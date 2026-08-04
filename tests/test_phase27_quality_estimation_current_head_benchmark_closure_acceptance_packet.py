from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.quality import DOCUMENT_CLASS_THRESHOLDS, QUALITY_REPORT_SCHEMA_FIELDS
from edc_translation.quality_estimation_current_head_benchmark_closure_acceptance_packet import (
    FRESHNESS_WINDOW_DAYS,
    MIN_DOCUMENT_CLASSES,
    MIN_LANGUAGE_PAIRS,
    MIN_REPRESENTATIVE_SAMPLE_COUNT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_METRICS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_template,
    phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_blockers,
    phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_contract,
    phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_summary,
    quality_estimation_current_head_benchmark_closure_acceptance_packet_template,
    validate_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet,
    validate_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "quality-estimation-current-head-benchmark-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase27"
REVIEWER_ID = "external-reviewer-phase27-current-head-qe-001"
NOW = "2026-05-24T12:30:00Z"


def test_phase27_current_head_benchmark_closure_contract_is_fail_closed() -> None:
    contract = (
        phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_contract()
    )

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_metrics"] == sorted(REQUIRED_METRICS)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["freshness_window_days"] == FRESHNESS_WINDOW_DAYS
    assert contract["minimum_representative_sample_count"] == (
        MIN_REPRESENTATIVE_SAMPLE_COUNT
    )
    assert contract["minimum_language_pairs"] == MIN_LANGUAGE_PAIRS
    assert contract["minimum_document_classes"] == MIN_DOCUMENT_CLASSES
    assert contract["requires_approved_qe_provider_model_evidence"] is True
    assert contract["requires_representative_benchmark_corpus"] is True
    assert contract["requires_dataset_license_proof"] is True
    assert contract["requires_threshold_policy_approval"] is True
    assert contract["requires_conforming_quality_report_artifacts"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_current_commit_range"] is True
    assert contract["requires_independent_reviewer_acceptance"] is True
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["rejects_placeholders_tbd"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["rejects_official_bhs_or_bhs100_overclaims"] is True
    assert contract["official_bhs_without_external_authentication"] == 0
    assert contract["claimable_100_without_external_authentication"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_blockers()
    )


def test_phase27_current_head_benchmark_closure_template_validates() -> None:
    file_result = (
        load_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = (
        validate_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_template(
            quality_estimation_current_head_benchmark_closure_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["current_head_benchmark_closure_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase27_current_head_benchmark_closure_accepts_complete_shape() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = (
        phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_summary(
            packet,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
            implementer_id=IMPLEMENTER_ID,
            current_time=NOW,
        )
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["current_head_benchmark_closure_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["provider_model_ref"] == (
        "https://evidence.acme.invalid/phase27/current-head-qe/"
        "model-version-20260524.json"
    )
    assert result["benchmark_corpus_ref"] == (
        "https://evidence.acme.invalid/phase27/current-head-qe/corpus.json"
    )
    assert result["dataset_license_ref"] == (
        "https://evidence.acme.invalid/phase27/current-head-qe/dataset-license.json"
    )
    assert result["threshold_policy_ref"] == (
        "https://evidence.acme.invalid/phase27/current-head-qe/threshold-policy.json"
    )
    assert result["quality_report_artifact_refs"] == [
        "https://evidence.acme.invalid/phase27/current-head-qe/"
        "report-clinical-en-fr.json"
    ]
    assert result["aggregate_ref"].endswith("bhs-aggregate-breakdown.json")
    assert result["ledger_ref"].endswith("bhs-ledger.jsonl")
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/270"
    assert result["reviewer_id"] == REVIEWER_ID
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "current_head_benchmark_closure_refs_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase27_current_head_benchmark_closure_rejects_stale_data_and_head_drift() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    packet["provider_model_evidence"]["captured_at"] = "2026-04-01T12:00:00Z"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert any("provider_model_evidence.captured_at is stale" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase27_current_head_benchmark_closure_rejects_placeholders_templates_and_secrets() -> None:
    packet = _valid_packet()
    packet["provider_model_evidence"]["provider_ref"] = "<provider-ref>"
    packet["quality_report_artifacts"][0]["artifact_ref"] = (
        "docs/evidence-templates/"
        "quality-estimation-current-head-benchmark-closure-acceptance-packet.template.json"
    )
    packet["dataset_license_evidence"]["license_review_ref"] = (
        "https://localhost/phase27/license-review.json"
    )
    packet["provider_model_evidence"]["api_key"] = "sk-test-secret-like-value"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("provider_model_evidence.provider_ref must not contain placeholders" in item for item in result["rejected"])
    assert any("must not reference template evidence" in item for item in result["rejected"])
    assert any("dataset_license_evidence.license_review_ref must not reference local/mock/dev" in item for item in result["rejected"])
    assert any("provider_model_evidence.api_key must not contain secret-like" in item for item in result["rejected"])
    assert all("sk-test-secret-like-value" not in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def test_phase27_current_head_benchmark_closure_rejects_incomplete_evidence_shape() -> None:
    packet = _valid_packet()
    packet["provider_model_evidence"]["approved_for_quality_estimation"] = False
    packet["benchmark_corpus_evidence"]["representative_sample_count"] = 99
    packet["benchmark_corpus_evidence"]["metric_set"] = ["segment_score_distribution"]
    packet["dataset_license_evidence"]["commercial_or_internal_use_allowed"] = False
    packet["threshold_policy_evidence"]["document_class_thresholds"]["clinical"] = {
        "minimum_score": 0.97,
        "review_below": 0.95,
        "block_below": 0.82,
    }
    packet["quality_report_artifacts"][0]["required_schema_fields"] = ["schema_version"]
    packet["quality_report_artifacts"][0]["below_threshold_count"] = 241

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "provider_model_evidence.approved_for_quality_estimation must be true"
        in result["rejected"]
    )
    assert any("representative_sample_count must be at least" in item for item in result["rejected"])
    assert "benchmark_corpus_evidence.metric_set missing required metrics" in (
        result["rejected"]
    )
    assert (
        "dataset_license_evidence.commercial_or_internal_use_allowed must be true"
        in result["rejected"]
    )
    assert any("clinical must satisfy" in item for item in result["rejected"])
    assert "quality_report_artifacts[0].required_schema_fields" in result["missing"]
    assert "quality_report_artifacts[0].below_threshold_count cannot exceed segment_count" in (
        result["rejected"]
    )
    assert result["claimable_100"] is False


def test_phase27_current_head_benchmark_closure_rejects_overclaims_self_review_and_missing_commands() -> None:
    packet = _valid_packet()
    packet["nonclaimable_guardrails"]["official_bhs_score"] = 100
    packet["nonclaimable_guardrails"]["claimable_100"] = True
    packet["nonclaimable_guardrails"]["helper_claims_quality_report_acceptance"] = True
    packet["closure_decision"]["official_bhs_score"] = 100
    packet["closure_decision"]["claimable_100"] = True
    packet["independent_reviewer_acceptance"]["reviewer_id"] = IMPLEMENTER_ID
    packet["independent_reviewer_acceptance"]["status"] = "score100"
    packet["command_transcripts"] = packet["command_transcripts"][:1]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "nonclaimable_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "nonclaimable_guardrails.claimable_100 must be false" in result["rejected"]
    assert "closure_decision.official_bhs_score must be 0" in result["rejected"]
    assert "closure_decision.claimable_100 must be false" in result["rejected"]
    assert "independent_reviewer_acceptance.reviewer_id must not self-review" in (
        result["rejected"]
    )
    assert any("status must not claim" in item for item in result["rejected"])
    assert any("command_transcripts missing required commands" in item for item in result["rejected"])
    assert any("must not be 100" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(packet: dict) -> dict:
    return validate_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        current_time=NOW,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    packet = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase27/current-head-qe"
    captured_at = "2026-05-24T12:00:00Z"
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_current_head_benchmark_closure_shape_only"
    packet["template_notice"] = (
        "This packet supplies current-HEAD local closure refs only and cannot "
        "raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-25-26-27-30-32",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": captured_at,
        "binding_status": "current_head_benchmark_closure_refs_supplied",
    }
    packet["provider_model_evidence"] = {
        "status": "provider_model_refs_supplied",
        "provider_ref": f"{base}/provider.json",
        "provider_sha256": _digest("1"),
        "model_ref": f"{base}/model.json",
        "model_sha256": _digest("2"),
        "model_version_ref": f"{base}/model-version-20260524.json",
        "model_version_sha256": _digest("3"),
        "approval_status": "approved_for_quality_estimation",
        "approval_ref": f"{base}/provider-model-approval.json",
        "approval_sha256": _digest("4"),
        "approval_authority_ref": f"{base}/approval-authority.json",
        "provider_terms_ref": f"{base}/provider-terms.json",
        "calibration_report_ref": f"{base}/calibration-report.json",
        "quality_evidence_ref": f"{base}/provider-quality-evidence.json",
        "approved_for_quality_estimation": True,
        "captured_at": captured_at,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    packet["benchmark_corpus_evidence"] = {
        "status": "benchmark_corpus_refs_supplied",
        "corpus_id": "edc-qe-current-head-2026-05",
        "corpus_version": "2026.05",
        "corpus_ref": f"{base}/corpus.json",
        "corpus_sha256": _digest("5"),
        "manifest_ref": f"{base}/corpus-manifest.json",
        "manifest_sha256": _digest("6"),
        "benchmark_run_ref": f"{base}/benchmark-run-20260524.json",
        "benchmark_run_sha256": _digest("7"),
        "metric_report_ref": f"{base}/metric-report-20260524.json",
        "metric_report_sha256": _digest("8"),
        "human_reference_policy_ref": f"{base}/human-reference-policy.json",
        "representative_sample_count": 240,
        "language_pairs": ["en-fr", "en-es"],
        "document_classes": ["clinical", "regulatory", "legal"],
        "metric_set": sorted(REQUIRED_METRICS),
        "captured_at": captured_at,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    packet["dataset_license_evidence"] = {
        "status": "dataset_license_refs_supplied",
        "dataset_license_ref": f"{base}/dataset-license.json",
        "license_sha256": _digest("9"),
        "license_review_ref": f"{base}/dataset-license-review.json",
        "license_review_sha256": _digest("a"),
        "allowed_use_ref": f"{base}/allowed-use-policy.json",
        "data_origin_ref": f"{base}/data-origin.json",
        "redistribution_policy_ref": f"{base}/redistribution-policy.json",
        "commercial_or_internal_use_allowed": True,
        "contains_restricted_phi": False,
        "captured_at": captured_at,
    }
    packet["threshold_policy_evidence"] = {
        "status": "threshold_policy_refs_supplied",
        "policy_ref": f"{base}/threshold-policy.json",
        "policy_sha256": _digest("b"),
        "document_class_thresholds": deepcopy(DOCUMENT_CLASS_THRESHOLDS),
        "approval_ref": f"{base}/threshold-policy-approval.json",
        "approval_sha256": _digest("c"),
        "approval_authority_ref": f"{base}/threshold-approval-authority.json",
        "threshold_review_ref": f"{base}/threshold-review.json",
        "threshold_policy_approved": True,
        "captured_at": captured_at,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    report_ref = f"{base}/report-clinical-en-fr.json"
    packet["quality_report_artifacts"] = [
        {
            "status": "quality_report_artifacts_supplied",
            "artifact_ref": report_ref,
            "artifact_sha256": _digest("d"),
            "report_schema_ref": f"{base}/quality-report-schema.json",
            "provider_model_ref": f"{base}/model-version-20260524.json",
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
            "generated_at": captured_at,
            "current_head_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "reviewed_by": REVIEWER_ID,
            "conforms_to_schema": True,
        }
    ]
    packet["aggregate_ledger_refs"] = {
        "status": "aggregate_ledger_refs_supplied",
        "aggregate_ref": f"{base}/bhs-aggregate-breakdown.json",
        "aggregate_sha256": _digest("e"),
        "ledger_ref": f"{base}/bhs-ledger.jsonl",
        "ledger_sha256": _digest("f"),
        "ledger_line": 27,
        "phase_scorecard_ref": f"{base}/phase-scorecard.md",
        "bhs_manifest_ref": f"{base}/bhs-run-manifest.json",
        "refs_bind_current_commit": True,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    packet["pr_check_refs"] = {
        "status": "pr_check_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/270",
        "pr_body_ref": f"{base}/pr-body-validation.json",
        "required_checks_ref": f"{base}/required-checks.json",
        "check_suite_ref": f"{base}/check-suite.json",
        "quality_gate_ref": f"{base}/quality-gate.json",
        "hosted_ci_ref": f"{base}/hosted-ci.json",
        "head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "checks_bind_current_commit": True,
    }
    packet["independent_reviewer_acceptance"] = {
        "status": "nonclaiming_reviewer_acceptance_supplied",
        "reviewer_id": REVIEWER_ID,
        "candidate_implementer_id": IMPLEMENTER_ID,
        "identity_ref": f"{base}/reviewer-identity.json",
        "identity_sha256": _digest("1"),
        "authority_ref": f"{base}/reviewer-authority.json",
        "authority_sha256": _digest("2"),
        "independence_ref": f"{base}/reviewer-independence.json",
        "independence_sha256": _digest("3"),
        "acceptance_ref": f"{base}/reviewer-nonclaiming-closure-review.json",
        "acceptance_sha256": _digest("4"),
        "acceptance_scope_ref": f"{base}/reviewer-acceptance-scope.json",
        "reviewed_at": captured_at,
        "authority_current_as_of": captured_at,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "independent": True,
        "no_self_review": True,
        "reviewer_accepts_shape_only": True,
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
            "captured_at": captured_at,
            "reviewed_by": REVIEWER_ID,
        }
        for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
    ]
    packet["closure_decision"] = {
        "status": "current_head_benchmark_closure_refs_supplied",
        "provider_model_ref": f"{base}/model-version-20260524.json",
        "benchmark_corpus_ref": f"{base}/corpus.json",
        "dataset_license_ref": f"{base}/dataset-license.json",
        "threshold_policy_ref": f"{base}/threshold-policy.json",
        "quality_report_refs": [report_ref],
        "aggregate_ref": f"{base}/bhs-aggregate-breakdown.json",
        "ledger_ref": f"{base}/bhs-ledger.jsonl",
        "pr_ref": "https://github.com/acme/edc-translation/pull/270",
        "reviewer_id": REVIEWER_ID,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "all_required_refs_present": True,
        "stale_data_rejected": True,
        "placeholders_rejected": True,
        "secret_like_values_rejected": True,
        "overclaim_rejected": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "closure_can_raise_official_bhs": False,
    }
    packet["nonclaimable_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_real_qe_provider_model_evidence": False,
        "helper_claims_representative_benchmark_corpus": False,
        "helper_claims_dataset_license_approval": False,
        "helper_claims_threshold_policy_approval": False,
        "helper_claims_quality_report_acceptance": False,
        "helper_claims_external_artifact_authentication": False,
        "helper_claims_production_or_live_evidence": False,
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
        "rejects_stale_data": True,
        "rejects_placeholders": True,
        "rejects_secret_like_values": True,
        "rejects_overclaims": True,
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
        "real representative benchmark corpus and dataset license proof remain unauthenticated",
        "real independent reviewer acceptance remains unauthenticated",
        "official BHS remains 0 from this helper",
    ]
    return packet


def _digest(char: str) -> str:
    return char * 64
