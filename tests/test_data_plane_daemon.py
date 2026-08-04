from __future__ import annotations

from collections import deque
import json
from pathlib import Path
import shutil
import subprocess
import threading
from types import SimpleNamespace
from typing import Any

import pytest

from edc_translation.data_plane_daemon import (
    OutboxPublisherDaemon,
    ResultConsumerDaemon,
    RuntimeStatus,
    SegmentConsumerDaemon,
    build_parser,
)
from edc_translation.governance import (
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.kafka_backend import (
    KafkaEnvelope,
    KafkaRecord,
    TranslationResultMessage,
)
from edc_translation.jobs import TranslationWorkItem
from edc_translation.outbox_contracts import (
    OutboxPublisher,
    PersistentResultReassembler,
    build_document_segment_fanout,
    message_idempotency_key,
)


ROOT = Path(__file__).resolve().parents[1]


def _translation_bundle() -> dict[str, Any]:
    payload = json.loads(
        (
            ROOT / "tests/fixtures/edc_contracts/translation-bundle-v1.valid.json"
        ).read_text(encoding="utf-8")
    )
    payload["document_id"] = "doc-1"
    return payload


def _governed_item(
    document: dict[str, Any],
    *,
    job_id: str,
    tenant_id: str = "tenant-a",
) -> TranslationWorkItem:
    governance = resolve_governance_snapshot(
        tenant_id=tenant_id,
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    )
    return TranslationWorkItem(
        document_bundle=document,
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id=tenant_id,
        job_id=job_id,
        work_id=f"{job_id}:document",
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
        metadata={"segment_fanout": True},
    )


def test_segment_consumer_translates_and_commits_after_result_publish() -> None:
    document = json.loads(
        (ROOT / "tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text(
            encoding="utf-8"
        )
    )
    item = _governed_item(document, job_id="job-1")
    event = build_document_segment_fanout(item)[0]
    event["payload"]["payload"]["metadata"]["expected_segment_ids"] = [
        event["payload"]["payload"]["segment_id"]
    ]
    event["payload"]["idempotency_key"] = message_idempotency_key(event["payload"])
    record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=1,
        envelope=KafkaEnvelope.from_message(event["payload"]),
    )
    transport = FakeTransport([record])

    result = SegmentConsumerDaemon(transport).run_once()

    assert result is not None
    assert result["event_type"] == "translation.result.succeeded"
    assert result["payload"]["metadata"]["expected_segment_ids"]
    assert transport.published[0].event_type == "translation.result.succeeded"
    assert transport.committed == [record]


def test_real_two_span_fanout_translates_and_reassembles_canonical_parent() -> None:
    document = json.loads(
        (ROOT / "tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text(
            encoding="utf-8"
        )
    )
    item = _governed_item(document, job_id="job-two-span")
    events = build_document_segment_fanout(item, spans_per_segment=1)
    expected = [event["payload"]["payload"]["segment_id"] for event in events]
    records: list[KafkaRecord] = []
    for offset, event in enumerate(events):
        event["payload"]["payload"]["metadata"]["expected_segment_ids"] = expected
        event["payload"]["idempotency_key"] = message_idempotency_key(event["payload"])
        records.append(
            KafkaRecord(
                topic="translation-segments",
                partition=0,
                offset=offset,
                envelope=KafkaEnvelope.from_message(event["payload"]),
            )
        )
    transport = FakeTransport(records)
    worker = SegmentConsumerDaemon(
        transport,
        runtime_probe=lambda: {"model_cache": {"ok": True}},
    )
    for _ in records:
        worker.run_once()

    class Store:
        def __init__(self) -> None:
            self.results: dict[str, dict[str, Any]] = {}
            self.assembled: dict[str, Any] | None = None

        def put_segment_result(self, *, job_id, segment_id, idempotency_key, message):  # type: ignore[no-untyped-def]
            del job_id, idempotency_key
            self.results[segment_id] = message

        def list_segment_results(self, *, job_id):  # type: ignore[no-untyped-def]
            del job_id
            return list(self.results.values())

        def put_reassembly(self, *, job_id, idempotency_key, payload):  # type: ignore[no-untyped-def]
            del job_id, idempotency_key
            self.assembled = payload

    store = Store()
    reassembler = PersistentResultReassembler(store)
    readiness: dict[str, Any] = {}
    for envelope in transport.published:
        readiness = reassembler.record(
            job_id="job-two-span",
            tenant_id="tenant-a",
            expected_segment_ids=expected,
            result_message=envelope.to_message(),
        )

    assert readiness["ready"] is True
    assert store.assembled is not None
    assembled = readiness["translation_bundle"]
    assert [span["span_id"] for span in assembled["translated_spans"]] == [
        span["span_id"] for span in document["spans"]
    ]
    assert (
        len(
            {
                message["payload"]["translation_bundle"]["source_bundle_sha256"]
                for message in store.results.values()
            }
        )
        == 1
    )


def test_segment_worker_readiness_fails_closed_on_model_runtime_probe() -> None:
    status = RuntimeStatus("segment-worker")
    daemon = SegmentConsumerDaemon(
        FakeTransport([]),
        status=status,
        runtime_probe=lambda: {
            "model_cache": {"ok": False, "detail": "model_cache_unavailable"},
            "gpu_runtime": {"ok": True},
        },
    )

    assert daemon.run_once() is None
    assert status.ready is False
    assert status.last_error == "ModelRuntimeUnavailable"


