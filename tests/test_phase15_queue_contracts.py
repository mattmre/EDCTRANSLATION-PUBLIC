from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from edc_translation.governance import (
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.jobs import (
    QUEUE_BACKEND_CONTRACT_VERSION,
    FileTranslationJobRepository,
    InMemoryTranslationJobRepository,
    JobRepository,
    LocalSynchronousWorkQueue,
    TranslationJob,
    TranslationWorkItem,
    queue_backend_contracts,
)
from edc_translation.kafka_backend import (
    InMemoryKafkaTransport,
    KafkaWorkQueue,
    make_kafka_work_queue,
)
from edc_translation.postgres_backend import PostgresSubmitWorkQueue
from edc_translation.worker import (
    LocalWorkQueue,
    TranslationWorker,
    TranslationWorkerResult,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


def _document_bundle() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _translation_bundle() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _parity_work_item() -> TranslationWorkItem:
    """One canonical work item reused by every backend lane in the parity suite."""

    governance = resolve_governance_snapshot(
        tenant_id="tenant-parity",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    )
    return TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_parity",
        work_id="trwork_parity",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-parity",
        source_language="en",
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
        metadata={
            "job_id": "trjob_parity",
            "tenant_id": "tenant-parity",
            "governance_snapshot_required": True,
        },
    )


# Identity tuple every backend must preserve unchanged from submit to result:
# (job_id, work_id, document_id, tenant_id).
_EXPECTED_IDENTITY = (
    "trjob_parity",
    "trwork_parity",
    "doc-fixture-001",
    "tenant-parity",
)


class _RecordingFakeCursor:
    """Minimal DbCursor that records executed SQL and replays seeded rows.

    This mirrors the FakeConnection pattern already used in
    tests/test_postgres_backend.py so the durable submit adapter can be driven
    without a live Postgres. It is deliberately NOT a SQL engine: it proves the
    submit *contract* (what payload is enqueued) only, not durable poll/ack/nack
    semantics, which remain external (see the remaining_blocker assertions).
    """

    def __init__(self, connection: "_RecordingFakeConnection") -> None:
        self.connection = connection

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> None:
        self.connection.executed.append((sql, dict(params or {})))

    def fetchone(self) -> Any:
        if not self.connection.rows:
            return None
        return self.connection.rows.pop(0)

    def fetchall(self) -> list[Any]:
        rows = list(self.connection.rows)
        self.connection.rows.clear()
        return rows


class _RecordingFakeConnection:
    def __init__(self, rows: list[Any] | None = None) -> None:
        self.rows: list[Any] = list(rows or [])
        self.executed: list[tuple[str, dict[str, Any]]] = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self) -> _RecordingFakeCursor:
        return _RecordingFakeCursor(self)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def _run_local_synchronous_lane(
    repository: JobRepository,
) -> tuple[TranslationJob, dict[str, Any]]:
    """Drive the real LocalSynchronousWorkQueue submit->result lifecycle."""

    bundle = _translation_bundle()
    queue = LocalSynchronousWorkQueue()
    job = queue.submit(
        _parity_work_item(),
        repository=repository,
        executor=lambda _work_item: dict(bundle),
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )
    persisted = repository.get(job.job_id)
    assert persisted.translation_bundle is not None
    return persisted, persisted.translation_bundle


def test_queue_backend_contracts_name_required_backends_and_protocols():
    contract = queue_backend_contracts()

    assert contract["contract_version"] == QUEUE_BACKEND_CONTRACT_VERSION
    assert set(contract["backends"]) == {
        "local_synchronous",
        "postgres_durable",
        "kafka_fanout",
    }
    assert contract["submit_protocol"] == {
        "owner": "edc_translation.jobs.WorkQueue",
        "methods": ["submit"],
        "result": "TranslationJob",
    }
    assert contract["worker_protocol"]["methods"] == ["poll", "ack", "nack"]

    for backend in contract["backends"].values():
        for key in (
            "submit",
            "poll_claim",
            "ack",
            "nack_retry_dlq",
            "idempotency",
            "tenant_propagation",
            "result_durability",
            "remaining_blocker",
        ):
            assert backend[key]


