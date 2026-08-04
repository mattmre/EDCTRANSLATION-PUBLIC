from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.strimzi_keda_runtime_status_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    EXPECTED_CONSUMER_GROUP,
    EXPECTED_DLQ_TOPIC,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    REQUIRED_TOPICS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase18_strimzi_keda_runtime_status_packet_template,
    phase18_strimzi_keda_runtime_status_packet_blockers,
    phase18_strimzi_keda_runtime_status_packet_contract,
    phase18_strimzi_keda_runtime_status_packet_summary,
    validate_phase18_strimzi_keda_runtime_status_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "strimzi-keda-runtime-status-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase18"


def test_phase18_runtime_status_packet_contract_is_fail_closed() -> None:
    contract = phase18_strimzi_keda_runtime_status_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_local_bhs_score_context"] == CURRENT_LOCAL_BHS_SCORE_CONTEXT
    assert contract["required_topics"] == list(REQUIRED_TOPICS)
    assert contract["expected_consumer_group"] == EXPECTED_CONSUMER_GROUP
    assert contract["expected_dlq_topic"] == EXPECTED_DLQ_TOPIC
    assert contract["required_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_live_topic_creation_refs"] is True
    assert contract["requires_consumer_group_lag_refs"] is True
    assert contract["requires_keda_scaledobject_status_events_refs"] is True
    assert contract["requires_scale_out_scale_in_refs"] is True
    assert contract["requires_dlq_topic_binding_refs"] is True
    assert contract["requires_independent_reviewer_refs"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_invalid_digests"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase18_strimzi_keda_runtime_status_packet_blockers()
    )


