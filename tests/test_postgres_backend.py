from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Event, Lock
import uuid

import pytest

import edc_translation.postgres_backend as postgres_backend
from edc_translation.governance import (
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.contracts import canonical_json_sha256
from edc_translation.postgres_backend import (
    BASELINE_SCHEMA_VERSION,
    AUTHENTICATE_TOKEN_SQL,
    CATALOG_POSTCONDITION_SQL,
    CLAIM_WORK_SQL,
    GOVERNANCE_SCHEMA_VERSION,
    INSERT_DEAD_LETTER_SQL,
    KAFKA_SCHEMA_VERSION,
    LIST_APPLIED_MIGRATIONS_SQL,
    MARK_OUTBOX_FAILED_SQL,
    MIGRATION_LOCK_SQL,
    MIGRATION_METADATA_SQL,
    MODEL_APPROVAL_SCHEMA_VERSION,
    POSTGRES_SCHEMA_SQL,
    POSTGRES_KAFKA_OUTBOX_REASSEMBLY_SQL,
    POSTGRES_INDEXED_AUTH_TOKEN_SQL,
    POSTGRES_MODEL_APPROVAL_LIFECYCLE_SQL,
    POSTGRES_MIGRATIONS,
    RECORD_MIGRATION_SQL,
    RESULT_SUBMISSION_DIGEST_METADATA_KEY,
    SAVE_AUDIT_EVENT_SQL,
    SAVE_RESULT_SQL,
    SCHEMA_VERSION,
    PostgresAuditStore,
    PostgresEvidenceStore,
    PostgresJobRepository,
    PostgresMigrationRunner,
    PostgresMigrationStateError,
    PostgresModelRegistryStore,
    PostgresOutbox,
    PostgresReassemblyStore,
    PostgresReviewRepository,
    PostgresQueueSettings,
    PostgresResultStore,
    PostgresSubmitWorkQueue,
    PostgresTransactionalOutboxSubmitQueue,
    PostgresTokenStore,
    PostgresWorkQueue,
    connect,
    durable_sql_contract,
    migration_sql,
    queue_sql_contract,
    _durable_submission_identity,
    POSTGRES_LEASE_FENCING_SQL,
    AUTH_TOKEN_SCHEMA_VERSION,
    LEASE_FENCING_SCHEMA_VERSION,
)
from edc_translation.auth import (
    ApiTokenRecord,
    AuditEvent,
    AuditOutcome,
    AuthError,
    Principal,
    issue_api_token,
)
from edc_translation.jobs import IdempotencyConflictError, TranslationWorkItem
from edc_translation.model_registry import ModelBundleStatus, ModelLifecycleConflict
from edc_translation.outbox_contracts import (
    OutboxPublisher,
    build_outbox_event,
    build_document_segment_fanout,
    build_segment_requested_outbox_event,
    message_idempotency_key,
    topic_for_event,
)
from edc_translation.stores import ResultRecord
from edc_translation.worker import TranslationWorkerResult

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


def _document_bundle() -> dict:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _governance_snapshot(tenant_id: str) -> dict:
    return resolve_governance_snapshot(
        tenant_id=tenant_id,
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    ).to_dict()


class FakeCursor:
    def __init__(self, connection: "FakeConnection") -> None:
        self.connection = connection

    def execute(self, sql, params=None):
        self.connection.executed.append((sql, params or {}))
        if self.connection.fail_on_sql and self.connection.fail_on_sql in sql:
            raise self.connection.fail_exception

    def fetchone(self):
        if not self.connection.rows:
            return None
        return self.connection.rows.pop(0)

    def fetchall(self):
        rows = list(self.connection.rows)
        self.connection.rows.clear()
        return rows


class FakeConnection:
    def __init__(
        self,
        rows=None,
        *,
        fail_on_sql: str | None = None,
        fail_exception: Exception | None = None,
    ) -> None:
        self.rows = list(rows or [])
        self.executed: list[tuple[str, dict]] = []
        self.commits = 0
        self.rollbacks = 0
        self.fail_on_sql = fail_on_sql
        self.fail_exception = fail_exception or RuntimeError(
            "injected migration failure"
        )

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def _model_registry_row(
    model_id: str,
    *,
    tenant_id: str = "tenant-a",
    state: str = "candidate",
    version: int = 0,
    approved: bool = False,
) -> dict:
    return {
        "tenant_id": tenant_id,
        "model_id": model_id,
        "path": f"/models/{model_id}",
        "valid": True,
        "approved": approved,
        "errors": [],
        "provenance": {"weights_sha256": "a" * 64},
        "engine_family": "ct2_nmt",
        "license": None,
        "vram_profile": "gpu-16gb",
        "cache_location": None,
        "quality_evidence_ref": None,
        "lifecycle_state": state,
        "lifecycle_version": version,
        "updated_at": "2026-07-11T12:00:00Z",
    }


def _model_transition_row(
    model_id: str,
    *,
    action: str,
    from_state: str,
    to_state: str,
    version: int,
) -> dict:
    return {
        "tenant_id": "tenant-a",
        "model_id": model_id,
        "action": action,
        "from_state": from_state,
        "to_state": to_state,
        "actor": "principal:operator",
        "reference": "change://42",
        "reason": "reviewed transition",
        "lifecycle_version": version,
        "created_at": "2026-07-11T12:00:00Z",
    }


def _terminal_segment_job_row() -> dict:
    return {
        "job_id": "job-1",
        "status": "succeeded",
        "document_id": "doc-1",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "metadata": {"expected_segment_ids": ["seg-1", "seg-2"]},
    }


def _segment_result_message(segment_id: str, expected_segment_ids: list[str]) -> dict:
    return {
        "payload": {
            "job_id": "job-1",
            "tenant_id": "tenant-a",
            "segment_id": segment_id,
            "document_id": "doc-1",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "metadata": {"expected_segment_ids": expected_segment_ids},
        }
    }


def _fanout_event(segment_id: str) -> dict:
    governance = _governance_snapshot("tenant-a")
    return build_segment_requested_outbox_event(
        job_id="job-1",
        work_id=f"job-1:{segment_id}",
        segment_id=segment_id,
        document_id="doc-1",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        text="hello",
        span_ids=[segment_id],
        glossary_ids=[],
        instruction_set_id=str(governance["instruction_set"]["instruction_set_id"]),
        governance_snapshot=governance,
    )


def _running_segment_job_row(*, metadata: dict | None = None) -> dict:
    return {
        "job_id": "job-1",
        "status": "running",
        "document_id": "doc-1",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "metadata": metadata or {},
    }


def test_trusted_fanout_persists_contract_and_events_in_one_transaction() -> None:
    connection = FakeConnection([_running_segment_job_row()])
    events = [_fanout_event("seg-1"), _fanout_event("seg-2")]

    segment_ids = PostgresOutbox(connection).enqueue_segment_fanout(
        job_id="job-1",
        tenant_id="tenant-a",
        events=events,
    )

    assert segment_ids == ["seg-1", "seg-2"]
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert "FOR UPDATE" in connection.executed[0][0]
    assert "expected_segment_ids" in connection.executed[2][0]
    assert connection.executed[2][1]["expected"] == '["seg-1", "seg-2"]'
    assert all(
        "INSERT INTO translation_outbox" in sql
        for sql, _params in connection.executed[3:]
    )
    inserted_messages = [
        json.loads(params["payload"]) for _sql, params in connection.executed[3:]
    ]
    assert all(
        message["payload"]["metadata"]["expected_segment_ids"] == ["seg-1", "seg-2"]
        for message in inserted_messages
    )
    assert all(
        message["idempotency_key"] == message_idempotency_key(message)
        for message in inserted_messages
    )


def test_trusted_fanout_is_claimable_and_publishable_after_contract_injection() -> None:
    enqueue_connection = FakeConnection([_running_segment_job_row()])
    PostgresOutbox(enqueue_connection).enqueue_segment_fanout(
        job_id="job-1",
        tenant_id="tenant-a",
        events=[_fanout_event("seg-1")],
    )
    inserted = json.loads(enqueue_connection.executed[-1][1]["payload"])

    class ClaimCursor:
        def __init__(self, connection) -> None:
            self.connection = connection
            self.operation = ""

        def execute(self, sql, params=None):
            self.operation = sql
            self.connection.executed.append((sql, params or {}))
            if "UPDATE translation_outbox o" in sql:
                self.connection.event.update(
                    {
                        "status": "publishing",
                        "publish_attempts": 1,
                        "claimed_by": params["owner_id"],
                        "claim_token": params["claim_token"],
                    }
                )

        def fetchall(self):
            return [dict(self.connection.event)]

        def fetchone(self):
            if "SET status = 'published'" in self.operation:
                return {"outbox_id": 1}
            return None

    class ClaimConnection:
        def __init__(self) -> None:
            self.event = {
                "outbox_id": 1,
                "aggregate_type": "translation_job",
                "aggregate_id": "job-1",
                "event_type": "translation.segment.requested",
                "payload": inserted,
                "status": "pending",
                "publish_attempts": 0,
                "claimed_at": None,
                "claimed_by": None,
                "claim_token": None,
                "created_at": "2026-07-10T00:00:00Z",
                "published_at": None,
                "last_error": None,
            }
            self.executed = []
            self.commits = 0

        def cursor(self):
            return ClaimCursor(self)

        def commit(self):
            self.commits += 1

        def rollback(self):
            raise AssertionError("publishable fanout must not roll back")

    class Publisher:
        def __init__(self) -> None:
            self.messages = []

        def publish_message(self, *, topic, key, message):
            self.messages.append((topic, key, message))

    claim_connection = ClaimConnection()
    publisher = Publisher()
    summary = OutboxPublisher(
        PostgresOutbox(claim_connection),
        publisher,
        owner_id="publisher-a",
    ).publish_once()

    assert summary.published == 1
    assert publisher.messages[0][0:2] == ("translation-segments", "seg-1")
    assert publisher.messages[0][2]["idempotency_key"] == message_idempotency_key(
        publisher.messages[0][2]
    )


def test_trusted_fanout_identical_retry_does_not_insert_duplicate_rows() -> None:
    event = _fanout_event("seg-1")
    canonical = json.loads(json.dumps(event["payload"]))
    canonical["payload"]["metadata"]["expected_segment_ids"] = ["seg-1"]
    canonical["idempotency_key"] = message_idempotency_key(canonical)
    existing = {
        "outbox_id": 9,
        "aggregate_type": "translation_job",
        "aggregate_id": "job-1",
        "event_type": "translation.segment.requested",
        "payload": canonical,
        "status": "pending",
        "publish_attempts": 0,
    }
    connection = FakeConnection(
        [
            _running_segment_job_row(metadata={"expected_segment_ids": ["seg-1"]}),
            existing,
        ]
    )

    result = PostgresOutbox(connection).enqueue_segment_fanout(
        job_id="job-1", tenant_id="tenant-a", events=[event]
    )

    assert result == ["seg-1"]
    assert connection.commits == 1
    assert not any(
        "INSERT INTO translation_outbox" in sql for sql, _ in connection.executed
    )


def test_trusted_fanout_rejects_conflicting_caller_contract() -> None:
    connection = FakeConnection([_running_segment_job_row()])
    event = _fanout_event("seg-1")
    event["payload"]["payload"]["metadata"] = {
        "expected_segment_ids": ["other-segment"]
    }
    event["payload"].pop("idempotency_key", None)

    with pytest.raises(ValueError, match="conflicts with derived order"):
        PostgresOutbox(connection).enqueue_segment_fanout(
            job_id="job-1", tenant_id="tenant-a", events=[event]
        )

    assert connection.executed == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("document_id", "other-document"),
        ("target_language", "de"),
        ("provider_id", "other-provider"),
    ],
)
def test_trusted_fanout_rejects_durable_execution_identity_mismatch(
    field: str, value: str
) -> None:
    connection = FakeConnection([_running_segment_job_row()])
    event = _fanout_event("seg-1")
    event["payload"]["payload"][field] = value
    if field in {"document_id", "provider_id"}:
        event["payload"]["headers"][field] = value
    event["payload"].pop("idempotency_key", None)

    with pytest.raises(ValueError, match="durable job execution contract"):
        PostgresOutbox(connection).enqueue_segment_fanout(
            job_id="job-1", tenant_id="tenant-a", events=[event]
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_trusted_fanout_rolls_back_contract_when_outbox_insert_fails() -> None:
    connection = FakeConnection(
        [_running_segment_job_row()],
        fail_on_sql="INSERT INTO translation_outbox",
    )

    with pytest.raises(RuntimeError, match="injected migration failure"):
        PostgresOutbox(connection).enqueue_segment_fanout(
            job_id="job-1",
            tenant_id="tenant-a",
            events=[_fanout_event("seg-1")],
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert "expected_segment_ids" in connection.executed[2][0]


def test_generic_outbox_cannot_bypass_trusted_fanout_contract() -> None:
    connection = FakeConnection()
    event = _fanout_event("seg-1")

    with pytest.raises(ValueError, match="enqueue_segment_fanout"):
        PostgresOutbox(connection).enqueue(
            aggregate_type=event["aggregate_type"],
            aggregate_id=event["aggregate_id"],
            event_type=event["event_type"],
            payload=event["payload"],
        )

    assert connection.executed == []


def test_outbox_enqueue_rejects_ungoverned_submitted_job_before_db_write() -> None:
    connection = FakeConnection()
    bare_item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_poison",
        work_id="work_poison",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
    )
    event = build_outbox_event(
        job_id=bare_item.resolved_job_id,
        tenant_id=bare_item.tenant_id,
        event_type="translation.job.submitted",
        key=bare_item.resolved_work_id,
        payload=bare_item.to_message(),
    )

    with pytest.raises(ValueError, match="requires governance_snapshot"):
        PostgresOutbox(connection).enqueue(
            aggregate_type=event["aggregate_type"],
            aggregate_id=event["aggregate_id"],
            event_type=event["event_type"],
            payload=event["payload"],
        )

    assert connection.executed == []
    assert connection.commits == 0


def test_outbox_enqueue_rejects_identity_mismatch_before_db_write() -> None:
    connection = FakeConnection()
    item = queue_item()
    event = build_outbox_event(
        job_id=item.resolved_job_id,
        tenant_id=item.tenant_id,
        event_type="translation.job.submitted",
        key=item.resolved_work_id,
        payload=item.to_message(),
    )
    # aggregate_id / job_id mismatch must not write.
    with pytest.raises(ValueError, match="aggregate_id|job_id"):
        PostgresOutbox(connection).enqueue(
            aggregate_type=event["aggregate_type"],
            aggregate_id="wrong-job-id",
            event_type=event["event_type"],
            payload=event["payload"],
        )
    assert connection.executed == []


def test_outbox_enqueue_accepts_governed_submitted_job() -> None:
    connection = FakeConnection(
        rows=[
            {
                "outbox_id": 1,
                "aggregate_type": "translation_job",
                "aggregate_id": "trjob_pg",
                "event_type": "translation.job.submitted",
                "payload": {},
                "status": "pending",
                "publish_attempts": 0,
                "claimed_at": None,
                "claimed_by": None,
                "claim_token": None,
                "created_at": "2026-05-16T00:00:00Z",
                "published_at": None,
                "last_error": None,
            }
        ]
    )
    item = queue_item()
    event = build_outbox_event(
        job_id=item.resolved_job_id,
        tenant_id=item.tenant_id,
        event_type="translation.job.submitted",
        key=item.resolved_work_id,
        payload=item.to_message(),
    )
    row = PostgresOutbox(connection).enqueue(
        aggregate_type=event["aggregate_type"],
        aggregate_id=event["aggregate_id"],
        event_type=event["event_type"],
        payload=event["payload"],
    )
    assert row["outbox_id"] == 1
    assert len(connection.executed) == 1
    assert "INSERT INTO translation_outbox" in connection.executed[0][0]


def test_outbox_enqueue_rejects_bare_governed_work_item_before_db_write() -> None:
    connection = FakeConnection()
    item = queue_item()

    with pytest.raises(ValueError, match="message missing required fields"):
        PostgresOutbox(connection).enqueue(
            aggregate_type="translation_job",
            aggregate_id=item.resolved_job_id,
            event_type="translation.job.submitted",
            payload=item.to_message(),
        )

    assert connection.executed == []
    assert connection.commits == 0


def test_segment_fanout_rejects_ungoverned_segment_before_db_write() -> None:
    connection = FakeConnection([_running_segment_job_row()])
    event = build_segment_requested_outbox_event(
        job_id="job-1",
        work_id="job-1:seg-1",
        segment_id="seg-1",
        document_id="doc-1",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        text="hello",
        span_ids=["seg-1"],
        glossary_ids=[],
        instruction_set_id=str(
            _governance_snapshot("tenant-a")["instruction_set"]["instruction_set_id"]
        ),
        governance_snapshot=_governance_snapshot("tenant-a"),
    )
    # Strip root governance after builder validation to simulate a malformed
    # durable producer input; zero DB side effects are required.
    message = dict(event["payload"])
    payload = dict(message["payload"])
    payload.pop("governance_snapshot", None)
    message["payload"] = payload
    message.pop("idempotency_key", None)
    event = {**event, "payload": message}

    with pytest.raises(ValueError, match="requires governance_snapshot"):
        PostgresOutbox(connection).enqueue_segment_fanout(
            job_id="job-1",
            tenant_id="tenant-a",
            events=[event],
        )
    assert connection.executed == []
    assert connection.commits == 0


def test_segment_fanout_rejects_invalid_caller_idempotency_before_db_write() -> None:
    connection = FakeConnection([_running_segment_job_row()])
    event = _fanout_event("seg-1")
    event["payload"]["idempotency_key"] = "not-the-canonical-key"

    with pytest.raises(ValueError, match="idempotency_key"):
        PostgresOutbox(connection).enqueue_segment_fanout(
            job_id="job-1", tenant_id="tenant-a", events=[event]
        )

    assert connection.executed == []
    assert connection.commits == 0


def test_segment_result_cannot_establish_self_declared_singleton_contract() -> None:
    connection = FakeConnection([_running_segment_job_row()])

    with pytest.raises(ValueError, match="no trusted expected_segment_ids"):
        PostgresJobRepository(connection).persist_segment_result_atomic(
            result_message=_segment_result_message("seg-1", ["seg-1"]),
            expected_segment_ids=["seg-1"],
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert len(connection.executed) == 1
    assert "FOR UPDATE" in connection.executed[0][0]


def test_terminal_segment_replay_validates_durable_contract_before_commit() -> None:
    message = _segment_result_message("seg-1", ["seg-1", "seg-2"])
    connection = FakeConnection(
        [
            _terminal_segment_job_row(),
            {
                "job_id": "job-1",
                "segment_id": "seg-1",
                "idempotency_key": message_idempotency_key(message),
                "message": message,
                "created_at": None,
            },
        ]
    )
    repository = PostgresJobRepository(connection)

    result = repository.persist_segment_result_atomic(
        result_message=message,
        expected_segment_ids=["seg-1", "seg-2"],
    )

    assert result["replayed"] is True
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert len(connection.executed) == 2
    assert "FOR UPDATE" in connection.executed[0][0]
    assert "translation_segment_results" in connection.executed[1][0]


def test_terminal_segment_replay_rejects_absent_durable_result() -> None:
    connection = FakeConnection([_terminal_segment_job_row(), None])
    repository = PostgresJobRepository(connection)

    with pytest.raises(ValueError, match="no durable segment result"):
        repository.persist_segment_result_atomic(
            result_message=_segment_result_message("seg-2", ["seg-1", "seg-2"]),
            expected_segment_ids=["seg-1", "seg-2"],
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_failed_terminal_parent_persists_unseen_late_segment_without_reopening() -> (
    None
):
    job = _terminal_segment_job_row()
    job["status"] = "failed"
    connection = FakeConnection(
        [
            job,
            None,
            {"job_id": "job-1", "segment_id": "seg-2"},
        ]
    )
    message = _segment_result_message("seg-2", ["seg-1", "seg-2"])

    result = PostgresJobRepository(connection).persist_segment_result_atomic(
        result_message=message,
        expected_segment_ids=["seg-1", "seg-2"],
    )

    assert result == {
        "ready": False,
        "job_id": "job-1",
        "job_terminal_status": "failed",
        "replayed": False,
        "late_segment_persisted": True,
    }
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert "translation_segment_results" in connection.executed[-1][0]


def test_terminal_segment_replay_rejects_conflicting_durable_result() -> None:
    incoming = _segment_result_message("seg-1", ["seg-1", "seg-2"])
    stored = _segment_result_message("seg-1", ["seg-1", "seg-2"])
    stored["payload"]["provider_id"] = "other-provider"
    connection = FakeConnection(
        [
            _terminal_segment_job_row(),
            {
                "job_id": "job-1",
                "segment_id": "seg-1",
                "idempotency_key": message_idempotency_key(stored),
                "message": stored,
                "created_at": None,
            },
        ]
    )
    repository = PostgresJobRepository(connection)

    with pytest.raises(ValueError, match="conflicting terminal segment replay"):
        repository.persist_segment_result_atomic(
            result_message=incoming,
            expected_segment_ids=["seg-1", "seg-2"],
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("document_id", "other-document", "identity does not match"),
        ("target_language", "de", "execution contract"),
        ("provider_id", "other-provider", "execution contract"),
    ],
)
def test_segment_durable_identity_validation_rolls_back_locked_transaction(
    field: str, value: str, message: str
) -> None:
    result_message = _segment_result_message("seg-1", ["seg-1", "seg-2"])
    result_message["payload"][field] = value
    connection = FakeConnection([_terminal_segment_job_row()])

    with pytest.raises(ValueError, match=message):
        PostgresJobRepository(connection).persist_segment_result_atomic(
            result_message=result_message,
            expected_segment_ids=["seg-1", "seg-2"],
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert len(connection.executed) == 1
    assert "FOR UPDATE" in connection.executed[0][0]


@pytest.mark.parametrize(
    ("segment_id", "expected", "message"),
    [
        ("seg-1", ["seg-1", "seg-3"], "conflicts with durable"),
        ("seg-3", ["seg-1", "seg-2"], "outside expected_segment_ids"),
    ],
)
def test_terminal_segment_replay_rolls_back_contract_conflict(
    segment_id: str, expected: list[str], message: str
) -> None:
    connection = FakeConnection([_terminal_segment_job_row()])
    repository = PostgresJobRepository(connection)

    with pytest.raises(ValueError, match=message):
        repository.persist_segment_result_atomic(
            result_message=_segment_result_message(segment_id, expected),
            expected_segment_ids=expected,
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert len(connection.executed) == 1


def test_postgres_schema_includes_required_durable_tables():
    schema = migration_sql()

    for table in (
        "translation_jobs",
        "translation_work_queue",
        "translation_results",
        "auth_tokens",
        "audit_events",
        "model_registry",
        "current_model_state",
        "evidence_bundles",
        "translation_outbox",
        "translation_dead_letters",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in schema

    assert "FOR UPDATE SKIP LOCKED" not in POSTGRES_SCHEMA_SQL
    assert "edc_schema_migrations" in schema
    assert "CREATE TABLE translation_segment_results" in schema
    assert "CREATE TABLE translation_reassemblies" in schema
    assert "ADD COLUMN publish_attempts" in schema
    assert "ADD COLUMN claimed_at" in schema
    assert "CREATE TABLE model_registry_transition_audit" in schema


def test_kafka_outbox_migration_is_append_only_after_existing_history():
    assert [migration.version for migration in POSTGRES_MIGRATIONS] == [
        BASELINE_SCHEMA_VERSION,
        "2026_07_10_002",
        KAFKA_SCHEMA_VERSION,
        MODEL_APPROVAL_SCHEMA_VERSION,
        GOVERNANCE_SCHEMA_VERSION,
        AUTH_TOKEN_SCHEMA_VERSION,
        LEASE_FENCING_SCHEMA_VERSION,
    ]
    assert POSTGRES_MIGRATIONS[-5].sql == POSTGRES_KAFKA_OUTBOX_REASSEMBLY_SQL
    assert POSTGRES_MIGRATIONS[-5].name == "kafka_outbox_reassembly"
    assert POSTGRES_MIGRATIONS[-4].sql == POSTGRES_MODEL_APPROVAL_LIFECYCLE_SQL
    assert POSTGRES_MIGRATIONS[-4].name == "model_approval_lifecycle"
    assert POSTGRES_MIGRATIONS[-3].name == "durable_governance_and_review_ledgers"
    assert POSTGRES_MIGRATIONS[-2].sql == POSTGRES_INDEXED_AUTH_TOKEN_SQL
    assert POSTGRES_MIGRATIONS[-2].name == "indexed_versioned_auth_tokens"
    assert POSTGRES_MIGRATIONS[-1].sql == POSTGRES_LEASE_FENCING_SQL
    assert POSTGRES_MIGRATIONS[-1].name == "queue_lease_fencing"
    assert POSTGRES_MIGRATIONS[-1].version == SCHEMA_VERSION
    assert "CREATE UNIQUE INDEX uq_auth_tokens_lookup_digest" in (
        POSTGRES_INDEXED_AUTH_TOKEN_SQL
    )
    assert "lookup_digest = %(lookup_digest)s" in AUTHENTICATE_TOKEN_SQL
    assert "FOR UPDATE" in AUTHENTICATE_TOKEN_SQL
    assert "IF NOT EXISTS" not in POSTGRES_KAFKA_OUTBOX_REASSEMBLY_SQL
    assert "translation_segment_results" in CATALOG_POSTCONDITION_SQL
    assert "translation_reassemblies" in CATALOG_POSTCONDITION_SQL
    assert "publish_attempts" in CATALOG_POSTCONDITION_SQL
    assert "model_registry_transition_audit" in CATALOG_POSTCONDITION_SQL
    assert "PRIMARY KEY (tenant_id, model_id)" in (
        POSTGRES_MODEL_APPROVAL_LIFECYCLE_SQL
    )
    assert "SET approved = false" in POSTGRES_MODEL_APPROVAL_LIFECYCLE_SQL
    assert "model registry transition audit is append-only" in (
        POSTGRES_MODEL_APPROVAL_LIFECYCLE_SQL
    )


def test_postgres_model_registry_schema_includes_cache_planning_columns():
    schema = migration_sql()

    for column in (
        "engine_family text",
        "license text",
        "vram_profile text",
        "cache_location text",
        "quality_evidence_ref text",
        "tenant_id text NOT NULL DEFAULT 'standalone'",
        "lifecycle_state text NOT NULL DEFAULT 'candidate'",
        "lifecycle_version bigint NOT NULL DEFAULT 0",
        "updated_at timestamptz NOT NULL DEFAULT now()",
    ):
        assert column in schema


def test_postgres_queue_claim_uses_skip_locked_and_worker_id():
    assert "FOR UPDATE SKIP LOCKED" in CLAIM_WORK_SQL
    assert "locked_by = %(worker_id)s" in CLAIM_WORK_SQL
    assert "lease_token = %(lease_token)s" in CLAIM_WORK_SQL
    assert "lease_ttl_seconds" in CLAIM_WORK_SQL
    assert "clock_timestamp()" in CLAIM_WORK_SQL
    assert "lease_generation" in CLAIM_WORK_SQL
    assert "attempts < %(max_attempts)s" in CLAIM_WORK_SQL
    assert "make_interval(secs => %(lease_ttl_seconds)s)" in CLAIM_WORK_SQL
    assert "RETURNING q.work_id, q.job_id, q.payload, q.attempts" in CLAIM_WORK_SQL
    # Fenced terminal/renew paths must not require unexpired lease (token+generation fence).
    from edc_translation.postgres_backend import (
        MARK_WORK_FAILED_SQL,
        MARK_WORK_SUCCEEDED_SQL,
        RENEW_WORK_LEASE_SQL,
    )

    for sql in (MARK_WORK_SUCCEEDED_SQL, MARK_WORK_FAILED_SQL, RENEW_WORK_LEASE_SQL):
        assert "lease_expires_at > clock_timestamp()" not in sql
        assert "lease_token = %(lease_token)s" in sql
        assert "lease_generation = %(lease_generation)s" in sql


def test_postgres_queue_sql_contract_names_all_operations():
    contract = queue_sql_contract()

    assert set(contract) == {
        "enqueue_work_item",
        "get_work_item_by_work_id",
        "claim_work",
        "renew_work_lease",
        "mark_work_succeeded",
        "mark_work_failed",
        "reap_expired_max_attempt_work",
    }
    assert "INSERT INTO translation_work_queue" in contract["enqueue_work_item"]
    assert "FROM translation_work_queue" in contract["get_work_item_by_work_id"]
    assert "UPDATE translation_work_queue" in contract["mark_work_succeeded"]
    assert "max_attempts" in contract["mark_work_failed"]


def test_postgres_durable_sql_contract_names_runtime_operations():
    contract = durable_sql_contract()

    for name in (
        "insert_translation_job",
        "save_result",
        "save_evidence_bundle",
        "save_audit_event",
        "save_token",
        "save_model_status",
        "upsert_current_model_state",
        "transition_model_lifecycle",
        "insert_model_transition",
        "list_model_transitions",
        "enqueue_outbox_event",
        "claim_outbox_events",
        "mark_outbox_published",
        "mark_outbox_failed",
    ):
        assert name in contract

    assert "translation_outbox" in contract["enqueue_outbox_event"]
    assert "current_model_state" in contract["upsert_current_model_state"]
    assert "evidence_bundles" in contract["save_evidence_bundle"]
    assert "failed" in contract["mark_outbox_failed"]
    assert "translation_dead_letters" in contract["insert_dead_letter"]


def test_postgres_queue_settings_builds_driver_params():
    settings = PostgresQueueSettings(
        worker_id="worker-1",
        max_attempts=5,
        retry_delay_seconds=120,
        visibility_timeout_seconds=60,
    )

    assert settings.claim_params(lease_token="tok-a") == {
        "worker_id": "worker-1",
        "lease_token": "tok-a",
        "lease_ttl_seconds": 60,
        "max_attempts": 5,
        "visibility_timeout_seconds": 60,
    }
    assert settings.fail_params(
        work_id="work-1",
        error_json='{"code":"boom"}',
        lease_token="tok-a",
        lease_generation=2,
    ) == {
        "work_id": "work-1",
        "error": '{"code":"boom"}',
        "worker_id": "worker-1",
        "max_attempts": 5,
        "retry_delay_seconds": 120,
        "lease_token": "tok-a",
        "lease_generation": 2,
        "lease_ttl_seconds": 60,
    }


def test_postgres_migration_runner_executes_ordered_plan_and_commits_once():
    connection = FakeConnection()

    PostgresMigrationRunner(connection).apply()

    assert connection.executed[:3] == [
        (MIGRATION_LOCK_SQL, {}),
        (MIGRATION_METADATA_SQL, {}),
        (LIST_APPLIED_MIGRATIONS_SQL, {}),
    ]
    migration_end = 3 + len(POSTGRES_MIGRATIONS)
    assert [entry[0] for entry in connection.executed[3:migration_end]] == [
        migration.sql for migration in POSTGRES_MIGRATIONS
    ]
    assert connection.executed[migration_end] == (CATALOG_POSTCONDITION_SQL, {})
    recorded = [
        entry for entry in connection.executed if entry[0] == RECORD_MIGRATION_SQL
    ]
    assert [entry[1]["version"] for entry in recorded] == [
        migration.version for migration in POSTGRES_MIGRATIONS
    ]
    assert all(len(entry[1]["checksum"]) == 64 for entry in recorded)
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_postgres_migration_runner_upgrades_legacy_marker_and_backfills_checksum():
    connection = FakeConnection(
        rows=[{"version": BASELINE_SCHEMA_VERSION, "name": None, "checksum": None}]
    )

    PostgresMigrationRunner(connection).apply()

    recorded = [
        entry for entry in connection.executed if entry[0] == RECORD_MIGRATION_SQL
    ]
    assert [entry[1]["version"] for entry in recorded] == [
        migration.version for migration in POSTGRES_MIGRATIONS
    ]
    assert POSTGRES_SCHEMA_SQL not in [entry[0] for entry in connection.executed]
    assert CATALOG_POSTCONDITION_SQL in [entry[0] for entry in connection.executed]
    assert connection.commits == 1


def test_postgres_migration_runner_is_idempotent_at_current_version():
    connection = FakeConnection(
        rows=[
            {
                "version": migration.version,
                "name": migration.name,
                "checksum": migration.checksum,
            }
            for migration in POSTGRES_MIGRATIONS
        ]
    )

    PostgresMigrationRunner(connection).apply()

    assert connection.executed == [
        (MIGRATION_LOCK_SQL, {}),
        (MIGRATION_METADATA_SQL, {}),
        (LIST_APPLIED_MIGRATIONS_SQL, {}),
        (CATALOG_POSTCONDITION_SQL, {}),
    ]
    assert connection.commits == 1


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (
            [{"version": "2099_01_01_999", "checksum": "future"}],
            "unknown or newer",
        ),
        (
            [
                {
                    "version": SCHEMA_VERSION,
                    "checksum": POSTGRES_MIGRATIONS[-1].checksum,
                }
            ],
            "not an ordered prefix",
        ),
        (
            [
                {
                    "version": BASELINE_SCHEMA_VERSION,
                    "checksum": "0" * 64,
                }
            ],
            "checksum mismatch",
        ),
        (
            [
                *[
                    {"version": migration.version, "checksum": migration.checksum}
                    for migration in POSTGRES_MIGRATIONS[:-1]
                ],
                {"version": SCHEMA_VERSION, "checksum": None},
            ],
            "missing checksum",
        ),
        (
            [{"version": BASELINE_SCHEMA_VERSION, "checksum": ""}],
            "checksum mismatch",
        ),
        (
            [
                *[
                    {"version": migration.version, "checksum": migration.checksum}
                    for migration in POSTGRES_MIGRATIONS[:-1]
                ],
                {"version": SCHEMA_VERSION, "checksum": ""},
            ],
            "checksum mismatch",
        ),
    ],
)
def test_postgres_migration_runner_fails_closed_on_incompatible_history(rows, message):
    connection = FakeConnection(rows=rows)

    with pytest.raises(PostgresMigrationStateError, match=message):
        PostgresMigrationRunner(connection).apply()

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert POSTGRES_SCHEMA_SQL not in [entry[0] for entry in connection.executed]


def test_postgres_migration_runner_rolls_back_entire_forward_plan_on_failure():
    connection = FakeConnection(fail_on_sql="idx_translation_jobs_tenant_created")

    with pytest.raises(RuntimeError, match="injected migration failure"):
        PostgresMigrationRunner(connection).apply()

    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_postgres_migration_runner_normalizes_recorded_prefix_ddl_failure():
    class CatalogShapeError(RuntimeError):
        sqlstate = "42830"

    connection = FakeConnection(
        rows=[{"version": BASELINE_SCHEMA_VERSION, "name": None, "checksum": None}],
        fail_on_sql="idx_translation_jobs_tenant_created",
        fail_exception=CatalogShapeError("invalid foreign key catalog shape"),
    )

    with pytest.raises(
        PostgresMigrationStateError,
        match="schema postcondition failed before migration",
    ):
        PostgresMigrationRunner(connection).apply()

    assert connection.commits == 0
    assert connection.rollbacks == 1


@pytest.mark.parametrize("sqlstate", ["42501", "55P03", "57014", "53200", "08006"])
def test_postgres_migration_runner_preserves_non_catalog_ddl_errors(
    sqlstate: str,
) -> None:
    class OperationalDdlError(RuntimeError):
        pass

    error = OperationalDdlError("operational DDL failure")
    error.sqlstate = sqlstate  # type: ignore[attr-defined]
    connection = FakeConnection(
        rows=[{"version": BASELINE_SCHEMA_VERSION, "name": None, "checksum": None}],
        fail_on_sql="idx_translation_jobs_tenant_created",
        fail_exception=error,
    )

    with pytest.raises(OperationalDdlError, match="operational DDL failure"):
        PostgresMigrationRunner(connection).apply()

    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_postgres_migration_runner_rejects_catalog_drift_before_recording():
    connection = FakeConnection(fail_on_sql="schema postcondition failed")

    with pytest.raises(RuntimeError, match="injected migration failure"):
        PostgresMigrationRunner(connection).apply()

    assert CATALOG_POSTCONDITION_SQL in [entry[0] for entry in connection.executed]
    assert RECORD_MIGRATION_SQL not in [entry[0] for entry in connection.executed]
    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_postgres_migration_runner_rejects_catalog_drift_before_legacy_backfill():
    connection = FakeConnection(
        rows=[{"version": BASELINE_SCHEMA_VERSION, "checksum": None}],
        fail_on_sql="schema postcondition failed",
    )

    with pytest.raises(RuntimeError, match="injected migration failure"):
        PostgresMigrationRunner(connection).apply()

    assert POSTGRES_MIGRATIONS[-1].sql in [entry[0] for entry in connection.executed]
    assert CATALOG_POSTCONDITION_SQL in [entry[0] for entry in connection.executed]
    assert RECORD_MIGRATION_SQL not in [entry[0] for entry in connection.executed]
    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_postgres_migration_runner_rejects_autocommit_connection():
    connection = FakeConnection()
    connection.autocommit = True

    with pytest.raises(PostgresMigrationStateError, match="autocommit disabled"):
        PostgresMigrationRunner(connection).apply()

    assert connection.executed == []
    assert connection.commits == 0
    assert connection.rollbacks == 0


def test_rendered_migration_sql_records_every_version_and_checksum():
    rendered = migration_sql()

    assert rendered.startswith("BEGIN;")
    assert MIGRATION_LOCK_SQL in rendered
    assert "unknown or newer schema migration" in rendered
    assert "checksum mismatch for schema migration" in rendered
    assert "missing checksum for schema migration" in rendered
    assert "history is not an ordered prefix" in rendered
    assert "schema postcondition failed: column translation_jobs.job_id" in rendered
    assert rendered.count("\\gexec") == len(POSTGRES_MIGRATIONS)
    assert "ON CONFLICT (version) DO UPDATE" not in rendered
    assert "checksum IS NOT NULL" in rendered
    assert rendered.endswith("COMMIT;")
    for migration in POSTGRES_MIGRATIONS:
        assert migration.version in rendered
        assert migration.name in rendered
        assert migration.checksum in rendered


def test_catalog_postconditions_use_exact_defaults_and_owned_sequences():
    assert "position(" not in CATALOG_POSTCONDITION_SQL
    assert "pg_get_expr(d.adbin, d.adrelid) =" in CATALOG_POSTCONDITION_SQL
    assert "default_dependency.refobjid" in CATALOG_POSTCONDITION_SQL
    assert "ownership.refobjsubid = a.attnum" in CATALOG_POSTCONDITION_SQL
    assert "ownership.deptype IN ('a', 'i')" in CATALOG_POSTCONDITION_SQL


def test_catalog_postconditions_verify_trigger_and_check_semantics():
    from edc_translation.postgres_backend import (
        _CATALOG_CHECK_CONSTRAINTS,
        _CATALOG_IMMUTABLE_TRIGGERS,
        _CATALOG_REJECT_FUNCTIONS,
        _normalize_catalog_sql_fragment,
        _normalize_check_constraint_expression,
        _sql_literal,
        _trigger_tgtype_predicates,
    )

    # Triggers: origin/always only, unconditional, namespaced function, tgtype bits.
    assert "t.tgenabled IN ('O', 'A')" in CATALOG_POSTCONDITION_SQL
    assert "t.tgenabled IN ('O', 'A', 'R')" not in CATALOG_POSTCONDITION_SQL
    assert "t.tgqual IS NULL" in CATALOG_POSTCONDITION_SQL
    assert "n.nspname = current_schema()" in CATALOG_POSTCONDITION_SQL
    assert "p.proname =" in CATALOG_POSTCONDITION_SQL
    assert "pg_get_functiondef(p.oid)" in CATALOG_POSTCONDITION_SQL
    assert "edc_reject_immutable_record_mutation" in CATALOG_POSTCONDITION_SQL
    assert "edc_reject_immutable_ledger_truncate" in CATALOG_POSTCONDITION_SQL
    assert "(t.tgtype & 16) <> 0" in CATALOG_POSTCONDITION_SQL  # UPDATE
    assert "(t.tgtype & 8) <> 0" in CATALOG_POSTCONDITION_SQL  # DELETE
    assert "(t.tgtype & 32) <> 0" in CATALOG_POSTCONDITION_SQL  # TRUNCATE
    for (
        _table,
        trigger_name,
        events,
        for_each,
        function_name,
    ) in _CATALOG_IMMUTABLE_TRIGGERS:
        assert trigger_name in CATALOG_POSTCONDITION_SQL
        assert function_name in CATALOG_POSTCONDITION_SQL
        for predicate in _trigger_tgtype_predicates(events, for_each):
            assert predicate in CATALOG_POSTCONDITION_SQL

    for function_name, expected_definition in _CATALOG_REJECT_FUNCTIONS:
        assert function_name in CATALOG_POSTCONDITION_SQL
        normalized = _normalize_catalog_sql_fragment(expected_definition)
        # Compare the SQL-literal-escaped form embedded in the DO block, not the
        # unescaped expression (single quotes become doubled inside literals).
        assert _sql_literal(normalized) in CATALOG_POSTCONDITION_SQL

    # CHECK constraints: exact normalized definition, not name-only / CHECK(TRUE).
    assert "pg_get_constraintdef(c.oid)" in CATALOG_POSTCONDITION_SQL
    assert (
        "translation_review_decisions_content_sha256_check" in CATALOG_POSTCONDITION_SQL
    )
    names = {name for _table, name, _expr in _CATALOG_CHECK_CONSTRAINTS}
    # Governance version ledger CHECKs (record_version > 0, sha256 hex).
    for table in (
        "tenant_policy_versions",
        "glossary_versions",
        "instruction_set_versions",
    ):
        assert f"{table}_record_version_check" in names
        assert f"{table}_content_sha256_check" in names
    # Review CHECKs.
    assert "translation_review_decisions_decision_check" in names
    assert "translation_review_decisions_certified_result_binding" in names
    assert "translation_review_decisions_result_binding_pair" in names
    assert "translation_review_decisions_content_sha256_check" in names
    # Migration-004 model_registry CHECKs.
    assert "model_registry_tenant_model_nonempty" in names
    assert "model_registry_lifecycle_state_check" in names
    assert "model_registry_lifecycle_version_check" in names
    assert "model_registry_approved_state_check" in names
    for _table, constraint_name, expected in _CATALOG_CHECK_CONSTRAINTS:
        assert constraint_name in CATALOG_POSTCONDITION_SQL
        normalized = _normalize_check_constraint_expression(expected)
        assert _sql_literal(normalized) in CATALOG_POSTCONDITION_SQL
        assert "check(true)" != normalized


def test_postgres_connect_applies_bounded_driver_and_server_timeouts(monkeypatch):
    class Connection:
        autocommit = None

    class Psycopg:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict]] = []

        def connect(self, dsn, **kwargs):
            self.calls.append((dsn, kwargs))
            return Connection()

    driver = Psycopg()
    monkeypatch.setattr(postgres_backend, "HAS_PSYCOPG", True)
    monkeypatch.setattr(postgres_backend, "psycopg", driver)
    monkeypatch.setattr(postgres_backend, "dict_row", object())

    connection = connect("postgresql://db/app")

    assert connection.autocommit is False
    _, kwargs = driver.calls[0]
    assert kwargs["connect_timeout"] == 10
    assert kwargs["application_name"] == "edc_translation"
    assert "statement_timeout=30000" in kwargs["options"]
    assert "lock_timeout=10000" in kwargs["options"]
    assert "idle_in_transaction_session_timeout=60000" in kwargs["options"]


@pytest.mark.parametrize(
    ("keyword", "value", "message"),
    [
        ("connect_timeout_seconds", 0, "between 1 and 120"),
        ("statement_timeout_ms", 0, "between 100 and 600000"),
        ("lock_timeout_ms", 121_000, "between 100 and 120000"),
        ("idle_transaction_timeout_ms", 999, "between 1000 and 600000"),
    ],
)
def test_postgres_connect_rejects_unbounded_timeout_configuration(
    monkeypatch, keyword, value, message
):
    monkeypatch.setattr(postgres_backend, "HAS_PSYCOPG", True)
    monkeypatch.setattr(postgres_backend, "psycopg", object())

    with pytest.raises(ValueError, match=message):
        connect("postgresql://db/app", **{keyword: value})


def test_postgres_work_queue_claims_payload_from_driver_row():
    governance = _governance_snapshot("tenant-a")
    message = {
        "job_id": "trjob_pg",
        "work_id": "work_pg",
        "document_id": _document_bundle()["document_id"],
        "source_language": "en",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "tenant_id": "tenant-a",
        "document_bundle": _document_bundle(),
        "glossary_ids": [],
        "instruction_set_id": governance["instruction_set"]["instruction_set_id"],
        "governance_snapshot": governance,
        "metadata": {"governance_snapshot_required": True},
    }
    connection = FakeConnection(
        rows=[
            {
                "work_id": "work_pg",
                "job_id": "trjob_pg",
                "payload": message,
                "attempts": 1,
                "lease_token": "tok-claim",
                "lease_generation": 1,
                "lease_expires_at": "2026-07-14T00:00:00+00:00",
                "locked_by": "worker-a",
            }
        ]
    )
    queue = PostgresWorkQueue(
        connection,
        settings=PostgresQueueSettings(worker_id="worker-a"),
    )

    claim = queue.poll()

    assert claim is not None
    assert claim.item.resolved_work_id == "work_pg"
    assert claim.item.tenant_id == "tenant-a"
    assert claim.receipt.lease_token == "tok-claim"
    assert claim.receipt.lease_generation == 1
    assert connection.executed[0][0] == CLAIM_WORK_SQL
    assert connection.executed[0][1]["worker_id"] == "worker-a"
    assert connection.executed[0][1]["lease_ttl_seconds"] == 900
    assert "lease_token" in connection.executed[0][1]
    assert connection.commits == 1


def test_postgres_work_queue_marks_success_and_failure(monkeypatch):
    from edc_translation.custody import AppendOnlyCustodyLedger
    from edc_translation.worker import LeaseReceipt, QueueClaim

    monkeypatch.setattr(
        "edc_translation.service.DEFAULT_CUSTODY_LEDGER",
        AppendOnlyCustodyLedger(),
    )
    evidence_row = {
        "job_id": "trjob_pg",
        "evidence_bundle": {"job_id": "trjob_pg"},
        "created_at": "2026-07-22T00:00:00Z",
    }
    job_succeeded_row = {
        "job_id": "trjob_pg",
        "status": "succeeded",
        "document_id": "doc-1",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "created_at": "2026-07-22T00:00:00Z",
        "updated_at": "2026-07-22T00:00:00Z",
        "completed_at": "2026-07-22T00:00:00Z",
        "metadata": {},
        "error": None,
        "result_ref": "translation_results:trjob_pg",
    }
    connection = FakeConnection(
        rows=[
            {"work_id": "work_pg"},
            job_succeeded_row,
            evidence_row,
            {"status": "failed", "attempts": 2},
            evidence_row,
        ]
    )
    queue = PostgresWorkQueue(
        connection,
        settings=PostgresQueueSettings(worker_id="worker-a", max_attempts=2),
    )
    item = queue_item()
    claim = QueueClaim(
        item=item,
        receipt=LeaseReceipt(
            work_id=item.resolved_work_id,
            worker_id="worker-a",
            lease_token="tok-a",
            lease_generation=3,
            lease_expires_at=None,
        ),
    )
    success = TranslationWorkerResult(
        job_id=item.resolved_job_id,
        work_id=item.resolved_work_id,
        document_id=item.document_id,
        status="succeeded",
        target_language=item.target_language,
        provider_id=item.provider_id,
        tenant_id=item.tenant_id,
        translation_bundle={"document_id": item.document_id},
    )
    failure = TranslationWorkerResult.failed(item, {"code": "boom"})

    queue.ack(claim, success)
    queue.nack(claim, failure)

    # ack: fence queue first, then job CAS, then results, then custody evidence
    assert "UPDATE translation_work_queue" in connection.executed[0][0]
    assert connection.executed[0][1]["work_id"] == "work_pg"
    assert connection.executed[0][1]["worker_id"] == "worker-a"
    assert connection.executed[0][1]["lease_token"] == "tok-a"
    assert connection.executed[0][1]["lease_generation"] == 3
    assert "UPDATE translation_jobs" in connection.executed[1][0]
    assert "INSERT INTO translation_results" in connection.executed[2][0]
    assert connection.executed[3][0] == postgres_backend.SAVE_EVIDENCE_BUNDLE_SQL
    # nack: queue fence, then dead-letter, then job fail
    assert connection.executed[4][1]["work_id"] == "work_pg"
    assert connection.executed[4][1]["worker_id"] == "worker-a"
    assert connection.executed[4][1]["max_attempts"] == 2
    assert connection.executed[4][1]["error"] == '{"code": "boom"}'
    assert connection.executed[4][1]["lease_token"] == "tok-a"
    assert connection.executed[5][0] == INSERT_DEAD_LETTER_SQL
    assert connection.executed[5][1] == {
        "work_id": "work_pg",
        "error": '{"code": "boom"}',
        "worker_id": "worker-a",
    }
    assert "UPDATE translation_jobs" in connection.executed[6][0]
    assert connection.executed[7][0] == postgres_backend.SAVE_EVIDENCE_BUNDLE_SQL
    assert connection.commits == 2


def test_postgres_work_queue_rolls_back_terminal_state_when_evidence_fails(
    monkeypatch,
):
    from edc_translation.custody import AppendOnlyCustodyLedger
    from edc_translation.worker import LeaseReceipt, QueueClaim

    monkeypatch.setattr(
        "edc_translation.service.DEFAULT_CUSTODY_LEDGER",
        AppendOnlyCustodyLedger(),
    )
    item = queue_item()
    claim = QueueClaim(
        item=item,
        receipt=LeaseReceipt(
            work_id=item.resolved_work_id,
            worker_id="worker-a",
            lease_token="tok-a",
            lease_generation=3,
            lease_expires_at=None,
        ),
    )
    result = TranslationWorkerResult(
        job_id=item.resolved_job_id,
        work_id=item.resolved_work_id,
        document_id=item.document_id,
        status="succeeded",
        target_language=item.target_language,
        provider_id=item.provider_id,
        tenant_id=item.tenant_id,
        translation_bundle={"document_id": item.document_id},
    )
    connection = FakeConnection(
        rows=[
            {"work_id": item.resolved_work_id},
            {
                "job_id": item.resolved_job_id,
                "status": "succeeded",
                "document_id": item.document_id,
                "target_language": item.target_language,
                "provider_id": item.provider_id,
                "created_at": "2026-07-22T00:00:00Z",
                "updated_at": "2026-07-22T00:00:00Z",
                "completed_at": "2026-07-22T00:00:00Z",
                "metadata": {},
                "error": None,
                "result_ref": f"translation_results:{item.resolved_job_id}",
            },
        ],
        fail_on_sql="INSERT INTO evidence_bundles",
        fail_exception=RuntimeError("evidence unavailable"),
    )
    queue = PostgresWorkQueue(
        connection,
        settings=PostgresQueueSettings(worker_id="worker-a"),
    )

    with pytest.raises(RuntimeError, match="evidence unavailable"):
        queue.ack(claim, result)

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert any("UPDATE translation_jobs" in sql for sql, _ in connection.executed)
    assert any(
        "INSERT INTO translation_results" in sql for sql, _ in connection.executed
    )
    assert connection.executed[-1][0] == postgres_backend.SAVE_EVIDENCE_BUNDLE_SQL


def test_postgres_reaper_finalizes_failed_job_evidence_in_same_transaction(
    monkeypatch,
):
    item = queue_item()
    connection = FakeConnection(
        rows=[
            {
                "work_id": item.resolved_work_id,
                "job_id": item.resolved_job_id,
                "payload": item.to_message(),
                "attempts": 3,
            }
        ]
    )
    recorded: list[dict] = []

    def record_finalize(**kwargs):
        recorded.append(kwargs)

    monkeypatch.setattr(
        postgres_backend,
        "_finalize_worker_job_custody",
        record_finalize,
    )
    queue = PostgresWorkQueue(
        connection,
        settings=PostgresQueueSettings(
            worker_id="reaper-a",
            max_attempts=3,
        ),
    )

    assert queue.reap_expired_max_attempts() == [item.resolved_work_id]

    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert len(recorded) == 1
    assert recorded[0]["cursor"] is not None
    assert recorded[0]["item"].resolved_job_id == item.resolved_job_id
    assert recorded[0]["status"] == "failed"
    assert recorded[0]["error"]["code"] == "lease_expired_max_attempts"
    assert recorded[0]["actor"] == "reaper:reaper-a"


def test_postgres_result_store_saves_deterministic_json_params():
    row = {
        "job_id": "trjob_pg",
        "document_id": "doc-1",
        "status": "succeeded",
        "result_ref": "translation_results:trjob_pg",
        "translation_bundle": {"schema_version": "translation-bundle-v1"},
        "error": None,
        "metadata": {"b": 2, "a": 1},
        "created_at": "2026-05-16T00:00:00Z",
        "updated_at": "2026-05-16T00:00:00Z",
    }
    connection = FakeConnection(rows=[row])
    record = ResultRecord(
        job_id="trjob_pg",
        document_id="doc-1",
        status="succeeded",
        result_ref="translation_results:trjob_pg",
        translation_bundle={"schema_version": "translation-bundle-v1"},
        metadata={"b": 2, "a": 1},
    )

    saved = PostgresResultStore(connection).save(record)

    assert saved.job_id == "trjob_pg"
    params = connection.executed[0][1]
    assert params["metadata"] == '{"a": 1, "b": 2}'
    assert params["translation_bundle"] == '{"schema_version": "translation-bundle-v1"}'


def test_postgres_evidence_store_saves_and_gets_bundle():
    evidence = {
        "schema_version": "translation-evidence-bundle-v1",
        "job_id": "trjob_pg",
        "checks": [{"id": "outbox", "passed": True}],
    }
    connection = FakeConnection(
        rows=[
            {
                "job_id": "trjob_pg",
                "evidence_bundle": evidence,
                "created_at": "2026-05-16T00:00:00Z",
            },
            {
                "job_id": "trjob_pg",
                "evidence_bundle": json.dumps(evidence),
                "created_at": "2026-05-16T00:00:00Z",
            },
        ]
    )
    store = PostgresEvidenceStore(connection)

    saved = store.save("trjob_pg", evidence)
    fetched = store.get("trjob_pg")

    assert saved == evidence
    assert fetched == evidence
    assert "INSERT INTO evidence_bundles" in connection.executed[0][0]
    assert connection.executed[0][1]["evidence_bundle"] == json.dumps(
        evidence,
        ensure_ascii=False,
        sort_keys=True,
    )
    assert "SELECT job_id, evidence_bundle" in connection.executed[1][0]


def test_postgres_job_repository_create_uses_metadata_job_and_tenant():
    row = {
        "job_id": "trjob_fixed",
        "status": "queued",
        "document_id": "doc-1",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "created_at": "2026-05-16T00:00:00Z",
        "updated_at": "2026-05-16T00:00:00Z",
        "completed_at": None,
        "metadata": {"job_id": "trjob_fixed", "tenant_id": "tenant-a"},
        "error": None,
        "result_ref": None,
    }
    connection = FakeConnection(rows=[row])

    job = PostgresJobRepository(connection).create(
        document_id="doc-1",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"job_id": "trjob_fixed", "tenant_id": "tenant-a"},
    )

    assert job.job_id == "trjob_fixed"
    assert connection.executed[0][1]["tenant_id"] == "tenant-a"


