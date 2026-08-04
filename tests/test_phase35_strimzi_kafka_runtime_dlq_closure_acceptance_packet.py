from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

from edc_translation.strimzi_kafka_runtime_dlq_closure_acceptance_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    EXPECTED_CONSUMER_GROUP,
    EXPECTED_DLQ_TOPIC,
    EXPECTED_FANOUT_TOPIC,
    EXPECTED_RESULT_TOPIC,
    EXPECTED_STRIMZI_RUNTIME_TYPE,
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    REQUIRED_TOPICS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet,
    load_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template,
    phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_blockers,
    phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_contract,
    phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_summary,
    phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template,
    validate_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "strimzi-kafka-runtime-dlq-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase35"
FRESHNESS_CHECKED_AT = "2026-05-24T12:30:00Z"


def test_contract_is_fail_closed_and_covers_phase35_runtime_gaps() -> None:
    contract = phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_contract()

    assert contract["phase_id"] == "PHASE-35"
    assert contract["current_local_bhs_score_context"] == (
        CURRENT_LOCAL_BHS_SCORE_CONTEXT
    )
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["expected_runtime_type"] == EXPECTED_STRIMZI_RUNTIME_TYPE
    assert contract["required_topics"] == list(REQUIRED_TOPICS)
    assert contract["expected_consumer_group"] == EXPECTED_CONSUMER_GROUP
    assert contract["expected_fanout_topic"] == EXPECTED_FANOUT_TOPIC
    assert contract["expected_result_topic"] == EXPECTED_RESULT_TOPIC
    assert contract["expected_dlq_topic"] == EXPECTED_DLQ_TOPIC
    assert contract["required_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_live_strimzi_cluster_status_refs"] is True
    assert contract["requires_topic_describe_list_refs"] is True
    assert contract["requires_consumer_group_lag_refs"] is True
    assert contract["requires_retry_to_dlq_proof_refs"] is True
    assert contract["requires_result_consume_proof_refs"] is True
    assert contract["requires_command_transcripts_digests"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_manual_review_acceptance"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_mock_non_runtime_evidence"] is True
    assert contract["rejects_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_blockers()
    )