def test_phase18_runtime_status_packet_template_file_is_valid_non_evidence() -> None:
    result = load_phase18_strimzi_keda_runtime_status_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase18_runtime_status_packet_accepts_valid_local_packet() -> None:
    packet = _valid_local_packet()

    result = _validate(packet)
    summary = phase18_strimzi_keda_runtime_status_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_runtime_refs_complete"] is True
    assert result["validated_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert result["current_commit_sha"] == HEAD_SHA
    assert result["current_commit_range"] == COMMIT_RANGE
    assert result["cluster_context_ref"] == "evidence://phase18/cluster-context.json"
    assert result["keda_scaledobject_status_ref"] == (
        "evidence://phase18/keda-scaledobject-status.json"
    )
    assert result["scale_out_ref"] == "evidence://phase18/scale-out.json"
    assert result["scale_in_ref"] == "evidence://phase18/scale-in.json"
    assert result["dlq_binding_ref"] == "evidence://phase18/dlq-binding.json"
    assert sorted(result["command_transcript_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert summary["status"] == "runtime_refs_supplied_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase18_runtime_status_packet_rejects_missing_topic_lag_keda_scale_dlq_and_reviewer_refs() -> None:
    packet = _valid_local_packet()
    del packet["live_topic_creation_refs"]["topic_list_ref"]
    del packet["consumer_group_lag_refs"]["lag_during_ref"]
    del packet["keda_status_event_refs"]["scaledobject_status_ref"]
    del packet["scale_evidence_refs"]["scale_out_ref"]
    del packet["dlq_topic_binding_refs"]["dlq_binding_ref"]
    del packet["independent_reviewer_refs"]["review_artifact_ref"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "live_topic_creation_refs.topic_list_ref" in result["missing"]
    assert "consumer_group_lag_refs.lag_during_ref" in result["missing"]
    assert "keda_status_event_refs.scaledobject_status_ref" in result["missing"]
    assert "scale_evidence_refs.scale_out_ref" in result["missing"]
    assert "dlq_topic_binding_refs.dlq_binding_ref" in result["missing"]
    assert "independent_reviewer_refs.review_artifact_ref" in result["missing"]
    for family in (
        "live_topic_creation",
        "consumer_group_lag",
        "keda_scaledobject_status_events",
        "scale_out",
        "scale_in",
        "dlq_topic_binding",
    ):
        assert f"evidence_family.{family}" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase18_runtime_status_packet_rejects_template_as_evidence() -> None:
    result = _validate(_template_payload())

    assert result["packet_shape_valid"] is False
    assert (
        "Strimzi/KEDA runtime status packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase18_runtime_status_packet_rejects_fake_claimable_language() -> None:
    packet = _valid_local_packet()
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["keda_status_event_refs"]["status"] = "ready"
    packet["scale_evidence_refs"]["status"] = "passed"
    packet["cluster_identity_refs"]["cluster_health_summary"] = (
        "healthy score100 claimable"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert any("keda_status_event_refs.status" in item for item in result["rejected"])
    assert any("scale_evidence_refs.status" in item for item in result["rejected"])
    assert any(
        "cluster_health_summary must not contain fake" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase18_runtime_status_packet_rejects_local_only_cluster_proof() -> None:
    packet = _valid_local_packet()
    packet["runtime_subject"]["environment"] = "local"
    packet["cluster_identity_refs"]["cluster_context_ref"] = "local://kind-dev/cluster"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "runtime_subject.environment must not be local, dev, mock, or test" in (
        result["rejected"]
    )
    assert any(
        "cluster_identity_refs.cluster_context_ref must not reference local" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase18_runtime_status_packet_rejects_bad_digest() -> None:
    packet = _valid_local_packet()
    packet["keda_status_event_refs"]["scaledobject_status_sha256"] = "bad"
    packet["command_transcripts_digests"]["items"][0]["transcript_sha256"] = "bad"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "keda_status_event_refs.scaledobject_status_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )
    assert any(
        "command_transcripts_digests.items[0].transcript_sha256 must be a 64-character hex SHA-256"
        in item
        for item in result["rejected"]
    )


def test_phase18_runtime_status_packet_rejects_stale_commit_and_range() -> None:
    packet = _valid_local_packet()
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


def test_phase18_runtime_status_packet_rejects_secret_like_keys() -> None:
    packet = _valid_local_packet()
    packet["cluster_identity_refs"]["api_key"] = "redacted"
    packet["independent_reviewer_refs"]["authorization_header"] = "redacted"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("cluster_identity_refs.api_key must not contain" in item for item in result["rejected"])
    assert any(
        "independent_reviewer_refs.authorization_header must not contain" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase18_strimzi_keda_runtime_status_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_local_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_runtime_status_packet_shape_only"
    payload.pop("template_notice")
    payload["runtime_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-25-39-45-18",
        "environment": "approved-staging",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_range_bound",
    }
    payload["cluster_identity_refs"] = {
        "status": "cluster_refs_supplied",
        "cluster_context_ref": "evidence://phase18/cluster-context.json",
        "cluster_uid_ref": "evidence://phase18/cluster-uid.json",
        "namespace_ref": "evidence://phase18/namespace.json",
        "strimzi_operator_ref": "evidence://phase18/strimzi-operator.json",
        "keda_operator_ref": "evidence://phase18/keda-operator.json",
        "identity_artifact_sha256": _digest("1"),
        "captured_at": "2026-05-24T12:01:00Z",
    }
    payload["current_commit_range_refs"] = {
        "status": "real_ref_supplied",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "repository_remote_ref": "https://github.com/acme/edc-translation",
        "git_status_ref": "evidence://phase18/git-status.txt",
        "git_status_sha256": _digest("2"),
        "evidence_bundle_ref": "evidence://phase18/runtime-status-bundle.json",
        "evidence_bundle_sha256": _digest("3"),
        "range_review_ref": "evidence://phase18/current-range-review.json",
        "captured_at": "2026-05-24T12:02:00Z",
    }
    payload["live_topic_creation_refs"] = {
        "status": "runtime_refs_supplied",
        "topic_creation_command_ref": "evidence://phase18/topic-create-command.json",
        "topic_creation_transcript_ref": "evidence://phase18/topic-create.txt",
        "topic_creation_transcript_sha256": _digest("4"),
        "topic_list_ref": "evidence://phase18/topic-list.json",
        "topic_list_sha256": _digest("5"),
        "kafkatopic_manifest_ref": "evidence://phase18/kafkatopic-manifests.yaml",
        "kafkatopic_manifest_sha256": _digest("6"),
        "required_topics": list(REQUIRED_TOPICS),
        "observed_topics": list(REQUIRED_TOPICS),
        "captured_at": "2026-05-24T12:03:00Z",
    }
    payload["strimzi_status_refs"] = {
        "status": "runtime_refs_supplied",
        "kafka_status_ref": "evidence://phase18/strimzi-kafka-status.json",
        "kafka_status_sha256": _digest("7"),
        "kafkatopic_status_ref": "evidence://phase18/strimzi-kafkatopic-status.json",
        "kafkatopic_status_sha256": _digest("8"),
        "operator_log_ref": "evidence://phase18/strimzi-operator-status.txt",
        "operator_log_sha256": _digest("9"),
        "observed_kafka_cluster": "edc-translation-staging",
        "observed_kafkatopics": list(REQUIRED_TOPICS),
        "captured_at": "2026-05-24T12:04:00Z",
    }
    payload["consumer_group_lag_refs"] = {
        "status": "runtime_refs_supplied",
        "consumer_group": EXPECTED_CONSUMER_GROUP,
        "scale_topic": "translation-segments",
        "lag_before_ref": "evidence://phase18/lag-before.json",
        "lag_before_sha256": _digest("a"),
        "lag_during_ref": "evidence://phase18/lag-during.json",
        "lag_during_sha256": _digest("b"),
        "lag_after_ref": "evidence://phase18/lag-after.json",
        "lag_after_sha256": _digest("c"),
        "lag_summary_ref": "evidence://phase18/lag-summary.json",
        "lag_summary_sha256": _digest("d"),
        "observed_topics": list(REQUIRED_TOPICS),
        "captured_at": "2026-05-24T12:05:00Z",
    }
    payload["keda_status_event_refs"] = {
        "status": "runtime_refs_supplied",
        "scaledobject_name": "edc-translation-worker",
        "trigger_type": "kafka",
        "scaledobject_status_ref": "evidence://phase18/keda-scaledobject-status.json",
        "scaledobject_status_sha256": _digest("e"),
        "scaledobject_events_ref": "evidence://phase18/keda-scaledobject-events.json",
        "scaledobject_events_sha256": _digest("f"),
        "scaler_metrics_ref": "evidence://phase18/keda-scaler-metrics.json",
        "scaler_metrics_sha256": _digest("1"),
        "captured_at": "2026-05-24T12:06:00Z",
    }
    payload["scale_evidence_refs"] = {
        "status": "runtime_refs_supplied",
        "scale_target_ref": "evidence://phase18/worker-scale-target.json",
        "scale_out_ref": "evidence://phase18/scale-out.json",
        "scale_out_sha256": _digest("2"),
        "scale_in_ref": "evidence://phase18/scale-in.json",
        "scale_in_sha256": _digest("3"),
        "replica_history_ref": "evidence://phase18/replica-history.json",
        "replica_history_sha256": _digest("4"),
        "deployment_ref": "evidence://phase18/worker-deployment.json",
        "deployment_sha256": _digest("5"),
        "captured_at": "2026-05-24T12:07:00Z",
    }
    payload["dlq_topic_binding_refs"] = {
        "status": "runtime_refs_supplied",
        "dlq_topic": EXPECTED_DLQ_TOPIC,
        "dlq_topic_ref": "evidence://phase18/dlq-topic.json",
        "dlq_topic_sha256": _digest("6"),
        "dlq_binding_ref": "evidence://phase18/dlq-binding.json",
        "dlq_binding_sha256": _digest("7"),
        "dlq_consume_ref": "evidence://phase18/dlq-consume.txt",
        "dlq_consume_sha256": _digest("8"),
        "dead_letter_event_ref": "evidence://phase18/dead-letter-event.json",
        "dead_letter_event_sha256": _digest("9"),
        "captured_at": "2026-05-24T12:08:00Z",
    }
    payload["pr_check_refs"] = {
        "status": "real_ref_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/18",
        "hosted_ci_check_ref": "evidence://phase18/hosted-ci-checks.json",
        "hosted_ci_check_sha256": _digest("a"),
        "pr_body_validation_ref": "evidence://phase18/pr-body-validation.txt",
        "strict_bhk_gate_check_ref": "evidence://phase18/strict-bhk-gate.txt",
        "review_ref": "evidence://phase18/pr-check-review.json",
        "captured_at": "2026-05-24T12:09:00Z",
    }
    payload["aggregate_ledger_refs"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": "evidence://phase18/aggregate-breakdown.json",
        "aggregate_breakdown_sha256": _digest("b"),
        "bhs_ledger_ref": "evidence://phase18/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("c"),
        "ledger_integrity_ref": "evidence://phase18/ledger-integrity.json",
        "ledger_integrity_sha256": _digest("d"),
        "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-18",
        "strict_bhs_run_ref": "evidence://phase18/strict-bhs-run.json",
        "aggregate_claims_official_bhs": False,
        "aggregate_claims_claimable_100": False,
        "captured_at": "2026-05-24T12:10:00Z",
    }
    payload["command_transcripts_digests"] = {
        "status": "transcript_digest_refs_supplied",
        "items": [
            _command_item(name, index)
            for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
        ],
    }
    payload["redaction_scan_refs"] = {
        "status": "redaction_refs_supplied",
        "redaction_scan_ref": "evidence://phase18/redaction-scan.json",
        "redaction_scan_sha256": _digest("e"),
        "scanned_refs": [
            "evidence://phase18/runtime-status-packet.json",
            "evidence://phase18/runtime-status-bundle.json",
        ],
        "scan_result": "clean",
        "no_secret_like_keys_found": True,
        "scanner_version": "redaction-scan-2026.05",
        "scanned_at": "2026-05-24T12:12:00Z",
    }
    payload["independent_reviewer_refs"] = {
        "status": "reviewer_refs_supplied",
        "reviewer_id": "phase18-runtime-reviewer-20260524",
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": "evidence://phase18/reviewer-identity.json",
        "reviewer_independence_ref": "evidence://phase18/reviewer-independence.json",
        "reviewer_separation_ref": "evidence://phase18/reviewer-separation.json",
        "review_artifact_ref": "evidence://phase18/independent-review.json",
        "review_artifact_sha256": _digest("f"),
        "review_transcript_ref": "evidence://phase18/independent-review.txt",
        "review_transcript_sha256": _digest("1"),
        "disproof_attempt_ref": "evidence://phase18/disproof-attempt.json",
        "reviewed_at": "2026-05-24T12:13:00Z",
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
        "require_independent_review": True,
    }
    payload["remaining_blockers"] = list(
        phase18_strimzi_keda_runtime_status_packet_blockers()
    )
    return payload


def _command_item(name: str, index: int) -> dict:
    digit = f"{index % 16:x}"
    return {
        "name": name,
        "command_ref": f"evidence://phase18/commands/{name}.json",
        "command_sha256": _digest(digit),
        "transcript_ref": f"evidence://phase18/transcripts/{name}.txt",
        "transcript_sha256": _digest(digit),
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T12:11:00Z",
    }


def _digest(char: str) -> str:
    return char * 64
