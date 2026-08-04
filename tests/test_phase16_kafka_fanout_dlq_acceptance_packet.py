from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.kafka_fanout_dlq_acceptance_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    EXPECTED_CONSUMER_GROUP,
    EXPECTED_DLQ_TOPIC,
    EXPECTED_FANOUT_TOPIC,
    EXPECTED_RESULT_TOPIC,
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    REQUIRED_TOPICS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase16_kafka_fanout_dlq_acceptance_packet_template,
    phase16_kafka_fanout_dlq_acceptance_packet_blockers,
    phase16_kafka_fanout_dlq_acceptance_packet_contract,
    phase16_kafka_fanout_dlq_acceptance_packet_summary,
    phase16_kafka_fanout_dlq_acceptance_packet_template,
    validate_phase16_kafka_fanout_dlq_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "kafka-fanout-dlq-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase16"


def test_contract_is_fail_closed_and_dlq_focused() -> None:
    contract = phase16_kafka_fanout_dlq_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-16"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_local_bhs_score_context"] == (
        CURRENT_LOCAL_BHS_SCORE_CONTEXT
    )
    assert contract["required_topics"] == list(REQUIRED_TOPICS)
    assert contract["expected_consumer_group"] == EXPECTED_CONSUMER_GROUP
    assert contract["expected_fanout_topic"] == EXPECTED_FANOUT_TOPIC
    assert contract["expected_result_topic"] == EXPECTED_RESULT_TOPIC
    assert contract["expected_dlq_topic"] == EXPECTED_DLQ_TOPIC
    assert contract["required_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_cluster_identity_refs"] is True
    assert contract["requires_broker_topic_retention_refs"] is True
    assert contract["requires_consumer_lag_refs"] is True
    assert contract["requires_retry_to_dlq_refs"] is True
    assert contract["requires_result_fanout_reassembly_refs"] is True
    assert contract["requires_command_transcripts_digests"] is True
    assert contract["requires_independent_reviewer_acceptance"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_production_live_overclaims"] is True
    assert contract["rejects_official_bhs_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase16_kafka_fanout_dlq_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = load_phase16_kafka_fanout_dlq_acceptance_packet_template(TEMPLATE)
    helper_result = validate_phase16_kafka_fanout_dlq_acceptance_packet(
        phase16_kafka_fanout_dlq_acceptance_packet_template(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert file_result["template_shape_valid"] is True
    assert file_result["packet_shape_valid"] is False
    assert file_result["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert file_result["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert file_result["missing"] == []
    assert file_result["rejected"] == []
    assert helper_result["packet_shape_valid"] is False
    assert any(
        "template must not be used as evidence" in item
        for item in helper_result["rejected"]
    )
    assert helper_result["official_bhs_score"] == 0
    assert helper_result["claimable_100"] is False


def test_valid_packet_shape_keeps_official_bhs_nonclaiming() -> None:
    packet = _valid_packet()

    result = _validate(packet)
    summary = phase16_kafka_fanout_dlq_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_runtime_refs_complete"] is True
    assert result["validated_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert result["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert result["current_commit_sha"] == HEAD_SHA
    assert result["current_commit_range"] == COMMIT_RANGE
    assert result["broker_cluster_ref"] == "evidence://phase16/broker-cluster.json"
    assert result["retention_config_ref"] == "evidence://phase16/retention.json"
    assert result["retry_to_dlq_ref"] == "evidence://phase16/retry-dlq.txt"
    assert result["result_fanout_reassembly_ref"] == (
        "evidence://phase16/result-reassembly.json"
    )
    assert sorted(result["command_transcript_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert summary["status"] == "dlq_refs_supplied_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False


def test_rejects_missing_required_refs() -> None:
    packet = _valid_packet()
    del packet["broker_runtime_refs"]
    del packet["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del packet["pr_check_refs"]["hosted_ci_check_ref"]
    del packet["command_transcripts_digests"]["items"][0]["transcript_ref"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "broker_runtime_refs" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.hosted_ci_check_ref" in result["missing"]
    assert "command_transcripts_digests.items[0].transcript_ref" in result["missing"]
    assert "evidence_family.real_broker_runtime" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_stale_head_and_range_binding() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["runtime_subject"]["current_head_sha"] = stale_sha
    packet["runtime_subject"]["reviewed_commit_range"] = stale_range
    packet["current_commit_range_refs"]["current_head_sha"] = stale_sha
    packet["current_commit_range_refs"]["current_commit_range"] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "runtime_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "runtime_subject.reviewed_commit_range does not match current range" in (
        result["rejected"]
    )
    assert "current_commit_range_refs.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert any(
        "current_commit_range_refs.reviewed_commit_range does not match current range"
        in item
        for item in result["rejected"]
    )


def test_rejects_local_mock_or_template_final_proof() -> None:
    packet = _valid_packet()
    packet["runtime_subject"]["environment"] = "local"
    packet["broker_runtime_refs"]["broker_cluster_ref"] = "local://broker"
    packet["topic_describe_list_refs"]["topic_describe_ref"] = (
        "docs/evidence-templates/kafka-fanout-dlq-acceptance-packet.template.json"
    )
    packet["retry_to_dlq_refs"]["dlq_consume_ref"] = "mock://translation-dlq"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "runtime_subject.environment must not be local, dev, mock, or test" in (
        result["rejected"]
    )
    assert any("broker_runtime_refs.broker_cluster_ref" in item for item in result["rejected"])
    assert any("topic_describe_list_refs.topic_describe_ref" in item for item in result["rejected"])
    assert any("retry_to_dlq_refs.dlq_consume_ref" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def test_rejects_invalid_lag_retention_dlq_and_reassembly_records() -> None:
    packet = _valid_packet()
    packet["consumer_group_lag_refs"]["lag_during"] = 0
    packet["consumer_group_lag_refs"]["lag_after"] = 3
    packet["retention_config_refs"]["observed_topic_configs"][0]["retention_ms"] = 0
    packet["retention_config_refs"]["observed_topic_configs"][0]["cleanup_policy"] = (
        "none"
    )
    packet["retry_to_dlq_refs"]["dlq_topic"] = "translation-results"
    packet["retry_to_dlq_refs"]["retry_attempts"] = 1
    packet["retry_to_dlq_refs"]["max_retries"] = 3
    packet["retry_to_dlq_refs"]["dlq_record_count"] = 0
    packet["result_fanout_reassembly_refs"]["produced_segments"] = 1
    packet["result_fanout_reassembly_refs"]["consumed_results"] = 1
    packet["result_fanout_reassembly_refs"]["reassembled_segments"] = ["segment-1"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "consumer_group_lag_refs.lag_during must be positive" in (
        result["rejected"]
    )
    assert "consumer_group_lag_refs.lag_after must drain to lag_before or lower" in (
        result["rejected"]
    )
    assert any("translation-jobs.retention_ms must be a positive" in item for item in result["rejected"])
    assert any("translation-jobs.cleanup_policy must be a reviewed" in item for item in result["rejected"])
    assert f"retry_to_dlq_refs.dlq_topic must be {EXPECTED_DLQ_TOPIC}" in (
        result["rejected"]
    )
    assert "retry_to_dlq_refs.retry_attempts must meet or exceed max_retries" in (
        result["rejected"]
    )
    assert "retry_to_dlq_refs.dlq_record_count must be positive" in result["rejected"]
    assert (
        "result_fanout_reassembly_refs.produced_segments must match expected_segments"
        in result["rejected"]
    )
    assert (
        "result_fanout_reassembly_refs.consumed_results must match expected_segments"
        in result["rejected"]
    )
    assert any(
        "result_fanout_reassembly_refs.reassembled_segments length must match"
        in item
        for item in result["rejected"]
    )


def test_rejects_official_bhs_production_live_and_self_review_overclaims() -> None:
    packet = _valid_packet()
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["production_or_live_evidence_claimed"] = True
    packet["claimability_guardrails"][
        "local_shape_validation_can_raise_official_bhs"
    ] = True
    packet["aggregate_ledger_refs"]["aggregate_claims_official_bhs"] = True
    packet["independent_reviewer_refs"]["reviewer_id"] = IMPLEMENTER_ID
    packet["broker_runtime_refs"]["runtime_health_summary"] = (
        "healthy BHS 100 claimable"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.production_or_live_evidence_claimed must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.local_shape_validation_can_raise_official_bhs "
        "must be false"
    ) in result["rejected"]
    assert "aggregate_ledger_refs.aggregate_claims_official_bhs must be false" in (
        result["rejected"]
    )
    assert "independent_reviewer_refs.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert any(
        "runtime_health_summary must not contain fake" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase16_kafka_fanout_dlq_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = PACKET_EVIDENCE_STATUS
    payload["runtime_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-44-16-22-24-25",
        "environment": "approved-staging",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_range_bound_shape_only",
    }
    payload["broker_runtime_refs"] = {
        "status": "broker_refs_supplied",
        "broker_cluster_ref": "evidence://phase16/broker-cluster.json",
        "broker_cluster_sha256": _digest("1"),
        "broker_bootstrap_ref": "evidence://phase16/broker-bootstrap.json",
        "broker_bootstrap_sha256": _digest("2"),
        "broker_runtime_transcript_ref": "evidence://phase16/broker-runtime.txt",
        "broker_runtime_transcript_sha256": _digest("3"),
        "observed_broker_type": "strimzi-kafka",
        "observed_bootstrap_service": "edc-kafka-bootstrap.edc.svc:9092",
        "captured_at": "2026-05-24T12:01:00Z",
    }
    payload["topic_describe_list_refs"] = {
        "status": "runtime_refs_supplied",
        "topic_list_ref": "evidence://phase16/topic-list.json",
        "topic_list_sha256": _digest("4"),
        "topic_describe_ref": "evidence://phase16/topic-describe.json",
        "topic_describe_sha256": _digest("5"),
        "required_topics": list(REQUIRED_TOPICS),
        "observed_topics": list(REQUIRED_TOPICS),
        "observed_partitions": {topic: 3 for topic in REQUIRED_TOPICS},
        "captured_at": "2026-05-24T12:02:00Z",
    }
    payload["retention_config_refs"] = {
        "status": "runtime_refs_supplied",
        "retention_config_ref": "evidence://phase16/retention.json",
        "retention_config_sha256": _digest("6"),
        "observed_topic_configs": [
            {
                "topic": topic,
                "retention_ms": 604800000,
                "cleanup_policy": "delete",
                "min_insync_replicas": 2,
            }
            for topic in REQUIRED_TOPICS
        ],
        "captured_at": "2026-05-24T12:03:00Z",
    }
    payload["consumer_group_lag_refs"] = {
        "status": "runtime_refs_supplied",
        "consumer_group": EXPECTED_CONSUMER_GROUP,
        "scale_topic": EXPECTED_FANOUT_TOPIC,
        "lag_before_ref": "evidence://phase16/lag-before.json",
        "lag_before_sha256": _digest("7"),
        "lag_during_ref": "evidence://phase16/lag-during.json",
        "lag_during_sha256": _digest("8"),
        "lag_after_ref": "evidence://phase16/lag-after.json",
        "lag_after_sha256": _digest("9"),
        "lag_summary_ref": "evidence://phase16/lag-summary.json",
        "lag_summary_sha256": _digest("a"),
        "lag_before": 0,
        "lag_during": 18,
        "lag_after": 0,
        "captured_at": "2026-05-24T12:04:00Z",
    }
    payload["retry_to_dlq_refs"] = {
        "status": "runtime_refs_supplied",
        "source_topic": EXPECTED_FANOUT_TOPIC,
        "dlq_topic": EXPECTED_DLQ_TOPIC,
        "retry_transcript_ref": "evidence://phase16/retry-dlq.txt",
        "retry_transcript_sha256": _digest("b"),
        "dlq_consume_ref": "evidence://phase16/dlq-consume.txt",
        "dlq_consume_sha256": _digest("c"),
        "dead_letter_event_ref": "evidence://phase16/dead-letter.json",
        "dead_letter_event_sha256": _digest("d"),
        "retry_attempts": 3,
        "max_retries": 3,
        "dlq_record_count": 1,
        "terminal_event_type": "translation.dead_letter.recorded",
        "captured_at": "2026-05-24T12:05:00Z",
    }
    payload["result_fanout_reassembly_refs"] = {
        "status": "runtime_refs_supplied",
        "fanout_topic": EXPECTED_FANOUT_TOPIC,
        "result_topic": EXPECTED_RESULT_TOPIC,
        "fanout_transcript_ref": "evidence://phase16/fanout.txt",
        "fanout_transcript_sha256": _digest("e"),
        "result_consume_ref": "evidence://phase16/result-consume.txt",
        "result_consume_sha256": _digest("f"),
        "reassembly_artifact_ref": "evidence://phase16/result-reassembly.json",
        "reassembly_artifact_sha256": _digest("1"),
        "expected_segments": 2,
        "produced_segments": 2,
        "consumed_results": 2,
        "reassembled_segments": ["segment-000001", "segment-000002"],
        "captured_at": "2026-05-24T12:06:00Z",
    }
    payload["current_commit_range_refs"] = {
        "status": "real_ref_supplied",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "repository_remote_ref": "https://github.com/acme/edc-translation",
        "git_status_ref": "evidence://phase16/git-status.txt",
        "git_status_sha256": _digest("2"),
        "evidence_bundle_ref": "evidence://phase16/kafka-dlq-bundle.json",
        "evidence_bundle_sha256": _digest("3"),
        "range_review_ref": "evidence://phase16/range-review.json",
        "captured_at": "2026-05-24T12:07:00Z",
    }
    payload["aggregate_ledger_refs"] = {
        "status": "aggregate_refs_supplied",
        "aggregate_breakdown_ref": "evidence://phase16/aggregate.json",
        "aggregate_breakdown_sha256": _digest("4"),
        "bhs_ledger_ref": "evidence://phase16/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("5"),
        "ledger_integrity_ref": "evidence://phase16/ledger-integrity.json",
        "ledger_integrity_sha256": _digest("6"),
        "phase_scorecard_ref": "evidence://phase16/scorecard.md",
        "strict_bhs_run_ref": "evidence://phase16/strict-bhs-run.json",
        "aggregate_claims_official_bhs": False,
        "aggregate_claims_claimable_100": False,
        "captured_at": "2026-05-24T12:08:00Z",
    }
    payload["pr_check_refs"] = {
        "status": "pr_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/16",
        "hosted_ci_check_ref": "evidence://phase16/hosted-ci.json",
        "hosted_ci_check_sha256": _digest("7"),
        "pr_body_validation_ref": "evidence://phase16/pr-body.txt",
        "strict_bhk_gate_check_ref": "evidence://phase16/strict-bhk.txt",
        "review_ref": "evidence://phase16/pr-review.json",
        "captured_at": "2026-05-24T12:09:00Z",
    }
    payload["command_transcripts_digests"] = {
        "status": "transcript_digest_refs_supplied",
        "items": [
            _command_item(name, index)
            for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
        ],
    }
    payload["independent_reviewer_refs"] = {
        "status": "reviewer_refs_supplied",
        "reviewer_id": "phase16-independent-reviewer",
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": "evidence://phase16/reviewer-identity.json",
        "reviewer_independence_ref": "evidence://phase16/reviewer-independence.json",
        "reviewer_separation_ref": "evidence://phase16/reviewer-separation.json",
        "acceptance_artifact_ref": "evidence://phase16/reviewer-acceptance.json",
        "acceptance_artifact_sha256": _digest("8"),
        "acceptance_transcript_ref": "evidence://phase16/reviewer-acceptance.txt",
        "acceptance_transcript_sha256": _digest("9"),
        "disproof_attempt_ref": "evidence://phase16/disproof.json",
        "accepted_at": "2026-05-24T12:11:00Z",
    }
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_not_evidence": True,
        "reject_template_as_evidence": True,
        "reject_placeholders_as_evidence": True,
        "reject_local_mock_dev_refs": True,
        "require_independent_reviewer_acceptance": True,
    }
    payload["remaining_blockers"] = (
        phase16_kafka_fanout_dlq_acceptance_packet_blockers()
    )
    return payload


def _command_item(name: str, index: int) -> dict:
    digit = f"{index % 16:x}"
    return {
        "name": name,
        "command_ref": f"evidence://phase16/commands/{name}.json",
        "command_sha256": _digest(digit),
        "transcript_ref": f"evidence://phase16/transcripts/{name}.txt",
        "transcript_sha256": _digest(digit),
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T12:10:00Z",
    }


def _digest(char: str) -> str:
    return char * 64