def test_postgres_submit_work_queue_inserts_job_and_work_atomically():
    row = {
        "job_id": "trjob_pg",
        "status": "queued",
        "document_id": "doc-1",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "created_at": "2026-05-16T00:00:00Z",
        "updated_at": "2026-05-16T00:00:00Z",
        "completed_at": None,
        "metadata": {"job_id": "trjob_pg", "tenant_id": "tenant-a"},
        "error": None,
        "result_ref": None,
    }
    connection = FakeConnection(rows=[row])
    item = queue_item()

    job = PostgresSubmitWorkQueue(connection).submit(
        item,
        repository=None,
        executor=None,
        error_mapper=None,
    )

    assert job.job_id == "trjob_pg"
    assert "INSERT INTO translation_jobs" in connection.executed[0][0]
    assert "ON CONFLICT (job_id) DO NOTHING" in connection.executed[0][0]
    assert "INSERT INTO translation_work_queue" in connection.executed[1][0]
    assert connection.executed[1][1]["work_id"] == "work_pg"
    assert connection.executed[1][1]["job_id"] == "trjob_pg"
    assert json.loads(connection.executed[1][1]["payload"])["document_bundle"]
    assert connection.commits == 1


def test_postgres_submit_work_queue_honors_caller_idempotency_key() -> None:
    caller_key = "caller-secret-pg-submit-idempotency"
    request_item = replace(
        queue_item(),
        job_id=None,
        work_id=None,
        idempotency_key=f"  {caller_key}  ",
    )
    durable_item = _durable_submission_identity(request_item)
    row = {
        **_job_row(),
        "job_id": durable_item.resolved_job_id,
        "metadata": {
            "job_id": durable_item.resolved_job_id,
            "tenant_id": durable_item.tenant_id,
        },
    }
    connection = FakeConnection(rows=[row])

    job = PostgresSubmitWorkQueue(connection).submit(
        request_item,
        repository=None,
        executor=None,
        error_mapper=None,
    )

    stored_metadata = json.loads(connection.executed[0][1]["metadata"])
    enqueued = json.loads(connection.executed[1][1]["payload"])
    rendered = json.dumps(
        {"job_metadata": stored_metadata, "queue_payload": enqueued},
        sort_keys=True,
    )
    assert job.job_id.startswith("trjob_idem_")
    assert job.job_id == durable_item.resolved_job_id
    assert request_item.idempotency_key == caller_key
    assert caller_key not in repr(request_item)
    assert caller_key not in rendered
    assert "idempotency_key" not in stored_metadata
    assert "idempotency_key" not in enqueued["metadata"]
    assert "ON CONFLICT (job_id) DO NOTHING" in connection.executed[0][0]
    assert connection.commits == 1