def test_queue_backend_contracts_are_dependency_free_at_jobs_import_time():
    script = (
        "import sys; "
        "import edc_translation.jobs as jobs; "
        "jobs.queue_backend_contracts(); "
        "print('edc_translation.postgres_backend' in sys.modules); "
        "print('edc_translation.kafka_backend' in sys.modules)"
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout.splitlines() == ["False", "False"]


def test_translation_work_item_roundtrip_preserves_phase15_identity_fields():
    item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_phase15",
        work_id="trwork_phase15_document",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-phase15",
        source_language="en",
        allow_nc_licensed=True,
        certified=True,
        glossary_ids=["glossary-phase15"],
        instruction_set_id="instruction-phase15",
        metadata={
            "job_id": "trjob_phase15",
            "tenant_id": "tenant-phase15",
            "priority": 7,
        },
    )

    message = item.to_message()
    restored = TranslationWorkItem.from_message(message)

    assert restored == item
    assert message["job_id"] == "trjob_phase15"
    assert message["work_id"] == "trwork_phase15_document"
    assert message["document_id"] == item.document_id
    assert message["tenant_id"] == "tenant-phase15"
    assert message["source_language"] == "en"
    assert message["target_language"] == "fr"
    assert message["provider_id"] == "deterministic_ci"
    assert message["metadata"]["job_id"] == "trjob_phase15"
    assert message["metadata"]["tenant_id"] == "tenant-phase15"


def test_queue_contract_message_shape_matches_translation_work_item_message():
    item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_shape",
        work_id="trwork_shape",
        target_language="es",
        provider_id="passthrough",
        tenant_id="tenant-shape",
    )
    message = item.to_message()

    message_shape = queue_backend_contracts()["message_shape"]

    assert (
        message_shape["roundtrip"] == "TranslationWorkItem.from_message(to_message())"
    )
    assert set(message_shape["required_fields"]) == set(message)
    assert [message[field] for field in message_shape["identity_fields"]] == [
        "trjob_shape",
        "trwork_shape",
        item.document_id,
        "tenant-shape",
    ]


# ---------------------------------------------------------------------------
# Shared submit->result lifecycle parity (LOCAL portion of the PHASE-15 blocker)
#
# queue_backend_contracts() declares the expected submit/poll/ack lifecycle per
# backend as descriptive strings. These tests close the *local* portion of that
# blocker by driving the SAME canonical work item through every dependency-free
# adapter and asserting parity on the contract's identity fields. The live
# managed-Postgres / live-broker lifecycle remains external and is left
# explicitly asserted as the documented remaining_blocker.
# ---------------------------------------------------------------------------


def test_local_synchronous_inmemory_and_file_repositories_reach_parity(
    tmp_path: Path,
) -> None:
    """local_synchronous succeeds identically across both local repositories."""

    in_memory_job, in_memory_bundle = _run_local_synchronous_lane(
        InMemoryTranslationJobRepository()
    )
    file_job, file_bundle = _run_local_synchronous_lane(
        FileTranslationJobRepository(tmp_path / "jobs")
    )

    for job in (in_memory_job, file_job):
        assert job.status == "succeeded"
        assert job.document_id == "doc-fixture-001"
        assert job.target_language == "fr"
        assert job.provider_id == "deterministic_ci"
        assert job.completed_at is not None
        assert job.error is None

    # Both repositories must persist the exact same terminal translation bundle.
    assert in_memory_bundle == file_bundle == _translation_bundle()
    # Repository-generated job ids differ, but every other terminal field is at parity.
    assert in_memory_job.metadata["tenant_id"] == "tenant-parity"
    assert file_job.metadata["tenant_id"] == "tenant-parity"


def test_local_worker_poll_ack_lane_preserves_identity_and_acks_on_success() -> None:
    """The worker poll/ack lane carries the contract identity fields through ack."""

    queue = LocalWorkQueue([_parity_work_item()])
    worker = TranslationWorker()

    result = worker.run_once(queue)

    assert result is not None
    assert result.status == "succeeded"
    assert (
        result.job_id,
        result.work_id,
        result.document_id,
        result.tenant_id,
    ) == _EXPECTED_IDENTITY
    # Success routes to ack, never nack (poll_claim/ack contract for the local lane).
    assert [r.job_id for r in queue.acked] == ["trjob_parity"]
    assert queue.nacked == []
    # Idle poll after the single item drains returns None (FIFO exhaustion).
    assert worker.run_once(queue) is None


def test_local_worker_nack_lane_routes_failures_without_ack() -> None:
    """A failed result routes to nack (nack_retry_dlq contract) and never ack."""

    item = _parity_work_item()
    queue = LocalWorkQueue([item])
    claim = queue.poll()
    assert claim is not None
    failed = TranslationWorkerResult.failed(item, {"code": "boom", "message": "x"})

    queue.nack(claim, failed)

    assert queue.acked == []
    assert [r.status for r in queue.nacked] == ["failed"]
    assert (
        queue.nacked[0].job_id,
        queue.nacked[0].work_id,
        queue.nacked[0].document_id,
        queue.nacked[0].tenant_id,
    ) == _EXPECTED_IDENTITY