def test_segment_consumer_retries_then_publishes_terminal_result_and_dlq(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = json.loads(
        (ROOT / "tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text(
            encoding="utf-8"
        )
    )
    item = _governed_item(document, job_id="job-retry-dlq")
    event = build_document_segment_fanout(item)[0]
    expected = [event["payload"]["payload"]["segment_id"]]
    event["payload"]["payload"]["metadata"]["expected_segment_ids"] = expected
    event["payload"]["idempotency_key"] = message_idempotency_key(event["payload"])
    record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=7,
        envelope=KafkaEnvelope.from_message(event["payload"]),
    )
    transport = FakeTransport([record])

    def boom(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("synthetic_segment_failure")

    monkeypatch.setattr(
        "edc_translation.data_plane_daemon.translate_document_bundle",
        boom,
    )
    daemon = SegmentConsumerDaemon(
        transport,
        max_attempts=3,
        runtime_probe=lambda: {"model_cache": {"ok": True}},
    )

    # First failure: republish segment.requested with attempt=1
    first = daemon.run_once()
    assert first is not None
    assert first["event_type"] == "translation.segment.requested"
    assert first["payload"]["attempt"] == 1
    assert first["headers"]["retry_attempt"] == "1"
    assert transport.committed == [record]
    retry_envelope = transport.published[-1]
    retry_record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=8,
        envelope=retry_envelope,
    )
    transport.records.append(retry_record)

    # Second failure: attempt=2
    second = daemon.run_once()
    assert second is not None
    assert second["event_type"] == "translation.segment.requested"
    assert second["payload"]["attempt"] == 2
    retry_envelope = transport.published[-1]
    retry_record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=9,
        envelope=retry_envelope,
    )
    transport.records.append(retry_record)

    # Third failure: terminal failed result + dead letter
    third = daemon.run_once()
    assert third is not None
    assert third["event_type"] == "translation.dead_letter.recorded"
    terminal_types = [env.event_type for env in transport.published[-2:]]
    assert terminal_types == [
        "translation.result.failed",
        "translation.dead_letter.recorded",
    ]
    assert transport.published[-1].payload["attempts"] == 3
    assert transport.published[-1].payload["source_topic"] == "translation-segments"
    assert len(transport.committed) == 3


def test_segment_consumer_poison_contract_publishes_dlq_and_commits() -> None:
    document = json.loads(
        (ROOT / "tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text(
            encoding="utf-8"
        )
    )
    item = _governed_item(document, job_id="job-poison-seg")
    event = build_document_segment_fanout(item)[0]
    # Drop trusted execution contract so validation fails after envelope parse.
    event["payload"]["payload"]["metadata"].pop("segment_document_bundle", None)
    event["payload"]["payload"]["metadata"]["expected_segment_ids"] = [
        event["payload"]["payload"]["segment_id"]
    ]
    event["payload"]["idempotency_key"] = message_idempotency_key(event["payload"])
    record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=11,
        envelope=KafkaEnvelope.from_message(event["payload"]),
    )
    transport = FakeTransport([record])
    daemon = SegmentConsumerDaemon(
        transport,
        runtime_probe=lambda: {"model_cache": {"ok": True}},
    )

    result = daemon.run_once()

    assert result is not None
    assert result["event_type"] == "translation.dead_letter.poison"
    assert result["payload"]["reason"] == "invalid_segment_contract"
    assert transport.committed == [record]
    assert transport.published[0].event_type == "translation.dead_letter.poison"


def test_segment_consumer_poisons_incomplete_payload_keyerror() -> None:
    """Missing required segment keys raise KeyError → poison+commit (no stall)."""

    envelope = KafkaEnvelope(
        event_type="translation.segment.requested",
        job_id="job-seg-keyerror",
        tenant_id="tenant-a",
        key="seg-1",
        # governance_snapshot present so from_payload reaches payload["job_id"].
        payload={
            "work_id": "w1",
            "segment_id": "seg-1",
            "document_id": "doc-1",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-a",
            "text": "hello",
            "governance_snapshot": {"tenant_id": "tenant-a"},
        },
        headers={"document_id": "doc-1", "provider_id": "deterministic_ci"},
    )
    record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=21,
        envelope=envelope,
    )
    transport = FakeTransport([record])
    daemon = SegmentConsumerDaemon(
        transport,
        runtime_probe=lambda: {"model_cache": {"ok": True}},
    )

    result = daemon.run_once()

    assert result is not None
    assert result["event_type"] == "translation.dead_letter.poison"
    assert result["payload"]["reason"] == "invalid_segment_contract"
    assert "KeyError" in result["payload"]["detail"]
    assert transport.committed == [record]
    assert transport.published[0].event_type == "translation.dead_letter.poison"


