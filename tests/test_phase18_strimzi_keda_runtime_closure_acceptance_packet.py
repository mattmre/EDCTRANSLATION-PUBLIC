from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

from edc_translation.phase18_strimzi_keda_runtime_closure_acceptance_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    EXPECTED_CONSUMER_GROUP,
    EXPECTED_DLQ_TOPIC,
    EXPECTED_KEDA_ENV_VAR,
    EXPECTED_SCALE_TOPIC,
    EXPECTED_STRIMZI_ENV_VAR,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    REQUIRED_TOPICS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase18_strimzi_keda_runtime_closure_acceptance_packet_template,
    phase18_strimzi_keda_runtime_closure_acceptance_packet_blockers,
    phase18_strimzi_keda_runtime_closure_acceptance_packet_contract,
    phase18_strimzi_keda_runtime_closure_acceptance_packet_summary,
    validate_phase18_strimzi_keda_runtime_closure_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase18-strimzi-keda-runtime-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase18"
CLUSTER_UID = "cluster-uid-phase18-prod-01"
KAFKA_CLUSTER_UID = "kafka-uid-phase18-prod-01"
NAMESPACE = "edc-translation"
WORKER_DEPLOYMENT = "edc-translation-worker"


def test_runtime_closure_contract_is_fail_closed_and_cross_bound() -> None:
    contract = phase18_strimzi_keda_runtime_closure_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_local_bhs_score_context"] == CURRENT_LOCAL_BHS_SCORE_CONTEXT
    assert contract["required_topics"] == list(REQUIRED_TOPICS)
    assert contract["expected_consumer_group"] == EXPECTED_CONSUMER_GROUP
    assert contract["expected_scale_topic"] == EXPECTED_SCALE_TOPIC
    assert contract["expected_dlq_topic"] == EXPECTED_DLQ_TOPIC
    assert contract["expected_strimzi_env_var"] == EXPECTED_STRIMZI_ENV_VAR
    assert contract["expected_keda_env_var"] == EXPECTED_KEDA_ENV_VAR
    assert contract["required_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_strimzi_keda_cross_binding"] is True
    assert contract["requires_lag_threshold_and_drain_proof_refs"] is True
    assert contract["requires_scale_out_scale_in_runtime_refs"] is True
    assert contract["requires_dlq_runtime_binding_refs"] is True
    assert contract["requires_independent_reviewer_refs"] is True
    assert contract["rejects_score_100_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase18_strimzi_keda_runtime_closure_acceptance_packet_blockers()
    )


