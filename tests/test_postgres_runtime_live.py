"""Real-Postgres integration coverage for the bounded process runtime.

These tests intentionally use a loopback-only test DSN by default. Set
``EDC_TRANSLATION_POSTGRES_LIVE_TEST_DSN`` to select another disposable test
database; the normal application DSN is not consulted so a production DSN
cannot be modified accidentally.
"""

from __future__ import annotations

import os
import threading
import time
import uuid
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import pytest

from edc_translation.postgres_runtime import (
    PostgresRuntime,
    PostgresRuntimeSettings,
)

psycopg = pytest.importorskip(
    "psycopg", reason="psycopg is required for live Postgres runtime tests"
)
psycopg_pool = pytest.importorskip(
    "psycopg_pool", reason="psycopg_pool is required for live pool tests"
)
from psycopg import sql  # noqa: E402
from psycopg.conninfo import make_conninfo  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402


_DEFAULT_TEST_DSN = "postgresql://postgres:postgres@127.0.0.1:15432/edc_translation"


@dataclass(frozen=True, slots=True)
class _LiveRuntime:
    runtime: PostgresRuntime
    admin: Any
    schema: str
    application_name: str

    def relation(self, table: str) -> Any:
        return sql.Identifier(self.schema, table)


def _scalar(row: Mapping[str, Any] | None) -> Any:
    assert row is not None
    return next(iter(row.values()))


def _pool_stats(runtime: PostgresRuntime) -> dict[str, int]:
    return {
        str(key): int(value)
        for key, value in runtime.require_pool().get_stats().items()
    }


def _assert_pool_idle(runtime: PostgresRuntime) -> None:
    deadline = time.monotonic() + 2.0
    stats: dict[str, int] = {}
    while time.monotonic() < deadline:
        stats = _pool_stats(runtime)
        if stats.get("requests_waiting", 0) == 0 and stats.get(
            "pool_available", 0
        ) == stats.get("pool_size", 0):
            return
        time.sleep(0.02)
    pytest.fail(f"Postgres pool retained checked-out resources: {stats}")


def _assert_runtime_sessions_closed(admin: Any, application_name: str) -> None:
    deadline = time.monotonic() + 2.0
    active = -1
    while time.monotonic() < deadline:
        with admin.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) AS active FROM pg_stat_activity "
                "WHERE application_name = %(application_name)s",
                {"application_name": application_name},
            )
            active = int(_scalar(cursor.fetchone()))
        if active == 0:
            return
        time.sleep(0.02)
    pytest.fail(f"Postgres runtime left {active} session(s) after bounded shutdown")


@pytest.fixture
def live_runtime() -> Iterator[_LiveRuntime]:
    """Start a 1..2 connection runtime in a disposable test database."""

    dsn = os.environ.get("EDC_TRANSLATION_POSTGRES_LIVE_TEST_DSN", _DEFAULT_TEST_DSN)
    try:
        control_admin = psycopg.connect(
            dsn,
            autocommit=True,
            connect_timeout=1,
            row_factory=dict_row,
            application_name="edc_p3_live_admin",
        )
        with control_admin.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception as exc:
        pytest.skip(
            "real Postgres unavailable at the configured live-test endpoint "
            f"({type(exc).__name__})"
        )

    unique = uuid.uuid4().hex
    database = f"edc_p3_pool_{unique}"
    application_name = f"edc_p3_pool_{unique[:24]}"
    runtime_dsn = make_conninfo(dsn, dbname=database)
    runtime = PostgresRuntime(
        PostgresRuntimeSettings(
            dsn=runtime_dsn,
            min_size=1,
            max_size=2,
            # Docker Desktop can take longer than one second to establish the
            # pool's first connection while the migration failure-path tests
            # are generating PostgreSQL I/O. Keep startup bounded without
            # making this integration fixture host-load sensitive.
            timeout_seconds=5.0,
            max_waiting=2,
            max_lifetime_seconds=30.0,
            max_idle_seconds=5.0,
            reconnect_timeout_seconds=2.0,
            shutdown_timeout_seconds=2.0,
            readiness_timeout_seconds=0.2,
            connect_timeout_seconds=2,
            statement_timeout_ms=10_000,
            lock_timeout_ms=2_000,
            idle_transaction_timeout_ms=5_000,
            application_name=application_name,
        )
    )
    database_created = False
    admin: Any | None = None
    try:
        with control_admin.cursor() as cursor:
            cursor.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database))
            )
        database_created = True
        admin = psycopg.connect(
            runtime_dsn,
            autocommit=True,
            connect_timeout=1,
            row_factory=dict_row,
            application_name="edc_p3_live_admin",
        )
        runtime.start()
        yield _LiveRuntime(
            runtime=runtime,
            admin=admin,
            schema="public",
            application_name=application_name,
        )
        if runtime.started:
            _assert_pool_idle(runtime)
    finally:
        try:
            runtime.close()
        finally:
            if admin is not None:
                admin.close()
            _assert_runtime_sessions_closed(control_admin, application_name)
            if database_created:
                with control_admin.cursor() as cursor:
                    cursor.execute(
                        sql.SQL("DROP DATABASE IF EXISTS {}").format(
                            sql.Identifier(database)
                        )
                    )
                    cursor.execute(
                        "SELECT count(*) AS databases FROM pg_database "
                        "WHERE datname = %(database)s",
                        {"database": database},
                    )
                    assert cursor.fetchone() == {"databases": 0}
            control_admin.close()


