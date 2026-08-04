from __future__ import annotations

import json
from typing import Any

from edc_translation.auth import (
    ApiTokenRecord,
    AuditEvent,
    AuditOutcome,
    JsonTokenAuditStore,
    Principal,
    audit_event,
    issue_api_token,
    verify_api_token,
)
from edc_translation.postgres_backend import PostgresAuditStore, PostgresTokenStore


class FakeCursor:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> None:
        self.connection.executed.append((sql, params or {}))

    def fetchone(self) -> dict[str, Any] | None:
        if not self.connection.rows:
            return None
        return self.connection.rows.pop(0)

    def fetchall(self) -> list[dict[str, Any]]:
        rows = list(self.connection.rows)
        self.connection.rows.clear()
        return rows


class FakeConnection:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = list(rows or [])
        self.executed: list[tuple[str, dict[str, Any]]] = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def test_json_file_token_audit_store_persists_hash_only_across_reload(tmp_path):
    store_path = tmp_path / "security" / "token-audit.json"
    issued = issue_api_token(
        tenant_id="tenant-a",
        scopes={"translation:read", "evidence:read"},
        created_by="phase12-worker",
        ttl_seconds=300,
        now=1778880000,
    )

    first_store = JsonTokenAuditStore(store_path)
    first_store.save(issued.record)

    reloaded_store = JsonTokenAuditStore(store_path)
    principal = reloaded_store.principal_from_token(
        issued.plaintext_token,
        now=1778880030,
    )
    second_reload = JsonTokenAuditStore(store_path)
    tokens = second_reload.list(tenant_id="tenant-a")
    events = second_reload.list_events(
        tenant_id="tenant-a",
        event_type="api_token.used",
    )
    raw = store_path.read_text(encoding="utf-8")

    assert issued.plaintext_token not in raw
    assert principal.subject == "phase12-worker"
    assert principal.token_id == issued.record.token_id
    assert len(tokens) == 1
    assert tokens[0].token_hash.startswith("pbkdf2_sha256$210000$")
    assert verify_api_token(issued.plaintext_token, tokens[0].token_hash)
    assert tokens[0].last_used_at == 1778880030
    assert events[0].resource == issued.record.token_id
    assert events[0].timestamp == 1778880030


def test_json_file_audit_export_shape_retains_events_and_filters(tmp_path):
    store = JsonTokenAuditStore(tmp_path / "token-audit.json")
    tenant_a = Principal(subject="auditor-a", tenant_id="tenant-a")
    tenant_b = Principal(subject="auditor-b", tenant_id="tenant-b")

    store.record(
        audit_event(
            event_type="token.exported",
            outcome=AuditOutcome.SUCCESS,
            principal=tenant_a,
            resource="tok_export",
            details={"format": "json-file", "retention": "local-evidence"},
            now=1778880100,
        )
    )
    store.record(
        audit_event(
            event_type="token.exported",
            outcome=AuditOutcome.DENIED,
            principal=tenant_b,
            resource="tok_export",
            details={"reason": "wrong-tenant"},
            now=1778880110,
        )
    )

    exported = json.loads(store.path.read_text(encoding="utf-8"))
    retained = JsonTokenAuditStore(store.path).list_events(
        tenant_id="tenant-a",
        event_type="token.exported",
    )

    assert sorted(exported) == ["audit_events", "tokens"]
    assert exported["tokens"] == []
    assert len(exported["audit_events"]) == 2
    assert sorted(exported["audit_events"][0]) == [
        "details",
        "event_type",
        "outcome",
        "resource",
        "subject",
        "tenant_id",
        "timestamp",
    ]
    assert exported["audit_events"][0]["details"] == {
        "format": "json-file",
        "retention": "local-evidence",
    }
    assert retained == [
        AuditEvent(
            event_type="token.exported",
            outcome=AuditOutcome.SUCCESS,
            tenant_id="tenant-a",
            subject="auditor-a",
            resource="tok_export",
            timestamp=1778880100,
            details={"format": "json-file", "retention": "local-evidence"},
        )
    ]


def test_postgres_token_store_interface_uses_hash_only_params_and_decodes_rows():
    token_record = ApiTokenRecord(
        token_id="tok_phase12",
        token_hash="pbkdf2_sha256$210000$c2FsdA==$ZGlnZXN0",
        tenant_id="tenant-a",
        scopes=frozenset({"translation:read", "audit:read"}),
        created_by="phase12-worker",
        created_at=1778880200,
        expires_at=1778880300,
        revoked_at=None,
        last_used_at=1778880210,
        token_version=1,
        lookup_digest="a" * 64,
    )
    token_row = {
        "token_id": token_record.token_id,
        "token_hash": token_record.token_hash,
        "tenant_id": token_record.tenant_id,
        "scopes": ["audit:read", "translation:read"],
        "created_by": token_record.created_by,
        "created_at": token_record.created_at,
        "expires_at": token_record.expires_at,
        "revoked_at": None,
        "last_used_at": token_record.last_used_at,
        "token_version": 1,
        "lookup_digest": "a" * 64,
        "revision": 0,
    }

    save_connection = FakeConnection()
    PostgresTokenStore(save_connection).save(token_record)
    save_sql, save_params = save_connection.executed[0]

    list_connection = FakeConnection(rows=[token_row])
    listed = PostgresTokenStore(list_connection).list(tenant_id="tenant-a")

    get_connection = FakeConnection(rows=[token_row])
    fetched = PostgresTokenStore(get_connection).get("tok_phase12")

    assert "INSERT INTO auth_tokens" in save_sql
    assert save_params["token_hash"] == token_record.token_hash
    assert save_params["scopes"] == '["audit:read", "translation:read"]'
    assert "edc_plaintext" not in json.dumps(save_params)
    assert list_connection.executed[0][1] == {"tenant_id": "tenant-a"}
    assert listed == [token_record]
    assert get_connection.executed[0][1] == {"token_id": "tok_phase12"}
    assert fetched == token_record


def test_postgres_audit_store_interface_records_and_decodes_event_shape():
    event = AuditEvent(
        event_type="api_token.used",
        outcome=AuditOutcome.SUCCESS,
        tenant_id="tenant-a",
        subject="phase12-worker",
        resource="tok_phase12",
        timestamp=1778880400,
        details={"source": "phase12-local-test", "store": "postgres-adapter"},
    )
    row = {
        "event_type": event.event_type,
        "outcome": event.outcome.value,
        "tenant_id": event.tenant_id,
        "subject": event.subject,
        "resource": event.resource,
        "timestamp": event.timestamp,
        "details": event.details,
    }

    record_connection = FakeConnection()
    recorded = PostgresAuditStore(record_connection).record(event)
    record_sql, record_params = record_connection.executed[0]

    list_connection = FakeConnection(rows=[row])
    listed = PostgresAuditStore(list_connection).list_events(
        tenant_id="tenant-a",
        event_type="api_token.used",
    )

    assert recorded == event
    assert "INSERT INTO audit_events" in record_sql
    assert record_params == {
        "details": '{"source": "phase12-local-test", "store": "postgres-adapter"}',
        "event_type": "api_token.used",
        "outcome": "success",
        "resource": "tok_phase12",
        "subject": "phase12-worker",
        "tenant_id": "tenant-a",
        "timestamp": 1778880400,
    }
    assert list_connection.executed[0][1] == {
        "tenant_id": "tenant-a",
        "event_type": "api_token.used",
    }
    assert listed == [event]