def test_template_file_validates_as_non_evidence() -> None:
    file_result = (
        load_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = validate_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet(
        phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert file_result["template_shape_valid"] is True
    assert file_result["packet_shape_valid"] is False
    assert file_result["missing"] == []
    assert file_result["rejected"] == []
    assert file_result["official_bhs_score"] == 0
    assert file_result["claimable_100"] is False
    assert helper_result["packet_shape_valid"] is False
    assert "template must not be used as evidence" in helper_result["rejected"]
    assert helper_result["official_bhs_score"] == 0
    assert helper_result["claimable_100"] is False


def test_packet_file_loader_reads_and_binds_commit(tmp_path) -> None:
    packet = _valid_packet()
    packet_path = tmp_path / "phase35-runtime-dlq-packet.json"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    file_result = load_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet(
        packet_path,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )
    helper_result = _validate(packet)

    assert file_result == helper_result
    assert file_result["template_shape_valid"] is False
    assert file_result["packet_shape_valid"] is True
    assert file_result["supplied_runtime_dlq_closure_refs_complete"] is True
    assert file_result["reviewed_commit_sha"] == HEAD_SHA
    assert file_result["reviewed_commit_range"] == COMMIT_RANGE
    assert file_result["missing"] == []
    assert file_result["rejected"] == []
    assert file_result["official_bhs_score"] == 0
    assert file_result["claimable_100"] is False


def test_packet_file_loader_rejects_commit_binding_mismatch(tmp_path) -> None:
    packet = _valid_packet()
    packet_path = tmp_path / "phase35-runtime-dlq-packet.json"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    file_result = load_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet(
        packet_path,
        current_commit_sha="b" * 40,
        current_commit_range=f"{BASE_SHA}..{'b' * 40}",
        implementer_id=IMPLEMENTER_ID,
    )

    assert file_result["packet_shape_valid"] is False
    assert (
        "current_commit_range_refs.current_head_sha does not match current HEAD"
        in file_result["rejected"]
    )
    assert (
        "reviewed_runtime_subject.current_head_sha does not match current HEAD"
        in file_result["rejected"]
    )
    assert file_result["official_bhs_score"] == 0
    assert file_result["claimable_100"] is False


def test_valid_runtime_dlq_packet_shape_stays_nonclaiming() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_runtime_dlq_closure_refs_complete"] is True
    assert result["validated_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert result["freshness_checked_at"] == FRESHNESS_CHECKED_AT
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["strimzi_cluster_status_ref"] == (
        "evidence://phase35-runtime/strimzi/kafka-status.json"
    )
    assert result["topic_describe_ref"] == (
        "evidence://phase35-runtime/kafka/topic-describe.json"
    )
    assert result["consumer_group_lag_ref"] == (
        "evidence://phase35-runtime/kafka/lag-summary.json"
    )
    assert result["retry_to_dlq_ref"] == (
        "evidence://phase35-runtime/dlq/retry-transcript.txt"
    )
    assert result["result_consume_ref"] == (
        "evidence://phase35-runtime/results/result-consume.txt"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase35-runtime/bhs/aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase35-runtime/bhs/ledger.jsonl"
    )
    assert result["manual_reviewer_acceptance_ref"] == (
        "evidence://phase35-runtime/review/acceptance.json"
    )
    assert sorted(result["command_transcript_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert summary["status"] == (
        "runtime_dlq_closure_refs_supplied_for_external_review"
    )
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_stale_future_placeholder_mock_and_non_runtime_refs() -> None:
    packet = _valid_packet()
    packet["live_strimzi_cluster_status_refs"]["captured_at"] = (
        "2026-05-22T12:00:00Z"
    )
    packet["topic_describe_list_refs"]["topic_list_ref"] = "<path-to-topic-list>"
    packet["consumer_group_lag_refs"]["lag_summary_ref"] = (
        "mock://phase35-runtime/kafka/lag-summary.json"
    )
    packet["retry_to_dlq_proof_refs"]["retry_transcript_ref"] = (
        "evidence://phase35/source-inspection/retry.txt"
    )
    packet["redaction_scan_refs"]["captured_at"] = "2026-05-24T12:45:00Z"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "live_strimzi_cluster_status_refs.captured_at is stale" in item
        for item in result["rejected"]
    )
    assert "topic_describe_list_refs.topic_list_ref must not be placeholder or TBD" in (
        result["rejected"]
    )
    assert any(
        "consumer_group_lag_refs.lag_summary_ref must not reference" in item
        for item in result["rejected"]
    )
    assert (
        "retry_to_dlq_proof_refs.retry_transcript_ref must reference runtime evidence"
        in result["rejected"]
    )
    assert "redaction_scan_refs.captured_at must not be later than freshness_checked_at" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_missing_required_phase35_runtime_refs() -> None:
    packet = _valid_packet()
    del packet["live_strimzi_cluster_status_refs"]
    del packet["topic_describe_list_refs"]["topic_describe_ref"]
    del packet["consumer_group_lag_refs"]["lag_summary_ref"]
    del packet["retry_to_dlq_proof_refs"]["dlq_consume_ref"]
    del packet["result_consume_proof_refs"]["result_consume_ref"]
    del packet["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del packet["pr_check_refs"]["hosted_ci_check_ref"]
    del packet["manual_review_acceptance_refs"]["acceptance_artifact_ref"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "live_strimzi_cluster_status_refs" in result["missing"]
    assert "topic_describe_list_refs.topic_describe_ref" in result["missing"]
    assert "consumer_group_lag_refs.lag_summary_ref" in result["missing"]
    assert "retry_to_dlq_proof_refs.dlq_consume_ref" in result["missing"]
    assert "result_consume_proof_refs.result_consume_ref" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.hosted_ci_check_ref" in result["missing"]
    assert "manual_review_acceptance_refs.acceptance_artifact_ref" in (
        result["missing"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_bad_runtime_semantics_for_status_lag_retry_result() -> None:
    packet = _valid_packet()
    packet["live_strimzi_cluster_status_refs"]["ready_condition_status"] = False
    packet["live_strimzi_cluster_status_refs"]["observed_runtime_type"] = "redpanda"
    packet["topic_describe_list_refs"]["observed_topics"] = ["translation-jobs"]
    packet["consumer_group_lag_refs"]["consumer_group"] = "other-workers"
    packet["consumer_group_lag_refs"]["lag_during"] = 0
    packet["consumer_group_lag_refs"]["lag_after"] = 3
    packet["retry_to_dlq_proof_refs"]["attempts_observed"] = 1
    packet["retry_to_dlq_proof_refs"]["terminal_failure_observed"] = False
    packet["result_consume_proof_refs"]["consumed_results"] = 1
    packet["result_consume_proof_refs"]["result_consume_verified"] = False

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "live_strimzi_cluster_status_refs.ready_condition_status must be true"
        in result["rejected"]
    )
    assert any("observed_runtime_type" in item for item in result["rejected"])
    assert "topic_describe_list_refs.observed_topics.translation-segments" in (
        result["missing"]
    )
    assert (
        f"consumer_group_lag_refs.consumer_group must be {EXPECTED_CONSUMER_GROUP}"
        in result["rejected"]
    )
    assert "consumer_group_lag_refs.lag_during must be positive" in (
        result["rejected"]
    )
    assert "consumer_group_lag_refs.lag_after must drain to lag_before" in (
        result["rejected"]
    )
    assert (
        "retry_to_dlq_proof_refs.attempts_observed must meet max_retries"
        in result["rejected"]
    )
    assert (
        "retry_to_dlq_proof_refs.terminal_failure_observed must be true"
        in result["rejected"]
    )
    assert (
        "result_consume_proof_refs.consumed_results must cover produced_segments"
        in result["rejected"]
    )
    assert (
        "result_consume_proof_refs.result_consume_verified must be true"
        in result["rejected"]
    )
    assert result["claimable_100"] is False


def test_rejects_overclaims_self_review_and_secret_like_content() -> None:
    packet = _valid_packet()
    packet["official_bhs_score"] = 100
    packet["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["aggregate_ledger_refs"]["aggregate_claims_official_bhs"] = True
    packet["manual_review_acceptance_refs"]["reviewer_id"] = IMPLEMENTER_ID
    packet["manual_review_acceptance_refs"]["candidate_implementer_id"] = (
        IMPLEMENTER_ID
    )
    packet["manual_review_acceptance_refs"]["review_summary"] = (
        "production complete and claimable_100=true"
    )
    packet["command_transcripts_digests"]["items"][0]["transcript_excerpt"] = (
        "token=abc1234567890"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "official_bhs_score must be 0" in result["rejected"]
    assert "claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_claims_official_bhs must be false" in (
        result["rejected"]
    )
    assert (
        "manual_review_acceptance_refs.reviewer_id must not match implementer_id"
        in result["rejected"]
    )
    assert any("production-complete language" in item for item in result["rejected"])
    assert any("secret-like values" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _valid_packet() -> dict:
    packet = deepcopy(_template_payload())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = PACKET_EVIDENCE_STATUS
    packet["freshness_checked_at"] = FRESHNESS_CHECKED_AT
    packet["template_notice"] = (
        "Supplied shape only; local validation does not prove runtime closure "
        "or raise official BHS."
    )
    packet["reviewed_runtime_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/bhs-lowest-33-35-39-40-44",
        "environment_kind": "approved_production_strimzi_kafka",
        "namespace": "edc-translation",
        "strimzi_cluster_name": "edc-translation-prod",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "PHASE-35 Strimzi/Kafka runtime DLQ closure",
    }
    packet["live_strimzi_cluster_status_refs"] = {
        "status": "strimzi_status_refs_supplied",
        "cluster_status_ref": "evidence://phase35-runtime/strimzi/kafka-status.json",
        "cluster_status_sha256": _digest("cluster-status"),
        "kafka_resource_ref": "evidence://phase35-runtime/strimzi/kafka-resource.json",
        "kafka_resource_sha256": _digest("kafka-resource"),
        "bootstrap_service_ref": (
            "evidence://phase35-runtime/strimzi/bootstrap-service.json"
        ),
        "bootstrap_service_sha256": _digest("bootstrap-service"),
        "operator_status_ref": (
            "evidence://phase35-runtime/strimzi/operator-status.json"
        ),
        "operator_status_sha256": _digest("operator-status"),
        "observed_runtime_type": EXPECTED_STRIMZI_RUNTIME_TYPE,
        "observed_cluster_name": "edc-translation-prod",
        "observed_namespace": "edc-translation",
        "observed_bootstrap_service": (
            "edc-translation-prod-kafka-bootstrap.edc-translation.svc:9092"
        ),
        "ready_condition_status": True,
        "kafka_status_observed_generation": 12,
        "kafka_status_replicas": 3,
        "captured_at": "2026-05-24T12:01:00Z",
    }
    packet["topic_describe_list_refs"] = {
        "status": "topic_refs_supplied",
        "topic_list_ref": "evidence://phase35-runtime/kafka/topic-list.json",
        "topic_list_sha256": _digest("topic-list"),
        "topic_describe_ref": "evidence://phase35-runtime/kafka/topic-describe.json",
        "topic_describe_sha256": _digest("topic-describe"),
        "kafkatopic_status_ref": (
            "evidence://phase35-runtime/strimzi/kafkatopic-status.json"
        ),
        "kafkatopic_status_sha256": _digest("kafkatopic-status"),
        "required_topics": list(REQUIRED_TOPICS),
        "observed_topics": list(REQUIRED_TOPICS),
        "observed_partitions": {topic: 3 for topic in REQUIRED_TOPICS},
        "captured_at": "2026-05-24T12:02:00Z",
    }
    packet["consumer_group_lag_refs"] = {
        "status": "lag_refs_supplied",
        "consumer_group": EXPECTED_CONSUMER_GROUP,
        "scale_topic": EXPECTED_FANOUT_TOPIC,
        "lag_before_ref": "evidence://phase35-runtime/kafka/lag-before.json",
        "lag_before_sha256": _digest("lag-before"),
        "lag_during_ref": "evidence://phase35-runtime/kafka/lag-during.json",
        "lag_during_sha256": _digest("lag-during"),
        "lag_after_ref": "evidence://phase35-runtime/kafka/lag-after.json",
        "lag_after_sha256": _digest("lag-after"),
        "lag_summary_ref": "evidence://phase35-runtime/kafka/lag-summary.json",
        "lag_summary_sha256": _digest("lag-summary"),
        "lag_before": 0,
        "lag_during": 24,
        "lag_after": 0,
        "captured_at": "2026-05-24T12:03:00Z",
    }
    packet["retry_to_dlq_proof_refs"] = {
        "status": "retry_dlq_refs_supplied",
        "source_topic": EXPECTED_FANOUT_TOPIC,
        "dlq_topic": EXPECTED_DLQ_TOPIC,
        "retry_policy_ref": "evidence://phase35-runtime/dlq/retry-policy.json",
        "retry_policy_sha256": _digest("retry-policy"),
        "retry_transcript_ref": (
            "evidence://phase35-runtime/dlq/retry-transcript.txt"
        ),
        "retry_transcript_sha256": _digest("retry-transcript"),
        "dlq_consume_ref": "evidence://phase35-runtime/dlq/dlq-consume.txt",
        "dlq_consume_sha256": _digest("dlq-consume"),
        "dead_letter_event_ref": "evidence://phase35-runtime/dlq/dead-letter.json",
        "dead_letter_event_sha256": _digest("dead-letter"),
        "max_retries": 3,
        "attempts_observed": 3,
        "dlq_record_count": 1,
        "terminal_event_type": "translation.dead_letter.recorded",
        "terminal_failure_observed": True,
        "captured_at": "2026-05-24T12:04:00Z",
    }
    packet["result_consume_proof_refs"] = {
        "status": "result_consume_refs_supplied",
        "fanout_topic": EXPECTED_FANOUT_TOPIC,
        "result_topic": EXPECTED_RESULT_TOPIC,
        "produce_transcript_ref": "evidence://phase35-runtime/results/produce.txt",
        "produce_transcript_sha256": _digest("produce"),
        "result_consume_ref": (
            "evidence://phase35-runtime/results/result-consume.txt"
        ),
        "result_consume_sha256": _digest("result-consume"),
        "result_event_ref": "evidence://phase35-runtime/results/result-event.json",
        "result_event_sha256": _digest("result-event"),
        "job_correlation_ref": (
            "evidence://phase35-runtime/results/job-correlation.json"
        ),
        "job_correlation_sha256": _digest("job-correlation"),
        "produced_segments": 2,
        "consumed_results": 2,
        "result_event_type_prefix": "translation.result.",
        "result_consume_verified": True,
        "captured_at": "2026-05-24T12:05:00Z",
    }
    packet["current_commit_range_refs"] = {
        "status": "current_head_refs_supplied",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "repository_remote_ref": "https://github.com/acme/edc-translation",
        "git_status_ref": "evidence://phase35-runtime/git/status.txt",
        "git_status_sha256": _digest("git-status"),
        "evidence_bundle_ref": "evidence://phase35-runtime/bundle/runtime-dlq.json",
        "evidence_bundle_sha256": _digest("bundle"),
        "range_review_ref": "evidence://phase35-runtime/git/range-review.json",
        "captured_at": "2026-05-24T12:06:00Z",
    }
    packet["command_transcripts_digests"] = {
        "status": "transcript_digest_refs_supplied",
        "coverage_manifest_ref": "evidence://phase35-runtime/commands/coverage.json",
        "coverage_manifest_sha256": _digest("coverage"),
        "all_required_commands_present": True,
        "items": [
            _command_item(name, index)
            for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
        ],
    }
    packet["aggregate_ledger_refs"] = {
        "status": "aggregate_refs_supplied",
        "aggregate_breakdown_ref": (
            "evidence://phase35-runtime/bhs/aggregate-breakdown.json"
        ),
        "aggregate_breakdown_sha256": _digest("aggregate-breakdown"),
        "bhs_ledger_ref": "evidence://phase35-runtime/bhs/ledger.jsonl",
        "bhs_ledger_sha256": _digest("ledger"),
        "ledger_integrity_ref": "evidence://phase35-runtime/bhs/ledger-integrity.json",
        "ledger_integrity_sha256": _digest("ledger-integrity"),
        "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-35",
        "strict_bhs_run_ref": "evidence://phase35-runtime/bhs/strict-run.json",
        "strict_bhs_run_sha256": _digest("strict-run"),
        "aggregate_claims_official_bhs": False,
        "aggregate_claims_claimable_100": False,
        "captured_at": "2026-05-24T12:07:00Z",
    }
    packet["pr_check_refs"] = {
        "status": "pr_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/35",
        "hosted_ci_check_ref": "evidence://phase35-runtime/pr/hosted-ci.json",
        "hosted_ci_check_sha256": _digest("hosted-ci"),
        "pr_body_validation_ref": "evidence://phase35-runtime/pr/body.txt",
        "strict_bhk_gate_check_ref": "evidence://phase35-runtime/pr/bhk-gate.txt",
        "review_ref": "evidence://phase35-runtime/pr/review.json",
        "captured_at": "2026-05-24T12:08:00Z",
    }
    packet["manual_review_acceptance_refs"] = {
        "status": "manual_review_acceptance_refs_supplied",
        "reviewer_id": "phase35-independent-reviewer",
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": "evidence://phase35-runtime/review/identity.json",
        "reviewer_identity_sha256": _digest("reviewer-identity"),
        "reviewer_independence_ref": (
            "evidence://phase35-runtime/review/independence.json"
        ),
        "reviewer_independence_sha256": _digest("reviewer-independence"),
        "reviewer_separation_ref": "evidence://phase35-runtime/review/separation.json",
        "reviewer_separation_sha256": _digest("reviewer-separation"),
        "acceptance_artifact_ref": (
            "evidence://phase35-runtime/review/acceptance.json"
        ),
        "acceptance_artifact_sha256": _digest("acceptance"),
        "acceptance_transcript_ref": (
            "evidence://phase35-runtime/review/acceptance.txt"
        ),
        "acceptance_transcript_sha256": _digest("acceptance-transcript"),
        "disproof_attempt_ref": "evidence://phase35-runtime/review/disproof.json",
        "disproof_attempt_sha256": _digest("disproof"),
        "reviewer_accepts_runtime_refs": True,
        "independent": True,
        "no_self_review": True,
        "reviewed_at": "2026-05-24T12:09:00Z",
    }
    packet["redaction_scan_refs"] = {
        "status": "redaction_scan_refs_supplied",
        "redaction_scan_ref": "evidence://phase35-runtime/redaction/scan.json",
        "redaction_scan_sha256": _digest("redaction-scan"),
        "scanned_refs": [
            "evidence://phase35-runtime/bundle/runtime-dlq.json",
            "evidence://phase35-runtime/review/acceptance.json",
        ],
        "scan_result": "clean",
        "no_credentials_or_secret_values": True,
        "reviewed_redaction": True,
        "captured_at": "2026-05-24T12:10:00Z",
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase35_bhs_100_claimed": False,
        "production_or_live_evidence_claimed": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "helper_verifies_artifact_existence": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "reject_template_as_evidence": True,
        "reject_placeholders_as_evidence": True,
        "reject_mock_non_runtime_evidence": True,
        "require_manual_reviewer_acceptance": True,
    }
    packet["remaining_blockers"] = (
        phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_blockers()
    )
    return packet


def _command_item(name: str, index: int) -> dict:
    return {
        "name": name,
        "command_ref": f"evidence://phase35-runtime/commands/{name}.json",
        "command_sha256": _digest(f"{name}-command-{index}"),
        "transcript_ref": f"evidence://phase35-runtime/transcripts/{name}.txt",
        "transcript_sha256": _digest(f"{name}-transcript-{index}"),
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T12:06:30Z",
    }
