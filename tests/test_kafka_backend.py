from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pytest

from edc_translation.governance import (
    GlossaryRepository,
    InstructionSet,
    InstructionSetRepository,
    TenantPolicyRepository,
    default_instruction_set,
    resolve_governance_snapshot,
)
from edc_translation.kafka_backend import (
    KAFKA_CONTRACT_VERSION,
    InMemoryKafkaTransport,
    KafkaEnvelope,
    KafkaWorkQueue,
    TranslationDeadLetterMessage,
    TranslationResultMessage,
    TranslationSegmentMessage,
    fanout_segments_for_work_item,
    kafka_contract,
    make_kafka_work_queue,
    outbox_event_for_envelope,
    outbox_events_for_fanout,
    reassembly_plan,
    topic_for_event,
)
from edc_translation.jobs import TranslationWorkItem
from edc_translation.worker import StaleLeaseError, TranslationWorkerResult

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


def _document_bundle() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _governed_work_item(
    *,
    job_id: str = "trjob_kafka",
    work_id: str = "work_kafka",
    tenant_id: str = "tenant-a",
    metadata: dict[str, Any] | None = None,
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
    return TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id=job_id,
        work_id=work_id,
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id=tenant_id,
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
        metadata=dict(metadata or {}),
    )


def test_kafka_contract_is_deterministic():
    contract = kafka_contract()

    assert contract["contract_version"] == KAFKA_CONTRACT_VERSION
    assert contract["jobs"] == "translation-jobs"
    assert contract["segments"] == "translation-segments"
    assert contract["results"] == "translation-results"
    assert contract["dlq"] == "translation-dlq"
    assert tuple(contract["required_keys"]) == (
        "contract_version",
        "event_type",
        "job_id",
        "tenant_id",
    )


def test_segment_message_round_trips_through_envelope_and_outbox():
    item = _governed_work_item(metadata={"priority": "normal"})
    segment = TranslationSegmentMessage.from_work_item(
        item,
        segment_id="segment-000001",
        model_id="opus-small",
        engine_family="ct2_nmt",
    )

    envelope = segment.to_envelope()
    restored = TranslationSegmentMessage.from_payload(envelope.payload)
    outbox = outbox_event_for_envelope(envelope)

    assert restored == segment
    assert envelope.to_message()["contract_version"] == KAFKA_CONTRACT_VERSION
    assert outbox["kafka_topic"] == "translation-segments"
    assert outbox["kafka_key"] == "segment-000001"
    assert outbox["payload"]["payload"]["model_id"] == "opus-small"


def test_result_message_and_reassembly_plan_are_stable():
    item = _governed_work_item()
    result = TranslationWorkerResult.failed(item, {"code": "boom"})
    message = TranslationResultMessage.from_worker_result(
        result,
        segment_id="segment-000001",
    )

    assert topic_for_event(message.to_envelope().event_type) == "translation-results"
    assert reassembly_plan(
        job_id="trjob_kafka",
        expected_segment_ids=["segment-000001", "segment-000002"],
        results=[message],
    ) == {
        "job_id": "trjob_kafka",
        "expected_segments": ["segment-000001", "segment-000002"],
        "received_segments": ["segment-000001"],
        "missing_segments": ["segment-000002"],
        "failed_segments": ["segment-000001"],
        "ready": False,
    }


def test_dead_letter_message_targets_dlq_topic():
    item = _governed_work_item()
    result = TranslationResultMessage.from_worker_result(
        TranslationWorkerResult.failed(item, {"code": "boom"}),
        segment_id="segment-000001",
    )

    dead_letter = TranslationDeadLetterMessage.from_result(result, attempts=3)
    envelope = dead_letter.to_envelope()
    restored = TranslationDeadLetterMessage.from_payload(envelope.payload)

    assert restored == dead_letter
    assert topic_for_event(envelope.event_type) == "translation-dlq"
    assert envelope.headers["source_topic"] == "translation-segments"
    assert envelope.key == "segment-000001"


