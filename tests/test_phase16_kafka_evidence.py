from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from edc_translation.jobs import TranslationWorkItem
from edc_translation.kafka_backend import (
    KAFKA_CONTRACT_VERSION,
    KafkaEnvelope,
    KafkaWorkQueue,
    TranslationDeadLetterMessage,
    TranslationResultMessage,
    fanout_segments_for_work_item,
    kafka_readiness_evidence,
    topic_for_event,
)
from edc_translation.worker import TranslationWorkerResult

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


def _document_bundle() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _work_item() -> TranslationWorkItem:
    from edc_translation.governance import (
        GlossaryRepository,
        InstructionSetRepository,
        TenantPolicyRepository,
        resolve_governance_snapshot,
    )

    governance = resolve_governance_snapshot(
        tenant_id="tenant-phase16",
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
        job_id="trjob_phase16_kafka",
        work_id="work_phase16_kafka",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-phase16",
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
        metadata={"priority": "normal"},
    )


def test_phase16_envelope_routing_contract_is_explicit() -> None:
    assert topic_for_event("translation.job.submitted") == "translation-jobs"
    assert topic_for_event("translation.segment.requested") == "translation-segments"
    assert topic_for_event("translation.result.succeeded") == "translation-results"
    assert topic_for_event("translation.dead_letter.recorded") == "translation-dlq"
    assert topic_for_event("translation.audit.recorded") == "translation-events"


def test_phase16_fanout_segment_construction_is_deterministic() -> None:
    segments = fanout_segments_for_work_item(
        _work_item(),
        max_spans_per_segment=1,
        model_id="opus-small",
        engine_family="ct2_nmt",
    )

    assert [segment.segment_id for segment in segments] == [
        "segment-000001",
        "segment-000002",
    ]
    assert [segment.span_ids for segment in segments] == [["p1-s1"], ["p1-s2"]]
    assert [segment.to_envelope().key for segment in segments] == [
        "segment-000001",
        "segment-000002",
    ]
    assert all(
        topic_for_event(segment.to_envelope().event_type) == "translation-segments"
        for segment in segments
    )


def test_phase16_dead_letter_routes_terminal_failure_to_dlq() -> None:
    item = _work_item()
    result = TranslationResultMessage.from_worker_result(
        TranslationWorkerResult.failed(item, {"code": "model_timeout"}),
        segment_id="segment-000001",
    )

    dead_letter = TranslationDeadLetterMessage.from_result(result, attempts=3)
    envelope = dead_letter.to_envelope()
    restored = TranslationDeadLetterMessage.from_payload(envelope.payload)

    assert restored == dead_letter
    assert envelope.event_type == "translation.dead_letter.recorded"
    assert topic_for_event(envelope.event_type) == "translation-dlq"
    assert envelope.headers["source_topic"] == "translation-segments"
    assert envelope.payload["attempts"] == 3


def test_phase16_work_item_envelope_roundtrip_without_broker() -> None:
    item = _work_item()
    envelope = KafkaWorkQueue.work_item_to_envelope(item)
    message = envelope.to_message()

    restored_envelope = KafkaEnvelope.from_message(message)
    restored_item = KafkaWorkQueue.from_envelope(restored_envelope)

    assert message["contract_version"] == KAFKA_CONTRACT_VERSION
    assert topic_for_event(restored_envelope.event_type) == "translation-jobs"
    assert restored_item.to_message() == item.to_message()


def test_phase16_readiness_helper_is_honest_about_remaining_evidence() -> None:
    readiness = kafka_readiness_evidence(aiokafka_available=False)

    assert readiness["contract_version"] == KAFKA_CONTRACT_VERSION
    assert readiness["topics"] == {
        "jobs": "translation-jobs",
        "segments": "translation-segments",
        "results": "translation-results",
        "events": "translation-events",
        "dlq": "translation-dlq",
    }
    assert readiness["required_event_routes"]["translation.segment.requested"] == (
        "translation-segments"
    )
    assert readiness["consumer_defaults"]["group_id"] == "edc-translation-workers"
    assert readiness["failure_behavior"]["aiokafka_available"] is False
    assert "construction fails" in readiness["failure_behavior"]["when_aiokafka_absent"]
    assert readiness["consumer_defaults"]["enable_auto_commit"] is False
    assert readiness["bhs_100_ready"] is False
    assert readiness["required_for_bhs_100"]["broker"]
    assert readiness["required_for_bhs_100"]["strimzi"]