def test_postgres_submit_work_queue_duplicate_returns_existing_without_reenqueue() -> None:
    item = queue_item()
    work_row = {
        "work_id": item.resolved_work_id,
        "job_id": item.resolved_job_id,
        "payload": item.to_message(),
    }
    connection = FakeConnection(rows=[None, _job_row(), work_row])

    job = PostgresSubmitWorkQueue(connection).submit(
        item, repository=None, executor=None, error_mapper=None
    )

    assert job.job_id == item.resolved_job_id
    assert len(connection.executed) == 3
    assert "ON CONFLICT (job_id) DO NOTHING" in connection.executed[0][0]
    assert "FROM translation_jobs" in connection.executed[1][0]
    assert "FROM translation_work_queue" in connection.executed[2][0]
    assert not any("INSERT INTO translation_work_queue" in sql for sql, _ in connection.executed)
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_postgres_submit_work_queue_rejects_job_id_reuse_with_changed_payload() -> None:
    item = queue_item()
    work_row = {
        "work_id": item.resolved_work_id,
        "job_id": item.resolved_job_id,
        "payload": {
            **item.to_message(),
            "target_language": "de",
        },
    }
    connection = FakeConnection(rows=[None, _job_row(), work_row])

    with pytest.raises(IdempotencyConflictError):
        PostgresSubmitWorkQueue(connection).submit(
            item, repository=None, executor=None, error_mapper=None
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_postgres_submit_work_queue_same_key_reuses_and_rejects_changed() -> None:
    original = replace(
        queue_item(),
        job_id=None,
        work_id=None,
        idempotency_key="client-request-pg-submit-7",
    )
    durable = _durable_submission_identity(original)
    existing_job = {
        **_job_row(),
        "job_id": durable.resolved_job_id,
        "metadata": {
            "job_id": durable.resolved_job_id,
            "tenant_id": durable.tenant_id,
        },
    }
    work_row = {
        "work_id": durable.resolved_work_id,
        "job_id": durable.resolved_job_id,
        "payload": durable.to_message(),
    }
    exact_connection = FakeConnection(rows=[None, existing_job, work_row])

    exact = PostgresSubmitWorkQueue(exact_connection).submit(
        original, repository=None, executor=None, error_mapper=None
    )

    assert exact.job_id == durable.resolved_job_id
    assert exact_connection.commits == 1
    assert exact_connection.rollbacks == 0

    changed = replace(original, target_language="de")
    conflict_connection = FakeConnection(rows=[None, existing_job, work_row])
    with pytest.raises(IdempotencyConflictError):
        PostgresSubmitWorkQueue(conflict_connection).submit(
            changed,
            repository=None,
            executor=None,
            error_mapper=None,
        )

    assert conflict_connection.commits == 0
    assert conflict_connection.rollbacks == 1


def _job_row() -> dict:
    return {
        "job_id": "trjob_pg",
        "status": "queued",
        "document_id": "doc-fixture-001",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "created_at": "2026-05-16T00:00:00Z",
        "updated_at": "2026-05-16T00:00:00Z",
        "completed_at": None,
        "metadata": {"job_id": "trjob_pg", "tenant_id": "standalone"},
        "error": None,
        "result_ref": None,
    }


def test_transactional_submit_inserts_job_and_outbox_before_one_commit():
    connection = FakeConnection(rows=[_job_row()])

    job = PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
        queue_item(), repository=None, executor=None, error_mapper=None
    )

    assert job.job_id == "trjob_pg"
    assert "INSERT INTO translation_jobs" in connection.executed[0][0]
    assert "ON CONFLICT (job_id) DO NOTHING" in connection.executed[0][0]
    assert "INSERT INTO translation_outbox" in connection.executed[1][0]
    event = json.loads(connection.executed[1][1]["payload"])
    assert event["event_type"] == "translation.job.submitted"
    assert event["payload"]["work_id"] == "work_pg"
    assert len(event["idempotency_key"]) == 64
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_caller_idempotency_key_is_ephemeral_across_job_and_outbox() -> None:
    caller_key = "caller-secret-postgres-idempotency"
    request_item = replace(
        queue_item(),
        job_id=None,
        work_id=None,
        idempotency_key=f"  {caller_key}  ",
    )
    durable_item = _durable_submission_identity(request_item)
    row = {
        **_job_row(),
        "job_id": durable_item.resolved_job_id,
        "metadata": {
            "job_id": durable_item.resolved_job_id,
            "tenant_id": durable_item.tenant_id,
        },
    }
    connection = FakeConnection(rows=[row])

    job = PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
        request_item,
        repository=None,
        executor=None,
        error_mapper=None,
    )

    stored_metadata = json.loads(connection.executed[0][1]["metadata"])
    event = json.loads(connection.executed[1][1]["payload"])
    rendered_persistence = json.dumps(
        {"job_metadata": stored_metadata, "outbox_message": event},
        sort_keys=True,
    )
    assert job.job_id.startswith("trjob_idem_")
    assert request_item.idempotency_key == caller_key
    assert caller_key not in repr(request_item)
    assert caller_key not in rendered_persistence
    assert "idempotency_key" not in stored_metadata
    assert "idempotency_key" not in event["payload"]["metadata"]
    assert len(event["idempotency_key"]) == 64
    assert caller_key not in json.dumps(job.status_payload(), sort_keys=True)