def test_fanout_segments_for_work_item_are_deterministic_outbox_inputs():
    item = _governed_work_item(job_id="trjob_fanout", work_id="work_fanout")

    segments = fanout_segments_for_work_item(
        item,
        max_spans_per_segment=1,
        model_id="opus-small",
        engine_family="ct2_nmt",
    )
    outbox_events = outbox_events_for_fanout(segments)

    assert [segment.segment_id for segment in segments] == [
        "segment-000001",
        "segment-000002",
    ]
    assert [segment.span_ids for segment in segments] == [["p1-s1"], ["p1-s2"]]
    assert [event["kafka_topic"] for event in outbox_events] == [
        "translation-segments",
        "translation-segments",
    ]
    assert [event["kafka_key"] for event in outbox_events] == [
        "segment-000001",
        "segment-000002",
    ]
    assert outbox_events[0]["payload"]["payload"]["model_id"] == "opus-small"


# =============================================================================
# KafkaWorkQueue tests (explicit in-memory transport + envelope roundtrips)
# =============================================================================


def test_kafka_work_queue_explicit_inmemory_submit_poll_roundtrip():
    item = _governed_work_item(
        job_id="kbuf_job",
        work_id="kbuf_work",
        tenant_id="tenant-k",
    )
    # Override target language after construction for this roundtrip.
    item = TranslationWorkItem.from_message(
        {**item.to_message(), "target_language": "es"},
        require_governance_snapshot=True,
    )
    transport = InMemoryKafkaTransport()
    q: KafkaWorkQueue = make_kafka_work_queue(transport=transport)
    # submit (full sig, no repo)
    returned_job = q.submit(item)
    assert returned_job.status in ("queued", "created")
    assert returned_job.job_id == "kbuf_job"

    claim = q.poll()
    polled = None if claim is None else claim.item
    assert polled is not None
    assert polled.resolved_job_id == "kbuf_job"
    assert polled.target_language == "es"
    assert polled.governance_snapshot is not None

    # second poll empty
    assert q.poll() is None


def test_kafka_work_queue_ack_and_nack_publish_before_commit():
    item = _governed_work_item(
        job_id="kres_job",
        work_id="kres_work",
        tenant_id="tenant-k",
    )
    item = TranslationWorkItem.from_message(
        {**item.to_message(), "target_language": "it"},
        require_governance_snapshot=True,
    )
    transport = InMemoryKafkaTransport(consume_topics=["translation-jobs"])
    q = make_kafka_work_queue(
        consume_topics=["translation-jobs"],
        transport=transport,
        max_attempts=1,
    )
    q.submit(item)
    claim = q.poll()
    polled = None if claim is None else claim.item
    assert polled is not None

    # valid minimal result bundle (use the helper to satisfy schema in real path; here just ensure no crash in path)
    # For buffer path ack just queues envelope internally; we exercise the call
    ok_result = TranslationWorkerResult.failed(item, {"code": "test-fail-for-nack"})
    q.ack(
        claim,
        TranslationWorkerResult.succeeded(
            item,
            {
                "schema_version": "translation-bundle-v1",
                "document_id": item.document_id,
                "source_ocr_sha256": "a" * 64,
                "source_bundle_sha256": "b" * 64,
                "target_language": "it",
                "translated_spans": [],
                "engine_provider": {
                    "id": "passthrough",
                    "family": "passthrough",
                    "is_local": True,
                    "is_cloud": False,
                    "license": "unknown",
                    "provider_retention_class": "none",
                },
                "model_provenance": {
                    "weights_sha256": "c" * 64,
                    "runtime": "stub",
                    "runtime_version": "1",
                },
                "quality_scores": {
                    "mean_score": 0.9,
                    "below_threshold_count": 0,
                    "quality_class": "high",
                },
                "certified": False,
                "custody_chain_head": "head-1",
                "artifact_manifest": {"artifacts": []},
            },
        ),
    )
    assert [record.envelope.event_type for record in transport.published] == [
        "translation.job.submitted",
        "translation.result.succeeded",
    ]
    assert len(transport.committed) == 1

    q.submit(item)
    claim = q.poll()
    failed_item = None if claim is None else claim.item
    assert failed_item is not None
    q.nack(claim, ok_result)
    assert [record.envelope.event_type for record in transport.published[-2:]] == [
        "translation.result.failed",
        "translation.dead_letter.recorded",
    ]
    assert len(transport.committed) == 2