def test_segment_consumer_poisons_null_attempt_typeerror() -> None:
    """attempt:null must poison+commit (strict nonneg int; c12)."""

    envelope = KafkaEnvelope(
        event_type="translation.segment.requested",
        job_id="job-seg-typeerror",
        tenant_id="tenant-a",
        key="seg-1",
        payload={
            "job_id": "job-seg-typeerror",
            "work_id": "w1",
            "segment_id": "seg-1",
            "document_id": "doc-1",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-a",
            "text": "hello",
            "attempt": None,
            "governance_snapshot": {"tenant_id": "tenant-a"},
        },
        headers={"document_id": "doc-1", "provider_id": "deterministic_ci"},
    )
    record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=22,
        envelope=envelope,
    )
    transport = FakeTransport([record])
    daemon = SegmentConsumerDaemon(
        transport,
        runtime_probe=lambda: {"model_cache": {"ok": True}},
    )

    result = daemon.run_once()

    assert result is not None
    assert result["event_type"] == "translation.dead_letter.poison"
    # Strict helper raises ValueError (not bare TypeError from int(None)).
    assert "segment.attempt" in result["payload"]["detail"]
    assert transport.committed == [record]
    assert transport.published[0].event_type == "translation.dead_letter.poison"


@pytest.mark.parametrize("bad_attempt", [-1, -1_000_000, True, 1.5, "nope", []])
def test_segment_consumer_poisons_invalid_attempt_values(bad_attempt: object) -> None:
    """Negative/bool/float/non-int attempt must poison (no retry amplification)."""

    envelope = KafkaEnvelope(
        event_type="translation.segment.requested",
        job_id="job-seg-bad-attempt",
        tenant_id="tenant-a",
        key="seg-1",
        payload={
            "job_id": "job-seg-bad-attempt",
            "work_id": "w1",
            "segment_id": "seg-1",
            "document_id": "doc-1",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-a",
            "text": "hello",
            "attempt": bad_attempt,
            "governance_snapshot": {"tenant_id": "tenant-a"},
        },
        headers={"document_id": "doc-1", "provider_id": "deterministic_ci"},
    )
    record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=23,
        envelope=envelope,
    )
    transport = FakeTransport([record])
    daemon = SegmentConsumerDaemon(
        transport,
        runtime_probe=lambda: {"model_cache": {"ok": True}},
    )

    result = daemon.run_once()

    assert result is not None
    assert result["event_type"] == "translation.dead_letter.poison"
    assert result["payload"]["reason"] == "invalid_segment_contract"
    assert transport.committed == [record]
    # No retry republish of segment.requested
    assert all(
        env.event_type == "translation.dead_letter.poison" for env in transport.published
    )


def test_segment_consumer_poison_commits_even_if_dlq_publish_fails() -> None:
    """Poison DLQ publish failure must not stall the segment partition.

    ResultConsumerDaemon and KafkaWorkQueue.poll already commit past poison when
    the best-effort DLQ publish fails; segment consumer must match that contract.
    """

    envelope = KafkaEnvelope(
        event_type="translation.segment.requested",
        job_id="job-seg-dlq-fail",
        tenant_id="tenant-a",
        key="seg-1",
        payload={
            "work_id": "w1",
            "segment_id": "seg-1",
            "document_id": "doc-1",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-a",
            "text": "hello",
            "governance_snapshot": {"tenant_id": "tenant-a"},
        },
        headers={"document_id": "doc-1", "provider_id": "deterministic_ci"},
    )
    record = KafkaRecord(
        topic="translation-segments",
        partition=0,
        offset=23,
        envelope=envelope,
    )
    transport = FakeTransport([record])
    original_publish = transport.publish

    def _fail_poison(envelope: KafkaEnvelope) -> None:
        if envelope.event_type == "translation.dead_letter.poison":
            raise RuntimeError("dlq_unavailable")
        original_publish(envelope)

    transport.publish = _fail_poison  # type: ignore[method-assign]
    daemon = SegmentConsumerDaemon(
        transport,
        runtime_probe=lambda: {"model_cache": {"ok": True}},
    )

    result = daemon.run_once()

    assert result is not None
    assert result["event_type"] == "translation.dead_letter.poison"
    assert transport.committed == [record]
    assert transport.published == []
    assert daemon.status.last_error == "SegmentContractPoison"
    assert daemon.status.processed == 1


def test_segment_worker_does_not_poll_or_terminalize_when_runtime_is_unavailable() -> (
    None
):
    document = json.loads(
        (ROOT / "tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text(
            encoding="utf-8"
        )
    )
    item = _governed_item(document, job_id="job-runtime-down")
    event = build_document_segment_fanout(item)[0]
    expected = [event["payload"]["payload"]["segment_id"]]
    event["payload"]["payload"]["metadata"]["expected_segment_ids"] = expected
    event["payload"]["idempotency_key"] = message_idempotency_key(event["payload"])
    record = KafkaRecord(
        "translation-segments",
        0,
        1,
        KafkaEnvelope.from_message(event["payload"]),
    )
    transport = FakeTransport([record])
    daemon = SegmentConsumerDaemon(
        transport,
        runtime_probe=lambda: {"model_cache": {"ok": False}},
    )

    assert daemon.run_once() is None
    assert list(transport.records) == [record]
    assert transport.published == []
    assert transport.committed == []
    assert daemon.status.last_error == "ModelRuntimeUnavailable"


