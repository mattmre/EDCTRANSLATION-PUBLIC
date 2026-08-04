from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

from edc_translation.strimzi_keda_live_readiness_acceptance_packet import (
    EXPECTED_CONSUMER_GROUP,
    EXPECTED_DLQ_TOPIC,
    EXPECTED_SCALE_TOPIC,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    REQUIRED_TOPICS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_strimzi_keda_live_readiness_acceptance_packet_template,
    phase18_strimzi_keda_live_readiness_acceptance_packet_blockers,
    strimzi_keda_live_readiness_acceptance_packet_contract,
    strimzi_keda_live_readiness_acceptance_packet_summary,
    validate_strimzi_keda_live_readiness_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "strimzi-keda-live-readiness-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase18"


def test_contract_metadata_is_fail_closed_and_nonclaiming() -> None:
    contract = strimzi_keda_live_readiness_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_topics"] == list(REQUIRED_TOPICS)
    assert contract["expected_consumer_group"] == EXPECTED_CONSUMER_GROUP
    assert contract["expected_scale_topic"] == EXPECTED_SCALE_TOPIC
    assert contract["expected_dlq_topic"] == EXPECTED_DLQ_TOPIC
    assert contract["required_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_real_reviewed_live_topic_creation"] is True
    assert contract["requires_real_reviewed_keda_scaledobject_status_events"] is True
    assert contract["requires_real_reviewed_scale_out_scale_in"] is True
    assert contract["requires_real_reviewed_dlq_topic_binding"] is True
    assert contract["requires_cluster_identity"] is True
    assert contract["requires_command_transcripts_digests"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_current_commit_range_refs"] is True
    assert contract["requires_independent_review_artifacts"] is True
    assert contract["rejects_invalid_topic_dlq_lag_scale_fields"] is True
    assert contract["rejects_score_100_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase18_strimzi_keda_live_readiness_acceptance_packet_blockers()
    )


def test_template_file_validates_as_non_evidence() -> None:
    result = load_strimzi_keda_live_readiness_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_live_readiness_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_synthetic_complete_packet_validates_shape_only() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = strimzi_keda_live_readiness_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_live_readiness_refs_complete"] is True
    assert result["validated_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["cluster_context_ref"] == "evidence://phase18-live/cluster/context.json"
    assert result["topic_creation_ref"] == (
        "evidence://phase18-live/topics/topic-create.txt"
    )
    assert result["consumer_group_lag_ref"] == (
        "evidence://phase18-live/lag/lag-summary.json"
    )
    assert result["keda_scaledobject_status_ref"] == (
        "evidence://phase18-live/keda/scaledobject-status.json"
    )
    assert result["scale_out_ref"] == "evidence://phase18-live/scale/scale-out.json"
    assert result["scale_in_ref"] == "evidence://phase18-live/scale/scale-in.json"
    assert result["dlq_binding_ref"] == "evidence://phase18-live/dlq/dlq-binding.json"
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase18-live/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase18-live/ledger/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/21"
    assert result["reviewer_id"] == "phase18-live-readiness-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_external_live_readiness_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_stale_and_mismatched_commit_bindings() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_commit_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["current_commit_range_refs"]["current_head_sha"] = stale_sha
    packet["current_commit_range_refs"]["current_commit_range"] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "current_commit_range_refs.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "current_commit_range_refs.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_placeholder_local_mock_and_dev_proof() -> None:
    packet = _valid_packet()
    packet["live_topic_creation_refs"]["topic_creation_transcript_ref"] = (
        "<replace-me-topic-transcript>"
    )
    packet["cluster_identity_refs"]["cluster_context_ref"] = (
        "http://localhost:8080/api/cluster"
    )
    packet["keda_scaledobject_refs"]["scaledobject_events_ref"] = (
        "evidence://phase18-live/dev/keda-events.json"
    )
    packet["scale_activity_refs"]["scale_out_ref"] = "mock://scale-out"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "live_topic_creation_refs.topic_creation_transcript_ref must reference a real current artifact"
        in item
        for item in result["rejected"]
    )
    assert any(
        "cluster_identity_refs.cluster_context_ref must not reference" in item
        for item in result["rejected"]
    )
    assert any(
        "keda_scaledobject_refs.scaledobject_events_ref must not reference" in item
        for item in result["rejected"]
    )
    assert any(
        "scale_activity_refs.scale_out_ref must not reference" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_missing_evidence_families() -> None:
    packet = _valid_packet()
    del packet["live_topic_creation_refs"]
    del packet["consumer_group_lag_refs"]["lag_summary_ref"]
    del packet["keda_scaledobject_refs"]
    del packet["scale_activity_refs"]
    del packet["dlq_topic_binding_refs"]["dlq_binding_ref"]
    del packet["independent_review_refs"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "live_topic_creation_refs" in result["missing"]
    assert "consumer_group_lag_refs.lag_summary_ref" in result["missing"]
    assert "keda_scaledobject_refs" in result["missing"]
    assert "scale_activity_refs" in result["missing"]
    assert "dlq_topic_binding_refs.dlq_binding_ref" in result["missing"]
    assert "independent_review_refs" in result["missing"]
    for family in (
        "live_topic_creation",
        "consumer_group_lag",
        "keda_scaledobject_status_events",
        "scale_out_scale_in",
        "dlq_topic_binding",
        "independent_review",
    ):
        assert f"evidence_family.{family}" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_invalid_topic_dlq_lag_and_scale_fields() -> None:
    packet = _valid_packet()
    packet["live_topic_creation_refs"]["observed_topics"] = ["translation-jobs"]
    packet["consumer_group_lag_refs"]["consumer_group"] = "wrong-group"
    packet["consumer_group_lag_refs"]["scale_topic"] = "translation-jobs"
    packet["consumer_group_lag_refs"]["lag_during"] = 0
    packet["consumer_group_lag_refs"]["lag_after"] = 5
    packet["consumer_group_lag_refs"]["threshold_crossed"] = False
    packet["scale_activity_refs"]["max_replicas"] = 1
    packet["scale_activity_refs"]["replicas_during"] = 1
    packet["scale_activity_refs"]["scale_in_observed"] = False
    packet["dlq_topic_binding_refs"]["dlq_topic"] = "translation-results"
    packet["dlq_topic_binding_refs"]["dlq_record_count"] = 0
    packet["keda_scaledobject_refs"]["trigger_type"] = "postgresql"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "live_topic_creation_refs.observed_topics.translation-segments" in (
        result["missing"]
    )
    assert f"consumer_group_lag_refs.consumer_group must be {EXPECTED_CONSUMER_GROUP}" in (
        result["rejected"]
    )
    assert f"consumer_group_lag_refs.scale_topic must be {EXPECTED_SCALE_TOPIC}" in (
        result["rejected"]
    )
    assert "consumer_group_lag_refs.lag_during must be positive" in result["rejected"]
    assert "consumer_group_lag_refs.lag_after must drain to lag_before or lower" in (
        result["rejected"]
    )
    assert "consumer_group_lag_refs.threshold_crossed must be true" in (
        result["rejected"]
    )
    assert "scale_activity_refs.max_replicas must exceed min_replicas" in (
        result["rejected"]
    )
    assert "scale_activity_refs.replicas_during must exceed replicas_before" in (
        result["rejected"]
    )
    assert "scale_activity_refs.scale_in_observed must be true" in result["rejected"]
    assert f"dlq_topic_binding_refs.dlq_topic must be {EXPECTED_DLQ_TOPIC}" in (
        result["rejected"]
    )
    assert "dlq_topic_binding_refs.dlq_record_count must be positive" in (
        result["rejected"]
    )
    assert "keda_scaledobject_refs.trigger_type must be kafka" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_score_100_and_claimable_overclaim() -> None:
    packet = _valid_packet()
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["claimable_bhs_100"] = True
    packet["claimability_guardrails"]["real_reviewed_live_readiness_complete"] = True
    packet["aggregate_ledger_refs"]["aggregate_claims_claimable_100"] = True
    packet["independent_review_refs"]["acceptance_status"] = "approved"
    packet["independent_review_refs"]["review_summary"] = (
        "live readiness complete score100 claimable_100=true"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.real_reviewed_live_readiness_complete must be false"
        in result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_claims_claimable_100 must be false" in (
        result["rejected"]
    )
    assert "independent_review_refs.acceptance_status must be nonclaiming" in (
        result["rejected"]
    )
    assert any("score100" in item or "claimable" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_strimzi_keda_live_readiness_acceptance_packet(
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
    packet["evidence_status"] = "local_live_readiness_acceptance_shape_only"
    packet["template_notice"] = (
        "Supplied shape only; local validation does not prove live readiness "
        "or raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/bhs-lowest-36-41-18-19-20",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "PHASE-18 Strimzi/KEDA live-readiness acceptance shape",
    }
    packet["cluster_identity_refs"] = {
        "environment_kind": "approved_staging_strimzi_keda",
        "cluster_context_ref": "evidence://phase18-live/cluster/context.json",
        "cluster_context_sha256": _digest("cluster-context"),
        "cluster_uid_ref": "evidence://phase18-live/cluster/uid.json",
        "cluster_uid_sha256": _digest("cluster-uid"),
        "namespace_ref": "evidence://phase18-live/cluster/namespace.json",
        "namespace_sha256": _digest("namespace"),
        "strimzi_operator_ref": "evidence://phase18-live/cluster/strimzi-operator.json",
        "strimzi_operator_sha256": _digest("strimzi-operator"),
        "keda_operator_ref": "evidence://phase18-live/cluster/keda-operator.json",
        "keda_operator_sha256": _digest("keda-operator"),
        "approved_cluster": True,
    }
    packet["live_topic_creation_refs"] = {
        "topic_creation_command_ref": "evidence://phase18-live/topics/topic-create-command.json",
        "topic_creation_transcript_ref": "evidence://phase18-live/topics/topic-create.txt",
        "topic_creation_transcript_sha256": _digest("topic-create"),
        "topic_list_ref": "evidence://phase18-live/topics/topic-list.json",
        "topic_list_sha256": _digest("topic-list"),
        "kafkatopic_manifest_ref": "evidence://phase18-live/topics/kafkatopics.yaml",
        "kafkatopic_manifest_sha256": _digest("kafkatopics"),
        "topic_creation_review_ref": "evidence://phase18-live/topics/topic-review.json",
        "topic_creation_review_sha256": _digest("topic-review"),
        "required_topics": list(REQUIRED_TOPICS),
        "observed_topics": list(REQUIRED_TOPICS),
        "real_live_topic_creation_observed": True,
    }
    packet["consumer_group_lag_refs"] = {
        "consumer_group": EXPECTED_CONSUMER_GROUP,
        "scale_topic": EXPECTED_SCALE_TOPIC,
        "lag_before_ref": "evidence://phase18-live/lag/lag-before.json",
        "lag_before_sha256": _digest("lag-before"),
        "lag_during_ref": "evidence://phase18-live/lag/lag-during.json",
        "lag_during_sha256": _digest("lag-during"),
        "lag_after_ref": "evidence://phase18-live/lag/lag-after.json",
        "lag_after_sha256": _digest("lag-after"),
        "lag_summary_ref": "evidence://phase18-live/lag/lag-summary.json",
        "lag_summary_sha256": _digest("lag-summary"),
        "lag_before": 0,
        "lag_during": 25,
        "lag_after": 0,
        "threshold_crossed": True,
        "lag_drained": True,
    }
    packet["keda_scaledobject_refs"] = {
        "scaledobject_name": "edc-translation-worker",
        "trigger_type": "kafka",
        "scaledobject_status_ref": "evidence://phase18-live/keda/scaledobject-status.json",
        "scaledobject_status_sha256": _digest("scaledobject-status"),
        "scaledobject_events_ref": "evidence://phase18-live/keda/scaledobject-events.json",
        "scaledobject_events_sha256": _digest("scaledobject-events"),
        "scaler_metrics_ref": "evidence://phase18-live/keda/scaler-metrics.json",
        "scaler_metrics_sha256": _digest("scaler-metrics"),
        "keda_operator_version_ref": "evidence://phase18-live/keda/operator-version.txt",
        "keda_operator_version_sha256": _digest("operator-version"),
        "kafka_trigger_confirmed": True,
    }
    packet["scale_activity_refs"] = {
        "scale_target_ref": "evidence://phase18-live/scale/target.json",
        "scale_out_ref": "evidence://phase18-live/scale/scale-out.json",
        "scale_out_sha256": _digest("scale-out"),
        "scale_in_ref": "evidence://phase18-live/scale/scale-in.json",
        "scale_in_sha256": _digest("scale-in"),
        "replica_history_ref": "evidence://phase18-live/scale/replica-history.json",
        "replica_history_sha256": _digest("replica-history"),
        "min_replicas": 1,
        "max_replicas": 5,
        "replicas_before": 1,
        "replicas_during": 4,
        "replicas_after": 1,
        "scale_out_observed": True,
        "scale_in_observed": True,
    }
    packet["dlq_topic_binding_refs"] = {
        "dlq_topic": EXPECTED_DLQ_TOPIC,
        "dlq_topic_ref": "evidence://phase18-live/dlq/dlq-topic.json",
        "dlq_topic_sha256": _digest("dlq-topic"),
        "dlq_binding_ref": "evidence://phase18-live/dlq/dlq-binding.json",
        "dlq_binding_sha256": _digest("dlq-binding"),
        "dlq_consume_ref": "evidence://phase18-live/dlq/dlq-consume.txt",
        "dlq_consume_sha256": _digest("dlq-consume"),
        "dead_letter_event_ref": "evidence://phase18-live/dlq/dead-letter-event.json",
        "dead_letter_event_sha256": _digest("dead-letter-event"),
        "terminal_message_observed": True,
        "dlq_record_count": 1,
    }
    packet["current_commit_range_refs"] = {
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "git_status_ref": "evidence://phase18-live/git/status.txt",
        "git_status_sha256": _digest("git-status"),
        "evidence_bundle_ref": "evidence://phase18-live/bundle/live-readiness.json",
        "evidence_bundle_sha256": _digest("evidence-bundle"),
        "range_review_ref": "evidence://phase18-live/git/range-review.json",
        "range_review_sha256": _digest("range-review"),
        "refs_bind_current_commit": True,
    }
    packet["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": "evidence://phase18-live/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": _digest("aggregate"),
        "bhs_ledger_ref": "evidence://phase18-live/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("ledger"),
        "ledger_delta_ref": "evidence://phase18-live/ledger/delta.json",
        "ledger_delta_sha256": _digest("ledger-delta"),
        "phase_scorecard_ref": "evidence://phase18-live/scorecard/phase18.json",
        "strict_bhs_run_ref": "evidence://phase18-live/bhs-run/strict-manifest.json",
        "aggregate_claims_official_bhs": False,
        "aggregate_claims_claimable_100": False,
        "refs_bind_current_commit": True,
    }
    packet["pr_check_refs"] = {
        "pr_ref": "https://github.com/acme/edc-translation/pull/21",
        "hosted_ci_check_ref": "evidence://phase18-live/pr/hosted-ci-checks.json",
        "hosted_ci_check_sha256": _digest("hosted-ci"),
        "pr_body_validation_ref": "evidence://phase18-live/pr/body-validation.txt",
        "pr_body_validation_sha256": _digest("pr-body"),
        "strict_bhk_gate_check_ref": "evidence://phase18-live/pr/strict-bhk-gate.txt",
        "strict_bhk_gate_check_sha256": _digest("strict-bhk"),
        "review_ref": "evidence://phase18-live/pr/review.json",
        "review_sha256": _digest("pr-review"),
        "checks_bind_current_commit": True,
    }
    packet["command_transcripts_digests"] = {
        "items": [
            _command_item(name, index)
            for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
        ],
    }
    packet["independent_review_refs"] = {
        "reviewer_id": "phase18-live-readiness-reviewer",
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": "evidence://phase18-live/reviewer/identity.json",
        "reviewer_identity_sha256": _digest("reviewer-identity"),
        "reviewer_independence_ref": "evidence://phase18-live/reviewer/independence.json",
        "reviewer_independence_sha256": _digest("reviewer-independence"),
        "reviewer_separation_ref": "evidence://phase18-live/reviewer/separation.json",
        "reviewer_separation_sha256": _digest("reviewer-separation"),
        "review_artifact_ref": "evidence://phase18-live/reviewer/review.json",
        "review_artifact_sha256": _digest("review-artifact"),
        "review_transcript_ref": "evidence://phase18-live/reviewer/review.txt",
        "review_transcript_sha256": _digest("review-transcript"),
        "disproof_attempt_ref": "evidence://phase18-live/reviewer/disproof.json",
        "acceptance_status": "reviewed_local_shape_only",
        "reviewed_at": "2026-05-24T12:10:00Z",
        "independent": True,
        "no_self_review": True,
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_bhs_claimed": False,
        "phase18_bhs_100_claimed": False,
        "helper_authenticates_reviewed_live_readiness": False,
        "helper_verifies_artifact_existence": False,
        "template_is_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "real_reviewed_live_readiness_complete": False,
        "official_score_authority_attached": False,
    }
    packet["remaining_blockers"] = (
        phase18_strimzi_keda_live_readiness_acceptance_packet_blockers()
    )
    return packet


def _command_item(name: str, index: int) -> dict:
    return {
        "name": name,
        "command_ref": f"evidence://phase18-live/commands/{name}.json",
        "command_sha256": _digest(f"{name}-command-{index}"),
        "transcript_ref": f"evidence://phase18-live/transcripts/{name}.txt",
        "transcript_sha256": _digest(f"{name}-transcript-{index}"),
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
    }