def test_kafka_work_queue_from_envelope_rejects_segment_payloads():
    # Segment payloads are intentionally NOT consume-ready as translate work
    # items: they do not carry the source DocumentBundle (source_ocr_sha256,
    # custody_chain_head, artifact_manifest, per-span page_number/bbox/bboxes),
    # so a schema-conformant DocumentBundle v1 cannot be reconstructed and
    # from_envelope must reject them instead of fabricating a degenerate bundle.
    seg_env = KafkaEnvelope(
        event_type="translation.segment.requested",
        job_id="segjob",
        tenant_id="tseg",
        key="segment-000001",
        payload={
            "job_id": "segjob",
            "work_id": "wseg",
            "segment_id": "segment-000001",
            "document_id": "dseg",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "ct2",
            "tenant_id": "tseg",
            "text": "hello world segment",
            "span_ids": ["p1-s1"],
            "model_id": "test-model",
        },
    )
    with pytest.raises(ValueError, match="segment payloads are not consume-ready"):
        KafkaWorkQueue.from_envelope(seg_env)


def test_kafka_work_queue_rejects_legacy_governance_less_envelope():
    envelope = KafkaEnvelope(
        event_type="translation.job.submitted",
        job_id="legacy-job",
        tenant_id="tenant-a",
        key="legacy-work",
        payload={
            "job_id": "legacy-job",
            "work_id": "legacy-work",
            "document_id": "doc-legacy",
            # intentionally incomplete: no document_bundle / governance_snapshot
            "target_language": "fr",
            "provider_id": "passthrough",
            "tenant_id": "tenant-a",
        },
    )
    with pytest.raises(ValueError, match="governance-bound"):
        KafkaWorkQueue.from_envelope(envelope)


def test_kafka_work_queue_poll_app_poison_dlq_commit_returns_none():
    """App-level from_envelope poison must DLQ+commit and not stall the partition.

    Wire-level decode poison is handled inside AiokafkaSyncTransport._poll.
    This covers the residual: a schema-valid KafkaEnvelope whose payload is
    not a consume-ready TranslationWorkItem (c05 KAFKA-SEMANTIC-POISON).
    """
    transport = InMemoryKafkaTransport(consume_topics=["translation-jobs"])
    queue = make_kafka_work_queue(
        transport=transport,
        consume_topics=["translation-jobs"],
    )

    # Well-formed envelope that passes KafkaEnvelope validation but fails
    # from_envelope (missing document_bundle / governance).
    poison_env = KafkaEnvelope(
        event_type="translation.job.submitted",
        job_id="app-poison-job",
        tenant_id="tenant-a",
        key="app-poison-work",
        payload={
            "job_id": "app-poison-job",
            "work_id": "app-poison-work",
            "document_id": "doc-app-poison",
            "target_language": "fr",
            "provider_id": "passthrough",
            "tenant_id": "tenant-a",
        },
    )
    transport.publish(poison_env)
    assert queue.poll() is None

    poison_records = [
        record
        for record in transport.published
        if record.envelope.event_type == "translation.dead_letter.poison"
    ]
    assert len(poison_records) == 1
    poison = poison_records[0].envelope
    assert poison.headers.get("poison") == "1"
    assert poison.payload["reason"] == "invalid_work_item_contract"
    assert poison.payload["source_topic"] == "translation-jobs"
    assert poison.job_id == "app-poison-job"
    assert poison.tenant_id == "tenant-a"
    assert topic_for_event(poison.event_type) == "translation-dlq"
    assert len(transport.committed) == 1
    assert transport.committed[0].envelope is poison_env
    # Poison must not be stored as in-flight (ack/nack would be unreachable).
    assert queue._inflight == {}

    # Partition advances: a subsequent valid job is consumable.
    good = _governed_work_item(
        job_id="app-poison-followup",
        work_id="app-poison-followup-work",
    )
    queue.submit(good)
    claim = queue.poll()
    assert claim is not None
    assert claim.item.resolved_job_id == "app-poison-followup"


