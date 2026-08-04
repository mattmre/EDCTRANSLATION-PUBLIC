from __future__ import annotations

from typing import Any

from edc_translation.governance import (
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.outbox_contracts import (
    CONTRACT_VERSION,
    TRANSLATION_DLQ_TOPIC,
    TRANSLATION_RESULTS_TOPIC,
    TRANSLATION_SEGMENTS_TOPIC,
    build_dead_letter_record,
    build_result_message,
    build_segment_requested_outbox_event,
    reassembly_readiness,
)


def _governance_snapshot(tenant_id: str = "tenant-a") -> dict[str, Any]:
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


def test_outbox_event_shape_matches_postgres_row_and_kafka_message_contracts():
    governance = _governance_snapshot("tenant-a")
    event = build_segment_requested_outbox_event(
        job_id="trjob_phase17",
        work_id="work_phase17",
        segment_id="segment-000001",
        document_id="doc-1",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        text="hello",
        span_ids=["p1-s1"],
        glossary_ids=[],
        instruction_set_id=str(governance["instruction_set"]["instruction_set_id"]),
        governance_snapshot=governance,
        metadata={"model_id": "local-test"},
    )

    assert event["aggregate_type"] == "translation_job"
    assert event["aggregate_id"] == "trjob_phase17"
    assert event["event_type"] == "translation.segment.requested"
    assert event["kafka_topic"] == TRANSLATION_SEGMENTS_TOPIC
    assert event["kafka_key"] == "segment-000001"

    message = event["payload"]
    assert message["contract_version"] == CONTRACT_VERSION
    assert message["job_id"] == "trjob_phase17"
    assert message["tenant_id"] == "tenant-a"
    assert message["key"] == "segment-000001"
    assert message["headers"] == {
        "document_id": "doc-1",
        "provider_id": "deterministic_ci",
    }
    assert message["payload"]["work_id"] == "work_phase17"
    assert message["payload"]["span_ids"] == ["p1-s1"]


def test_reassembly_readiness_is_ready_when_all_segments_succeeded():
    result_a = _result("segment-000001", status="succeeded")
    result_b = _result("segment-000002", status="succeeded")

    readiness = reassembly_readiness(
        job_id="trjob_phase17",
        expected_segment_ids=["segment-000001", "segment-000002"],
        result_messages=[result_b, result_a],
    )

    assert readiness == {
        "contract_version": CONTRACT_VERSION,
        "job_id": "trjob_phase17",
        "expected_segments": ["segment-000001", "segment-000002"],
        "received_segments": ["segment-000001", "segment-000002"],
        "missing_segments": [],
        "failed_segments": [],
        "ready": True,
        "can_persist_reassembled_result": True,
        "claim_scope": "local_contract_evidence_only",
        "production_evidence": False,
    }


def test_reassembly_readiness_reports_missing_segments():
    readiness = reassembly_readiness(
        job_id="trjob_phase17",
        expected_segment_ids=["segment-000001", "segment-000002"],
        result_messages=[_result("segment-000001", status="succeeded")],
    )

    assert readiness["ready"] is False
    assert readiness["can_persist_reassembled_result"] is False
    assert readiness["received_segments"] == ["segment-000001"]
    assert readiness["missing_segments"] == ["segment-000002"]
    assert readiness["failed_segments"] == []
    assert readiness["production_evidence"] is False


def test_reassembly_readiness_reports_failed_segments():
    readiness = reassembly_readiness(
        job_id="trjob_phase17",
        expected_segment_ids=["segment-000001", "segment-000002"],
        result_messages=[
            _result("segment-000001", status="succeeded"),
            _result("segment-000002", status="failed", error={"code": "boom"}),
        ],
    )

    assert readiness["ready"] is False
    assert readiness["can_persist_reassembled_result"] is False
    assert readiness["missing_segments"] == []
    assert readiness["failed_segments"] == ["segment-000002"]


def test_dead_letter_record_shape_matches_postgres_and_kafka_dlq_contracts():
    failed_result = _result(
        "segment-000002",
        status="failed",
        error={"code": "model_timeout", "retryable": False},
    )

    record = build_dead_letter_record(
        job_id="trjob_phase17",
        work_id="work_phase17",
        tenant_id="tenant-a",
        source_topic=TRANSLATION_RESULTS_TOPIC,
        source_key="segment-000002",
        payload=failed_result["payload"],
        error={"code": "model_timeout", "retryable": False},
        attempts=3,
        worker_id="worker-a",
    )

    assert record["job_id"] == "trjob_phase17"
    assert record["work_id"] == "work_phase17"
    assert record["payload"]["status"] == "failed"
    assert record["error"] == {"code": "model_timeout", "retryable": False}
    assert record["attempts"] == 3
    assert record["worker_id"] == "worker-a"
    assert record["kafka_topic"] == TRANSLATION_DLQ_TOPIC
    assert record["kafka_key"] == "segment-000002"

    message = record["message"]
    assert message["contract_version"] == CONTRACT_VERSION
    assert message["event_type"] == "translation.dead_letter.recorded"
    assert message["headers"] == {
        "source_topic": TRANSLATION_RESULTS_TOPIC,
        "work_id": "work_phase17",
    }
    assert message["payload"]["source_key"] == "segment-000002"


def _result(
    segment_id: str,
    *,
    status: str,
    error: dict | None = None,
) -> dict:
    return build_result_message(
        job_id="trjob_phase17",
        work_id="work_phase17",
        segment_id=segment_id,
        document_id="doc-1",
        status=status,
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        translation_bundle=(
            {"translated_spans": [{"span_id": segment_id, "text": "bonjour"}]}
            if status == "succeeded"
            else None
        ),
        error=error,
    )