class _ForceRollback(RuntimeError):
    pass


def test_live_pool_isolates_concurrent_commit_from_other_rollback(
    live_runtime: _LiveRuntime,
) -> None:
    """P3-DB-002: simultaneous leases use distinct sessions and transactions."""

    table = f"tx_{uuid.uuid4().hex}"
    relation = live_runtime.relation(table)
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            sql.SQL(
                "CREATE TABLE {} (actor text PRIMARY KEY, value text NOT NULL)"
            ).format(relation)
        )

    a_inserted = threading.Event()
    b_committed = threading.Event()

    def transaction_a() -> tuple[int, int]:
        try:
            with live_runtime.runtime.connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid() AS pid")
                    pid = int(_scalar(cursor.fetchone()))
                    cursor.execute(
                        sql.SQL("INSERT INTO {} VALUES ('A', 'rolled-back')").format(
                            relation
                        )
                    )
                    a_inserted.set()
                    assert b_committed.wait(timeout=3.0)
                    cursor.execute(
                        sql.SQL(
                            "SELECT count(*) AS found FROM {} WHERE actor = 'B'"
                        ).format(relation)
                    )
                    sees_b = int(_scalar(cursor.fetchone()))
                    raise _ForceRollback
        except _ForceRollback:
            return pid, sees_b

    def transaction_b() -> tuple[int, int]:
        assert a_inserted.wait(timeout=3.0)
        with live_runtime.runtime.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid() AS pid")
                pid = int(_scalar(cursor.fetchone()))
                cursor.execute(
                    sql.SQL(
                        "SELECT count(*) AS found FROM {} WHERE actor = 'A'"
                    ).format(relation)
                )
                sees_uncommitted_a = int(_scalar(cursor.fetchone()))
                cursor.execute(
                    sql.SQL("INSERT INTO {} VALUES ('B', 'committed')").format(relation)
                )
        b_committed.set()
        return pid, sees_uncommitted_a

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_a = executor.submit(transaction_a)
        future_b = executor.submit(transaction_b)
        pid_a, a_saw_b = future_a.result(timeout=5.0)
        pid_b, b_saw_a = future_b.result(timeout=5.0)

    assert pid_a != pid_b
    assert b_saw_a == 0
    assert a_saw_b == 1
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            sql.SQL("SELECT actor, value FROM {} ORDER BY actor").format(relation)
        )
        assert cursor.fetchall() == [{"actor": "B", "value": "committed"}]


def test_live_pool_exhaustion_is_bounded_and_recovers(
    live_runtime: _LiveRuntime,
) -> None:
    """P3-DB-003: a third lease times out, then capacity is reusable."""

    with live_runtime.runtime.connection() as first:
        with live_runtime.runtime.connection() as second:
            with first.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid() AS pid")
                first_pid = int(_scalar(cursor.fetchone()))
            with second.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid() AS pid")
                second_pid = int(_scalar(cursor.fetchone()))
            assert first_pid != second_pid

            started = time.monotonic()
            with pytest.raises(psycopg_pool.PoolTimeout):
                with live_runtime.runtime.connection(timeout_seconds=0.15):
                    pytest.fail("exhausted pool unexpectedly granted a third lease")
            elapsed = time.monotonic() - started

    assert 0.10 <= elapsed < 0.75
    with live_runtime.runtime.connection(timeout_seconds=0.25) as recovered:
        with recovered.cursor() as cursor:
            cursor.execute("SELECT 1 AS value")
            assert _scalar(cursor.fetchone()) == 1