def test_runtime_closure_template_file_is_valid_non_evidence() -> None:
    result = load_phase18_strimzi_keda_runtime_closure_acceptance_packet_template(
        TEMPLATE
    )

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_runtime_closure_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_synthetic_runtime_closure_packet_validates_shape_only() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = phase18_strimzi_keda_runtime_closure_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_runtime_closure_refs_complete"] is True
    assert result["validated_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["environment_kind"] == "approved_production_strimzi_keda"
    assert result["cluster_uid"] == CLUSTER_UID
    assert result["namespace"] == NAMESPACE
    assert result["kafka_cluster_name"] == "edc-translation-prod"
    assert result["scale_topic"] == EXPECTED_SCALE_TOPIC
    assert result["keda_scaledobject_ref"] == (
        "evidence://phase18-runtime/keda/scaledobject-status.json"
    )
    assert result["scale_out_ref"] == (
        "evidence://phase18-runtime/scale/scale-out.json"
    )
    assert result["scale_in_ref"] == "evidence://phase18-runtime/scale/scale-in.json"
    assert result["dlq_binding_ref"] == (
        "evidence://phase18-runtime/dlq/binding.json"
    )
    assert result["strict_bhs_run_ref"] == (
        "evidence://phase18-runtime/bhs/strict-run.json"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/18"
    assert sorted(result["command_transcript_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["production_completion_claimed"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert summary["status"] == "runtime_closure_refs_supplied_for_external_review"
    assert summary["claimable_100"] is False


def test_runtime_closure_rejects_cross_binding_drift() -> None:
    packet = _valid_packet()
    packet["runtime_correlation"]["cluster_uid"] = "wrong-cluster"
    packet["runtime_correlation"]["keda_trigger_topic"] = "translation-jobs"
    packet["runtime_correlation"]["keda_trigger_consumer_group"] = "other-group"
    packet["runtime_correlation"]["dlq_binding_matches_runtime"] = False
    packet["keda_scaledobject_runtime"]["trigger_topic"] = "translation-jobs"
    packet["scale_cycle_runtime"]["scale_target_name"] = "other-worker"
    packet["dlq_runtime_binding"]["dlq_topic"] = "translation-results"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_correlation.cluster_uid must match the corresponding runtime section"
        in result["rejected"]
    )
    assert (
        "runtime_correlation.keda_trigger_consumer_group must match the corresponding runtime section"
        in result["rejected"]
    )
    assert "runtime_correlation.dlq_binding_matches_runtime must be true" in (
        result["rejected"]
    )
    assert (
        f"keda_scaledobject_runtime.trigger_topic must be {EXPECTED_SCALE_TOPIC}"
        in result["rejected"]
    )
    assert "scale_cycle_runtime.scale_target_name must match KEDA target" in (
        result["rejected"]
    )
    assert f"dlq_runtime_binding.dlq_topic must be {EXPECTED_DLQ_TOPIC}" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_runtime_closure_rejects_lag_scale_and_keda_metric_gaps() -> None:
    packet = _valid_packet()
    packet["kafka_lag_runtime"]["lag_during"] = 1
    packet["kafka_lag_runtime"]["lag_threshold"] = 10
    packet["kafka_lag_runtime"]["lag_after"] = 3
    packet["kafka_lag_runtime"]["threshold_crossed"] = False
    packet["scale_cycle_runtime"]["replicas_during"] = 1
    packet["scale_cycle_runtime"]["scale_in_observed"] = False
    packet["keda_scaledobject_runtime"]["fallback_or_paused"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "kafka_lag_runtime.lag_during must meet or exceed lag_threshold" in (
        result["rejected"]
    )
    assert "kafka_lag_runtime.lag_after must drain to lag_before or lower" in (
        result["rejected"]
    )
    assert "kafka_lag_runtime.threshold_crossed must be true" in result["rejected"]
    assert "scale_cycle_runtime.replicas_during must exceed replicas_before" in (
        result["rejected"]
    )
    assert "scale_cycle_runtime.scale_in_observed must be true" in result["rejected"]
    assert "keda_scaledobject_runtime.fallback_or_paused must be false" in (
        result["rejected"]
    )
    assert result["claimable_100"] is False


def test_runtime_closure_rejects_missing_commands_bad_digest_and_local_refs() -> None:
    packet = _valid_packet()
    packet["command_transcripts_digests"]["items"] = [
        item
        for item in packet["command_transcripts_digests"]["items"]
        if item["name"] != "keda_scale_in"
    ]
    packet["production_runtime_identity"]["cluster_context_ref"] = (
        "http://localhost:8080/cluster"
    )
    packet["keda_scaledobject_runtime"]["scaledobject_status_sha256"] = "bad"
    packet["redaction_scan_refs"]["scanned_refs"] = ["mock://runtime-packet.json"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "command_transcripts_digests.items.keda_scale_in" in result["missing"]
    assert any(
        "production_runtime_identity.cluster_context_ref must not reference" in item
        for item in result["rejected"]
    )
    assert (
        "keda_scaledobject_runtime.scaledobject_status_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )
    assert any(
        "redaction_scan_refs.scanned_refs[0] must not reference" in item
        for item in result["rejected"]
    )


def test_runtime_closure_rejects_production_completion_overclaims() -> None:
    packet = _valid_packet()
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["production_completion_claimed"] = True
    packet["production_closure_refs"]["closure_review_status"] = "approved"
    packet["production_closure_refs"]["production_completion_claimed"] = True
    packet["independent_review_refs"]["acceptance_status"] = "approved"
    packet["independent_review_refs"]["reviewer_id"] = IMPLEMENTER_ID
    packet["independent_review_refs"]["candidate_implementer_id"] = IMPLEMENTER_ID
    packet["production_closure_refs"]["review_summary"] = (
        "production complete score100 claimable_100=true"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.production_completion_claimed must be false" in (
        result["rejected"]
    )
    assert "production_closure_refs.closure_review_status must be nonclaiming" in (
        result["rejected"]
    )
    assert "production_closure_refs.production_completion_claimed must be false" in (
        result["rejected"]
    )
    assert "independent_review_refs.acceptance_status must be nonclaiming" in (
        result["rejected"]
    )
    assert "independent_review_refs.reviewer_id must differ from candidate" in (
        result["rejected"]
    )
    assert any("production-complete claims" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase18_strimzi_keda_runtime_closure_acceptance_packet(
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
    packet["evidence_status"] = "local_runtime_closure_acceptance_shape_only"
    packet["template_notice"] = (
        "Supplied shape only; local validation does not prove production "
        "runtime closure or raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/phase18-runtime-closure",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "PHASE-18 Strimzi/KEDA runtime closure shape",
    }
    packet["production_runtime_identity"] = {
        "environment_kind": "approved_production_strimzi_keda",
        "cluster_context_ref": "evidence://phase18-runtime/cluster/context.json",
        "cluster_context_sha256": _digest("cluster-context"),
        "cluster_uid": CLUSTER_UID,
        "cluster_uid_ref": "evidence://phase18-runtime/cluster/uid.json",
        "cluster_uid_sha256": _digest("cluster-uid"),
        "namespace": NAMESPACE,
        "namespace_ref": "evidence://phase18-runtime/cluster/namespace.json",
        "namespace_sha256": _digest("namespace"),
        "strimzi_operator_ref": (
            "evidence://phase18-runtime/cluster/strimzi-operator.json"
        ),
        "strimzi_operator_sha256": _digest("strimzi-operator"),
        "keda_operator_ref": "evidence://phase18-runtime/cluster/keda-operator.json",
        "keda_operator_sha256": _digest("keda-operator"),
        "approved_cluster": True,
        "no_cross_environment_refs": True,
    }
    packet["strimzi_topic_runtime"] = {
        "kafka_cluster_name": "edc-translation-prod",
        "kafka_cluster_uid": KAFKA_CLUSTER_UID,
        "kafka_status_ref": "evidence://phase18-runtime/strimzi/kafka-status.json",
        "kafka_status_sha256": _digest("kafka-status"),
        "kafkatopic_status_ref": (
            "evidence://phase18-runtime/strimzi/kafkatopic-status.json"
        ),
        "kafkatopic_status_sha256": _digest("kafkatopic-status"),
        "topic_creation_transcript_ref": (
            "evidence://phase18-runtime/strimzi/topic-create.txt"
        ),
        "topic_creation_transcript_sha256": _digest("topic-create"),
        "topic_list_ref": "evidence://phase18-runtime/strimzi/topic-list.json",
        "topic_list_sha256": _digest("topic-list"),
        "required_topics": list(REQUIRED_TOPICS),
        "observed_topics": list(REQUIRED_TOPICS),
        "scale_topic": EXPECTED_SCALE_TOPIC,
        "dlq_topic": EXPECTED_DLQ_TOPIC,
        "topic_uids_ref": "evidence://phase18-runtime/strimzi/topic-uids.json",
        "topic_uids_sha256": _digest("topic-uids"),
    }
    packet["kafka_lag_runtime"] = {
        "consumer_group": EXPECTED_CONSUMER_GROUP,
        "scale_topic": EXPECTED_SCALE_TOPIC,
        "lag_threshold": 10,
        "lag_before": 0,
        "lag_during": 42,
        "lag_after": 0,
        "lag_before_ref": "evidence://phase18-runtime/lag/before.json",
        "lag_before_sha256": _digest("lag-before"),
        "lag_during_ref": "evidence://phase18-runtime/lag/during.json",
        "lag_during_sha256": _digest("lag-during"),
        "lag_after_ref": "evidence://phase18-runtime/lag/after.json",
        "lag_after_sha256": _digest("lag-after"),
        "lag_summary_ref": "evidence://phase18-runtime/lag/summary.json",
        "lag_summary_sha256": _digest("lag-summary"),
        "threshold_crossed": True,
        "lag_drained": True,
    }
    packet["keda_scaledobject_runtime"] = {
        "scaledobject_name": "edc-translation-worker",
        "scaledobject_namespace": NAMESPACE,
        "trigger_type": "kafka",
        "trigger_topic": EXPECTED_SCALE_TOPIC,
        "trigger_consumer_group": EXPECTED_CONSUMER_GROUP,
        "lag_threshold": 10,
        "min_replicas": 1,
        "max_replicas": 5,
        "scale_target_kind": "Deployment",
        "scale_target_name": WORKER_DEPLOYMENT,
        "scaledobject_status_ref": (
            "evidence://phase18-runtime/keda/scaledobject-status.json"
        ),
        "scaledobject_status_sha256": _digest("scaledobject-status"),
        "scaledobject_events_ref": (
            "evidence://phase18-runtime/keda/scaledobject-events.json"
        ),
        "scaledobject_events_sha256": _digest("scaledobject-events"),
        "scaler_metrics_ref": "evidence://phase18-runtime/keda/scaler-metrics.json",
        "scaler_metrics_sha256": _digest("scaler-metrics"),
        "keda_operator_version_ref": (
            "evidence://phase18-runtime/keda/operator-version.txt"
        ),
        "keda_operator_version_sha256": _digest("operator-version"),
        "fallback_or_paused": False,
    }
    packet["scale_cycle_runtime"] = {
        "scale_target_name": WORKER_DEPLOYMENT,
        "min_replicas": 1,
        "max_replicas": 5,
        "replicas_before": 1,
        "replicas_during": 4,
        "replicas_after": 1,
        "scale_out_observed": True,
        "scale_in_observed": True,
        "scale_out_ref": "evidence://phase18-runtime/scale/scale-out.json",
        "scale_out_sha256": _digest("scale-out"),
        "scale_in_ref": "evidence://phase18-runtime/scale/scale-in.json",
        "scale_in_sha256": _digest("scale-in"),
        "replica_history_ref": "evidence://phase18-runtime/scale/history.json",
        "replica_history_sha256": _digest("replica-history"),
        "deployment_status_ref": "evidence://phase18-runtime/scale/deployment.json",
        "deployment_status_sha256": _digest("deployment-status"),
    }
    packet["dlq_runtime_binding"] = {
        "dlq_topic": EXPECTED_DLQ_TOPIC,
        "dlq_topic_ref": "evidence://phase18-runtime/dlq/topic.json",
        "dlq_topic_sha256": _digest("dlq-topic"),
        "dlq_binding_ref": "evidence://phase18-runtime/dlq/binding.json",
        "dlq_binding_sha256": _digest("dlq-binding"),
        "dlq_consume_ref": "evidence://phase18-runtime/dlq/consume.txt",
        "dlq_consume_sha256": _digest("dlq-consume"),
        "dead_letter_event_ref": "evidence://phase18-runtime/dlq/dead-letter.json",
        "dead_letter_event_sha256": _digest("dead-letter"),
        "terminal_message_observed": True,
        "dlq_record_count": 2,
        "dlq_binding_verified": True,
    }
    packet["runtime_correlation"] = {
        "cluster_uid": CLUSTER_UID,
        "kafka_cluster_uid": KAFKA_CLUSTER_UID,
        "namespace": NAMESPACE,
        "strimzi_scale_topic": EXPECTED_SCALE_TOPIC,
        "keda_trigger_topic": EXPECTED_SCALE_TOPIC,
        "keda_trigger_consumer_group": EXPECTED_CONSUMER_GROUP,
        "worker_deployment": WORKER_DEPLOYMENT,
        "dlq_topic": EXPECTED_DLQ_TOPIC,
        "correlation_matrix_ref": (
            "evidence://phase18-runtime/correlation/matrix.json"
        ),
        "correlation_matrix_sha256": _digest("correlation-matrix"),
        "correlation_review_ref": (
            "evidence://phase18-runtime/correlation/review.json"
        ),
        "correlation_review_sha256": _digest("correlation-review"),
        "bindings_match_current_cluster": True,
        "trigger_matches_strimzi_topic": True,
        "worker_consumes_scale_topic": True,
        "dlq_binding_matches_runtime": True,
        "no_cross_environment_refs": True,
    }
    packet["production_closure_refs"] = {
        "strimzi_evidence_class": "strimzi-kafka",
        "strimzi_env_var": EXPECTED_STRIMZI_ENV_VAR,
        "strimzi_artifact_ref": (
            "evidence://phase18-runtime/closure/strimzi-artifact.json"
        ),
        "strimzi_artifact_sha256": _digest("strimzi-artifact"),
        "strimzi_review_ref": (
            "evidence://phase18-runtime/closure/strimzi-review.json"
        ),
        "strimzi_review_sha256": _digest("strimzi-review"),
        "keda_evidence_class": "keda-scaling",
        "keda_env_var": EXPECTED_KEDA_ENV_VAR,
        "keda_artifact_ref": (
            "evidence://phase18-runtime/closure/keda-artifact.json"
        ),
        "keda_artifact_sha256": _digest("keda-artifact"),
        "keda_review_ref": "evidence://phase18-runtime/closure/keda-review.json",
        "keda_review_sha256": _digest("keda-review"),
        "strict_bhs_run_ref": "evidence://phase18-runtime/bhs/strict-run.json",
        "strict_bhs_run_sha256": _digest("strict-run"),
        "aggregate_breakdown_ref": (
            "evidence://phase18-runtime/bhs/aggregate-breakdown.json"
        ),
        "aggregate_breakdown_sha256": _digest("aggregate-breakdown"),
        "bhs_ledger_ref": "evidence://phase18-runtime/bhs/ledger.jsonl",
        "bhs_ledger_sha256": _digest("ledger"),
        "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-18",
        "pr_ref": "https://github.com/acme/edc-translation/pull/18",
        "hosted_ci_check_ref": "evidence://phase18-runtime/pr/checks.json",
        "hosted_ci_check_sha256": _digest("hosted-ci"),
        "closure_review_status": "external_review_pending",
        "production_completion_claimed": False,
        "closure_decision_claims_official_bhs": False,
        "closure_decision_claims_claimable_100": False,
    }
    packet["command_transcripts_digests"] = {
        "items": [
            _command_item(name, index)
            for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
        ],
        "coverage_manifest_ref": "evidence://phase18-runtime/commands/coverage.json",
        "coverage_manifest_sha256": _digest("command-coverage"),
        "all_required_commands_present": True,
    }
    packet["redaction_scan_refs"] = {
        "redaction_scan_ref": "evidence://phase18-runtime/redaction/scan.json",
        "redaction_scan_sha256": _digest("redaction-scan"),
        "scanned_refs": [
            "evidence://phase18-runtime/packet/runtime-closure.json",
            "evidence://phase18-runtime/bundle/runtime-closure-bundle.json",
        ],
        "scan_result": "clean",
        "no_credentials_or_secret_values": True,
        "scanner_version": "redaction-scan-2026.05",
        "review_ref": "evidence://phase18-runtime/redaction/review.json",
        "review_sha256": _digest("redaction-review"),
    }
    packet["independent_review_refs"] = {
        "reviewer_id": "phase18-runtime-closure-reviewer",
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": "evidence://phase18-runtime/review/identity.json",
        "reviewer_identity_sha256": _digest("reviewer-identity"),
        "reviewer_independence_ref": (
            "evidence://phase18-runtime/review/independence.json"
        ),
        "reviewer_independence_sha256": _digest("reviewer-independence"),
        "reviewer_separation_ref": (
            "evidence://phase18-runtime/review/separation.json"
        ),
        "reviewer_separation_sha256": _digest("reviewer-separation"),
        "review_artifact_ref": "evidence://phase18-runtime/review/artifact.json",
        "review_artifact_sha256": _digest("review-artifact"),
        "review_transcript_ref": "evidence://phase18-runtime/review/transcript.txt",
        "review_transcript_sha256": _digest("review-transcript"),
        "disproof_attempt_ref": "evidence://phase18-runtime/review/disproof.json",
        "disproof_attempt_sha256": _digest("disproof"),
        "acceptance_status": "external_review_pending",
        "reviewed_at": "2026-05-24T12:20:00Z",
        "independent": True,
        "no_self_review": True,
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_bhs_claimed": False,
        "phase18_bhs_100_claimed": False,
        "production_completion_claimed": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "helper_verifies_artifact_existence": False,
        "template_is_evidence": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "real_reviewed_runtime_closure_complete": False,
        "official_score_authority_attached": False,
    }
    packet["remaining_blockers"] = (
        phase18_strimzi_keda_runtime_closure_acceptance_packet_blockers()
    )
    return packet


def _command_item(name: str, index: int) -> dict:
    return {
        "name": name,
        "command_ref": f"evidence://phase18-runtime/commands/{name}.json",
        "command_sha256": _digest(f"{name}-command-{index}"),
        "transcript_ref": f"evidence://phase18-runtime/transcripts/{name}.txt",
        "transcript_sha256": _digest(f"{name}-transcript-{index}"),
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
    }