def test_transactional_submit_rolls_back_job_when_outbox_insert_fails():
    connection = FakeConnection(
        rows=[_job_row()], fail_on_sql="INSERT INTO translation_outbox"
    )

    with pytest.raises(RuntimeError, match="injected migration failure"):
        PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
            queue_item(), repository=None, executor=None, error_mapper=None
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_transactional_submit_duplicate_returns_existing_pair_without_new_event():
    item = queue_item()
    from edc_translation.outbox_contracts import build_outbox_event

    event = build_outbox_event(
        job_id=item.resolved_job_id,
        tenant_id=item.tenant_id,
        event_type="translation.job.submitted",
        key=item.resolved_work_id,
        payload=item.to_message(),
    )
    outbox_row = {
        "outbox_id": 9,
        **{
            key: event[key]
            for key in ("aggregate_type", "aggregate_id", "event_type", "payload")
        },
        "status": "pending",
        "publish_attempts": 0,
        "claimed_at": None,
        "claimed_by": None,
        "claim_token": None,
        "created_at": "2026-05-16T00:00:00Z",
        "published_at": None,
        "last_error": None,
    }
    connection = FakeConnection(rows=[None, _job_row(), outbox_row])

    job = PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
        item, repository=None, executor=None, error_mapper=None
    )

    assert job.job_id == item.resolved_job_id
    assert len(connection.executed) == 3
    assert "SELECT outbox_id" in connection.executed[2][0]
    assert connection.executed[2][1]["tenant_id"] == item.tenant_id
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_transactional_submit_rejects_job_id_reuse_with_changed_payload():
    item = queue_item()
    outbox_row = {
        "outbox_id": 9,
        "aggregate_type": "translation_job",
        "aggregate_id": item.resolved_job_id,
        "event_type": "translation.job.submitted",
        "payload": {"idempotency_key": "different"},
        "status": "pending",
        "publish_attempts": 0,
        "claimed_at": None,
        "claimed_by": None,
        "claim_token": None,
        "created_at": "2026-05-16T00:00:00Z",
        "published_at": None,
        "last_error": None,
    }
    connection = FakeConnection(rows=[None, _job_row(), outbox_row])

    with pytest.raises(IdempotencyConflictError):
        PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
            item, repository=None, executor=None, error_mapper=None
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1


def _submission_outbox_row(item) -> dict:  # type: ignore[no-untyped-def]
    from edc_translation.outbox_contracts import build_outbox_event

    event = build_outbox_event(
        job_id=item.resolved_job_id,
        tenant_id=item.tenant_id,
        event_type="translation.job.submitted",
        key=item.resolved_work_id,
        payload=item.to_message(),
    )
    return {
        "outbox_id": 9,
        **{
            key: event[key]
            for key in ("aggregate_type", "aggregate_id", "event_type", "payload")
        },
        "status": "pending",
        "publish_attempts": 0,
    }


def test_idempotent_retry_rejects_nonsegmented_to_segmented_transition():
    original = queue_item()
    retry = replace(
        original,
        metadata={"segment_fanout": True, "spans_per_segment": 1},
    )
    connection = FakeConnection(
        rows=[None, _job_row(), _submission_outbox_row(original)]
    )

    with pytest.raises(IdempotencyConflictError):
        PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
            retry, repository=None, executor=None, error_mapper=None
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert not any("expected_segment_ids" in sql for sql, _ in connection.executed)


def test_segmented_idempotent_retry_rejects_altered_document_bundle():
    original = replace(
        queue_item(),
        metadata={"segment_fanout": True, "spans_per_segment": 1},
    )
    altered_document = json.loads(json.dumps(original.document_bundle))
    altered_document["spans"][0]["text"] = "altered retry payload"
    retry = replace(original, document_bundle=altered_document)
    existing_job = {
        **_job_row(),
        "metadata": {
            "job_id": original.resolved_job_id,
            "tenant_id": original.tenant_id,
            "segment_fanout": True,
            "spans_per_segment": 1,
        },
    }
    canonical_events = build_document_segment_fanout(original)
    expected_ids = [
        event["payload"]["payload"]["segment_id"] for event in canonical_events
    ]
    existing_rows = []
    for index, event in enumerate(canonical_events, start=1):
        message = json.loads(json.dumps(event["payload"]))
        message["payload"]["metadata"]["expected_segment_ids"] = expected_ids
        message["idempotency_key"] = message_idempotency_key(message)
        existing_rows.append(
            {
                "outbox_id": index,
                **{
                    key: event[key]
                    for key in ("aggregate_type", "aggregate_id", "event_type")
                },
                "payload": message,
                "status": "pending",
                "publish_attempts": 0,
            }
        )
    connection = FakeConnection(rows=[None, existing_job, existing_job, *existing_rows])

    with pytest.raises(IdempotencyConflictError):
        PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
            retry, repository=None, executor=None, error_mapper=None
        )

    assert connection.commits == 0
    # Both the fanout transaction helper and its outer submission boundary
    # defensively roll back the shared connection on this injected conflict.
    assert connection.rollbacks == 2
    assert not any("expected_segment_ids" in sql for sql, _ in connection.executed)


@pytest.mark.parametrize("terminal_status", ["succeeded", "failed"])
def test_segmented_idempotent_retry_returns_identical_terminal_job(
    terminal_status: str,
):
    item = replace(
        queue_item(),
        metadata={"segment_fanout": True, "spans_per_segment": 1},
    )
    canonical_events = build_document_segment_fanout(item)
    expected_ids = [
        event["payload"]["payload"]["segment_id"] for event in canonical_events
    ]
    existing_rows = []
    for index, event in enumerate(canonical_events, start=1):
        message = json.loads(json.dumps(event["payload"]))
        message["payload"]["metadata"]["expected_segment_ids"] = expected_ids
        message["idempotency_key"] = message_idempotency_key(message)
        existing_rows.append(
            {
                "outbox_id": index,
                **{
                    key: event[key]
                    for key in ("aggregate_type", "aggregate_id", "event_type")
                },
                "payload": message,
                "status": "published",
                "publish_attempts": 1,
            }
        )
    terminal_job = {
        **_job_row(),
        "status": terminal_status,
        "metadata": {
            "job_id": item.resolved_job_id,
            "tenant_id": item.tenant_id,
            "segment_fanout": True,
            "spans_per_segment": 1,
            "expected_segment_ids": expected_ids,
        },
    }
    connection = FakeConnection(rows=[None, terminal_job, terminal_job, *existing_rows])

    job = PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
        item, repository=None, executor=None, error_mapper=None
    )

    assert job.status == terminal_status
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_segmented_submit_enqueues_only_segment_topics() -> None:
    item = replace(
        queue_item(),
        metadata={"segment_fanout": True, "spans_per_segment": 1},
    )
    inserted_job = {
        **_job_row(),
        "metadata": {
            "job_id": item.resolved_job_id,
            "tenant_id": item.tenant_id,
            "segment_fanout": True,
            "spans_per_segment": 1,
        },
    }
    connection = FakeConnection(rows=[inserted_job, inserted_job])

    PostgresTransactionalOutboxSubmitQueue(lambda: connection).submit(
        item, repository=None, executor=None, error_mapper=None
    )

    inserted = [
        json.loads(params["payload"])
        for sql, params in connection.executed
        if "INSERT INTO translation_outbox" in sql
    ]
    assert inserted
    assert {message["event_type"] for message in inserted} == {
        "translation.segment.requested"
    }
    assert {topic_for_event(message["event_type"]) for message in inserted} == {
        "translation-segments"
    }

    class ClaimedStore:
        def __init__(self) -> None:
            self.published: list[int] = []

        def claim(self, *, owner_id: str, limit: int) -> list[dict]:
            assert limit == 100
            return [
                {
                    "outbox_id": index,
                    "aggregate_id": message["job_id"],
                    "event_type": message["event_type"],
                    "payload": message,
                    "claimed_by": owner_id,
                    "claim_token": f"claim-{index}",
                    "publish_attempts": 1,
                }
                for index, message in enumerate(inserted, start=1)
            ]

        def mark_published(self, outbox_id: int, **kwargs) -> None:
            del kwargs
            self.published.append(outbox_id)

        def mark_failed(self, outbox_id: int, **kwargs) -> None:
            raise AssertionError((outbox_id, kwargs))

    class TopicPublisher:
        def __init__(self) -> None:
            self.topics: list[str] = []

        def publish_message(self, *, topic: str, key: str, message: dict) -> None:
            assert key == message["key"]
            self.topics.append(topic)

    store = ClaimedStore()
    publisher = TopicPublisher()
    summary = OutboxPublisher(
        store, publisher, owner_id="test-publisher"
    ).publish_once()

    assert summary.claimed == summary.published == len(inserted)
    assert publisher.topics == ["translation-segments"] * len(inserted)
    assert store.published == list(range(1, len(inserted) + 1))


