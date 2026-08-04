"""Live auth tests use only the dedicated disposable-test Postgres DSN."""

from __future__ import annotations

import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event

import pytest

from edc_translation.auth import AuthError, Principal, issue_api_token
from edc_translation.postgres_backend import (
    AUTHENTICATE_TOKEN_SQL,
    MIGRATION_METADATA_SQL,
    POSTGRES_MIGRATIONS,
    RECORD_MIGRATION_SQL,
    PostgresMigrationRunner,
    PostgresTokenStore,
    connect,
)


def _dsn() -> str:
    return os.environ.get(
        "EDC_TRANSLATION_POSTGRES_LIVE_TEST_DSN",
        "postgresql://postgres:postgres@127.0.0.1:15432/edc_translation",
    )


def _has_postgres() -> bool:
    try:
        connection = connect(_dsn())
        connection.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _has_postgres(), reason="local Postgres integration service is unavailable"
)


@contextmanager
def _isolated_auth_schema(*, migrate: bool = True):
    schema = f"auth_v1_{uuid.uuid4().hex}"
    admin = connect(_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    connections = []

    def make_connection(*, application_name: str | None = None):
        options = f"-c search_path={schema}"
        session_name = f"{schema}_{application_name or len(connections)}"
        options += f" -c application_name={session_name}"
        connection = connect(_dsn(), options=options)
        connections.append(connection)
        return connection

    try:
        if migrate:
            setup = make_connection()
            PostgresMigrationRunner(setup).apply()
        yield make_connection
    finally:
        for connection in connections:
            connection.close()
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        cursor = admin.cursor()
        cursor.execute("SELECT to_regnamespace(%s)", (schema,))
        assert cursor.fetchone() == {"to_regnamespace": None}
        cursor.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE application_name LIKE %s",
            (f"{schema}%",),
        )
        assert cursor.fetchone() == {"count": 0}
        admin.close()


def _plan_index_names(plan: dict) -> set[str]:
    names: set[str] = set()
    index_name = plan.get("Index Name")
    if index_name:
        names.add(str(index_name))
    for child in plan.get("Plans", []):
        names.update(_plan_index_names(child))
    return names


def test_migration_006_preserves_legacy_rows_and_installs_unique_lookup_index():
    with _isolated_auth_schema(migrate=False) as make_connection:
        connection = make_connection()
        cursor = connection.cursor()
        for migration in POSTGRES_MIGRATIONS[:-1]:
            cursor.execute(migration.sql)
        cursor.execute(MIGRATION_METADATA_SQL)
        for migration in POSTGRES_MIGRATIONS[:-1]:
            cursor.execute(
                RECORD_MIGRATION_SQL,
                {
                    "version": migration.version,
                    "name": migration.name,
                    "checksum": migration.checksum,
                },
            )
        cursor.execute(
            """
            INSERT INTO auth_tokens (
                token_id, token_hash, tenant_id, scopes, created_by
            ) VALUES (
                'tok_legacy', 'legacy-hash', 'tenant-a', '[]'::jsonb, 'legacy'
            )
            """
        )
        connection.commit()

        PostgresMigrationRunner(connection).apply()

        cursor.execute(
            "SELECT token_version, lookup_digest, revision "
            "FROM auth_tokens WHERE token_id = 'tok_legacy'"
        )
        assert cursor.fetchone() == {
            "token_version": 0,
            "lookup_digest": None,
            "revision": 0,
        }
        cursor.execute(
            """
            SELECT i.indisunique, a.attnotnull
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indexrelid
            JOIN pg_attribute a
              ON a.attrelid = i.indrelid
             AND a.attname = 'lookup_digest'
            WHERE c.relname = 'uq_auth_tokens_lookup_digest'
            """
        )
        assert cursor.fetchone() == {"indisunique": True, "attnotnull": False}


def test_indexed_auth_success_reconnect_expiry_and_query_plan():
    with _isolated_auth_schema() as make_connection:
        connection = make_connection()
        issued = issue_api_token(
            tenant_id="tenant-a",
            scopes={"models:read"},
            created_by="service-a",
            now=1778880000,
        )
        store = PostgresTokenStore(connection)
        store.save(issued.record)

        principal = store.authenticate(issued.plaintext_token, now=1778880010)
        assert principal.token_id == issued.record.token_id
        connection.close()

        reconnected = make_connection()
        assert (
            PostgresTokenStore(reconnected)
            .authenticate(issued.plaintext_token, now=1778880020)
            .token_id
            == issued.record.token_id
        )
        cursor = reconnected.cursor()
        cursor.execute(
            "SELECT revision, extract(epoch from last_used_at)::bigint AS last_used_at "
            "FROM auth_tokens WHERE token_id = %s",
            (issued.record.token_id,),
        )
        assert cursor.fetchone() == {"revision": 2, "last_used_at": 1778880020}
        cursor.execute(
            "SELECT count(*) FROM audit_events "
            "WHERE resource = %s AND event_type = 'api_token.used'",
            (issued.record.token_id,),
        )
        assert cursor.fetchone() == {"count": 2}

        cursor.execute("SET LOCAL enable_seqscan = off")
        cursor.execute(
            "EXPLAIN (FORMAT JSON) " + AUTHENTICATE_TOKEN_SQL,
            {"lookup_digest": issued.record.lookup_digest},
        )
        explain = cursor.fetchone()["QUERY PLAN"]
        if isinstance(explain, str):
            explain = json.loads(explain)
        assert "uq_auth_tokens_lookup_digest" in _plan_index_names(explain[0]["Plan"])
        reconnected.rollback()

        expired = issue_api_token(
            tenant_id="tenant-a",
            scopes=set(),
            created_by="expired-service",
            ttl_seconds=5,
            now=100,
        )
        store = PostgresTokenStore(reconnected)
        store.save(expired.record)
        with pytest.raises(AuthError, match="expired or revoked"):
            store.authenticate(expired.plaintext_token, now=106)
        cursor.execute(
            "SELECT details FROM audit_events "
            "WHERE resource = %s AND event_type = 'api_token.denied'",
            (expired.record.token_id,),
        )
        assert cursor.fetchone()["details"] == {"reason": "expired"}