def test_kafka_work_queue_poll_invalid_kafka_attempt_poison_dlq_and_commit():
    """Governed work with non-int metadata.kafka_attempt must DLQ+commit (c11).

    Pre-fix: from_envelope succeeded, then int(metadata['kafka_attempt'])
    raised outside the poison try and stalled the partition (no DLQ, no commit).
    """
    transport = InMemoryKafkaTransport(consume_topics=["translation-jobs"])
    queue = make_kafka_work_queue(
        transport=transport,
        consume_topics=["translation-jobs"],
    )
    item = _governed_work_item(
        job_id="trjob_bad_attempt",
        work_id="work_bad_attempt",
        metadata={"kafka_attempt": "not-an-int"},
    )
    bad_env = KafkaEnvelope(
        event_type="translation.job.submitted",
        job_id=item.resolved_job_id,
        tenant_id=item.tenant_id,
        key=item.resolved_work_id,
        payload=item.to_message(),
    )
    transport.publish(bad_env)
    assert queue.poll() is None
    poison_records = [
        record
        for record in transport.published
        if record.envelope.event_type == "translation.dead_letter.poison"
    ]
    assert len(poison_records) == 1
    assert poison_records[0].envelope.payload["reason"] == "invalid_work_item_contract"
    assert "kafka_attempt" in poison_records[0].envelope.payload["detail"]
    assert len(transport.committed) == 1
    assert transport.committed[0].envelope is bad_env
    assert queue._inflight == {}

    good = _governed_work_item(
        job_id="trjob_bad_attempt_followup",
        work_id="work_bad_attempt_followup",
    )
    queue.submit(good)
    claim = queue.poll()
    assert claim is not None
    assert claim.item.resolved_job_id == "trjob_bad_attempt_followup"
    assert claim.receipt.lease_generation == 1


@pytest.mark.parametrize(
    "metadata,detail_substr",
    [
        ({"segment_fanout": True}, "segment_fanout"),
        ({"expected_segment_ids": ["segment-000001"]}, "expected_segment_ids"),
        ({"segment_fanout": "false"}, "segment_fanout"),
    ],
)
def test_kafka_work_queue_poll_segmented_jobs_markers_poison_dlq_and_commit(
    metadata: dict[str, object],
    detail_substr: str,
) -> None:
    """Governed jobs-topic item with segment markers must DLQ+commit (c13).

    Pre-fix: poll claimed successfully, TranslationWorker.process raised
    ValueError without ack/nack → permanent jobs-partition stall on redelivery.
    """
    transport = InMemoryKafkaTransport(consume_topics=["translation-jobs"])
    queue = make_kafka_work_queue(
        transport=transport,
        consume_topics=["translation-jobs"],
    )
    item = _governed_work_item(
        job_id="trjob_segmented_jobs",
        work_id="work_segmented_jobs",
        metadata=dict(metadata),
    )
    bad_env = KafkaEnvelope(
        event_type="translation.job.submitted",
        job_id=item.resolved_job_id,
        tenant_id=item.tenant_id,
        key=item.resolved_work_id,
        payload=item.to_message(),
    )
    transport.publish(bad_env)
    assert queue.poll() is None
    poison_records = [
        record
        for record in transport.published
        if record.envelope.event_type == "translation.dead_letter.poison"
    ]
    assert len(poison_records) == 1
    assert poison_records[0].envelope.payload["reason"] == "invalid_work_item_contract"
    assert detail_substr in poison_records[0].envelope.payload["detail"]
    assert len(transport.committed) == 1
    assert transport.committed[0].envelope is bad_env
    assert queue._inflight == {}

    good = _governed_work_item(
        job_id="trjob_segmented_jobs_followup",
        work_id="work_segmented_jobs_followup",
    )
    queue.submit(good)
    claim = queue.poll()
    assert claim is not None
    assert claim.item.resolved_job_id == "trjob_segmented_jobs_followup"