@pytest.mark.parametrize("status", ["queued", "succeeded"])
def test_whole_result_cannot_rewrite_segmented_job_before_or_after_assembly(
    status: str,
) -> None:
    job = {
        **_job_row(),
        "status": status,
        "metadata": {
            "tenant_id": "standalone",
            "segment_fanout": True,
            "expected_segment_ids": ["segment-000001"],
        },
    }
    connection = FakeConnection(rows=[job])

    with pytest.raises(ValueError, match="cannot terminalize a segmented job"):
        PostgresJobRepository(connection).persist_whole_result_atomic(
            job_id="trjob_pg",
            tenant_id="standalone",
            work_id="work_pg",
            document_id="doc-fixture-001",
            target_language="fr",
            provider_id="deterministic_ci",
            status="succeeded",
            translation_bundle={"document_id": "doc-fixture-001"},
            error=None,
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert len(connection.executed) == 1
    assert "FOR UPDATE" in connection.executed[0][0]
    assert not any("translation_results" in sql for sql, _ in connection.executed)


def _whole_submission_outbox_row() -> dict:
    item = queue_item()
    event = build_outbox_event(
        job_id=item.resolved_job_id,
        tenant_id=item.tenant_id,
        event_type="translation.job.submitted",
        key=item.resolved_work_id,
        payload=item.to_message(),
    )
    return {"payload": event["payload"]}


def _durable_result_row(
    bundle: dict,
    *,
    submission_digest: str | None = None,
) -> dict:
    digest = (
        submission_digest
        or _whole_submission_outbox_row()["payload"]["idempotency_key"]
    )
    return {
        "job_id": "trjob_pg",
        "document_id": "doc-fixture-001",
        "status": "succeeded",
        "result_ref": "translation_results:trjob_pg",
        "translation_bundle": bundle,
        "error": None,
        "metadata": {
            "source": "kafka_result_consumer",
            "work_id": "work_pg",
            RESULT_SUBMISSION_DIGEST_METADATA_KEY: digest,
        },
        "created_at": "2026-05-16T00:00:00Z",
        "updated_at": "2026-05-16T00:00:00Z",
    }


def test_whole_result_binds_first_terminal_write_to_submission_causation() -> None:
    bundle = json.loads(
        (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    submission = _whole_submission_outbox_row()
    digest = submission["payload"]["idempotency_key"]
    terminal_job = {
        **_job_row(),
        "status": "succeeded",
        "result_ref": "translation_results:trjob_pg",
    }
    connection = FakeConnection(
        rows=[_job_row(), submission, _durable_result_row(bundle), terminal_job]
    )

    job = PostgresJobRepository(connection).persist_whole_result_atomic(
        job_id="trjob_pg",
        tenant_id="standalone",
        work_id="work_pg",
        document_id="doc-fixture-001",
        target_language="fr",
        provider_id="deterministic_ci",
        status="succeeded",
        translation_bundle=bundle,
        error=None,
    )

    result_params = next(
        params for sql, params in connection.executed if sql == SAVE_RESULT_SQL
    )
    metadata = json.loads(result_params["metadata"])
    assert metadata == {
        "source": "kafka_result_consumer",
        "work_id": "work_pg",
        RESULT_SUBMISSION_DIGEST_METADATA_KEY: digest,
    }
    assert job.translation_bundle == bundle
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_whole_result_identical_terminal_replay_is_idempotent() -> None:
    bundle = json.loads(
        (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    terminal_job = {
        **_job_row(),
        "status": "succeeded",
        "result_ref": "translation_results:trjob_pg",
    }
    connection = FakeConnection(
        rows=[terminal_job, _whole_submission_outbox_row(), _durable_result_row(bundle)]
    )

    job = PostgresJobRepository(connection).persist_whole_result_atomic(
        job_id="trjob_pg",
        tenant_id="standalone",
        work_id="work_pg",
        document_id="doc-fixture-001",
        target_language="fr",
        provider_id="deterministic_ci",
        status="succeeded",
        translation_bundle=bundle,
        error=None,
    )

    assert job.status == "succeeded"
    assert job.translation_bundle == bundle
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert not any(sql == SAVE_RESULT_SQL for sql, _ in connection.executed)


def test_whole_result_conflicting_terminal_replay_is_audited_first_wins() -> None:
    bundle = json.loads(
        (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    terminal_job = {
        **_job_row(),
        "status": "succeeded",
        "result_ref": "translation_results:trjob_pg",
    }
    connection = FakeConnection(
        rows=[terminal_job, _whole_submission_outbox_row(), _durable_result_row(bundle)]
    )
    conflicting = {**bundle, "target_language": "de"}

    job = PostgresJobRepository(connection).persist_whole_result_atomic(
        job_id="trjob_pg",
        tenant_id="standalone",
        work_id="work_pg",
        document_id="doc-fixture-001",
        target_language="fr",
        provider_id="deterministic_ci",
        status="succeeded",
        translation_bundle=conflicting,
        error=None,
    )

    assert job.translation_bundle == bundle
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert not any(sql == SAVE_RESULT_SQL for sql, _ in connection.executed)
    audit_params = next(
        params for sql, params in connection.executed if sql == SAVE_AUDIT_EVENT_SQL
    )
    assert audit_params["event_type"] == "translation.result.replay_conflict"
    assert audit_params["outcome"] == "denied"
    details = json.loads(audit_params["details"])
    assert details["policy"] == "first_terminal_result_wins"
    assert details["work_id"] == "work_pg"
    assert details["accepted_result_sha256"] != details["rejected_result_sha256"]


def test_whole_result_replay_rejects_mismatched_stored_causation() -> None:
    bundle = json.loads(
        (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    terminal_job = {
        **_job_row(),
        "status": "succeeded",
        "result_ref": "translation_results:trjob_pg",
    }
    connection = FakeConnection(
        rows=[
            terminal_job,
            _whole_submission_outbox_row(),
            _durable_result_row(bundle, submission_digest="0" * 64),
        ]
    )

    with pytest.raises(RuntimeError, match="causation"):
        PostgresJobRepository(connection).persist_whole_result_atomic(
            job_id="trjob_pg",
            tenant_id="standalone",
            work_id="work_pg",
            document_id="doc-fixture-001",
            target_language="fr",
            provider_id="deterministic_ci",
            status="succeeded",
            translation_bundle=bundle,
            error=None,
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert not any(sql == SAVE_AUDIT_EVENT_SQL for sql, _ in connection.executed)


def test_postgres_job_repository_hydrates_succeeded_durable_result() -> None:
    bundle = json.loads(
        (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    terminal_job = {
        **_job_row(),
        "status": "succeeded",
        "result_ref": "translation_results:trjob_pg",
    }
    connection = FakeConnection(rows=[terminal_job, _durable_result_row(bundle)])

    job = PostgresJobRepository(connection).get("trjob_pg")

    assert job.translation_bundle == bundle
    assert job.status_payload()["translation_bundle_available"] is True
    assert connection.commits == 1


def test_durable_submission_identity_does_not_collapse_repeated_documents():
    item = replace(queue_item(), job_id=None, work_id=None)

    first = _durable_submission_identity(item)
    second = _durable_submission_identity(item)

    assert first.resolved_job_id != second.resolved_job_id
    assert first.resolved_job_id.startswith("trjob_")
    assert second.resolved_work_id == f"{second.resolved_job_id}:document"


def test_durable_idempotency_is_scoped_to_tenant():
    base = replace(
        queue_item(),
        job_id=None,
        work_id=None,
        metadata={"idempotency_key": "client-request-7"},
    )

    tenant_a = _durable_submission_identity(replace(base, tenant_id="tenant-a"))
    tenant_b = _durable_submission_identity(replace(base, tenant_id="tenant-b"))
    tenant_a_retry = _durable_submission_identity(replace(base, tenant_id="tenant-a"))

    assert base.idempotency_key == "client-request-7"
    assert "idempotency_key" not in base.metadata
    assert "client-request-7" not in repr(base)
    assert "client-request-7" not in json.dumps(base.to_message(), sort_keys=True)
    assert tenant_a.resolved_job_id == tenant_a_retry.resolved_job_id
    assert tenant_a.resolved_job_id != tenant_b.resolved_job_id


def test_same_tenant_key_reuses_exact_request_and_rejects_changed_request() -> None:
    original = replace(
        queue_item(),
        job_id=None,
        work_id=None,
        idempotency_key="client-request-conflict-7",
    )
    durable = _durable_submission_identity(original)
    existing_job = {
        **_job_row(),
        "job_id": durable.resolved_job_id,
        "metadata": {
            "job_id": durable.resolved_job_id,
            "tenant_id": durable.tenant_id,
        },
    }
    outbox = _submission_outbox_row(durable)
    exact_connection = FakeConnection(rows=[None, existing_job, outbox])

    exact = PostgresTransactionalOutboxSubmitQueue(lambda: exact_connection).submit(
        original, repository=None, executor=None, error_mapper=None
    )

    assert exact.job_id == durable.resolved_job_id
    assert exact_connection.commits == 1
    assert exact_connection.rollbacks == 0

    changed = replace(original, target_language="de")
    conflict_connection = FakeConnection(rows=[None, existing_job, outbox])
    with pytest.raises(IdempotencyConflictError):
        PostgresTransactionalOutboxSubmitQueue(lambda: conflict_connection).submit(
            changed,
            repository=None,
            executor=None,
            error_mapper=None,
        )

    assert conflict_connection.commits == 0
    assert conflict_connection.rollbacks == 1


def test_transactional_submits_use_isolated_connections_under_concurrent_failure():
    success = FakeConnection(rows=[_job_row()])
    failure = FakeConnection(
        rows=[_job_row()], fail_on_sql="INSERT INTO translation_outbox"
    )
    available = [success, failure]
    lock = Lock()
    ready = Barrier(2)

    def connection_factory():
        with lock:
            connection = available.pop()
        ready.wait(timeout=5)
        return connection

    queue = PostgresTransactionalOutboxSubmitQueue(connection_factory)
    items = [
        replace(queue_item(), job_id="trjob_concurrent_a", work_id="work-a"),
        replace(queue_item(), job_id="trjob_concurrent_b", work_id="work-b"),
    ]

    def submit(item):
        try:
            queue.submit(item, repository=None, executor=None, error_mapper=None)
            return "committed"
        except RuntimeError:
            return "rolled-back"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(submit, items))

    assert sorted(outcomes) == ["committed", "rolled-back"]
    assert success.commits == 1
    assert success.rollbacks == 0
    assert failure.commits == 0
    assert failure.rollbacks == 1


def test_postgres_audit_token_model_and_outbox_adapters_bind_params():
    connection = FakeConnection(
        rows=[
            {
                "model_id": "opus-small",
                "tenant_id": "standalone",
                "path": "/models/opus",
                "valid": True,
                "approved": False,
                "errors": [],
                "provenance": {"license": "CC-BY-4.0"},
                "engine_family": "ct2_nmt",
                "license": "CC-BY-4.0",
                "vram_profile": "16gb",
                "cache_location": "/models/opus",
                "quality_evidence_ref": "qe:local",
                "lifecycle_state": "candidate",
                "lifecycle_version": 0,
                "updated_at": "2026-05-16T00:00:00Z",
            },
            {
                "outbox_id": 1,
                "aggregate_type": "translation_job",
                "aggregate_id": "trjob_pg",
                "event_type": "translation.job.created",
                "payload": {"job_id": "trjob_pg"},
                "status": "pending",
                "created_at": "2026-05-16T00:00:00Z",
                "published_at": None,
                "last_error": None,
            },
        ]
    )

    PostgresAuditStore(connection).record(
        AuditEvent(
            event_type="job.submit",
            outcome=AuditOutcome.SUCCESS,
            tenant_id="tenant-a",
            subject="subject-a",
            resource="trjob_pg",
            timestamp=1778880000,
            details={"job_id": "trjob_pg"},
        )
    )
    PostgresTokenStore(connection).save(
        ApiTokenRecord(
            token_id="tok_1",
            token_hash="pbkdf2_sha256$210000$salt$digest",
            tenant_id="tenant-a",
            scopes=frozenset({"translation:read"}),
            created_by="subject-a",
            created_at=1778880000,
            token_version=1,
            lookup_digest="a" * 64,
        )
    )
    saved_model = PostgresModelRegistryStore(connection).save(
        ModelBundleStatus(
            model_id="opus-small",
            path="/models/opus",
            valid=True,
            approved=False,
            errors=[],
            provenance={"license": "CC-BY-4.0"},
            engine_family="ct2_nmt",
            license="CC-BY-4.0",
            vram_profile="16gb",
            cache_location="/models/opus",
            quality_evidence_ref="qe:local",
        )
    )
    outbox = PostgresOutbox(connection).enqueue(
        aggregate_type="translation_job",
        aggregate_id="trjob_pg",
        event_type="translation.job.created",
        payload={"job_id": "trjob_pg"},
    )

    assert saved_model.model_id == "opus-small"
    assert outbox["outbox_id"] == 1
    assert connection.executed[0][1]["details"] == '{"job_id": "trjob_pg"}'
    assert connection.executed[1][1]["scopes"] == '["translation:read"]'
    assert connection.executed[2][1]["errors"] == "[]"
    assert connection.executed[3][1]["payload"] == '{"job_id": "trjob_pg"}'


def test_postgres_token_auth_is_indexed_atomic_and_secret_safe():
    issued = issue_api_token(
        tenant_id="tenant-a",
        scopes={"models:read"},
        created_by="service-a",
        now=1778880000,
    )
    connection = FakeConnection(
        rows=[
            issued.record.to_dict(),
            {"token_id": issued.record.token_id, "revision": 1},
        ]
    )

    principal = PostgresTokenStore(connection).authenticate(
        issued.plaintext_token, now=1778880010
    )

    assert principal.token_id == issued.record.token_id
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert [sql for sql, _params in connection.executed] == [
        postgres_backend.AUTHENTICATE_TOKEN_SQL,
        postgres_backend.MARK_TOKEN_USED_SQL,
        SAVE_AUDIT_EVENT_SQL,
    ]
    assert "FOR UPDATE" in connection.executed[0][0]
    assert "lookup_digest = %(lookup_digest)s" in connection.executed[0][0]
    assert "auth_tokens" not in connection.executed[0][0].split("WHERE", 1)[1]
    audit_params = connection.executed[-1][1]
    assert audit_params["event_type"] == "api_token.used"
    assert "token_hash" not in audit_params
    assert "lookup_digest" not in audit_params
    assert issued.plaintext_token not in json.dumps(connection.executed)


def test_postgres_token_save_rejects_unindexed_legacy_record():
    connection = FakeConnection()
    record = ApiTokenRecord(
        token_id="tok_legacy",
        token_hash="pbkdf2_sha256$210000$salt$digest",
        tenant_id="tenant-a",
        scopes=frozenset(),
        created_by="legacy",
        created_at=1778880000,
    )

    with pytest.raises(AuthError, match="indexed v1"):
        PostgresTokenStore(connection).save(record)

    assert connection.executed == []


def test_postgres_token_auth_audit_failure_rolls_back_last_used():
    issued = issue_api_token(
        tenant_id="tenant-a", scopes=set(), created_by="service-a", now=1778880000
    )
    connection = FakeConnection(
        rows=[
            issued.record.to_dict(),
            {"token_id": issued.record.token_id, "revision": 1},
        ],
        fail_on_sql="INSERT INTO audit_events",
        fail_exception=RuntimeError("audit unavailable"),
    )

    with pytest.raises(RuntimeError, match="audit unavailable"):
        PostgresTokenStore(connection).authenticate(
            issued.plaintext_token, now=1778880010
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert any(
        sql == postgres_backend.MARK_TOKEN_USED_SQL
        for sql, _params in connection.executed
    )


def test_postgres_known_revoked_token_denial_is_durably_audited():
    issued = issue_api_token(
        tenant_id="tenant-a", scopes=set(), created_by="service-a", now=1778880000
    )
    revoked = issued.record.to_dict()
    revoked["revoked_at"] = 1778880005
    connection = FakeConnection(rows=[revoked])

    with pytest.raises(AuthError, match="expired or revoked"):
        PostgresTokenStore(connection).authenticate(
            issued.plaintext_token, now=1778880010
        )

    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert [sql for sql, _params in connection.executed] == [
        postgres_backend.AUTHENTICATE_TOKEN_SQL,
        SAVE_AUDIT_EVENT_SQL,
    ]
    assert json.loads(connection.executed[-1][1]["details"]) == {"reason": "revoked"}


def test_postgres_unknown_or_legacy_token_rejects_without_scan_or_audit():
    connection = FakeConnection()

    with pytest.raises(AuthError, match="rotation required"):
        PostgresTokenStore(connection).authenticate("edc_legacy_token")

    assert connection.executed == []
    assert connection.commits == 0
    assert connection.rollbacks == 0


def test_postgres_token_revoke_is_tenant_bound_and_atomic():
    issued = issue_api_token(
        tenant_id="tenant-a", scopes=set(), created_by="service-a", now=1778880000
    )
    revoked = issued.record.to_dict()
    revoked.update({"revoked_at": 1778880010, "revision": 1})
    connection = FakeConnection(rows=[issued.record.to_dict(), revoked])
    principal = Principal(subject="admin", tenant_id="tenant-a")

    result = PostgresTokenStore(connection).revoke(
        issued.record.token_id,
        tenant_id="tenant-a",
        principal=principal,
        now=1778880010,
    )

    assert result.revoked_at == 1778880010
    assert result.revision == 1
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert [sql for sql, _params in connection.executed] == [
        postgres_backend.LOCK_TOKEN_FOR_REVOCATION_SQL,
        postgres_backend.REVOKE_TOKEN_SQL,
        SAVE_AUDIT_EVENT_SQL,
    ]
    assert connection.executed[0][1]["tenant_id"] == "tenant-a"


def test_postgres_token_revoke_audit_failure_rolls_back():
    issued = issue_api_token(
        tenant_id="tenant-a", scopes=set(), created_by="service-a", now=1778880000
    )
    revoked = issued.record.to_dict()
    revoked.update({"revoked_at": 1778880010, "revision": 1})
    connection = FakeConnection(
        rows=[issued.record.to_dict(), revoked],
        fail_on_sql="INSERT INTO audit_events",
        fail_exception=RuntimeError("audit unavailable"),
    )

    with pytest.raises(RuntimeError, match="audit unavailable"):
        PostgresTokenStore(connection).revoke(
            issued.record.token_id,
            tenant_id="tenant-a",
            principal=Principal(subject="admin", tenant_id="tenant-a"),
            now=1778880010,
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_postgres_model_lifecycle_transition_is_atomic_and_attributed():
    connection = FakeConnection(
        rows=[
            _model_registry_row("model-a"),
            _model_registry_row("model-a", state="approved", version=1, approved=True),
            _model_transition_row(
                "model-a",
                action="approve",
                from_state="candidate",
                to_state="approved",
                version=1,
            ),
        ]
    )
    store = PostgresModelRegistryStore(connection)

    status = store.transition(
        tenant_id="tenant-a",
        model_id="model-a",
        action="approve",
        actor="principal:operator",
        expected_version=0,
        reference="change://42",
        reason="reviewed transition",
    )

    assert status.lifecycle_state == "approved"
    assert status.lifecycle_version == 1
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert [sql for sql, _ in connection.executed] == [
        postgres_backend.MODEL_LIFECYCLE_TENANT_LOCK_SQL,
        postgres_backend.GET_MODEL_STATUS_FOR_UPDATE_SQL,
        postgres_backend.TRANSITION_MODEL_LIFECYCLE_SQL,
        postgres_backend.INSERT_MODEL_TRANSITION_SQL,
    ]
    audit_params = connection.executed[-1][1]
    assert audit_params["actor"] == "principal:operator"
    assert audit_params["reference"] == "change://42"
    assert audit_params["reason"] == "reviewed transition"


def test_postgres_model_lifecycle_stale_version_rolls_back_without_audit():
    connection = FakeConnection(rows=[_model_registry_row("model-a", version=1)])
    store = PostgresModelRegistryStore(connection)

    with pytest.raises(ModelLifecycleConflict, match="version changed"):
        store.transition(
            tenant_id="tenant-a",
            model_id="model-a",
            action="approve",
            actor="principal:operator",
            expected_version=0,
            reference="change://42",
            reason="reviewed transition",
        )

    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert postgres_backend.INSERT_MODEL_TRANSITION_SQL not in [
        sql for sql, _ in connection.executed
    ]


def test_postgres_model_rollback_updates_both_models_and_both_audit_rows():
    connection = FakeConnection(
        rows=[
            _model_registry_row(
                "model-current", state="active", version=2, approved=True
            ),
            _model_registry_row(
                "model-previous", state="approved", version=1, approved=True
            ),
            _model_registry_row(
                "model-current", state="approved", version=3, approved=True
            ),
            _model_registry_row(
                "model-previous", state="active", version=2, approved=True
            ),
            _model_transition_row(
                "model-current",
                action="rollback",
                from_state="active",
                to_state="approved",
                version=3,
            ),
            _model_transition_row(
                "model-previous",
                action="rollback",
                from_state="approved",
                to_state="active",
                version=2,
            ),
        ]
    )
    store = PostgresModelRegistryStore(connection)

    active = store.rollback(
        tenant_id="tenant-a",
        active_model_id="model-current",
        rollback_model_id="model-previous",
        actor="principal:operator",
        expected_active_version=2,
        expected_rollback_version=1,
        reference="change://42",
        reason="reviewed rollback",
    )

    assert active.model_id == "model-previous"
    assert active.is_active_and_approved is True
    assert connection.commits == 1
    executed_sql = [sql for sql, _ in connection.executed]
    assert executed_sql.count(postgres_backend.INSERT_MODEL_TRANSITION_SQL) == 2
    assert (
        executed_sql.count(postgres_backend.SYNC_MODEL_LIFECYCLE_CURRENT_STATE_SQL) == 2
    )


def test_postgres_model_transition_rows_are_tenant_scoped():
    connection = FakeConnection(
        rows=[
            _model_transition_row(
                "model-a",
                action="approve",
                from_state="candidate",
                to_state="approved",
                version=1,
            )
        ]
    )

    transitions = PostgresModelRegistryStore(connection).list_transitions(
        tenant_id="tenant-a",
        model_id="model-a",
    )

    assert len(transitions) == 1
    assert transitions[0].tenant_id == "tenant-a"
    assert connection.executed[0][1] == {
        "tenant_id": "tenant-a",
        "model_id": "model-a",
    }


def test_postgres_outbox_can_record_retryable_or_terminal_publish_failure():
    connection = FakeConnection(rows=[{"outbox_id": 10}, {"outbox_id": 11}])
    outbox = PostgresOutbox(connection)

    outbox.mark_failed(
        10,
        owner_id="publisher-a",
        claim_token="claim-a",
        publish_attempts=1,
        error={"code": "publish_timeout"},
    )
    outbox.mark_failed(
        11,
        owner_id="publisher-b",
        claim_token="claim-b",
        publish_attempts=3,
        error={"code": "serialization_failed"},
        retry=False,
    )

    assert connection.executed[0] == (
        MARK_OUTBOX_FAILED_SQL,
        {
            "outbox_id": 10,
            "owner_id": "publisher-a",
            "claim_token": "claim-a",
            "publish_attempts": 1,
            "error": '{"code": "publish_timeout"}',
            "retry": True,
        },
    )
    assert connection.executed[1][1] == {
        "outbox_id": 11,
        "owner_id": "publisher-b",
        "claim_token": "claim-b",
        "publish_attempts": 3,
        "error": '{"code": "serialization_failed"}',
        "retry": False,
    }
    assert connection.commits == 2


def test_postgres_outbox_claim_and_completion_are_fenced():
    claimed_row = {
        "outbox_id": 10,
        "aggregate_type": "translation_job",
        "aggregate_id": "trjob_pg",
        "event_type": "translation.job.created",
        "payload": {"job_id": "trjob_pg"},
        "status": "publishing",
        "publish_attempts": 2,
        "claimed_by": "publisher-a",
        "claim_token": "claim-current",
    }
    connection = FakeConnection(rows=[claimed_row])
    outbox = PostgresOutbox(connection)

    claimed = outbox.claim(owner_id="publisher-a", limit=1)

    assert len(claimed) == 1
    assert claimed[0]["outbox_id"] == claimed_row["outbox_id"]
    assert claimed[0]["claimed_by"] == "publisher-a"
    assert claimed[0]["claim_token"] == "claim-current"
    assert claimed[0]["publish_attempts"] == 2
    claim_params = connection.executed[0][1]
    assert claim_params["owner_id"] == "publisher-a"
    assert len(claim_params["claim_token"]) == 32
    assert claim_params["limit"] == 1

    stale_connection = FakeConnection()
    with pytest.raises(KeyError):
        PostgresOutbox(stale_connection).mark_published(
            10,
            owner_id="publisher-stale",
            claim_token="claim-stale",
            publish_attempts=1,
        )
    assert stale_connection.rollbacks == 0
    assert stale_connection.commits == 1
    assert "claimed_by = %(owner_id)s" in stale_connection.executed[0][0]
    assert "claim_token = %(claim_token)s" in stale_connection.executed[0][0]
    assert "publish_attempts = %(publish_attempts)s" in stale_connection.executed[0][0]

    stale_failure_connection = FakeConnection()
    with pytest.raises(KeyError):
        PostgresOutbox(stale_failure_connection).mark_failed(
            10,
            owner_id="publisher-stale",
            claim_token="claim-stale",
            publish_attempts=1,
            error={"code": "broker_timeout"},
        )
    assert "claimed_by = %(owner_id)s" in stale_failure_connection.executed[0][0]
    assert "claim_token = %(claim_token)s" in stale_failure_connection.executed[0][0]
    assert (
        "publish_attempts = %(publish_attempts)s"
        in stale_failure_connection.executed[0][0]
    )


def test_postgres_reassembly_store_binds_idempotent_segment_and_completion_rows():
    message = {"job_id": "trjob_pg", "payload": {"segment_id": "segment-1"}}
    segment_row = {
        "job_id": "trjob_pg",
        "segment_id": "segment-1",
        "idempotency_key": "a" * 64,
        "message": message,
        "created_at": "2026-07-10T00:00:00Z",
    }
    segment_connection = FakeConnection(rows=[segment_row])
    PostgresReassemblyStore(segment_connection).put_segment_result(
        job_id="trjob_pg",
        segment_id="segment-1",
        idempotency_key="a" * 64,
        message=message,
    )
    assert segment_connection.executed[0][1]["message"] == json.dumps(
        message, sort_keys=True
    )

    list_connection = FakeConnection(rows=[segment_row])
    assert PostgresReassemblyStore(list_connection).list_segment_results(
        job_id="trjob_pg"
    ) == [message]

    completion = {"job_id": "trjob_pg", "result_messages": [message]}
    completion_connection = FakeConnection(
        rows=[
            {
                "job_id": "trjob_pg",
                "idempotency_key": "b" * 64,
                "payload": completion,
                "completed_at": "2026-07-10T00:00:00Z",
            }
        ]
    )
    PostgresReassemblyStore(completion_connection).put_reassembly(
        job_id="trjob_pg",
        idempotency_key="b" * 64,
        payload=completion,
    )
    assert completion_connection.executed[0][1]["payload"] == json.dumps(
        completion, sort_keys=True
    )


def test_postgres_reassembly_store_rejects_conflicting_upsert():
    store = PostgresReassemblyStore(FakeConnection())

    with pytest.raises(ValueError, match="conflicting duplicate result"):
        store.put_segment_result(
            job_id="trjob_pg",
            segment_id="segment-1",
            idempotency_key="a" * 64,
            message={"payload": {}},
        )


def queue_item(*, tenant_id: str = "standalone"):
    from edc_translation.jobs import TranslationWorkItem

    governance = _governance_snapshot(tenant_id)
    return TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_pg",
        work_id="work_pg",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id=tenant_id,
        glossary_ids=[],
        instruction_set_id=governance["instruction_set"]["instruction_set_id"],
        governance_snapshot=governance,
        metadata={"governance_snapshot_required": True},
    )


# =============================================================================
# Real Postgres integration tests (exercise the new connect + factories + SQL
# against the live DB on 15432). These prove the durable tranche is executable.
# Existing fake-based tests continue to run without a DB (kept hermetic).
# =============================================================================


def _integration_dsn() -> str:
    # Force the documented test DSN for these tests (container we started)
    return os.environ.get(
        "EDC_TRANSLATION_POSTGRES_DSN",
        "postgresql://postgres:postgres@127.0.0.1:15432/edc_translation",
    )


def _has_real_postgres() -> bool:
    try:
        conn = connect(_integration_dsn())
        conn.close()
        return True
    except Exception:
        return False


requires_real_postgres = pytest.mark.skipif(
    not _has_real_postgres(),
    reason="real Postgres (port 15432, user=postgres) not reachable; the overnight harness starts the container",
)


@contextmanager
def _isolated_model_registry_schema():
    """Yield stores in a disposable schema so append-only audits leave no debris."""

    schema = f"model_lifecycle_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    connections = []

    def make_store() -> PostgresModelRegistryStore:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        PostgresMigrationRunner(connection).apply()
        connections.append(connection)
        return PostgresModelRegistryStore(connection)

    try:
        yield make_store
    finally:
        for connection in connections:
            connection.close()
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_migration_fresh_install_and_idempotence():
    schema = f"migration_fresh_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        PostgresMigrationRunner(connection).apply()
        PostgresMigrationRunner(connection).apply()
        cursor = connection.cursor()
        cursor.execute(LIST_APPLIED_MIGRATIONS_SQL)
        rows = cursor.fetchall()
        connection.commit()

        assert [row["version"] for row in rows] == [
            migration.version for migration in POSTGRES_MIGRATIONS
        ]
        assert [row["checksum"] for row in rows] == [
            migration.checksum for migration in POSTGRES_MIGRATIONS
        ]
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_migration_upgrades_legacy_marker():
    schema = f"migration_legacy_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        connection.cursor().execute(POSTGRES_SCHEMA_SQL)
        connection.commit()

        PostgresMigrationRunner(connection).apply()
        cursor = connection.cursor()
        cursor.execute(LIST_APPLIED_MIGRATIONS_SQL)
        rows = cursor.fetchall()
        connection.commit()

        assert [row["version"] for row in rows] == [
            migration.version for migration in POSTGRES_MIGRATIONS
        ]
        assert all(row["checksum"] for row in rows)
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_migration_rejects_recorded_but_partial_catalog():
    schema = f"migration_partial_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        cursor = connection.cursor()
        cursor.execute(MIGRATION_METADATA_SQL)
        cursor.execute("CREATE TABLE translation_jobs (job_id text PRIMARY KEY)")
        for migration in POSTGRES_MIGRATIONS:
            cursor.execute(
                RECORD_MIGRATION_SQL,
                {
                    "version": migration.version,
                    "name": migration.name,
                    "checksum": migration.checksum,
                },
            )
        connection.commit()

        with pytest.raises(Exception, match="schema postcondition failed"):
            PostgresMigrationRunner(connection).apply()

        cursor = connection.cursor()
        cursor.execute(LIST_APPLIED_MIGRATIONS_SQL)
        rows = cursor.fetchall()
        connection.commit()
        assert [row["version"] for row in rows] == [
            migration.version for migration in POSTGRES_MIGRATIONS
        ]
        cursor.execute("SELECT to_regclass('translation_work_queue') AS table_name")
        assert cursor.fetchone()["table_name"] is None
        connection.commit()
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_migration_does_not_bless_partial_legacy_schema():
    schema = f"migration_partial_legacy_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        cursor = connection.cursor()
        cursor.execute(MIGRATION_METADATA_SQL)
        cursor.execute(
            "CREATE TABLE translation_jobs ("
            "job_id text, tenant_id text, created_at timestamptz, "
            "status text, updated_at timestamptz)"
        )
        cursor.execute(
            "CREATE TABLE auth_tokens (tenant_id text, expires_at timestamptz, "
            "token_id text)"
        )
        cursor.execute(
            "CREATE TABLE translation_outbox (status text, created_at timestamptz, "
            "outbox_id bigint)"
        )
        cursor.execute(
            "INSERT INTO edc_schema_migrations (version) VALUES (%(version)s)",
            {"version": BASELINE_SCHEMA_VERSION},
        )
        connection.commit()

        with pytest.raises(Exception, match="schema postcondition failed"):
            PostgresMigrationRunner(connection).apply()

        cursor = connection.cursor()
        cursor.execute(LIST_APPLIED_MIGRATIONS_SQL)
        rows = cursor.fetchall()
        connection.commit()
        assert rows == [
            {
                "version": BASELINE_SCHEMA_VERSION,
                "name": None,
                "checksum": None,
            }
        ]
        cursor.execute(
            "SELECT to_regclass('idx_translation_jobs_tenant_created') AS index_name"
        )
        assert cursor.fetchone()["index_name"] is None
        connection.commit()
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_migration_rejects_checksumless_nonbaseline_marker():
    schema = f"migration_null_checksum_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        cursor = connection.cursor()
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
            "INSERT INTO edc_schema_migrations (version, name, checksum) "
            "VALUES (%(version)s, %(name)s, NULL)",
            {"version": SCHEMA_VERSION, "name": POSTGRES_MIGRATIONS[-1].name},
        )
        connection.commit()

        with pytest.raises(PostgresMigrationStateError, match="missing checksum"):
            PostgresMigrationRunner(connection).apply()
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_runtime_and_psql_guard_reject_empty_checksum():
    schema = f"migration_empty_checksum_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        cursor = connection.cursor()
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
            "INSERT INTO edc_schema_migrations (version, name, checksum) "
            "VALUES (%(version)s, %(name)s, '')",
            {"version": SCHEMA_VERSION, "name": POSTGRES_MIGRATIONS[-1].name},
        )
        connection.commit()

        with pytest.raises(PostgresMigrationStateError, match="checksum mismatch"):
            PostgresMigrationRunner(connection).apply()
        with pytest.raises(Exception, match="checksum mismatch"):
            connection.cursor().execute(postgres_backend._render_history_guard_sql())
        connection.rollback()
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@pytest.mark.parametrize(
    "drift_sql",
    [
        (
            "ALTER TABLE translation_jobs ALTER COLUMN tenant_id "
            "SET DEFAULT ('stand'::text || 'alone'::text)"
        ),
        "ALTER TABLE translation_work_queue ALTER COLUMN attempts SET DEFAULT 1",
        (
            "ALTER TABLE translation_results ALTER COLUMN metadata "
            "SET DEFAULT '{\"malicious\": true}'::jsonb"
        ),
        (
            "ALTER TABLE audit_events ALTER COLUMN audit_id SET DEFAULT "
            "(nextval('audit_events_audit_id_seq'::regclass) + 0)"
        ),
        (
            "CREATE SEQUENCE unowned_audit_sequence; "
            "ALTER TABLE audit_events ALTER COLUMN audit_id SET DEFAULT "
            "nextval('unowned_audit_sequence'::regclass)"
        ),
    ],
)
@requires_real_postgres
def test_postgres_real_migration_rejects_material_default_drift(drift_sql):
    schema = f"migration_default_drift_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        PostgresMigrationRunner(connection).apply()
        connection.cursor().execute(drift_sql)
        connection.commit()

        with pytest.raises(Exception, match="schema postcondition failed: column"):
            PostgresMigrationRunner(connection).apply()
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_migration_rejects_trigger_semantic_drift():
    """No-op / wrong-event / replica-only / WHEN(false) triggers fail closed."""

    drifts = (
        # Disable the immutability trigger entirely.
        "ALTER TABLE glossary_versions DISABLE TRIGGER glossary_versions_immutable",
        # Replica-only mode is not protective for normal sessions.
        "ALTER TABLE glossary_versions ENABLE REPLICA TRIGGER glossary_versions_immutable",
        # WHEN (false) stores tgqual and must not satisfy unconditional protection.
        """
        DROP TRIGGER glossary_versions_immutable ON glossary_versions;
        CREATE TRIGGER glossary_versions_immutable
        BEFORE UPDATE OR DELETE ON glossary_versions
        FOR EACH ROW WHEN (false)
        EXECUTE FUNCTION edc_reject_immutable_record_mutation();
        """,
        # Replace with a no-op wrong function on the same events.
        """
        CREATE OR REPLACE FUNCTION edc_probe_noop_trigger() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN RETURN NULL; END; $$;
        DROP TRIGGER glossary_versions_immutable ON glossary_versions;
        CREATE TRIGGER glossary_versions_immutable
        BEFORE UPDATE OR DELETE ON glossary_versions
        FOR EACH ROW EXECUTE FUNCTION edc_probe_noop_trigger();
        """,
        # Same function name but pass-through body (must fail function catalog).
        """
        CREATE OR REPLACE FUNCTION edc_reject_immutable_record_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NULL; END; $$;
        """,
        # Wrong event set (INSERT instead of UPDATE/DELETE).
        """
        DROP TRIGGER glossary_versions_immutable ON glossary_versions;
        CREATE TRIGGER glossary_versions_immutable
        BEFORE INSERT ON glossary_versions
        FOR EACH ROW EXECUTE FUNCTION edc_reject_immutable_record_mutation();
        """,
        # Wrong level: STATEMENT instead of ROW.
        """
        DROP TRIGGER glossary_versions_immutable ON glossary_versions;
        CREATE TRIGGER glossary_versions_immutable
        BEFORE UPDATE OR DELETE ON glossary_versions
        FOR EACH STATEMENT EXECUTE FUNCTION edc_reject_immutable_record_mutation();
        """,
    )
    for drift_sql in drifts:
        schema = f"migration_trigger_drift_{uuid.uuid4().hex}"
        admin = connect(_integration_dsn())
        admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
        admin.commit()
        try:
            connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
            PostgresMigrationRunner(connection).apply()
            connection.cursor().execute(drift_sql)
            connection.commit()
            with pytest.raises(
                Exception,
                match=(
                    "schema postcondition failed: "
                    "(immutability trigger|reject function)"
                ),
            ):
                PostgresMigrationRunner(connection).apply()
            connection.close()
        finally:
            admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
            admin.commit()
            admin.close()


def _check_true_drift_cases() -> list[tuple[str, str]]:
    """One (table, constraint) sample per governance class + all model_registry CHECKs.

    Governance classes: record_version>0 and content_sha256 hex, sampled once
    per class across the three version ledgers (not 6× bloated table×class).
    Review CHECKs and model_registry migration-004 CHECKs are fully listed.
    """

    return [
        # Governance constraint classes (one table each).
        ("tenant_policy_versions", "tenant_policy_versions_record_version_check"),
        ("glossary_versions", "glossary_versions_content_sha256_check"),
        # Review CHECKs (full set; prior Medium finding coverage).
        (
            "translation_review_decisions",
            "translation_review_decisions_decision_check",
        ),
        (
            "translation_review_decisions",
            "translation_review_decisions_certified_result_binding",
        ),
        (
            "translation_review_decisions",
            "translation_review_decisions_result_binding_pair",
        ),
        (
            "translation_review_decisions",
            "translation_review_decisions_content_sha256_check",
        ),
        # model_registry migration-004 CHECKs (full set).
        ("model_registry", "model_registry_tenant_model_nonempty"),
        ("model_registry", "model_registry_lifecycle_state_check"),
        ("model_registry", "model_registry_lifecycle_version_check"),
        ("model_registry", "model_registry_approved_state_check"),
    ]


@requires_real_postgres
@pytest.mark.parametrize(
    "table,constraint_name",
    _check_true_drift_cases(),
    ids=[f"{t}.{c}" for t, c in _check_true_drift_cases()],
)
def test_postgres_real_migration_rejects_check_constraint_true_drift(
    table: str, constraint_name: str
):
    """Replacing named CHECKs with same-name CHECK(TRUE) must fail closed."""

    schema = f"migration_check_drift_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        PostgresMigrationRunner(connection).apply()
        connection.cursor().execute(
            f"""
            ALTER TABLE {table}
            DROP CONSTRAINT {constraint_name};
            ALTER TABLE {table}
            ADD CONSTRAINT {constraint_name}
            CHECK (TRUE);
            """
        )
        connection.commit()
        with pytest.raises(
            Exception,
            match="schema postcondition failed: check constraint",
        ):
            PostgresMigrationRunner(connection).apply()
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_migration_governance_and_model_registry_checks_present():
    """Fresh migrations install catalog-validated governance/model_registry CHECKs."""

    from edc_translation.postgres_backend import _CATALOG_CHECK_CONSTRAINTS

    expected = {
        (table, name)
        for table, name, _expr in _CATALOG_CHECK_CONSTRAINTS
        if table
        in {
            "tenant_policy_versions",
            "glossary_versions",
            "instruction_set_versions",
            "model_registry",
        }
    }
    schema = f"migration_check_present_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    try:
        connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
        PostgresMigrationRunner(connection).apply()
        # Re-apply must remain idempotent with full CHECK semantics intact.
        PostgresMigrationRunner(connection).apply()
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT c.relname AS table_name, con.conname
            FROM pg_constraint con
            JOIN pg_class c ON c.oid = con.conrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = current_schema()
              AND con.contype = 'c'
              AND c.relname = ANY(%(tables)s)
            """,
            {
                "tables": [
                    "tenant_policy_versions",
                    "glossary_versions",
                    "instruction_set_versions",
                    "model_registry",
                ]
            },
        )
        found = {(row["table_name"], row["conname"]) for row in cursor.fetchall()}
        connection.commit()
        assert expected <= found
        connection.close()
    finally:
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@contextmanager
def _disposable_postgres_connection():
    """Yield a migrated connection inside a disposable schema (no shared drift)."""

    schema = f"edc_itest_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    connection = connect(_integration_dsn(), options=f"-c search_path={schema}")
    try:
        PostgresMigrationRunner(connection).apply()
        yield connection
    finally:
        connection.close()
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


@requires_real_postgres
def test_postgres_real_job_create_get_list_and_status_flow():
    """Create job via durable repo, retrieve, list, and simulate success path."""
    with _disposable_postgres_connection() as connection:
        repo = PostgresJobRepository(connection)
        doc_id = f"itest-doc-{uuid.uuid4().hex[:8]}"
        job = repo.create(
            document_id=doc_id,
            target_language="fr",
            provider_id="deterministic_ci",
            metadata={"suite": "postgres-integration", "run": "test6"},
        )
        assert job.job_id.startswith("trjob_")
        assert job.status == "queued"
        assert job.document_id == doc_id

        fetched = repo.get(job.job_id)
        assert fetched.status == "queued"

        # mark running + succeeded (exercises result insert too)
        repo.mark_running(job.job_id)
        bundle = {"document_id": doc_id, "translated_spans": [{"text": "bonjour"}]}
        succeeded = repo.mark_succeeded(job.job_id, translation_bundle=bundle)
        assert succeeded.status == "succeeded"
        assert succeeded.completed_at is not None

        jobs = repo.list()
        assert any(j.job_id == job.job_id for j in jobs)


@requires_real_postgres
def test_postgres_real_claim_process_ack_result_and_audit_roundtrip():
    """Enqueue via submit queue, claim via work queue (FOR UPDATE SKIP LOCKED), ack, verify result + audit."""
    unique = uuid.uuid4().hex[:8]
    tenant_id = f"tenant-{unique}"
    with _disposable_postgres_connection() as connection:
        submit_queue = PostgresSubmitWorkQueue(connection)
        work_queue = PostgresWorkQueue(
            connection,
            settings=PostgresQueueSettings(worker_id=f"itest-{unique}"),
        )

        # Durable poll requires an immutable governance snapshot bound to the tenant.
        item = replace(
            queue_item(tenant_id=tenant_id),
            job_id=f"trjob_it_{unique}",
            work_id=f"work_it_{unique}",
            metadata={
                "test": "claim-roundtrip",
                "governance_snapshot_required": True,
            },
        )

        job = submit_queue.submit(
            item, repository=None, executor=None, error_mapper=None
        )
        assert job.job_id == f"trjob_it_{unique}"

        # Claim (exercises the SKIP LOCKED + visibility logic)
        claimed = work_queue.poll()
        assert claimed is not None
        assert claimed.resolved_job_id == f"trjob_it_{unique}"
        assert claimed.tenant_id == tenant_id
        assert claimed.governance_snapshot is not None

        # Simulate successful processing with a schema-valid bundle (succeeded() validates)
        valid_bundle = json.loads(
            (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
        )
        valid_bundle["document_id"] = claimed.document_id
        success_result = TranslationWorkerResult.succeeded(claimed, valid_bundle)
        work_queue.ack(claimed, success_result)

        # Verify result landed
        rs = PostgresResultStore(connection)
        rec = rs.get(claimed.resolved_job_id)
        assert rec.status == "succeeded"
        assert rec.translation_bundle is not None

        # Audit write (via store, not through job path)
        audit = PostgresAuditStore(connection)
        event = AuditEvent(
            event_type="itest.claim.ack",
            outcome=AuditOutcome.SUCCESS,
            tenant_id=f"tenant-{unique}",
            subject="itest-worker",
            resource=claimed.resolved_job_id,
            timestamp=1778880000,
            details={"unique": unique},
        )
        audit.record(event)
        events = audit.list_events(tenant_id=f"tenant-{unique}")
        assert any(e.event_type == "itest.claim.ack" for e in events)


@requires_real_postgres
def test_postgres_real_token_store_roundtrip_and_audit_list_filter():
    """Save, get, list tokens; also list audit with filters."""
    unique = uuid.uuid4().hex[:8]
    with _disposable_postgres_connection() as connection:
        token_store = PostgresTokenStore(connection)
        issued = issue_api_token(
            tenant_id=f"tenant-{unique}",
            scopes=frozenset({"translation:submit", "translation:read"}),
            created_by="itest",
            ttl_seconds=3600,
            now=1778880000,
        )
        rec = issued.record
        saved = token_store.save(rec)
        assert saved.token_id == rec.token_id

        fetched = token_store.get(rec.token_id)
        assert fetched.tenant_id == f"tenant-{unique}"
        assert "translation:submit" in fetched.scopes

        listed = token_store.list(tenant_id=f"tenant-{unique}")
        assert len(listed) >= 1

        # Record + filter audit for this tenant (unique per test run)
        audit = PostgresAuditStore(connection)
        audit.record(
            AuditEvent(
                event_type="itest.token.saved",
                outcome=AuditOutcome.SUCCESS,
                tenant_id=f"tenant-{unique}",
                subject="itest",
                resource=rec.token_id,
                timestamp=1778880000,
                details={"unique": unique},
            )
        )
        evs = audit.list_events(
            tenant_id=f"tenant-{unique}", event_type="itest.token.saved"
        )
        assert len(evs) >= 1


@requires_real_postgres
def test_postgres_real_model_registry_store_roundtrip_and_prewarm_state():
    """Persist explicit approval/activation, audit, and active-only prewarm."""
    unique = uuid.uuid4().hex[:8]
    with _isolated_model_registry_schema() as make_store:
        store = make_store()
        status = ModelBundleStatus(
            model_id=f"model-it-{unique}",
            tenant_id=f"tenant-{unique}",
            path="/models/test-model-it",
            valid=True,
            approved=False,
            errors=[],
            provenance={"license": "CC-BY-4.0", "weights_sha256": "deadbeef" * 8},
            engine_family="ct2_nllb",
            license="CC-BY-4.0",
            vram_profile="gpu-16gb",
            cache_location="/cache/models/test-model-it",
            quality_evidence_ref="local:overnight-smoke",
            updated_at="2026-05-18T00:00:00+00:00",
        )

        saved = store.save(status)
        assert saved.model_id == f"model-it-{unique}"
        assert saved.approved is False
        assert saved.lifecycle_state == "candidate"
        assert saved.vram_profile == "gpu-16gb"

        approved = store.transition(
            tenant_id=status.tenant_id,
            model_id=status.model_id,
            action="approve",
            actor="itest:operator",
            expected_version=0,
            reference="itest://approval",
            reason="integration lifecycle approval",
        )
        active = store.transition(
            tenant_id=status.tenant_id,
            model_id=status.model_id,
            action="activate",
            actor="itest:operator",
            expected_version=approved.lifecycle_version,
            reference="itest://activation",
            reason="integration lifecycle activation",
        )
        assert active.is_active_and_approved is True
        assert any(
            model.model_id == status.model_id
            for model in store.list(tenant_id=status.tenant_id)
        )

        # A new connection observes durable lifecycle and audit after restart.
        restarted = make_store()
        fetched = restarted.get(status.model_id, tenant_id=status.tenant_id)
        assert fetched.valid is True
        assert fetched.engine_family == "ct2_nllb"
        assert fetched.lifecycle_state == "active"
        assert [
            transition.action
            for transition in restarted.list_transitions(
                tenant_id=status.tenant_id,
                model_id=status.model_id,
            )
        ] == ["approve", "activate"]

        assert store.upsert_current_state(
            tenant_id=status.tenant_id,
            model_id=status.model_id,
            state="prewarming",
            worker_id=f"worker-it-{unique}",
            model_profile="gpu-1x16",
            # Worker startup uses None until real model loading completes.
            loaded_at=None,
            metadata={"prewarm_source": "tranche4_test", "profile": "gpu-1x16"},
        )
        assert store.upsert_current_state(
            tenant_id=status.tenant_id,
            model_id=status.model_id,
            state="warm",
            worker_id=f"worker-it-{unique}",
            model_profile="gpu-1x16",
            loaded_at=1778880100,
            metadata={"loaded": True},
        )


@requires_real_postgres
def test_postgres_real_model_registry_tenant_isolation_and_concurrency():
    unique = uuid.uuid4().hex[:8]
    model_id = f"model-shared-{unique}"
    tenant_a = f"tenant-a-{unique}"
    tenant_b = f"tenant-b-{unique}"
    with _isolated_model_registry_schema() as make_store:
        store = make_store()
        for tenant_id in (tenant_a, tenant_b):
            store.save(
                ModelBundleStatus(
                    model_id=model_id,
                    tenant_id=tenant_id,
                    path=f"/models/{model_id}",
                    valid=True,
                    approved=False,
                    errors=[],
                )
            )

        ready = Barrier(2)

        def approve_once() -> str:
            contender = make_store()
            ready.wait(timeout=5)
            try:
                contender.transition(
                    tenant_id=tenant_a,
                    model_id=model_id,
                    action="approve",
                    actor="itest:operator",
                    expected_version=0,
                    reference="itest://race",
                    reason="optimistic concurrency integration test",
                )
            except ModelLifecycleConflict:
                return "conflict"
            return "approved"

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _: approve_once(), range(2)))

        assert sorted(outcomes) == ["approved", "conflict"]
        verifier = make_store()
        assert verifier.get(model_id, tenant_id=tenant_a).approved is True
        assert verifier.get(model_id, tenant_id=tenant_b).approved is False
        assert (
            len(verifier.list_transitions(tenant_id=tenant_a, model_id=model_id)) == 1
        )
        assert verifier.list_transitions(tenant_id=tenant_b, model_id=model_id) == []


@requires_real_postgres
def test_postgres_real_revoke_serializes_against_stale_worker_prewarm():
    """A prewarm waiting behind revoke cannot overwrite its revoked projection."""

    unique = uuid.uuid4().hex[:8]
    tenant_id = f"tenant-race-{unique}"
    model_id = f"model-race-{unique}"
    revoke_ready = Event()
    allow_revoke_commit = Event()
    prewarm_lock_attempted = Event()

    class PausingCommitConnection:
        def __init__(self, connection):
            self.connection = connection

        def cursor(self):
            return self.connection.cursor()

        def commit(self):
            revoke_ready.set()
            if not allow_revoke_commit.wait(timeout=5):
                raise TimeoutError("revoke commit was not released")
            return self.connection.commit()

        def rollback(self):
            return self.connection.rollback()

    class SignalingCursor:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, sql, params=None):
            if "pg_advisory_xact_lock" in sql:
                prewarm_lock_attempted.set()
            return self.cursor.execute(sql, params)

        def fetchone(self):
            return self.cursor.fetchone()

        def fetchall(self):
            return self.cursor.fetchall()

    class SignalingConnection:
        def __init__(self, connection):
            self.connection = connection

        def cursor(self):
            return SignalingCursor(self.connection.cursor())

        def commit(self):
            return self.connection.commit()

        def rollback(self):
            return self.connection.rollback()

    with _isolated_model_registry_schema() as make_store:
        setup = make_store()
        saved = setup.save(
            ModelBundleStatus(
                model_id=model_id,
                tenant_id=tenant_id,
                path=f"/models/{model_id}",
                valid=True,
                approved=False,
                errors=[],
            )
        )
        approved = setup.transition(
            tenant_id=tenant_id,
            model_id=model_id,
            action="approve",
            actor="itest:operator",
            expected_version=saved.lifecycle_version,
            reference="itest://approval",
            reason="prepare concurrent revoke regression",
        )
        active = setup.transition(
            tenant_id=tenant_id,
            model_id=model_id,
            action="activate",
            actor="itest:operator",
            expected_version=approved.lifecycle_version,
            reference="itest://activation",
            reason="prepare concurrent revoke regression",
        )
        assert setup.upsert_current_state(
            tenant_id=tenant_id,
            model_id=model_id,
            state="warm",
            worker_id="worker-before-revoke",
            loaded_at=None,
        )

        revoke_base = make_store()
        prewarm_base = make_store()
        revoker = PostgresModelRegistryStore(
            PausingCommitConnection(revoke_base.connection)
        )
        prewarmer = PostgresModelRegistryStore(
            SignalingConnection(prewarm_base.connection)
        )

        with ThreadPoolExecutor(max_workers=2) as executor:
            revoke_future = executor.submit(
                revoker.transition,
                tenant_id=tenant_id,
                model_id=model_id,
                action="revoke",
                actor="itest:operator",
                expected_version=active.lifecycle_version,
                reference="itest://revoke-race",
                reason="verify stale prewarm cannot win",
            )
            assert revoke_ready.wait(timeout=5)
            prewarm_future = executor.submit(
                prewarmer.upsert_current_state,
                tenant_id=tenant_id,
                model_id=model_id,
                state="prewarming",
                worker_id="worker-stale",
                loaded_at=None,
            )
            try:
                assert prewarm_lock_attempted.wait(timeout=5)
            finally:
                allow_revoke_commit.set()

            assert revoke_future.result(timeout=5).lifecycle_state == "revoked"
            assert prewarm_future.result(timeout=5) is False

        verifier = make_store()
        status = verifier.get(model_id, tenant_id=tenant_id)
        assert status.lifecycle_state == "revoked"
        cursor = verifier.connection.cursor()
        cursor.execute(
            "SELECT state, worker_id FROM current_model_state "
            "WHERE tenant_id = %(tenant_id)s AND model_id = %(model_id)s",
            {"tenant_id": tenant_id, "model_id": model_id},
        )
        projection = cursor.fetchone()
        verifier.connection.commit()
        assert projection == {"state": "revoked", "worker_id": None}


@requires_real_postgres
def test_postgres_real_result_and_evidence_stores():
    """Direct result + evidence store paths (used by worker ack and custody)."""
    unique = uuid.uuid4().hex[:8]
    with _disposable_postgres_connection() as connection:
        # Parent job row required by FK on translation_results
        jrepo = PostgresJobRepository(connection)
        jrepo.create(
            document_id=f"doc-res-{unique}",
            target_language="de",
            provider_id="passthrough",
            metadata={"job_id": f"trjob_res_{unique}", "tenant_id": "itest"},
        )

        rs = PostgresResultStore(connection)
        rec = ResultRecord(
            job_id=f"trjob_res_{unique}",
            document_id=f"doc-res-{unique}",
            status="succeeded",
            result_ref=f"translation_results:trjob_res_{unique}",
            translation_bundle={"document_id": f"doc-res-{unique}"},
            metadata={"via": "itest"},
        )
        saved = rs.save(rec)
        assert saved.job_id == rec.job_id

        got = rs.get(rec.job_id)
        assert got.status == "succeeded"

        ev = PostgresEvidenceStore(connection)
        bundle = {"job_id": rec.job_id, "checks": [{"id": "schema", "passed": True}]}
        ev.save(rec.job_id, bundle)
        got_bundle = ev.get(rec.job_id)
        assert got_bundle["checks"][0]["passed"] is True


@requires_real_postgres
def test_postgres_review_repository_certified_binding_defense_in_depth():
    """Certified append locks tenant-owned result and recomputes digest in Python."""

    unique = uuid.uuid4().hex[:8]
    tenant_id = f"tenant-review-{unique}"
    other_tenant = f"tenant-other-{unique}"
    with _disposable_postgres_connection() as connection:
        jobs = PostgresJobRepository(connection)
        reviews = PostgresReviewRepository(connection)

        succeeded = jobs.create(
            document_id=f"doc-ok-{unique}",
            target_language="fr",
            provider_id="deterministic_ci",
            metadata={
                "job_id": f"trjob_ok_{unique}",
                "tenant_id": tenant_id,
                "submitted_by": "alice",
            },
        )
        jobs.mark_running(succeeded.job_id)
        bundle = {
            "schema": "translation-bundle-v1",
            "document_id": succeeded.document_id,
            "target_language": "fr",
            "spans": [{"text": "bonjour"}],
        }
        terminal = jobs.mark_succeeded(succeeded.job_id, translation_bundle=bundle)
        durable_ref = f"translation_results:{succeeded.job_id}"
        durable_digest = canonical_json_sha256(bundle)
        assert terminal.result_ref == durable_ref

        certified = reviews.add(
            job_id=succeeded.job_id,
            tenant_id=tenant_id,
            decision="certified",
            reviewer="bob",
            result_ref=durable_ref,
            result_content_sha256=durable_digest,
        )
        assert certified.decision == "certified"
        assert certified.result_ref == durable_ref
        assert certified.result_content_sha256 == durable_digest

        # Canonical result is unchanged by certified append.
        reloaded = jobs.get(succeeded.job_id)
        assert reloaded.translation_bundle == bundle
        assert canonical_json_sha256(reloaded.translation_bundle) == durable_digest

        with pytest.raises(ValueError, match="result_content_sha256"):
            reviews.add(
                job_id=succeeded.job_id,
                tenant_id=tenant_id,
                decision="certified",
                reviewer="mallory",
                result_ref=durable_ref,
                result_content_sha256="0" * 64,
            )

        with pytest.raises(ValueError, match="result_ref"):
            reviews.add(
                job_id=succeeded.job_id,
                tenant_id=tenant_id,
                decision="certified",
                reviewer="mallory",
                result_ref=f"forged:{succeeded.job_id}",
                result_content_sha256=durable_digest,
            )

        queued = jobs.create(
            document_id=f"doc-queued-{unique}",
            target_language="fr",
            provider_id="deterministic_ci",
            metadata={
                "job_id": f"trjob_queued_{unique}",
                "tenant_id": tenant_id,
                "submitted_by": "alice",
            },
        )
        with pytest.raises(ValueError, match="durable canonical result"):
            reviews.add(
                job_id=queued.job_id,
                tenant_id=tenant_id,
                decision="certified",
                reviewer="bob",
                result_ref=f"translation_results:{queued.job_id}",
                result_content_sha256=durable_digest,
            )

        failed = jobs.create(
            document_id=f"doc-failed-{unique}",
            target_language="fr",
            provider_id="deterministic_ci",
            metadata={
                "job_id": f"trjob_failed_{unique}",
                "tenant_id": tenant_id,
                "submitted_by": "alice",
            },
        )
        jobs.mark_running(failed.job_id)
        jobs.mark_failed(
            failed.job_id,
            error={"code": "failed", "message": "boom"},
        )
        with pytest.raises(ValueError, match="durable canonical result"):
            reviews.add(
                job_id=failed.job_id,
                tenant_id=tenant_id,
                decision="certified",
                reviewer="bob",
                result_ref=f"translation_results:{failed.job_id}",
                result_content_sha256=durable_digest,
            )

        with pytest.raises(KeyError):
            reviews.add(
                job_id="trjob_missing",
                tenant_id=tenant_id,
                decision="certified",
                reviewer="bob",
                result_ref="translation_results:trjob_missing",
                result_content_sha256=durable_digest,
            )

        with pytest.raises(KeyError):
            reviews.add(
                job_id=succeeded.job_id,
                tenant_id=other_tenant,
                decision="certified",
                reviewer="bob",
                result_ref=durable_ref,
                result_content_sha256=durable_digest,
            )

        # Non-certified decisions still require tenant ownership, not a result.
        noted = reviews.add(
            job_id=queued.job_id,
            tenant_id=tenant_id,
            decision="needs_review",
            reviewer="bob",
        )
        assert noted.decision == "needs_review"
        assert noted.result_ref is None


class _ScopeTrackingCursor(FakeCursor):
    def __init__(self, connection: "_ScopeTrackingConnection") -> None:
        super().__init__(connection)
        self.closed = False
        self.close_attempts = 0

    def close(self) -> None:
        self.close_attempts += 1
        self.closed = True
        if self.connection.cursor_close_error is not None:
            raise self.connection.cursor_close_error


class _ScopeTrackingConnection(FakeConnection):
    def __init__(
        self,
        rows=None,
        *,
        fail_on_sql: str | None = None,
        fail_exception: Exception | None = None,
        cursor_close_error: Exception | None = None,
    ) -> None:
        super().__init__(
            rows=rows,
            fail_on_sql=fail_on_sql,
            fail_exception=fail_exception,
        )
        self.cursors: list[_ScopeTrackingCursor] = []
        self.cursor_close_error = cursor_close_error

    def cursor(self) -> _ScopeTrackingCursor:
        cursor = _ScopeTrackingCursor(self)
        self.cursors.append(cursor)
        return cursor


class _ScopeTrackingSource:
    def __init__(
        self,
        rows=None,
        *,
        fail_on_sql: str | None = None,
        fail_exception: Exception | None = None,
        cursor_close_error: Exception | None = None,
    ) -> None:
        self.rows = list(rows or [])
        self.fail_on_sql = fail_on_sql
        self.fail_exception = fail_exception
        self.cursor_close_error = cursor_close_error
        self.leases: list[_ScopeTrackingConnection] = []
        self.active = 0
        self.releases = 0

    @contextmanager
    def connection(self):
        connection = _ScopeTrackingConnection(
            self.rows,
            fail_on_sql=self.fail_on_sql,
            fail_exception=self.fail_exception,
            cursor_close_error=self.cursor_close_error,
        )
        self.leases.append(connection)
        self.active += 1
        try:
            yield connection
        finally:
            self.active -= 1
            self.releases += 1


_ADAPTER_SCOPE_FAMILIES = (
    "tenant_policy",
    "glossary",
    "instruction_set",
    "review",
    "job",
    "submit_queue",
    "transactional_submit",
    "result",
    "evidence",
    "audit",
    "token",
    "model_registry",
    "outbox",
    "reassembly",
    "work_queue",
)


def _adapter_scope_rows(family: str) -> list[dict]:
    if family in {"submit_queue", "transactional_submit"}:
        return [_job_row()]
    if family == "evidence":
        return [
            {
                "job_id": "trjob_pg",
                "evidence_bundle": {"schema_version": "evidence-bundle-v1"},
                "created_at": "2026-07-11T00:00:00Z",
            }
        ]
    return []


def _exercise_adapter_scope(family: str, source: _ScopeTrackingSource) -> None:
    if family == "tenant_policy":
        postgres_backend.PostgresTenantPolicyRepository(source).history("tenant-a")
    elif family == "glossary":
        postgres_backend.PostgresGlossaryRepository(source).list(tenant_id="tenant-a")
    elif family == "instruction_set":
        postgres_backend.PostgresInstructionSetRepository(source).history(
            "instructions-default",
            tenant_id="tenant-a",
        )
    elif family == "review":
        PostgresReviewRepository(source).list(tenant_id="tenant-a")
    elif family == "job":
        PostgresJobRepository(source).list(tenant_id="tenant-a")
    elif family == "submit_queue":
        PostgresSubmitWorkQueue(source).submit(
            queue_item(), repository=None, executor=None, error_mapper=None
        )
    elif family == "transactional_submit":
        PostgresTransactionalOutboxSubmitQueue(source).submit(
            queue_item(), repository=None, executor=None, error_mapper=None
        )
    elif family == "result":
        PostgresResultStore(source).list()
    elif family == "evidence":
        PostgresEvidenceStore(source).get("trjob_pg")
    elif family == "audit":
        PostgresAuditStore(source).list_events(tenant_id="tenant-a")
    elif family == "token":
        PostgresTokenStore(source).list(tenant_id="tenant-a")
    elif family == "model_registry":
        PostgresModelRegistryStore(source).list(tenant_id="tenant-a")
    elif family == "outbox":
        PostgresOutbox(source).claim(owner_id="publisher-a")
    elif family == "reassembly":
        PostgresReassemblyStore(source).list_segment_results(job_id="trjob_pg")
    elif family == "work_queue":
        PostgresWorkQueue(
            source,
            settings=PostgresQueueSettings(worker_id="worker-a"),
        ).poll()
    else:  # pragma: no cover - the parameter list is the exhaustive contract
        raise AssertionError(f"unknown adapter family: {family}")


@pytest.mark.parametrize("family", _ADAPTER_SCOPE_FAMILIES)
def test_postgres_adapter_family_uses_one_released_lease_and_closes_cursor(
    family: str,
) -> None:
    source = _ScopeTrackingSource(_adapter_scope_rows(family))

    _exercise_adapter_scope(family, source)

    assert len(source.leases) == 1
    assert source.active == 0
    assert source.releases == 1
    connection = source.leases[0]
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert connection.cursors
    assert all(cursor.closed for cursor in connection.cursors)


def test_postgres_adapter_failure_rolls_back_releases_and_closes_cursor() -> None:
    source = _ScopeTrackingSource(fail_on_sql="FROM translation_results")

    with pytest.raises(RuntimeError, match="injected migration failure"):
        PostgresResultStore(source).list()

    assert source.active == 0
    assert source.releases == 1
    connection = source.leases[0]
    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert len(connection.cursors) == 1
    assert connection.cursors[0].closed is True


def test_cursor_close_failure_preserves_active_operation_error_and_rollback() -> None:
    operation_error = ValueError("domain operation failed")
    close_error = RuntimeError("cursor close failed")
    source = _ScopeTrackingSource(
        fail_on_sql="FROM translation_results",
        fail_exception=operation_error,
        cursor_close_error=close_error,
    )

    with pytest.raises(ValueError, match="domain operation failed") as raised:
        PostgresResultStore(source).list()

    assert raised.value is operation_error
    assert source.active == 0
    assert source.releases == 1
    connection = source.leases[0]
    assert connection.commits == 0
    assert connection.rollbacks == 1
    assert connection.cursors[0].close_attempts == 1
    notes = getattr(raised.value, "__notes__", [])
    assert any(
        "cursor.close" in note and "cursor close failed" in note for note in notes
    )


def test_cursor_close_failure_without_primary_error_surfaces_same_failure() -> None:
    close_error = OSError("cursor close failed after success")
    source = _ScopeTrackingSource(cursor_close_error=close_error)

    with pytest.raises(OSError, match="cursor close failed after success") as raised:
        PostgresResultStore(source).list()

    assert raised.value is close_error
    assert source.active == 0
    assert source.releases == 1
    connection = source.leases[0]
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert connection.cursors[0].close_attempts == 1
    notes = getattr(raised.value, "__notes__", [])
    assert any("operation completed" in note for note in notes)


def test_postgres_adapter_fixed_connection_remains_compatible_without_cursor_cm() -> (
    None
):
    connection = FakeConnection()

    assert PostgresResultStore(connection).list() == []

    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_postgres_job_hydration_uses_one_lease_and_one_cursor() -> None:
    bundle = json.loads(
        (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    terminal_job = {
        **_job_row(),
        "status": "succeeded",
        "result_ref": "translation_results:trjob_pg",
    }
    source = _ScopeTrackingSource([terminal_job, _durable_result_row(bundle)])

    job = PostgresJobRepository(source).get("trjob_pg")

    assert job.translation_bundle == bundle
    assert len(source.leases) == 1
    assert source.releases == 1
    connection = source.leases[0]
    assert connection.commits == 1
    assert len(connection.cursors) == 1
    assert connection.cursors[0].closed is True


def test_instruction_set_list_bootstrap_and_query_share_one_lease(monkeypatch) -> None:
    baseline = postgres_backend.default_instruction_set(tenant_id="tenant-a")
    row = {
        "content": baseline.content_payload(),
        "record_version": baseline.record_version,
        "content_sha256": baseline.content_sha256,
        "created_by": baseline.created_by,
        "created_at": baseline.created_at,
        "reference": baseline.reference,
    }
    source = _ScopeTrackingSource([row, row])
    monkeypatch.setattr(
        postgres_backend,
        "allow_local_governance_bootstrap",
        lambda: True,
    )

    records = postgres_backend.PostgresInstructionSetRepository(source).list(
        tenant_id="tenant-a"
    )

    assert len(records) == 1
    assert len(source.leases) == 1
    assert source.releases == 1
    connection = source.leases[0]
    assert connection.commits == 1
    assert len(connection.cursors) == 1
    assert connection.cursors[0].closed is True


def test_postgres_migration_runner_closes_cursor_without_cursor_context_manager() -> (
    None
):
    connection = _ScopeTrackingConnection()

    PostgresMigrationRunner(connection).apply()

    assert connection.commits == 1
    assert len(connection.cursors) == 1
    assert connection.cursors[0].closed is True
    GOVERNANCE_SCHEMA_VERSION,