def test_auth_and_revoke_audit_failures_roll_back_all_token_mutations():
    with _isolated_auth_schema() as make_connection:
        connection = make_connection()
        success = issue_api_token(
            tenant_id="tenant-a", scopes=set(), created_by="service", now=100
        )
        expired = issue_api_token(
            tenant_id="tenant-a",
            scopes=set(),
            created_by="expired",
            ttl_seconds=1,
            now=100,
        )
        revocable = issue_api_token(
            tenant_id="tenant-a", scopes=set(), created_by="revoke", now=100
        )
        store = PostgresTokenStore(connection)
        for issued in (success, expired, revocable):
            store.save(issued.record)

        cursor = connection.cursor()
        cursor.execute(
            """
            CREATE FUNCTION reject_token_audit() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'injected token audit failure';
            END;
            $$;
            CREATE TRIGGER reject_token_audit
            BEFORE INSERT ON audit_events
            FOR EACH ROW
            WHEN (NEW.event_type LIKE 'api_token.%')
            EXECUTE FUNCTION reject_token_audit();
            """
        )
        connection.commit()

        with pytest.raises(Exception, match="injected token audit failure"):
            store.authenticate(success.plaintext_token, now=110)
        with pytest.raises(Exception, match="injected token audit failure"):
            store.authenticate(expired.plaintext_token, now=110)
        with pytest.raises(Exception, match="injected token audit failure"):
            store.revoke(
                revocable.record.token_id,
                tenant_id="tenant-a",
                principal=Principal(subject="admin", tenant_id="tenant-a"),
                now=110,
            )

        cursor.execute(
            "SELECT token_id, last_used_at, revoked_at, revision "
            "FROM auth_tokens ORDER BY token_id"
        )
        assert all(
            row["last_used_at"] is None
            and row["revoked_at"] is None
            and row["revision"] == 0
            for row in cursor.fetchall()
        )
        cursor.execute("SELECT count(*) FROM audit_events")
        assert cursor.fetchone() == {"count": 0}


class _PausingCommitConnection:
    def __init__(self, connection, ready: Event, release: Event) -> None:
        self._connection = connection
        self._ready = ready
        self._release = release

    def cursor(self):
        return self._connection.cursor()

    def commit(self) -> None:
        self._ready.set()
        if not self._release.wait(timeout=5):
            raise TimeoutError("revocation commit was not released")
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()


class _SignalingCursor:
    def __init__(self, cursor, started: Event) -> None:
        self._cursor = cursor
        self._started = started

    def execute(self, sql, params=None):
        if sql == AUTHENTICATE_TOKEN_SQL:
            self._started.set()
        return self._cursor.execute(sql, params)

    def fetchone(self):
        return self._cursor.fetchone()

    def close(self) -> None:
        self._cursor.close()


class _SignalingConnection:
    def __init__(self, connection, started: Event) -> None:
        self._connection = connection
        self._started = started

    def cursor(self):
        return _SignalingCursor(self._connection.cursor(), self._started)

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()


def test_revoke_wins_row_lock_and_waiting_auth_deterministically_denies():
    with _isolated_auth_schema() as make_connection:
        setup = make_connection()
        issued = issue_api_token(
            tenant_id="tenant-a", scopes=set(), created_by="service", now=100
        )
        PostgresTokenStore(setup).save(issued.record)

        revoke_ready = Event()
        release_revoke = Event()
        auth_started = Event()
        revoker = PostgresTokenStore(
            _PausingCommitConnection(
                make_connection(application_name="auth_revoke"),
                revoke_ready,
                release_revoke,
            )
        )
        authenticator = PostgresTokenStore(
            _SignalingConnection(
                make_connection(application_name="auth_waiter"), auth_started
            )
        )
        actor = Principal(subject="admin", tenant_id="tenant-a")

        with ThreadPoolExecutor(max_workers=2) as executor:
            revoke_future = executor.submit(
                revoker.revoke,
                issued.record.token_id,
                tenant_id="tenant-a",
                principal=actor,
                now=110,
            )
            assert revoke_ready.wait(timeout=5)
            auth_future = executor.submit(
                authenticator.authenticate, issued.plaintext_token, now=111
            )
            assert auth_started.wait(timeout=5)
            release_revoke.set()
            assert revoke_future.result(timeout=5).revoked_at == 110
            with pytest.raises(AuthError, match="expired or revoked"):
                auth_future.result(timeout=5)

        verify = make_connection().cursor()
        verify.execute(
            "SELECT revision, extract(epoch from revoked_at)::bigint AS revoked_at "
            "FROM auth_tokens WHERE token_id = %s",
            (issued.record.token_id,),
        )
        assert verify.fetchone() == {"revision": 1, "revoked_at": 110}
        verify.execute(
            "SELECT event_type, outcome FROM audit_events "
            "WHERE resource = %s ORDER BY audit_id",
            (issued.record.token_id,),
        )
        assert verify.fetchall() == [
            {"event_type": "api_token.revoked", "outcome": "success"},
            {"event_type": "api_token.denied", "outcome": "denied"},
        ]