def test_segment_worker_unavailable_loop_is_rate_limited_and_stops_promptly() -> None:
    transport = FakeTransport([])
    probe_calls = 0

    def unavailable_probe() -> dict[str, dict[str, Any]]:
        nonlocal probe_calls
        probe_calls += 1
        return {"model_cache": {"ok": False}}

    daemon = SegmentConsumerDaemon(
        transport,
        runtime_probe=unavailable_probe,
        runtime_probe_interval_seconds=30.0,
        runtime_unavailable_backoff_seconds=30.0,
    )

    class InterruptibleStop:
        def __init__(self) -> None:
            self.event = threading.Event()
            self.wait_started = threading.Event()
            self.wait_calls = 0

        def is_set(self) -> bool:
            return self.event.is_set()

        def wait(self, timeout: float) -> bool:
            assert timeout == 30.0
            self.wait_calls += 1
            self.wait_started.set()
            return self.event.wait(timeout)

        def stop(self) -> None:
            self.event.set()

    stop = InterruptibleStop()
    thread = threading.Thread(target=daemon.run_forever, args=(stop,), daemon=True)
    thread.start()
    assert stop.wait_started.wait(timeout=1.0)
    stop.stop()
    thread.join(timeout=1.0)

    assert not thread.is_alive()
    assert stop.wait_calls == 1
    assert probe_calls == 1
    assert list(transport.records) == []


@pytest.mark.parametrize(
    "values_file", ("values-staging.yaml", "values-production.yaml")
)
def test_segment_worker_render_separates_topology_and_carries_runtime(
    values_file: str,
) -> None:
    helm = shutil.which("helm")
    if helm is None:
        pytest.skip("helm is not installed")
    command = [
        helm,
        "template",
        "segment-test",
        str(ROOT / "helm/edc-translation"),
        "-f",
        str(ROOT / "helm/edc-translation" / values_file),
        "--set",
        "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
    ]
    if values_file == "values-production.yaml":
        command.extend(
            [
                "--set",
                "auth.offlineRenderNonProof=true",
                "--set",
                "platform.environment=offline-render-nonproof",
                "--set",
                "auth.mode=standalone_jwt",
            ]
        )
    rendered = subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    marker = "name: segment-test-edc-translation-segment-worker"
    marker_index = rendered.index(marker)
    start = rendered.rfind("kind: Deployment", 0, marker_index)
    end = rendered.find("\n---", marker_index)
    deployment = rendered[start : end if end >= 0 else None]

    assert "EDC_TRANSLATION_CT2_DEVICE" in deployment
    if values_file == "values-production.yaml":
        assert "EDC_TRANSLATION_MODEL_CACHE_REQUIRED" in deployment
        assert "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR" in deployment
        assert 'claimName: "edc-translation-model-cache"' in deployment
        assert "nvidia.com/gpu: 1" in deployment
    assert "readinessProbe:" in deployment and "path: /readyz" in deployment

    assert (
        'name: EDC_TRANSLATION_SEGMENT_TOPIC\n              value: "translation-segments"'
        in deployment
    )
    assert (
        'name: EDC_TRANSLATION_SEGMENT_CONSUMER_GROUP\n              value: "edc-translation-segment-workers"'
        in deployment
    )
    worker_marker = "name: segment-test-edc-translation-worker"
    worker_index = rendered.index(worker_marker)
    worker_start = rendered.rfind("kind: Deployment", 0, worker_index)
    worker_end = rendered.find("\n---", worker_index)
    worker_deployment = rendered[worker_start : worker_end if worker_end >= 0 else None]
    assert (
        'name: KAFKA_CONSUMER_GROUP\n              value: "edc-translation-workers"'
        in worker_deployment
    )
    assert (
        'name: KAFKA_CONSUME_TOPICS\n              value: "translation-jobs"'
        in worker_deployment
    )
    assert 'value: "translation-segments"' not in worker_deployment

    scaled_marker = "kind: ScaledObject"
    scaled_index = rendered.index(scaled_marker)
    scaled_end = rendered.find("\n---", scaled_index)
    scaled = rendered[scaled_index : scaled_end if scaled_end >= 0 else None]
    assert "name: segment-test-edc-translation-segment-worker" in scaled
    assert 'topic: "translation-segments"' in scaled
    assert 'consumerGroup: "edc-translation-segment-workers"' in scaled
    assert "type: postgresql" not in scaled


class FakeOutbox:
    def __init__(self, events: list[dict[str, Any]]) -> None:
        self.events = events
        self.published: list[int] = []
        self.failed: list[int] = []

    def claim(self, *, owner_id: str, limit: int = 100) -> list[dict[str, Any]]:
        del limit
        for event in self.events:
            event["claimed_by"] = owner_id
        return self.events

    def mark_published(
        self,
        outbox_id: int,
        *,
        owner_id: str,
        claim_token: str,
        publish_attempts: int,
    ) -> None:
        del owner_id, claim_token, publish_attempts
        self.published.append(outbox_id)

    def mark_failed(
        self,
        outbox_id: int,
        *,
        owner_id: str,
        claim_token: str,
        publish_attempts: int,
        error: dict[str, Any],
        retry: bool = True,
    ) -> None:
        del owner_id, claim_token, publish_attempts, error, retry
        self.failed.append(outbox_id)


class FakePublisher:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    def publish_message(self, *, topic: str, key: str, message: dict[str, Any]) -> None:
        del topic, key, message
        if self.fail:
            raise RuntimeError("broker unavailable")