def test_live_pool_discards_terminated_idle_backend_without_replay(
    live_runtime: _LiveRuntime,
) -> None:
    """P3-DB-003/004: a broken idle lease is discarded and reconnected."""

    table = f"reconnect_{uuid.uuid4().hex}"
    relation = live_runtime.relation(table)
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            sql.SQL("CREATE TABLE {} (marker text PRIMARY KEY)").format(relation)
        )

    with live_runtime.runtime.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT pg_backend_pid() AS pid")
            terminated_pid = int(_scalar(cursor.fetchone()))
            cursor.execute(
                sql.SQL("INSERT INTO {} VALUES ('before-kill')").format(relation)
            )

    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            "SELECT pg_terminate_backend(%(pid)s) AS terminated",
            {"pid": terminated_pid},
        )
        assert _scalar(cursor.fetchone()) is True

    failed_at = time.monotonic()
    with pytest.raises(psycopg.OperationalError):
        with live_runtime.runtime.connection(timeout_seconds=0.25) as broken:
            with broken.cursor() as cursor:
                cursor.execute(
                    sql.SQL("INSERT INTO {} VALUES ('must-not-replay')").format(
                        relation
                    )
                )
    assert time.monotonic() - failed_at < 0.75
    assert _pool_stats(live_runtime.runtime).get("returns_bad", 0) >= 1

    reconnect_deadline = time.monotonic() + 2.0
    while True:
        try:
            with live_runtime.runtime.connection(timeout_seconds=0.25) as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid() AS pid")
                    reconnected_pid = int(_scalar(cursor.fetchone()))
                    cursor.execute(
                        sql.SQL("INSERT INTO {} VALUES ('after-reconnect')").format(
                            relation
                        )
                    )
            break
        except psycopg_pool.PoolTimeout:
            if time.monotonic() >= reconnect_deadline:
                raise
            time.sleep(0.02)

    assert reconnected_pid != terminated_pid
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            sql.SQL("SELECT marker FROM {} ORDER BY marker").format(relation)
        )
        assert cursor.fetchall() == [
            {"marker": "after-reconnect"},
            {"marker": "before-kill"},
        ]


def test_live_runtime_close_rejects_leases_and_reopen_is_idempotent(
    live_runtime: _LiveRuntime,
) -> None:
    """P3-DB-004: close is terminal until a clean, idempotent restart."""

    table = f"reopen_{uuid.uuid4().hex}"
    relation = live_runtime.relation(table)
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            sql.SQL("CREATE TABLE {} (marker text PRIMARY KEY)").format(relation)
        )

    def migration_snapshot() -> list[dict[str, Any]]:
        with live_runtime.runtime.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT version, name, checksum FROM edc_schema_migrations "
                    "ORDER BY version"
                )
                return list(cursor.fetchall())

    before_migrations = migration_snapshot()
    assert before_migrations
    with live_runtime.runtime.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("INSERT INTO {} VALUES ('before')").format(relation))

    first_pool = live_runtime.runtime.require_pool()
    live_runtime.runtime.close()
    assert live_runtime.runtime.readiness() == {
        "required": True,
        "ok": False,
        "detail": "runtime_closed",
    }
    with pytest.raises(RuntimeError, match="runtime is not started"):
        with live_runtime.runtime.connection():
            pytest.fail("closed runtime unexpectedly granted a lease")

    live_runtime.runtime.start()
    reopened_pool = live_runtime.runtime.require_pool()
    assert reopened_pool is not first_pool
    assert migration_snapshot() == before_migrations
    with live_runtime.runtime.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("INSERT INTO {} VALUES ('after')").format(relation))

    live_runtime.runtime.start()
    assert live_runtime.runtime.require_pool() is reopened_pool
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            sql.SQL("SELECT marker FROM {} ORDER BY marker").format(relation)
        )
        assert cursor.fetchall() == [{"marker": "after"}, {"marker": "before"}]


def test_live_close_drains_old_transaction_before_successful_reopen(
    live_runtime: _LiveRuntime,
) -> None:
    """Shutdown closes admission, then waits for the old transaction commit."""

    table = f"drain_{uuid.uuid4().hex}"
    relation = live_runtime.relation(table)
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            sql.SQL("CREATE TABLE {} (marker text PRIMARY KEY)").format(relation)
        )

    operation_entered = threading.Event()
    release_operation = threading.Event()

    def old_operation() -> None:
        with live_runtime.runtime.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    sql.SQL("INSERT INTO {} VALUES ('old')").format(relation)
                )
            operation_entered.set()
            assert release_operation.wait(timeout=3.0)

    with ThreadPoolExecutor(max_workers=2) as executor:
        old_future = executor.submit(old_operation)
        assert operation_entered.wait(timeout=2.0)
        close_future = executor.submit(live_runtime.runtime.close)

        admission_deadline = time.monotonic() + 1.0
        while (
            live_runtime.runtime._accepting_connections
            and time.monotonic() < admission_deadline
        ):
            time.sleep(0.01)
        assert not live_runtime.runtime._accepting_connections
        assert not close_future.done()
        with pytest.raises(RuntimeError, match="not accepting"):
            with live_runtime.runtime.connection():
                pytest.fail("shutdown unexpectedly admitted a new operation")

        release_operation.set()
        old_future.result(timeout=3.0)
        close_future.result(timeout=3.0)

    # close() cannot return until the pool context has committed the old lease.
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(sql.SQL("SELECT marker FROM {}").format(relation))
        assert cursor.fetchall() == [{"marker": "old"}]

    live_runtime.runtime.start()
    with live_runtime.runtime.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("INSERT INTO {} VALUES ('new')").format(relation))
    with live_runtime.admin.cursor() as cursor:
        cursor.execute(
            sql.SQL("SELECT marker FROM {} ORDER BY marker").format(relation)
        )
        assert cursor.fetchall() == [{"marker": "new"}, {"marker": "old"}]