def test_kafka_work_queue_poll_segment_payload_poison_dlq_and_commit():
    """Segment payload on the jobs consumer path is app-level poison (not stall)."""
    transport = InMemoryKafkaTransport(consume_topics=["translation-jobs"])
    queue = make_kafka_work_queue(
        transport=transport,
        consume_topics=["translation-jobs"],
    )
    # Publish under job event_type so InMemoryKafkaTransport enqueues on jobs topic
    # while payload still looks like a segment (from_envelope rejects).
    segment_shaped = KafkaEnvelope(
        event_type="translation.job.submitted",
        job_id="segjob",
        tenant_id="tseg",
        key="segment-000001",
        payload={
            "job_id": "segjob",
            "work_id": "wseg",
            "segment_id": "segment-000001",
            "document_id": "dseg",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "ct2",
            "tenant_id": "tseg",
            "text": "hello world segment",
            "span_ids": ["p1-s1"],
            "model_id": "test-model",
        },
    )
    transport.publish(segment_shaped)
    assert queue.poll() is None
    assert any(
        record.envelope.event_type == "translation.dead_letter.poison"
        for record in transport.published
    )
    assert len(transport.committed) == 1
    assert queue.poll() is None


def test_kafka_work_queue_poll_app_poison_commits_even_if_dlq_publish_fails():
    """DLQ publish failure must not block commit past app-level poison."""

    class _DlqFailingTransport(InMemoryKafkaTransport):
        def publish(self, envelope: KafkaEnvelope) -> None:
            if envelope.event_type == "translation.dead_letter.poison":
                raise RuntimeError("injected dlq publish failure")
            super().publish(envelope)

    transport = _DlqFailingTransport(consume_topics=["translation-jobs"])
    queue = make_kafka_work_queue(
        transport=transport,
        consume_topics=["translation-jobs"],
    )
    poison_env = KafkaEnvelope(
        event_type="translation.job.submitted",
        job_id="dlq-fail-job",
        tenant_id="tenant-a",
        key="dlq-fail-work",
        payload={
            "job_id": "dlq-fail-job",
            "work_id": "dlq-fail-work",
            "document_id": "doc-dlq-fail",
            "target_language": "fr",
            "provider_id": "passthrough",
            "tenant_id": "tenant-a",
        },
    )
    transport.publish(poison_env)
    assert queue.poll() is None
    assert len(transport.committed) == 1
    assert transport.committed[0].envelope is poison_env
    assert not any(
        record.envelope.event_type == "translation.dead_letter.poison"
        for record in transport.published
    )


def test_kafka_submit_rejects_missing_governance_before_publish():
    transport = InMemoryKafkaTransport()
    q = make_kafka_work_queue(transport=transport)
    bare = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="bare-job",
        work_id="bare-work",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
    )
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        q.submit(bare)
    assert transport.published == []


def test_kafka_publish_message_rejects_ungoverned_submitted_job_before_broker():
    transport = InMemoryKafkaTransport()
    q = make_kafka_work_queue(transport=transport)
    bare = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="poison-job",
        work_id="poison-work",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
    )
    message = KafkaEnvelope(
        event_type="translation.job.submitted",
        job_id=bare.resolved_job_id,
        tenant_id=bare.tenant_id,
        key=bare.resolved_work_id,
        payload=bare.to_message(),
    ).to_message()
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        q.publish_message(
            topic=topic_for_event("translation.job.submitted"),
            key=bare.resolved_work_id,
            message=message,
        )
    assert transport.published == []


def test_kafka_publish_message_accepts_governed_submitted_job():
    transport = InMemoryKafkaTransport()
    q = make_kafka_work_queue(transport=transport)
    item = _governed_work_item(job_id="governed-job", work_id="governed-work")
    message = KafkaWorkQueue.work_item_to_envelope(item).to_message()
    q.publish_message(
        topic=topic_for_event("translation.job.submitted"),
        key=item.resolved_work_id,
        message=message,
    )
    assert len(transport.published) == 1
    assert transport.published[0].envelope.event_type == "translation.job.submitted"


def test_kafka_publish_message_rejects_ungoverned_segment_before_broker():
    transport = InMemoryKafkaTransport()
    q = make_kafka_work_queue(transport=transport)
    item = _governed_work_item(job_id="seg-poison-job", work_id="seg-poison-work")
    segment = TranslationSegmentMessage.from_work_item(item)
    message = segment.to_envelope().to_message()
    payload = dict(message["payload"])
    payload.pop("governance_snapshot", None)
    message["payload"] = payload
    # Recompute would still leave governance missing; drop idempotency so the
    # validator path is exercised on the executable segment envelope.
    message.pop("idempotency_key", None)
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        q.publish_message(
            topic=topic_for_event("translation.segment.requested"),
            key=segment.segment_id,
            message=message,
        )
    assert transport.published == []