class FakeTransport:
    def __init__(self, records: list[KafkaRecord]) -> None:
        self.records = deque(records)
        self.committed: list[KafkaRecord] = []
        self.published: list[KafkaEnvelope] = []

    def start(self) -> None:
        return

    def publish(self, envelope: KafkaEnvelope) -> None:
        self.published.append(envelope)

    def poll(self, *, timeout_ms: int) -> KafkaRecord | None:
        del timeout_ms
        return self.records.popleft() if self.records else None

    def commit(self, record: KafkaRecord) -> None:
        self.committed.append(record)

    def close(self) -> None:
        return


class FakeReassembler:
    def __init__(
        self, *, fail: bool = False, readiness: dict[str, Any] | None = None
    ) -> None:
        self.fail = fail
        self.readiness = readiness or {"ready": False, "missing_segments": ["seg-2"]}
        self.calls: list[dict[str, Any]] = []

    def record(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("database unavailable")
        return dict(self.readiness)


class FakeJobRepository:
    def __init__(
        self,
        *,
        fail: bool = False,
        job_overrides: dict[str, Any] | None = None,
        atomic_result: dict[str, Any] | None = None,
        established_expected: list[str] | None = None,
    ) -> None:
        self.fail = fail
        self.job_overrides = job_overrides or {}
        self.atomic_result = atomic_result
        self.established_expected = established_expected or ["seg-1", "seg-2"]
        self.succeeded: list[tuple[str, dict[str, Any]]] = []
        self.failed: list[tuple[str, dict[str, Any]]] = []

    def get_for_tenant(self, job_id: str, tenant_id: str) -> object:
        authoritative_tenant = str(self.job_overrides.pop("tenant_id", "tenant-a"))
        if tenant_id != authoritative_tenant:
            raise KeyError({"job_id": job_id, "tenant_id": tenant_id})
        values = {
            "job_id": job_id,
            "status": "queued",
            "document_id": "doc-1",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "metadata": {"tenant_id": "tenant-a"},
        }
        values.update(self.job_overrides)
        return SimpleNamespace(
            **values,
        )

    def mark_succeeded(
        self, job_id: str, *, translation_bundle: dict[str, Any]
    ) -> object:
        if self.fail:
            raise RuntimeError("job repository unavailable")
        self.succeeded.append((job_id, translation_bundle))
        return object()

    def mark_failed(self, job_id: str, *, error: dict[str, Any]) -> object:
        if self.fail:
            raise RuntimeError("job repository unavailable")
        self.failed.append((job_id, error))
        return object()

    def persist_whole_result_atomic(
        self,
        *,
        job_id: str,
        tenant_id: str,
        work_id: str,
        document_id: str,
        target_language: str,
        provider_id: str,
        status: str,
        translation_bundle: dict[str, Any] | None,
        error: dict[str, Any] | None,
    ) -> object:
        job = self.get_for_tenant(job_id, tenant_id)
        if work_id != f"{job_id}:document":
            raise ValueError("result work identity does not match durable submission")
        if getattr(job, "metadata", {}).get("segment_fanout") or getattr(
            job, "metadata", {}
        ).get("expected_segment_ids"):
            raise ValueError("whole result cannot terminalize a segmented job")
        if getattr(job, "status") in {"succeeded", "failed"}:
            raise ValueError("whole result cannot rewrite a terminal job")
        if getattr(job, "document_id") != document_id:
            raise ValueError("result identity does not match durable job")
        if (
            getattr(job, "target_language") != target_language
            or getattr(job, "provider_id") != provider_id
        ):
            raise ValueError("result execution contract does not match durable job")
        if self.fail:
            raise RuntimeError("job repository unavailable")
        if status == "succeeded":
            assert translation_bundle is not None
            self.succeeded.append((job_id, translation_bundle))
        else:
            assert error is not None
            self.failed.append((job_id, error))
        return object()

    def persist_segment_result_atomic(
        self, *, result_message: dict[str, Any], expected_segment_ids: list[str]
    ) -> dict[str, Any]:
        payload = dict(result_message["payload"])
        if self.fail:
            raise RuntimeError("job repository unavailable")
        if expected_segment_ids != self.established_expected:
            raise ValueError("expected_segment_ids conflicts with durable job contract")
        if payload["segment_id"] not in expected_segment_ids:
            raise ValueError("segment_id is outside expected_segment_ids")
        terminal = self.job_overrides.get("status")
        if terminal in {"succeeded", "failed"}:
            return {
                "ready": terminal == "succeeded",
                "job_id": payload["job_id"],
                "job_terminal_status": terminal,
                "replayed": True,
            }
        if payload["status"] == "failed":
            self.failed.append(
                (
                    payload["job_id"],
                    {
                        "code": "segment_failed",
                        "message": "one or more translation segments failed",
                    },
                )
            )
            return {"ready": False, "job_terminal_status": "failed"}
        return dict(
            self.atomic_result or {"ready": False, "missing_segments": ["seg-2"]}
        )


def _outbox_event() -> dict[str, Any]:
    message = KafkaEnvelope(
        event_type="translation.job.submitted",
        job_id="job-1",
        tenant_id="tenant-a",
        key="job-1:document",
        payload={"job_id": "job-1"},
    ).to_message()
    return {
        "outbox_id": 1,
        "aggregate_id": "job-1",
        "event_type": "translation.job.submitted",
        "payload": message,
        "claim_token": "token-1",
        "publish_attempts": 1,
    }


def _result_record(
    *, expected: object = None, status: str = "succeeded", segment_id: str = "seg-1"
) -> KafkaRecord:
    metadata = (
        {"expected_segment_ids": ["seg-1", "seg-2"]}
        if expected is None
        else {"expected_segment_ids": expected}
    )
    result = TranslationResultMessage(
        job_id="job-1",
        work_id=f"job-1:{segment_id}",
        document_id="doc-1",
        status=status,
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        segment_id=segment_id,
        translation_bundle=_translation_bundle() if status == "succeeded" else None,
        error={"code": "segment_failed"} if status == "failed" else None,
        metadata=metadata,
    )
    return KafkaRecord("translation-results", 0, 4, result.to_envelope())


def _job_result_record(*, status: str = "succeeded") -> KafkaRecord:
    result = TranslationResultMessage(
        job_id="job-1",
        work_id="job-1:document",
        document_id="doc-1",
        status=status,
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        translation_bundle=_translation_bundle() if status == "succeeded" else None,
        error={"code": "translation_failed"} if status == "failed" else None,
    )
    return KafkaRecord("translation-results", 0, 5, result.to_envelope())


def test_outbox_daemon_updates_runtime_status_after_confirmed_publish() -> None:
    store = FakeOutbox([_outbox_event()])
    status = RuntimeStatus("outbox-publisher")
    daemon = OutboxPublisherDaemon(
        OutboxPublisher(store, FakePublisher(), owner_id="publisher-1"),
        status=status,
    )

    summary = daemon.run_once()

    assert summary.published == 1
    assert store.published == [1]
    assert status.payload() == {
        "status": "ready",
        "role": "outbox-publisher",
        "processed": 1,
        "last_error": None,
    }


def test_outbox_daemon_fails_closed_and_records_only_error_class() -> None:
    store = FakeOutbox([_outbox_event()])
    status = RuntimeStatus("outbox-publisher")
    daemon = OutboxPublisherDaemon(
        OutboxPublisher(store, FakePublisher(fail=True), owner_id="publisher-1"),
        status=status,
    )

    with pytest.raises(Exception, match="was not published"):
        daemon.run_once()

    assert store.failed == [1]
    assert status.ready is False
    assert status.last_error == "OutboxPublishError"


def test_result_consumer_persists_incomplete_segment_before_commit() -> None:
    record = _result_record()
    transport = FakeTransport([record])
    reassembler = FakeReassembler()
    daemon = ResultConsumerDaemon(
        transport,
        reassembler,  # type: ignore[arg-type]
        FakeJobRepository(),
    )

    assert daemon.run_once() == {"ready": False, "missing_segments": ["seg-2"]}
    assert transport.committed == [record]
    assert reassembler.calls == []


def test_result_consumer_does_not_commit_segment_when_postgres_write_fails() -> None:
    transport = FakeTransport([_result_record()])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(fail=True),  # type: ignore[arg-type]
        FakeJobRepository(fail=True),
    )

    with pytest.raises(RuntimeError, match="job repository unavailable"):
        daemon.run_once()

    assert transport.committed == []
    assert daemon.status.ready is False
    assert daemon.status.last_error == "RuntimeError"