def test_kafka_fanout_explicit_inmemory_lane_reaches_parity() -> None:
    """The explicit test transport preserves queue identity and ack semantics."""

    transport = InMemoryKafkaTransport(consume_topics=["translation-jobs"])
    queue: KafkaWorkQueue = make_kafka_work_queue(
        consume_topics=["translation-jobs"],
        transport=transport,
    )
    submitted_job = queue.submit(_parity_work_item())

    assert submitted_job.status in ("queued", "created")
    assert submitted_job.job_id == "trjob_parity"
    assert submitted_job.document_id == "doc-fixture-001"

    claim = queue.poll()
    polled = None if claim is None else claim.item
    assert polled is not None
    assert (
        polled.resolved_job_id,
        polled.resolved_work_id,
        polled.document_id,
        polled.tenant_id,
    ) == _EXPECTED_IDENTITY
    # Explicit in-memory transport drains after one poll.
    assert queue.poll() is None

    succeeded = TranslationWorkerResult.succeeded(polled, _translation_bundle())
    queue.ack(claim, succeeded)
    assert transport.published[-1].envelope.event_type == "translation.result.succeeded"
    assert transport.committed[-1].envelope.key == "trwork_parity"


def test_postgres_durable_submit_enqueues_identical_work_item_message() -> None:
    """postgres_durable submit enqueues the SAME to_message() payload as every lane.

    Driven through a recording fake connection (same pattern as
    tests/test_postgres_backend.py): this proves the durable submit *contract* —
    the enqueued queue payload is byte-for-byte TranslationWorkItem.to_message()
    and the job row carries the contract identity — without claiming live durable
    poll/ack/nack, which stays external.
    """

    item = _parity_work_item()
    job_row = {
        "job_id": "trjob_parity",
        "status": "queued",
        "document_id": item.document_id,
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "completed_at": None,
        "metadata": json.dumps(
            {"job_id": "trjob_parity", "tenant_id": "tenant-parity"}
        ),
        "error": None,
        "result_ref": None,
    }
    connection = _RecordingFakeConnection(rows=[job_row])

    job = PostgresSubmitWorkQueue(connection).submit(
        item,
        repository=None,
        executor=None,
        error_mapper=None,
    )

    assert job.job_id == "trjob_parity"
    assert job.document_id == "doc-fixture-001"
    assert job.status == "queued"
    assert connection.commits == 1
    assert connection.rollbacks == 0

    enqueue_params = [
        params for sql, params in connection.executed if "translation_work_queue" in sql
    ]
    assert len(enqueue_params) == 1
    enqueued_payload = json.loads(enqueue_params[0]["payload"])
    # Cross-backend parity: the durable queue payload is exactly the same message
    # the local and Kafka lanes carry, so a worker reconstructs an identical item.
    assert enqueued_payload == item.to_message()
    assert [
        enqueued_payload[field]
        for field in queue_backend_contracts()["message_shape"]["identity_fields"]
    ] == list(_EXPECTED_IDENTITY)


def test_all_backends_agree_on_contract_identity_fields() -> None:
    """Every declared backend shares the same identity-field contract for parity.

    This is the single assertion that ties the descriptive contract to the
    executable lanes above: the message_shape identity_fields the lanes assert
    parity on are exactly the four the contract declares, and every backend
    documents the four lifecycle stages the parity lanes exercise.
    """

    contract = queue_backend_contracts()
    assert tuple(contract["message_shape"]["identity_fields"]) == (
        "job_id",
        "work_id",
        "document_id",
        "tenant_id",
    )
    # The parity item must round-trip to a message exposing those identity fields.
    message = _parity_work_item().to_message()
    assert [
        message[field] for field in contract["message_shape"]["identity_fields"]
    ] == list(_EXPECTED_IDENTITY)

    # Each backend still documents its submit/poll_claim/ack/nack lifecycle and an
    # explicit remaining_blocker; the local lanes above cover the dependency-free
    # portion, the blocker text records what stays external.
    for backend in contract["backends"].values():
        for stage in ("submit", "poll_claim", "ack", "nack_retry_dlq"):
            assert backend[stage]
        assert backend["remaining_blocker"]