def test_kafka_publish_message_accepts_governed_segment():
    transport = InMemoryKafkaTransport()
    q = make_kafka_work_queue(transport=transport)
    item = _governed_work_item(job_id="seg-ok-job", work_id="seg-ok-work")
    segment = TranslationSegmentMessage.from_work_item(item)
    message = segment.to_envelope().to_message()
    q.publish_message(
        topic=topic_for_event("translation.segment.requested"),
        key=segment.segment_id,
        message=message,
    )
    assert len(transport.published) == 1
    assert transport.published[0].envelope.event_type == "translation.segment.requested"


@pytest.mark.parametrize("header", ["document_id", "provider_id"])
def test_kafka_publish_message_rejects_segment_header_mismatch_before_broker(header):
    transport = InMemoryKafkaTransport()
    q = make_kafka_work_queue(transport=transport)
    item = _governed_work_item(job_id="seg-header-job", work_id="seg-header-work")
    segment = TranslationSegmentMessage.from_work_item(item)
    message = segment.to_envelope().to_message()
    message["headers"] = {**message["headers"], header: "mismatched"}
    message.pop("idempotency_key", None)

    with pytest.raises(ValueError, match=f"segment {header}"):
        q.publish_message(
            topic=topic_for_event("translation.segment.requested"),
            key=segment.segment_id,
            message=message,
        )

    assert transport.published == []


def test_segment_message_rejects_nested_metadata_snapshot_only():
    item = _governed_work_item(job_id="seg-root-job", work_id="seg-root-work")
    segment = TranslationSegmentMessage.from_work_item(item)
    payload = segment.to_payload()
    nested = dict(payload)
    nested["metadata"] = {
        **dict(payload.get("metadata") or {}),
        "governance_snapshot": nested.pop("governance_snapshot"),
    }
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        TranslationSegmentMessage.from_payload(nested)
    # Root form remains valid.
    restored = TranslationSegmentMessage.from_payload(payload)
    assert restored.governance_snapshot is not None

    duplicated = dict(payload)
    duplicated["metadata"] = {
        **dict(payload.get("metadata") or {}),
        "governance_snapshot": payload["governance_snapshot"],
    }
    with pytest.raises(ValueError, match="only at the payload root"):
        TranslationSegmentMessage.from_payload(duplicated)


def test_document_segment_fanout_root_only_no_metadata_snapshot_duplicate():
    from edc_translation.outbox_contracts import build_document_segment_fanout

    item = _governed_work_item(job_id="fanout-root-job", work_id="fanout-root-work")
    events = build_document_segment_fanout(item)
    assert events
    for event in events:
        payload = event["payload"]["payload"]
        assert "governance_snapshot" in payload
        assert "governance_snapshot" not in dict(payload.get("metadata") or {})