@pytest.mark.parametrize("expected", [[], "seg-1", ["", "seg-2"]])
def test_result_consumer_rejects_invalid_segment_contracts(
    expected: object,
) -> None:
    record = _result_record(expected=expected)
    transport = FakeTransport([record])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        FakeJobRepository(),
    )

    result = daemon.run_once()

    assert result is not None and result.get("poison") is True
    assert transport.committed == [record]
    assert transport.published
    assert transport.published[-1].event_type == "translation.dead_letter.poison"


def test_failed_segment_marks_parent_failed_before_offset_commit() -> None:
    record = _result_record(status="failed")
    transport = FakeTransport([record])
    jobs = FakeJobRepository(
        atomic_result={
            "ready": True,
            "translation_bundle": _translation_bundle(),
            "job_terminal_status": "succeeded",
        }
    )
    daemon = ResultConsumerDaemon(transport, FakeReassembler(), jobs)  # type: ignore[arg-type]

    result = daemon.run_once()

    assert result is not None and result["job_terminal_status"] == "failed"
    assert jobs.failed == [
        (
            "job-1",
            {
                "code": "segment_failed",
                "message": "one or more translation segments failed",
            },
        )
    ]
    assert transport.committed == [record]


def test_failed_segment_does_not_commit_when_parent_transition_fails() -> None:
    record = _result_record(status="failed")
    transport = FakeTransport([record])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        FakeJobRepository(fail=True),
    )

    with pytest.raises(RuntimeError, match="job repository unavailable"):
        daemon.run_once()

    assert transport.committed == []


def test_complete_segments_mark_parent_succeeded_before_offset_commit() -> None:
    record = _result_record(segment_id="seg-2")
    transport = FakeTransport([record])
    bundle = _translation_bundle()
    jobs = FakeJobRepository(
        atomic_result={
            "ready": True,
            "translation_bundle": bundle,
            "job_terminal_status": "succeeded",
        }
    )
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(readiness={"ready": True, "translation_bundle": bundle}),  # type: ignore[arg-type]
        jobs,
    )

    result = daemon.run_once()

    assert result is not None and result["job_terminal_status"] == "succeeded"
    assert jobs.succeeded == []
    assert transport.committed == [record]


