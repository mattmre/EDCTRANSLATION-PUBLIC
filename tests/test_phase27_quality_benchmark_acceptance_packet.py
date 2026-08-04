from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.quality import DOCUMENT_CLASS_THRESHOLDS, QUALITY_REPORT_SCHEMA_FIELDS
from edc_translation.quality_benchmark_acceptance_packet import (
    MIN_REPRESENTATIVE_SAMPLE_COUNT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_METRICS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase27_quality_benchmark_acceptance_packet_template,
    phase27_quality_benchmark_acceptance_packet_blockers,
    phase27_quality_benchmark_acceptance_packet_contract,
    phase27_quality_benchmark_acceptance_packet_summary,
    validate_phase27_quality_benchmark_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "quality-benchmark-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase27"
REVIEWER_ID = "external-reviewer-phase27-quality-001"


def test_phase27_quality_benchmark_acceptance_contract_metadata() -> None:
    contract = phase27_quality_benchmark_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_metrics"] == sorted(REQUIRED_METRICS)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["minimum_representative_sample_count"] == (
        MIN_REPRESENTATIVE_SAMPLE_COUNT
    )
    assert contract["requires_approved_qe_provider_model_evidence"] is True
    assert contract["requires_representative_benchmark_corpus"] is True
    assert contract["requires_dataset_license_proof"] is True
    assert contract["requires_threshold_policy_approval"] is True
    assert contract["requires_conforming_quality_report_artifacts"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_current_commit_range"] is True
    assert contract["requires_independent_reviewer_acceptance"] is True
    assert contract["rejects_stale_commit_or_range"] is True
    assert contract["rejects_invalid_thresholds_or_metrics"] is True
    assert contract["rejects_score_100_overclaim"] is True
    assert contract["official_bhs_without_external_authentication"] == 0
    assert contract["claimable_100_without_external_authentication"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase27_quality_benchmark_acceptance_packet_blockers()
    )


def test_phase27_quality_benchmark_acceptance_template_validates() -> None:
    result = load_phase27_quality_benchmark_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["acceptance_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase27_quality_benchmark_accepts_synthetic_complete_shape() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = phase27_quality_benchmark_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["acceptance_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["reviewer_id"] == REVIEWER_ID
    assert result["qe_provider_model_ref"] == (
        "https://evidence.acme.invalid/phase27/quality/qe-model.json"
    )
    assert result["benchmark_corpus_ref"] == (
        "https://evidence.acme.invalid/phase27/quality/corpus.json"
    )
    assert result["dataset_license_ref"] == (
        "https://evidence.acme.invalid/phase27/quality/dataset-license.json"
    )
    assert result["threshold_policy_ref"] == (
        "https://evidence.acme.invalid/phase27/quality/threshold-policy.json"
    )
    assert result["quality_report_artifact_refs"] == [
        "https://evidence.acme.invalid/phase27/quality/report-clinical-en-fr.json"
    ]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "acceptance_refs_shape_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase27_quality_benchmark_rejects_stale_or_mismatched_commit() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase27_quality_benchmark_rejects_invalid_thresholds_and_metrics() -> None:
    packet = _valid_packet()
    packet["threshold_policy_approval"]["document_class_thresholds"]["clinical"] = {
        "minimum_score": 0.97,
        "review_below": 0.95,
        "block_below": 0.82,
    }
    packet["representative_benchmark_corpus"]["metric_set"] = [
        "segment_score_distribution"
    ]
    packet["quality_report_artifacts"][0]["metric_set"] = [
        "segment_score_distribution"
    ]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("clinical must satisfy" in item for item in result["rejected"])
    assert any(
        "representative_benchmark_corpus.metric_set missing required metrics" in item
        for item in result["rejected"]
    )
    assert any(
        "quality_report_artifacts[0].metric_set missing required metrics" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase27_quality_benchmark_rejects_missing_corpus_and_license() -> None:
    packet = _valid_packet()
    packet["representative_benchmark_corpus"].pop("corpus_ref")
    packet["dataset_license_proof"].pop("dataset_license_ref")

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "representative_benchmark_corpus.corpus_ref" in result["missing"]
    assert "dataset_license_proof.dataset_license_ref" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase27_quality_benchmark_rejects_placeholder_local_and_mock_proof() -> None:
    packet = _valid_packet()
    packet["qe_provider_model_evidence"]["provider_ref"] = "<provider-ref>"
    packet["quality_report_artifacts"][0]["artifact_ref"] = (
        "local://mock/phase27/quality-report.json"
    )
    packet["dataset_license_proof"]["license_review_ref"] = (
        "https://localhost/phase27/license-review.json"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "qe_provider_model_evidence.provider_ref must reference a real artifact"
        in item
        for item in result["rejected"]
    )
    assert any(
        "quality_report_artifacts[0].artifact_ref must not reference local" in item
        for item in result["rejected"]
    )
    assert any(
        "dataset_license_proof.license_review_ref must not reference local" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase27_quality_benchmark_rejects_score_100_overclaim() -> None:
    packet = _valid_packet()
    packet["nonclaimable_guardrails"]["official_bhs_score"] = 100
    packet["nonclaimable_guardrails"]["claimable_100"] = True
    packet["nonclaimable_guardrails"]["helper_claims_official_quality_proof"] = True
    packet["independent_reviewer_acceptance"]["status"] = "score100"
    packet["independent_reviewer_acceptance"]["decision_claims_claimable_100"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "nonclaimable_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "nonclaimable_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "nonclaimable_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert any("must not be 100" in item for item in result["rejected"])
    assert any("status must not claim" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(packet: dict) -> dict:
    return validate_phase27_quality_benchmark_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    packet = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase27/quality"
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_shape_only_not_official"
    packet["template_notice"] = (
        "This packet supplies local acceptance refs only and cannot raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-43-44-16-24",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "threshold_policy_refs_supplied",
    }
    packet["qe_provider_model_evidence"] = {
        "status": "qe_provider_model_refs_supplied",
        "provider_ref": f"{base}/qe-provider.json",
        "model_ref": f"{base}/qe-model.json",
        "model_version_ref": f"{base}/qe-model-version-20260524.json",
        "approval_status": "approved",
        "approval_ref": f"{base}/qe-provider-model-approval.json",
        "approval_authority_ref": f"{base}/qe-approval-authority.json",
        "calibration_summary_ref": f"{base}/qe-calibration-summary.json",
        "quality_evidence_ref": f"{base}/qe-provider-quality-evidence.json",
        "provider_model_sha256": _digest("a"),
    }
    packet["representative_benchmark_corpus"] = {
        "status": "benchmark_corpus_refs_supplied",
        "corpus_id": "edc-qe-representative-2026-05",
        "corpus_version": "2026.05",
        "corpus_ref": f"{base}/corpus.json",
        "corpus_sha256": _digest("b"),
        "manifest_ref": f"{base}/corpus-manifest.json",
        "benchmark_run_ref": f"{base}/benchmark-run-20260524.json",
        "metric_report_ref": f"{base}/metric-report-20260524.json",
        "human_reference_policy_ref": f"{base}/human-reference-policy.json",
        "representative_sample_count": 240,
        "language_pairs": ["en-fr", "en-es"],
        "document_classes": ["clinical", "regulatory", "legal"],
        "metric_set": sorted(REQUIRED_METRICS),
    }
    packet["dataset_license_proof"] = {
        "status": "dataset_license_refs_supplied",
        "dataset_license_ref": f"{base}/dataset-license.json",
        "license_review_ref": f"{base}/dataset-license-review.json",
        "allowed_use_ref": f"{base}/allowed-use-policy.json",
        "data_origin_ref": f"{base}/data-origin.json",
        "redistribution_policy_ref": f"{base}/redistribution-policy.json",
        "license_sha256": _digest("c"),
        "commercial_or_internal_use_allowed": True,
        "contains_restricted_phi": False,
    }
    packet["threshold_policy_approval"] = {
        "status": "threshold_policy_refs_supplied",
        "policy_ref": f"{base}/threshold-policy.json",
        "policy_sha256": _digest("d"),
        "document_class_thresholds": deepcopy(DOCUMENT_CLASS_THRESHOLDS),
        "approval_ref": f"{base}/threshold-policy-approval.json",
        "approval_authority_ref": f"{base}/threshold-approval-authority.json",
        "threshold_review_ref": f"{base}/threshold-review.json",
        "threshold_policy_approved": True,
    }
    packet["quality_report_artifacts"] = [
        {
            "artifact_ref": f"{base}/report-clinical-en-fr.json",
            "artifact_sha256": _digest("e"),
            "report_schema_ref": f"{base}/quality-report-schema.json",
            "provider_model_ref": f"{base}/qe-model-version-20260524.json",
            "benchmark_corpus_ref": f"{base}/corpus.json",
            "dataset_license_ref": f"{base}/dataset-license.json",
            "threshold_policy_ref": f"{base}/threshold-policy.json",
            "document_class": "clinical",
            "language_pair": "en-fr",
            "metric_set": sorted(REQUIRED_METRICS),
            "required_schema_fields": list(QUALITY_REPORT_SCHEMA_FIELDS),
            "score": 0.934,
            "segment_count": 240,
            "below_threshold_count": 6,
            "generated_at": "2026-05-24T12:05:00Z",
            "reviewed_by": REVIEWER_ID,
        }
    ]
    packet["aggregate_ledger_refs"] = {
        "status": "aggregate_ledger_refs_supplied",
        "aggregate_ref": f"{base}/bhs-aggregate-breakdown.json",
        "aggregate_sha256": _digest("f"),
        "ledger_ref": f"{base}/bhs-ledger.jsonl",
        "ledger_sha256": _digest("1"),
        "ledger_line": 27,
        "phase_scorecard_ref": f"{base}/phase-scorecard.md",
        "bhs_manifest_ref": f"{base}/bhs-run-manifest.json",
        "refs_bind_current_commit": True,
    }
    packet["pr_check_refs"] = {
        "status": "pr_check_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/27",
        "pr_body_ref": f"{base}/pr-body-validation.json",
        "required_checks_ref": f"{base}/required-checks.json",
        "check_suite_ref": f"{base}/check-suite.json",
        "quality_gate_ref": f"{base}/quality-gate.json",
        "hosted_ci_ref": f"{base}/hosted-ci.json",
    }
    packet["independent_reviewer_acceptance"] = {
        "status": "nonclaiming_reviewer_acceptance_supplied",
        "reviewer_id": REVIEWER_ID,
        "candidate_implementer_id": IMPLEMENTER_ID,
        "identity_ref": f"{base}/reviewer-identity.json",
        "authority_ref": f"{base}/reviewer-authority.json",
        "independence_ref": f"{base}/reviewer-independence.json",
        "acceptance_ref": f"{base}/reviewer-nonclaiming-shape-review.json",
        "acceptance_scope_ref": f"{base}/reviewer-acceptance-scope.json",
        "reviewed_at": "2026-05-24T12:10:00Z",
        "independent": True,
        "no_self_review": True,
        "decision_claims_official_bhs": False,
        "decision_claims_claimable_100": False,
    }
    packet["command_transcripts"] = [
        {
            "name": name,
            "command_ref": f"{base}/commands/{name}.txt",
            "command_sha256": _digest(hex(index % 16)[2:]),
            "expected_exit_code": 0,
            "actual_exit_code": 0,
            "redacted": True,
            "reviewed_by": REVIEWER_ID,
        }
        for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
    ]
    packet["nonclaimable_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_official_quality_proof": False,
        "helper_claims_external_artifact_authentication": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "requires_approved_qe_provider_model_evidence": True,
        "requires_representative_benchmark_corpus": True,
        "requires_dataset_license_proof": True,
        "requires_threshold_policy_approval": True,
        "requires_conforming_quality_report_artifacts": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_current_commit_range": True,
        "requires_independent_reviewer_acceptance": True,
        "no_official_bhs_movement": True,
        "no_global_scorecard_update": True,
        "no_aggregate_json_update": True,
        "no_ledger_update": True,
        "no_pr_body_update": True,
        "template_is_not_evidence": True,
        "synthetic_packet_only": True,
    }
    packet["remaining_blockers"] = [
        "real approved QE provider/model evidence remains unauthenticated",
        "real benchmark corpus and dataset license proof remain unauthenticated",
        "official BHS remains 0 from this helper",
    ]
    return packet


def _digest(char: str) -> str:
    return char * 64