def test_segment_validate_rejects_target_outside_snapshot_constraints():
    policies = TenantPolicyRepository()
    instructions = InstructionSetRepository()
    glossaries = GlossaryRepository()
    baseline = default_instruction_set(tenant_id="tenant-a")
    fr_only = InstructionSet(
        tenant_id="tenant-a",
        instruction_set_id="fr-only-legal",
        version="1.0.0",
        allowed_engine_families=list(baseline.allowed_engine_families),
        document_classes=list(baseline.document_classes),
        target_language_constraints=["fr"],
        template=baseline.template,
        deterministic_settings=dict(baseline.deterministic_settings),
        safety_constraints=list(baseline.safety_constraints),
        approval=dict(baseline.approval),
    )
    instructions.upsert(fr_only, actor="test")
    policies.update(
        "tenant-a",
        {"approved_instruction_set_ids": ["fr-only-legal"]},
        actor="test",
    )
    snapshot = resolve_governance_snapshot(
        tenant_id="tenant-a",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id="fr-only-legal",
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_seg_lang",
        work_id="work_seg_lang",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        instruction_set_id="fr-only-legal",
        governance_snapshot=snapshot.to_dict(),
    )
    segment = TranslationSegmentMessage.from_work_item(item)
    poisoned = TranslationSegmentMessage(
        job_id=segment.job_id,
        work_id=segment.work_id,
        segment_id=segment.segment_id,
        document_id=segment.document_id,
        source_language=segment.source_language,
        target_language="de",
        provider_id=segment.provider_id,
        tenant_id=segment.tenant_id,
        text=segment.text,
        span_ids=list(segment.span_ids),
        glossary_ids=list(segment.glossary_ids),
        instruction_set_id=segment.instruction_set_id,
        governance_snapshot=segment.governance_snapshot,
        metadata=dict(segment.metadata),
    )
    with pytest.raises(ValueError, match="target language 'de' is not allowed"):
        poisoned.validate()

    transport = InMemoryKafkaTransport()
    q = make_kafka_work_queue(transport=transport)
    bad_payload = dict(segment.to_payload())
    bad_payload["target_language"] = "de"
    message = segment.to_envelope().to_message()
    message["payload"] = bad_payload
    message.pop("idempotency_key", None)
    with pytest.raises(ValueError, match="target language 'de' is not allowed"):
        q.publish_message(
            topic=topic_for_event("translation.segment.requested"),
            key=segment.segment_id,
            message=message,
        )
    assert transport.published == []


def test_kafka_work_queue_inflight_lock_serializes_renew_and_ack() -> None:
    """_inflight / _claim_tokens mutations are guarded by RLock (W2)."""

    item = _governed_work_item(
        job_id="klock_job",
        work_id="klock_work",
        tenant_id="tenant-k",
    )
    transport = InMemoryKafkaTransport(consume_topics=["translation-jobs"])
    q = make_kafka_work_queue(
        consume_topics=["translation-jobs"],
        transport=transport,
        max_attempts=1,
    )
    assert isinstance(q._inflight_lock, type(threading.RLock()))
    q.submit(item)
    claim = q.poll()
    assert claim is not None

    # Concurrent renew while holding the inflight lock must wait, then succeed.
    held = threading.Event()
    release = threading.Event()
    renew_done = threading.Event()
    renew_error: list[BaseException] = []

    def hold_lock() -> None:
        with q._inflight_lock:
            held.set()
            assert release.wait(timeout=2.0)

    def do_renew() -> None:
        assert held.wait(timeout=2.0)
        try:
            q.renew(claim)
        except BaseException as exc:  # noqa: BLE001 — capture for main thread
            renew_error.append(exc)
        finally:
            renew_done.set()

    holder = threading.Thread(target=hold_lock, daemon=True)
    renewer = threading.Thread(target=do_renew, daemon=True)
    holder.start()
    renewer.start()
    assert held.wait(timeout=2.0)
    # Renew should block while lock is held.
    assert not renew_done.wait(timeout=0.1)
    release.set()
    assert renew_done.wait(timeout=2.0)
    holder.join(timeout=1.0)
    renewer.join(timeout=1.0)
    assert renew_error == []

    # After ack, renew must fail closed (stale / not in flight).
    ok_result = TranslationWorkerResult.succeeded(
        claim.item,
        {
            "schema_version": "translation-bundle-v1",
            "document_id": claim.item.document_id,
            "source_ocr_sha256": "a" * 64,
            "source_bundle_sha256": "b" * 64,
            "target_language": claim.item.target_language,
            "translated_spans": [],
            "engine_provider": {
                "id": "passthrough",
                "family": "passthrough",
                "is_local": True,
                "is_cloud": False,
                "license": "unknown",
                "provider_retention_class": "none",
            },
            "model_provenance": {
                "weights_sha256": "c" * 64,
                "runtime": "stub",
                "runtime_version": "1",
            },
            "quality_scores": {
                "mean_score": 0.9,
                "below_threshold_count": 0,
                "quality_class": "high",
            },
            "certified": False,
            "custody_chain_head": "head-1",
            "artifact_manifest": {"artifacts": []},
        },
    )
    q.ack(claim, ok_result)
    with pytest.raises(StaleLeaseError, match="not in flight"):
        q.renew(claim)
    assert claim.item.resolved_work_id not in q._inflight
    assert claim.item.resolved_work_id not in q._claim_tokens