def test_complete_segments_do_not_commit_when_parent_transition_fails() -> None:
    record = _result_record(segment_id="seg-2")
    transport = FakeTransport([record])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(
            readiness={"ready": True, "translation_bundle": _translation_bundle()}
        ),  # type: ignore[arg-type]
        FakeJobRepository(fail=True),
    )

    with pytest.raises(RuntimeError, match="job repository unavailable"):
        daemon.run_once()

    assert transport.committed == []


@pytest.mark.parametrize("terminal_status", ["succeeded", "failed"])
def test_segment_replay_preserves_terminal_parent_state(terminal_status: str) -> None:
    record = _result_record()
    transport = FakeTransport([record])
    jobs = FakeJobRepository(job_overrides={"status": terminal_status})
    daemon = ResultConsumerDaemon(transport, FakeReassembler(), jobs)  # type: ignore[arg-type]

    result = daemon.run_once()

    assert result is not None and result["replayed"] is True
    assert result["job_terminal_status"] == terminal_status
    assert jobs.succeeded == [] and jobs.failed == []
    assert transport.committed == [record]


def test_late_segment_after_failed_parent_is_persisted_before_offset_commit() -> None:
    record = _result_record(segment_id="seg-2")
    transport = FakeTransport([record])

    class LateResultRepository(FakeJobRepository):
        def persist_segment_result_atomic(
            self,
            *,
            result_message: dict[str, Any],
            expected_segment_ids: list[str],
        ) -> dict[str, Any]:
            del result_message, expected_segment_ids
            self.failed.append(("late_segment_persisted", {}))
            return {
                "ready": False,
                "job_terminal_status": "failed",
                "late_segment_persisted": True,
            }

    jobs = LateResultRepository(job_overrides={"status": "failed"})
    daemon = ResultConsumerDaemon(transport, FakeReassembler(), jobs)

    result = daemon.run_once()

    assert result is not None and result["late_segment_persisted"] is True
    assert jobs.failed == [("late_segment_persisted", {})]
    assert transport.committed == [record]


@pytest.mark.parametrize(
    ("record", "message"),
    [
        (_result_record(expected=["seg-1", "seg-3"]), "expected_segment_ids"),
        (_result_record(segment_id="seg-3"), "outside expected_segment_ids"),
    ],
)
def test_terminal_segment_replay_rejects_durable_contract_conflict(
    record: KafkaRecord, message: str
) -> None:
    transport = FakeTransport([record])
    jobs = FakeJobRepository(job_overrides={"status": "succeeded"})
    daemon = ResultConsumerDaemon(transport, FakeReassembler(), jobs)  # type: ignore[arg-type]

    with pytest.raises(ValueError, match=message):
        daemon.run_once()

    assert transport.committed == []


@pytest.mark.parametrize(
    "message",
    [
        "terminal segment replay has no durable segment result",
        "conflicting terminal segment replay",
    ],
)
def test_terminal_segment_replay_repository_rejection_does_not_commit_offset(
    message: str,
) -> None:
    class RejectingReplayRepository(FakeJobRepository):
        def persist_segment_result_atomic(
            self,
            *,
            result_message: dict[str, Any],
            expected_segment_ids: list[str],
        ) -> dict[str, Any]:
            del result_message, expected_segment_ids
            raise ValueError(message)

    transport = FakeTransport([_result_record()])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        RejectingReplayRepository(),
    )

    with pytest.raises(ValueError, match=message):
        daemon.run_once()

    assert transport.committed == []


def test_parent_failure_is_canonical_for_reversed_segment_arrival() -> None:
    parent_errors: list[dict[str, Any]] = []
    for segment_id in ("seg-1", "seg-2"):
        record = _result_record(status="failed", segment_id=segment_id)
        jobs = FakeJobRepository()
        daemon = ResultConsumerDaemon(
            FakeTransport([record]),
            FakeReassembler(),
            jobs,  # type: ignore[arg-type]
        )

        daemon.run_once()
        parent_errors.append(jobs.failed[0][1])

    assert (
        parent_errors
        == [
            {
                "code": "segment_failed",
                "message": "one or more translation segments failed",
            }
        ]
        * 2
    )


@pytest.mark.parametrize("status", ["succeeded", "failed"])
def test_result_consumer_persists_whole_job_before_commit(status: str) -> None:
    record = _job_result_record(status=status)
    transport = FakeTransport([record])
    jobs = FakeJobRepository()
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        jobs,
    )

    assert daemon.run_once() == {
        "ready": True,
        "job_id": "job-1",
        "job_result": True,
    }
    assert transport.committed == [record]
    assert len(jobs.succeeded if status == "succeeded" else jobs.failed) == 1


def test_result_consumer_does_not_commit_when_job_persistence_fails() -> None:
    transport = FakeTransport([_job_result_record()])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        FakeJobRepository(fail=True),
    )

    with pytest.raises(RuntimeError, match="job repository unavailable"):
        daemon.run_once()

    assert transport.committed == []


def test_result_consumer_commits_audited_first_terminal_conflict() -> None:
    class FirstTerminalWinsRepository(FakeJobRepository):
        def __init__(self) -> None:
            super().__init__()
            self.conflicts = 0

        def persist_whole_result_atomic(self, **_kwargs: Any) -> object:
            # The real repository writes the denied replay audit in the same
            # transaction and returns the already-authoritative terminal row.
            self.conflicts += 1
            return object()

    record = _job_result_record()
    transport = FakeTransport([record])
    jobs = FirstTerminalWinsRepository()
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        jobs,
    )

    assert daemon.run_once() == {
        "ready": True,
        "job_id": "job-1",
        "job_result": True,
    }
    assert jobs.conflicts == 1
    assert transport.committed == [record]


def test_result_consumer_rejects_envelope_payload_identity_mismatch() -> None:
    record = _job_result_record()
    bad = KafkaRecord(
        record.topic,
        record.partition,
        record.offset,
        KafkaEnvelope(
            event_type=record.envelope.event_type,
            job_id="other-job",
            tenant_id=record.envelope.tenant_id,
            key=record.envelope.key,
            payload=record.envelope.payload,
        ),
    )
    transport = FakeTransport([bad])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        FakeJobRepository(),
    )

    result = daemon.run_once()

    assert result is not None and result.get("poison") is True
    assert transport.committed == [bad]
    assert transport.published[-1].event_type == "translation.dead_letter.poison"


def test_result_consumer_poisons_schema_invalid_translation_bundle() -> None:
    """Invalid translation_bundle schema fails closed via poison DLQ+commit."""
    result = TranslationResultMessage(
        job_id="job-1",
        work_id="job-1:document",
        document_id="doc-1",
        status="succeeded",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        translation_bundle={"not": "a valid translation-bundle-v1"},
    )
    record = KafkaRecord("translation-results", 0, 9, result.to_envelope())
    transport = FakeTransport([record])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        FakeJobRepository(),
    )

    out = daemon.run_once()

    assert out is not None and out.get("poison") is True
    # contracts.validate_payload maps jsonschema errors to ValueError (c08-a11).
    assert out["reason"] in {"ValueError", "ValidationError"}
    assert transport.committed == [record]
    assert transport.published[-1].event_type == "translation.dead_letter.poison"
    assert transport.published[-1].payload["reason"] == "invalid_result_contract"


def test_result_consumer_poisons_incomplete_result_payload() -> None:
    """Missing required payload keys raise KeyError during validation → poison."""
    record = KafkaRecord(
        "translation-results",
        0,
        10,
        KafkaEnvelope(
            event_type="translation.result.succeeded",
            job_id="job-1",
            tenant_id="tenant-a",
            key="job-1:document",
            headers={"document_id": "doc-1", "provider_id": "deterministic_ci"},
            payload={"status": "succeeded"},
        ),
    )
    transport = FakeTransport([record])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        FakeJobRepository(),
    )

    out = daemon.run_once()

    assert out is not None and out.get("poison") is True
    assert out["reason"] == "KeyError"
    assert transport.committed == [record]
    assert transport.published[-1].event_type == "translation.dead_letter.poison"


def test_result_consumer_repository_valueerror_still_does_not_commit() -> None:
    """Durable-contract ValueError from persist must not be treated as poison."""

    class PersistValueErrorRepo(FakeJobRepository):
        def persist_whole_result_atomic(self, **_kwargs: Any) -> object:
            raise ValueError("result identity does not match durable job")

    record = _job_result_record()
    transport = FakeTransport([record])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        PersistValueErrorRepo(),
    )

    with pytest.raises(ValueError, match="durable job"):
        daemon.run_once()

    assert transport.committed == []
    assert transport.published == []


@pytest.mark.parametrize(
    ("job_overrides", "message"),
    [
        ({"tenant_id": "tenant-b"}, "tenant-a"),
        ({"document_id": "doc-2"}, "durable job"),
        ({"target_language": "de"}, "execution contract"),
        ({"provider_id": "other"}, "execution contract"),
    ],
)
def test_result_consumer_rejects_durable_job_identity_mismatch(
    job_overrides: dict[str, Any], message: str
) -> None:
    record = _job_result_record()
    transport = FakeTransport([record])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        FakeJobRepository(job_overrides=job_overrides),
    )

    with pytest.raises((ValueError, KeyError), match=message):
        daemon.run_once()

    assert transport.committed == []


def test_result_consumer_rejects_event_status_mismatch() -> None:
    record = _job_result_record()
    bad = KafkaRecord(
        record.topic,
        record.partition,
        record.offset,
        KafkaEnvelope(
            event_type="translation.result.failed",
            job_id=record.envelope.job_id,
            tenant_id=record.envelope.tenant_id,
            key=record.envelope.key,
            headers=record.envelope.headers,
            payload=record.envelope.payload,
        ),
    )
    transport = FakeTransport([bad])
    daemon = ResultConsumerDaemon(
        transport,
        FakeReassembler(),  # type: ignore[arg-type]
        FakeJobRepository(),
    )

    result = daemon.run_once()

    assert result is not None and result.get("poison") is True
    assert transport.committed == [bad]
    assert transport.published[-1].event_type == "translation.dead_letter.poison"


def test_cli_requires_explicit_runtime_role() -> None:
    args = build_parser().parse_args(["outbox-publisher", "--once"])
    assert args.role == "outbox-publisher"
    assert args.once is True
