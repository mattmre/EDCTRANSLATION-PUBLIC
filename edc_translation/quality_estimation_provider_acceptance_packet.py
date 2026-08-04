"""PHASE-27 quality estimation provider acceptance packet validators.

This module validates a local-only PHASE-27 acceptance packet for quality
estimation provider evidence. It checks packet shape, current commit/range
binding, approved QE provider/model refs, representative benchmark corpus refs,
dataset license proof, threshold policy approval, conforming quality report
artifacts, aggregate/ledger refs, PR/check refs, and independent reviewer
acceptance.

It does not authenticate external evidence, run live quality benchmarks, update
shared BHS artifacts, raise official BHS, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)
from edc_translation.quality import (
    DOCUMENT_CLASS_THRESHOLDS,
    QUALITY_REPORT_SCHEMA_FIELDS,
)


PHASE_ID = "PHASE-27"
TEMPLATE_ARTIFACT_TYPE = (
    "phase27_quality_estimation_provider_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase27_quality_estimation_provider_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase27.quality_estimation_provider_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase27.quality_estimation_provider_acceptance_packet.v1"

MIN_REPRESENTATIVE_SAMPLE_COUNT = 100
REQUIRED_METRICS = frozenset(
    {
        "segment_score_distribution",
        "below_threshold_count",
        "document_class_breakdown",
        "human_review_disagreement_rate",
    }
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "phase27_quality_estimation_provider_acceptance_packet_tests",
        "quality_report_schema_validation",
        "threshold_policy_validation",
        "provider_model_approval_validation",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "review_subject",
    "qe_provider_model_evidence",
    "representative_benchmark_corpus",
    "dataset_license_proof",
    "threshold_policy_approval",
    "quality_report_artifacts",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_reviewer_acceptance",
    "command_transcripts",
    "nonclaimable_guardrails",
    "remaining_blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)
REQUIRED_QE_PROVIDER_FIELDS = (
    "status",
    "provider_ref",
    "provider_sha256",
    "model_ref",
    "model_version_ref",
    "model_sha256",
    "approval_status",
    "approval_ref",
    "approval_authority_ref",
    "calibration_summary_ref",
    "quality_evidence_ref",
    "provider_terms_ref",
    "provider_approved_for_phase27",
)
REQUIRED_CORPUS_FIELDS = (
    "status",
    "corpus_id",
    "corpus_version",
    "corpus_ref",
    "corpus_sha256",
    "manifest_ref",
    "benchmark_run_ref",
    "metric_report_ref",
    "human_reference_policy_ref",
    "representative_sample_count",
    "language_pairs",
    "document_classes",
    "metric_set",
)
REQUIRED_LICENSE_FIELDS = (
    "status",
    "dataset_license_ref",
    "license_review_ref",
    "allowed_use_ref",
    "data_origin_ref",
    "redistribution_policy_ref",
    "license_sha256",
    "commercial_or_internal_use_allowed",
    "contains_restricted_phi",
)
REQUIRED_THRESHOLD_FIELDS = (
    "status",
    "policy_ref",
    "policy_sha256",
    "document_class_thresholds",
    "approval_ref",
    "approval_authority_ref",
    "threshold_review_ref",
    "threshold_policy_approved",
)
REQUIRED_REPORT_FIELDS = (
    "artifact_ref",
    "artifact_sha256",
    "report_schema_ref",
    "provider_model_ref",
    "benchmark_corpus_ref",
    "dataset_license_ref",
    "threshold_policy_ref",
    "document_class",
    "language_pair",
    "metric_set",
    "required_schema_fields",
    "score",
    "segment_count",
    "below_threshold_count",
    "generated_at",
    "reviewed_by",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_ref",
    "aggregate_sha256",
    "ledger_ref",
    "ledger_sha256",
    "ledger_line",
    "phase_scorecard_ref",
    "bhs_manifest_ref",
    "refs_bind_current_commit",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "pr_body_ref",
    "required_checks_ref",
    "check_suite_ref",
    "quality_gate_ref",
    "hosted_ci_ref",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "identity_ref",
    "authority_ref",
    "independence_ref",
    "acceptance_ref",
    "acceptance_scope_ref",
    "reviewed_at",
    "independent",
    "no_self_review",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
)
REQUIRED_COMMAND_FIELDS = (
    "name",
    "command_ref",
    "command_sha256",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "reviewed_by",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "helper_claims_official_quality_proof",
    "helper_claims_external_artifact_authentication",
    "helper_claims_production_or_live_evidence",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "requires_approved_qe_provider_model_evidence",
    "requires_representative_benchmark_corpus",
    "requires_dataset_license_proof",
    "requires_threshold_policy_approval",
    "requires_conforming_quality_report_artifacts",
    "requires_aggregate_ledger_refs",
    "requires_pr_check_refs",
    "requires_current_commit_range",
    "requires_independent_reviewer_acceptance",
    "no_official_bhs_movement",
    "no_global_scorecard_update",
    "no_aggregate_json_update",
    "no_ledger_update",
    "no_pr_body_update",
    "template_is_not_evidence",
    "synthetic_packet_only",
)

TEMPLATE_EVIDENCE_STATUSES = frozenset({"template_non_evidence"})
PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "local_quality_estimation_provider_shape_only",
        "provider_acceptance_refs_supplied_not_official",
    }
)
TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_SECTION_STATUSES = frozenset(
    {
        "aggregate_ledger_refs_supplied",
        "benchmark_corpus_refs_supplied",
        "command_transcripts_supplied",
        "dataset_license_refs_supplied",
        "nonclaiming_reviewer_acceptance_supplied",
        "pr_check_refs_supplied",
        "qe_provider_model_refs_supplied",
        "quality_report_artifacts_supplied",
        "threshold_policy_refs_supplied",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "production_live",
        "ready_for_claim",
        "reviewed-approved",
        "score100",
        "score_100",
        "validated",
    }
)
LOCAL_MOCK_REF_PATTERN = re.compile(
    r"(?:^|[/:\\])(?:localhost|127\.0\.0\.1|local|mock|demo|dev|fixture|sample)"
    r"(?:[/:\\]|$)",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "approved QE provider/model evidence must be authenticated outside this helper",
    "representative benchmark corpus and dataset license proof must be reviewed",
    "threshold policy approval and quality report artifacts must be authenticated",
    "aggregate/ledger refs, PR/check refs, and command transcripts need review",
    "independent reviewer acceptance must be real, non-self, and nonclaiming",
    "production/live and official BHS 100 claims remain outside local shape checks",
)


@dataclass(frozen=True)
class Phase27QualityEstimationProviderAcceptancePacketResult:
    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    quality_estimation_provider_acceptance_packet_shape_valid: bool
    acceptance_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    qe_provider_ref: str
    qe_model_ref: str
    benchmark_corpus_ref: str
    dataset_license_ref: str
    threshold_policy_ref: str
    quality_report_artifact_refs: list[str]
    aggregate_ref: str
    ledger_ref: str
    pr_ref: str
    reviewer_id: str
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    official_bhs_score: int
    production_live_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    helper_claims_production_or_live_evidence: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase27_quality_estimation_provider_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-27 provider acceptance contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "minimum_representative_sample_count": MIN_REPRESENTATIVE_SAMPLE_COUNT,
        "required_metrics": sorted(REQUIRED_METRICS),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "requires_approved_qe_provider_model_evidence": True,
        "requires_representative_benchmark_corpus": True,
        "requires_dataset_license_proof": True,
        "requires_threshold_policy_approval": True,
        "requires_conforming_quality_report_artifacts": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_current_commit_range": True,
        "requires_independent_reviewer_acceptance": True,
        "rejects_templates_as_evidence": True,
        "rejects_production_live_overclaims": True,
        "rejects_official_bhs_overclaims": True,
        "official_bhs_without_external_authentication": 0,
        "production_live_without_external_authentication": 0,
        "claimable_100_without_external_authentication": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase27_quality_estimation_provider_acceptance_packet_blockers()
        ),
    }


def quality_estimation_provider_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-27 provider packet template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": "template_non_evidence",
        "template_notice": (
            "This file is a template and is not approved QE provider/model "
            "proof, benchmark proof, dataset license proof, threshold policy "
            "proof, quality report proof, reviewer acceptance, production/live "
            "proof, official BHS proof, or BHS 100 proof."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "review_subject": {
            "repository": "D:/GITHUB/EDC_TRANSLATION",
            "branch": "<current-branch>",
            "current_head_sha": "<current-head-sha>",
            "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
            "generated_at": "<iso-8601-timestamp>",
            "binding_status": "template_required",
        },
        "qe_provider_model_evidence": {
            "status": "missing_real_evidence",
            "provider_ref": "<approved-qe-provider-ref>",
            "provider_sha256": "<sha256-of-approved-provider-evidence>",
            "model_ref": "<approved-qe-model-ref>",
            "model_version_ref": "<approved-qe-model-version-ref>",
            "model_sha256": "<sha256-of-approved-qe-model-evidence>",
            "approval_status": "<approved-for-quality-estimation>",
            "approval_ref": "<qe-provider-model-approval-ref>",
            "approval_authority_ref": "<qe-approval-authority-ref>",
            "calibration_summary_ref": "<qe-calibration-summary-ref>",
            "quality_evidence_ref": "<qe-provider-quality-evidence-ref>",
            "provider_terms_ref": "<qe-provider-terms-ref>",
            "provider_approved_for_phase27": False,
        },
        "representative_benchmark_corpus": {
            "status": "missing_real_evidence",
            "corpus_id": "<representative-corpus-id>",
            "corpus_version": "<representative-corpus-version>",
            "corpus_ref": "<representative-corpus-ref>",
            "corpus_sha256": "<sha256-of-representative-corpus>",
            "manifest_ref": "<representative-corpus-manifest-ref>",
            "benchmark_run_ref": "<benchmark-run-ref>",
            "metric_report_ref": "<benchmark-metric-report-ref>",
            "human_reference_policy_ref": "<human-reference-policy-ref>",
            "representative_sample_count": "<representative-sample-count>",
            "language_pairs": ["<language-pair>"],
            "document_classes": ["<document-class>"],
            "metric_set": ["<benchmark-metric>"],
        },
        "dataset_license_proof": {
            "status": "missing_real_evidence",
            "dataset_license_ref": "<dataset-license-ref>",
            "license_review_ref": "<dataset-license-review-ref>",
            "allowed_use_ref": "<allowed-use-policy-ref>",
            "data_origin_ref": "<dataset-origin-ref>",
            "redistribution_policy_ref": "<redistribution-policy-ref>",
            "license_sha256": "<sha256-of-dataset-license-proof>",
            "commercial_or_internal_use_allowed": False,
            "contains_restricted_phi": False,
        },
        "threshold_policy_approval": {
            "status": "missing_real_evidence",
            "policy_ref": "<threshold-policy-ref>",
            "policy_sha256": "<sha256-of-threshold-policy>",
            "document_class_thresholds": {
                document_class: {
                    "minimum_score": "<minimum-score>",
                    "review_below": "<review-below-score>",
                    "block_below": "<block-below-score>",
                }
                for document_class in DOCUMENT_CLASS_THRESHOLDS
            },
            "approval_ref": "<threshold-policy-approval-ref>",
            "approval_authority_ref": "<threshold-policy-approval-authority-ref>",
            "threshold_review_ref": "<threshold-review-ref>",
            "threshold_policy_approved": False,
        },
        "quality_report_artifacts": [
            {
                "artifact_ref": "<quality-report-artifact-ref>",
                "artifact_sha256": "<sha256-of-quality-report-artifact>",
                "report_schema_ref": "<quality-report-schema-ref>",
                "provider_model_ref": "<approved-qe-model-version-ref>",
                "benchmark_corpus_ref": "<representative-corpus-ref>",
                "dataset_license_ref": "<dataset-license-ref>",
                "threshold_policy_ref": "<threshold-policy-ref>",
                "document_class": "<document-class>",
                "language_pair": "<language-pair>",
                "metric_set": ["<quality-report-metric>"],
                "required_schema_fields": ["<quality-report-schema-field>"],
                "score": "<quality-score>",
                "segment_count": "<segment-count>",
                "below_threshold_count": "<below-threshold-count>",
                "generated_at": "<iso-8601-timestamp>",
                "reviewed_by": "<independent-reviewer-id>",
            }
        ],
        "aggregate_ledger_refs": {
            "status": "template_required",
            "aggregate_ref": "<current-aggregate-breakdown-ref>",
            "aggregate_sha256": "<sha256-of-current-aggregate-breakdown>",
            "ledger_ref": "<current-bhs-ledger-ref>",
            "ledger_sha256": "<sha256-of-current-bhs-ledger>",
            "ledger_line": "<current-ledger-line>",
            "phase_scorecard_ref": "<current-phase-scorecard-ref>",
            "bhs_manifest_ref": "<current-bhs-manifest-ref>",
            "refs_bind_current_commit": False,
        },
        "pr_check_refs": {
            "status": "template_required",
            "pr_ref": "<current-pr-ref>",
            "pr_body_ref": "<current-pr-body-validation-ref>",
            "required_checks_ref": "<required-checks-ref>",
            "check_suite_ref": "<check-suite-ref>",
            "quality_gate_ref": "<quality-gate-ref>",
            "hosted_ci_ref": "<hosted-ci-ref>",
        },
        "independent_reviewer_acceptance": {
            "status": "missing_real_evidence",
            "reviewer_id": "<independent-reviewer-id>",
            "candidate_implementer_id": "<candidate-implementer-id>",
            "identity_ref": "<reviewer-identity-ref>",
            "authority_ref": "<reviewer-authority-ref>",
            "independence_ref": "<reviewer-independence-ref>",
            "acceptance_ref": "<reviewer-nonclaiming-acceptance-ref>",
            "acceptance_scope_ref": "<reviewer-acceptance-scope-ref>",
            "reviewed_at": "<iso-8601-review-time>",
            "independent": False,
            "no_self_review": False,
            "decision_claims_official_bhs": False,
            "decision_claims_claimable_100": False,
        },
        "command_transcripts": [
            {
                "name": "phase27_quality_estimation_provider_acceptance_packet_tests",
                "command_ref": "<phase27-provider-acceptance-test-command-ref>",
                "command_sha256": "<sha256-of-test-command-transcript>",
                "expected_exit_code": "<expected-exit-code>",
                "actual_exit_code": "<actual-exit-code>",
                "redacted": False,
                "reviewed_by": "<independent-reviewer-id>",
            }
        ],
        "nonclaimable_guardrails": {
            "official_bhs_score": None,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "helper_claims_official_quality_proof": False,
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
            "no_official_bhs_movement": True,
            "no_global_scorecard_update": True,
            "no_aggregate_json_update": True,
            "no_ledger_update": True,
            "no_pr_body_update": True,
            "template_is_not_evidence": True,
            "synthetic_packet_only": True,
        },
        "remaining_blockers": [
            "attach approved QE provider/model evidence",
            "attach representative benchmark corpus and dataset license proof",
            "attach approved threshold policy and conforming quality report artifacts",
            "attach aggregate/ledger refs, PR/check refs, current commit/range refs, and independent reviewer acceptance",
            "keep official_bhs_score at 0 and claimable_100 false until evidence is authenticated outside this local helper",
        ],
    }


def phase27_quality_estimation_provider_acceptance_packet_template() -> dict[str, Any]:
    """Return the PHASE-27 provider acceptance template."""

    return quality_estimation_provider_acceptance_packet_template()


def phase27_quality_estimation_provider_acceptance_packet_blockers() -> list[str]:
    """Return blockers that keep local shape validation from BHS 100."""

    return list(BHS_100_BLOCKERS)


def load_phase27_quality_estimation_provider_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the non-evidence JSON template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase27_quality_estimation_provider_acceptance_packet_template(
        payload
    )


def validate_phase27_quality_estimation_provider_acceptance_packet_template(
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate a PHASE-27 template as non-evidence."""

    return _validate(payload, expected_mode="template")


def validate_phase27_quality_estimation_provider_acceptance_packet(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
) -> dict[str, Any]:
    """Validate a supplied PHASE-27 provider acceptance packet shape."""

    return _validate(
        payload,
        expected_mode=None,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase27_quality_estimation_provider_acceptance_packet_summary(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
) -> dict[str, Any]:
    """Return a compact nonclaiming summary for a PHASE-27 provider packet."""

    result = validate_phase27_quality_estimation_provider_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    status = (
        "quality_estimation_provider_refs_shape_supplied"
        if result["packet_shape_valid"]
        else "quality_estimation_provider_refs_missing_or_rejected"
    )
    return {
        "phase": PHASE_ID,
        "status": status,
        "template_shape_valid": result["template_shape_valid"],
        "packet_shape_valid": result["packet_shape_valid"],
        "acceptance_refs_complete": result["acceptance_refs_complete"],
        "official_bhs_score": 0,
        "production_live_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "missing": result["missing"],
        "rejected": result["rejected"],
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _validate(
    payload: Mapping[str, Any],
    *,
    expected_mode: str | None,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            acceptance_refs_complete=False,
            missing=["packet"],
            rejected=["PHASE-27 provider packet must be a JSON object"],
            packet={},
            scope="quality_estimation_provider_acceptance_packet_invalid",
        )

    mode = _mode(payload)
    if expected_mode and mode != expected_mode:
        rejected.append(f"packet must be a {expected_mode}")
    if mode == "template":
        _validate_template(payload, missing=missing, rejected=rejected)
    elif mode == "packet":
        _validate_packet(
            payload,
            missing=missing,
            rejected=rejected,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
        )
    else:
        _validate_required(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing)
        rejected.append("template_only must be true for templates or false for packets")

    template_valid = mode == "template" and not missing and not rejected
    packet_valid = mode == "packet" and not missing and not rejected
    return _result(
        template_shape_valid=template_valid,
        packet_shape_valid=packet_valid,
        acceptance_refs_complete=packet_valid,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=_scope(mode),
    )


def _validate_template(
    payload: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_required(payload, (*REQUIRED_TOP_LEVEL_FIELDS, "template_notice"), "", missing)
    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template artifact_type is invalid")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append("template schema_version is invalid")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-27")
    if payload.get("evidence_status") not in TEMPLATE_EVIDENCE_STATUSES:
        rejected.append("template evidence_status must be template_non_evidence")
    _validate_bhk(payload, missing=missing, rejected=rejected)
    _validate_section_presence(payload, missing=missing, rejected=rejected, template=True)


def _validate_packet(
    payload: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
) -> None:
    _validate_required(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing)
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("packet artifact_type is invalid")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("packet schema_version is invalid")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-27")
    if payload.get("evidence_status") not in PACKET_EVIDENCE_STATUSES:
        rejected.append("packet evidence_status must be local shape-only and nonofficial")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in supplied packets")
    _validate_bhk(payload, missing=missing, rejected=rejected)
    _validate_section_presence(payload, missing=missing, rejected=rejected, template=False)
    _validate_review_subject(
        _mapping(payload.get("review_subject")),
        missing=missing,
        rejected=rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_qe_provider(_mapping(payload.get("qe_provider_model_evidence")), rejected)
    _validate_corpus(_mapping(payload.get("representative_benchmark_corpus")), rejected)
    _validate_license(_mapping(payload.get("dataset_license_proof")), rejected)
    _validate_thresholds(_mapping(payload.get("threshold_policy_approval")), rejected)
    _validate_quality_reports(payload.get("quality_report_artifacts"), missing, rejected)
    _validate_aggregate_ledger(_mapping(payload.get("aggregate_ledger_refs")), rejected)
    _validate_pr_checks(_mapping(payload.get("pr_check_refs")), rejected)
    _validate_reviewer(
        _mapping(payload.get("independent_reviewer_acceptance")),
        rejected,
        implementer_id=implementer_id,
    )
    _validate_commands(payload.get("command_transcripts"), missing, rejected)
    _validate_guardrails(_mapping(payload.get("nonclaimable_guardrails")), rejected)
    _reject_template_refs(payload, rejected=rejected)
    _reject_local_mock_refs(payload, rejected=rejected)
    _reject_placeholders(payload, rejected=rejected)
    _reject_overclaims(payload, rejected=rejected)


def _validate_section_presence(
    payload: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
    template: bool,
) -> None:
    section_specs = (
        ("review_subject", REQUIRED_REVIEW_SUBJECT_FIELDS),
        ("qe_provider_model_evidence", REQUIRED_QE_PROVIDER_FIELDS),
        ("representative_benchmark_corpus", REQUIRED_CORPUS_FIELDS),
        ("dataset_license_proof", REQUIRED_LICENSE_FIELDS),
        ("threshold_policy_approval", REQUIRED_THRESHOLD_FIELDS),
        ("aggregate_ledger_refs", REQUIRED_AGGREGATE_LEDGER_FIELDS),
        ("pr_check_refs", REQUIRED_PR_CHECK_FIELDS),
        ("independent_reviewer_acceptance", REQUIRED_REVIEWER_FIELDS),
        ("nonclaimable_guardrails", REQUIRED_GUARDRAIL_FIELDS),
    )
    for section, fields in section_specs:
        section_payload = payload.get(section)
        if not isinstance(section_payload, Mapping):
            rejected.append(f"{section} must be an object")
            continue
        _validate_required(section_payload, fields, section, missing)
        if "status" in fields:
            status = section_payload.get("status")
            statuses = TEMPLATE_STATUSES if template else PACKET_SECTION_STATUSES
            if status not in statuses:
                rejected.append(f"{section}.status has unsupported status")
    reports = payload.get("quality_report_artifacts")
    if not isinstance(reports, list) or not reports:
        rejected.append("quality_report_artifacts must be a non-empty list")
    else:
        for index, report in enumerate(reports):
            if not isinstance(report, Mapping):
                rejected.append(f"quality_report_artifacts[{index}] must be an object")
                continue
            _validate_required(
                report,
                REQUIRED_REPORT_FIELDS,
                f"quality_report_artifacts[{index}]",
                missing,
            )


def _validate_review_subject(
    review_subject: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
    current_commit_sha: str,
    current_commit_range: str,
) -> None:
    head = str(review_subject.get("current_head_sha", "")).strip()
    reviewed_range = str(review_subject.get("reviewed_commit_range", "")).strip()
    if not _is_full_sha(head):
        rejected.append("review_subject.current_head_sha must be a full 40-character SHA")
    if ".." not in reviewed_range or not _is_full_sha(_range_head(reviewed_range)):
        rejected.append("review_subject.reviewed_commit_range must end in a full SHA")
    if current_commit_sha and head != current_commit_sha:
        rejected.append("review_subject.current_head_sha does not match current HEAD")
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append("review_subject.reviewed_commit_range does not match reviewed range")
    if not review_subject.get("binding_status"):
        missing.append("review_subject.binding_status")


def _validate_qe_provider(provider: Mapping[str, Any], rejected: list[str]) -> None:
    if provider.get("provider_approved_for_phase27") is not True:
        rejected.append("qe_provider_model_evidence.provider_approved_for_phase27 must be true")
    if str(provider.get("approval_status", "")).casefold() not in {
        "approved",
        "approved_for_quality_estimation",
        "approved_for_phase27",
    }:
        rejected.append("qe_provider_model_evidence.approval_status must be approved")
    for field in ("provider_sha256", "model_sha256"):
        if not _is_sha256(str(provider.get(field, ""))):
            rejected.append(f"qe_provider_model_evidence.{field} must be a SHA-256")


def _validate_corpus(corpus: Mapping[str, Any], rejected: list[str]) -> None:
    sample_count = _int_value(corpus.get("representative_sample_count"))
    if sample_count is None or sample_count < MIN_REPRESENTATIVE_SAMPLE_COUNT:
        rejected.append(
            "representative_benchmark_corpus.representative_sample_count "
            f"must be at least {MIN_REPRESENTATIVE_SAMPLE_COUNT}"
        )
    for field in ("language_pairs", "document_classes"):
        if not _string_list(corpus.get(field)):
            rejected.append(f"representative_benchmark_corpus.{field} must be non-empty")
    if not REQUIRED_METRICS.issubset(set(_string_list(corpus.get("metric_set")))):
        rejected.append("representative_benchmark_corpus.metric_set missing required metrics")
    if not _is_sha256(str(corpus.get("corpus_sha256", ""))):
        rejected.append("representative_benchmark_corpus.corpus_sha256 must be a SHA-256")


def _validate_license(license_proof: Mapping[str, Any], rejected: list[str]) -> None:
    if license_proof.get("commercial_or_internal_use_allowed") is not True:
        rejected.append(
            "dataset_license_proof.commercial_or_internal_use_allowed must be true"
        )
    if license_proof.get("contains_restricted_phi") is not False:
        rejected.append("dataset_license_proof.contains_restricted_phi must be false")
    if not _is_sha256(str(license_proof.get("license_sha256", ""))):
        rejected.append("dataset_license_proof.license_sha256 must be a SHA-256")


def _validate_thresholds(threshold: Mapping[str, Any], rejected: list[str]) -> None:
    if threshold.get("threshold_policy_approved") is not True:
        rejected.append("threshold_policy_approval.threshold_policy_approved must be true")
    if not _is_sha256(str(threshold.get("policy_sha256", ""))):
        rejected.append("threshold_policy_approval.policy_sha256 must be a SHA-256")
    thresholds = threshold.get("document_class_thresholds")
    if not isinstance(thresholds, Mapping):
        rejected.append("threshold_policy_approval.document_class_thresholds must be an object")
        return
    for document_class in DOCUMENT_CLASS_THRESHOLDS:
        values = _mapping(thresholds.get(document_class))
        if not values:
            rejected.append(f"threshold_policy_approval.{document_class} thresholds missing")
            continue
        minimum = _float_value(values.get("minimum_score"))
        review_below = _float_value(values.get("review_below"))
        block_below = _float_value(values.get("block_below"))
        if minimum is None or review_below is None or block_below is None:
            rejected.append(f"threshold_policy_approval.{document_class} thresholds must be numeric")
            continue
        if not 0 <= block_below < minimum < review_below <= 1:
            rejected.append(
                f"threshold_policy_approval.{document_class} must satisfy "
                "0 <= block_below < minimum_score < review_below <= 1"
            )


def _validate_quality_reports(
    reports: Any,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(reports, list) or not reports:
        return
    for index, report in enumerate(reports):
        if not isinstance(report, Mapping):
            continue
        prefix = f"quality_report_artifacts[{index}]"
        metric_set = set(_string_list(report.get("metric_set")))
        if not REQUIRED_METRICS.issubset(metric_set):
            rejected.append(f"{prefix}.metric_set missing required metrics")
        schema_fields = set(_string_list(report.get("required_schema_fields")))
        if not set(QUALITY_REPORT_SCHEMA_FIELDS).issubset(schema_fields):
            missing.append(f"{prefix}.required_schema_fields")
        score = _float_value(report.get("score"))
        if score is None or not 0 <= score <= 1:
            rejected.append(f"{prefix}.score must be between 0 and 1")
        segment_count = _int_value(report.get("segment_count"))
        below_threshold_count = _int_value(report.get("below_threshold_count"))
        if segment_count is None or segment_count <= 0:
            rejected.append(f"{prefix}.segment_count must be positive")
        if below_threshold_count is None or below_threshold_count < 0:
            rejected.append(f"{prefix}.below_threshold_count must be non-negative")
        if (
            segment_count is not None
            and below_threshold_count is not None
            and below_threshold_count > segment_count
        ):
            rejected.append(f"{prefix}.below_threshold_count cannot exceed segment_count")
        if report.get("document_class") not in DOCUMENT_CLASS_THRESHOLDS:
            rejected.append(f"{prefix}.document_class is not configured")
        if not _is_sha256(str(report.get("artifact_sha256", ""))):
            rejected.append(f"{prefix}.artifact_sha256 must be a SHA-256")


def _validate_aggregate_ledger(
    aggregate: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in ("aggregate_sha256", "ledger_sha256"):
        if not _is_sha256(str(aggregate.get(field, ""))):
            rejected.append(f"aggregate_ledger_refs.{field} must be a SHA-256")
    if aggregate.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    if _int_value(aggregate.get("ledger_line")) is None:
        rejected.append("aggregate_ledger_refs.ledger_line must be an integer")


def _validate_pr_checks(pr_checks: Mapping[str, Any], rejected: list[str]) -> None:
    pr_ref = str(pr_checks.get("pr_ref", "")).strip()
    if not pr_ref.startswith("https://"):
        rejected.append("pr_check_refs.pr_ref must be an https URL")


def _validate_reviewer(
    reviewer: Mapping[str, Any],
    rejected: list[str],
    *,
    implementer_id: str,
) -> None:
    reviewer_id = str(reviewer.get("reviewer_id", "")).strip()
    candidate_id = str(reviewer.get("candidate_implementer_id", "")).strip()
    if reviewer.get("independent") is not True:
        rejected.append("independent_reviewer_acceptance.independent must be true")
    if reviewer.get("no_self_review") is not True:
        rejected.append("independent_reviewer_acceptance.no_self_review must be true")
    if reviewer.get("decision_claims_official_bhs") is not False:
        rejected.append(
            "independent_reviewer_acceptance.decision_claims_official_bhs must be false"
        )
    if reviewer.get("decision_claims_claimable_100") is not False:
        rejected.append(
            "independent_reviewer_acceptance.decision_claims_claimable_100 must be false"
        )
    if implementer_id and candidate_id != implementer_id:
        rejected.append(
            "independent_reviewer_acceptance.candidate_implementer_id "
            "does not match implementer"
        )
    if implementer_id and reviewer_id == implementer_id:
        rejected.append("independent_reviewer_acceptance.reviewer_id must not self-review")


def _validate_commands(commands: Any, missing: list[str], rejected: list[str]) -> None:
    if not isinstance(commands, list) or not commands:
        rejected.append("command_transcripts must be a non-empty list")
        return
    names: set[str] = set()
    for index, command in enumerate(commands):
        if not isinstance(command, Mapping):
            rejected.append(f"command_transcripts[{index}] must be an object")
            continue
        _validate_required(
            command,
            REQUIRED_COMMAND_FIELDS,
            f"command_transcripts[{index}]",
            missing,
        )
        names.add(str(command.get("name", "")).strip())
        if command.get("expected_exit_code") != command.get("actual_exit_code"):
            rejected.append(f"command_transcripts[{index}] exit code mismatch")
        if command.get("redacted") is not True:
            rejected.append(f"command_transcripts[{index}].redacted must be true")
        if not _is_sha256(str(command.get("command_sha256", ""))):
            rejected.append(f"command_transcripts[{index}].command_sha256 must be a SHA-256")
    missing_names = sorted(REQUIRED_COMMAND_NAMES.difference(names))
    if missing_names:
        rejected.append(
            "command_transcripts missing required commands: " + ", ".join(missing_names)
        )


def _validate_guardrails(guardrails: Mapping[str, Any], rejected: list[str]) -> None:
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("nonclaimable_guardrails.official_bhs_score must be null or 0")
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "helper_claims_official_quality_proof",
        "helper_claims_external_artifact_authentication",
        "helper_claims_production_or_live_evidence",
        "local_shape_validation_can_raise_official_bhs",
    )
    for field in false_fields:
        if guardrails.get(field) is not False:
            rejected.append(f"nonclaimable_guardrails.{field} must be false")
    true_fields = (
        "local_shape_validation_only",
        "requires_approved_qe_provider_model_evidence",
        "requires_representative_benchmark_corpus",
        "requires_dataset_license_proof",
        "requires_threshold_policy_approval",
        "requires_conforming_quality_report_artifacts",
        "requires_aggregate_ledger_refs",
        "requires_pr_check_refs",
        "requires_current_commit_range",
        "requires_independent_reviewer_acceptance",
        "no_official_bhs_movement",
        "no_global_scorecard_update",
        "no_aggregate_json_update",
        "no_ledger_update",
        "no_pr_body_update",
        "template_is_not_evidence",
        "synthetic_packet_only",
    )
    for field in true_fields:
        if guardrails.get(field) is not True:
            rejected.append(f"nonclaimable_guardrails.{field} must be true")


def _validate_bhk(
    payload: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    bhk = payload.get("brutal_honesty_kit")
    if not isinstance(bhk, Mapping):
        missing.append("brutal_honesty_kit")
        return
    if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match Brutal Honesty Kit")
    if bhk.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_required(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{prefix}.{field}" if prefix else field)
            continue
        if field == "official_bhs_score":
            continue
        if _is_blank(payload.get(field)):
            missing.append(f"{prefix}.{field}" if prefix else field)


def _reject_template_refs(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_template_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_refs(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_template_ref(value):
        _add_rejection(rejected, f"{path} must not reference template evidence")


def _reject_local_mock_refs(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_local_mock_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_local_mock_refs(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_local_mock_ref(value):
        _add_rejection(rejected, f"{path} must not reference local/mock/dev evidence")


def _reject_placeholders(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_placeholders(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder(value):
        _add_rejection(rejected, f"{path} must not contain placeholder/TBD text")


def _reject_overclaims(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in _boolean_claim_keys() and nested is True:
                _add_rejection(rejected, f"{nested_path} must not be true")
            if lowered in _score_claim_keys() and _int_value(nested) == 100:
                _add_rejection(rejected, f"{nested_path} must not be 100")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not claim completion or score100",
                )
            _reject_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    acceptance_refs_complete: bool,
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    review_subject = _mapping(packet.get("review_subject"))
    provider = _mapping(packet.get("qe_provider_model_evidence"))
    corpus = _mapping(packet.get("representative_benchmark_corpus"))
    license_proof = _mapping(packet.get("dataset_license_proof"))
    threshold = _mapping(packet.get("threshold_policy_approval"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    reviewer = _mapping(packet.get("independent_reviewer_acceptance"))
    blockers = [*missing, *rejected]
    return Phase27QualityEstimationProviderAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        quality_estimation_provider_acceptance_packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=acceptance_refs_complete,
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        qe_provider_ref=str(provider.get("provider_ref", "")),
        qe_model_ref=str(provider.get("model_ref", "")),
        benchmark_corpus_ref=str(corpus.get("corpus_ref", "")),
        dataset_license_ref=str(license_proof.get("dataset_license_ref", "")),
        threshold_policy_ref=str(threshold.get("policy_ref", "")),
        quality_report_artifact_refs=_quality_report_refs(
            packet.get("quality_report_artifacts")
        ),
        aggregate_ref=str(aggregate.get("aggregate_ref", "")),
        ledger_ref=str(aggregate.get("ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        reviewer_id=str(reviewer.get("reviewer_id", "")),
        missing=missing,
        rejected=rejected,
        blockers=blockers,
        official_bhs_score=0,
        production_live_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        helper_claims_production_or_live_evidence=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _quality_report_refs(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    refs: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            ref = str(item.get("artifact_ref", "")).strip()
            if ref:
                refs.append(ref)
    return refs


def _mode(payload: Mapping[str, Any]) -> str:
    if payload.get("template_only") is True:
        return "template"
    if payload.get("template_only") is False:
        return "packet"
    return "invalid"


def _scope(mode: str) -> str:
    if mode == "template":
        return "quality_estimation_provider_acceptance_packet_template_validation"
    if mode == "packet":
        return "quality_estimation_provider_acceptance_packet_shape_only"
    return "quality_estimation_provider_acceptance_packet_invalid"




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, Mapping):
        return not value
    if isinstance(value, (list, tuple, set)):
        return not value
    return False


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _is_sha256(value: str) -> bool:
    if len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _float_value(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return (
        "placeholder" in lowered
        or "replace-me" in lowered
        or lowered.startswith("todo")
        or lowered.startswith("tbd")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template." in lowered
        or lowered.endswith(".template.json")
        or "/evidence-templates/" in lowered
        or "\\evidence-templates\\" in lowered
        or lowered.startswith("template://")
    )


def _is_local_mock_ref(value: str) -> bool:
    return LOCAL_MOCK_REF_PATTERN.search(value.strip()) is not None


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in CLAIMING_STATUSES


def _boolean_claim_keys() -> set[str]:
    return {
        "claimable_100",
        "claimable_bhs_100",
        "decision_claims_claimable_100",
        "decision_claims_official_bhs",
        "helper_claims_external_artifact_authentication",
        "helper_claims_official_quality_proof",
        "helper_claims_production_or_live_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "live_evidence_claimed",
        "production_live_evidence_claimed",
        "score_claimed",
        "bhs_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {"official_bhs_score", "official_score", "reviewed_official_score"}


def _status_claim_keys() -> set[str]:
    return {"acceptance_status", "evidence_status", "review_status", "status"}


def _add_rejection(rejected: list[str], message: str) -> None:
    if message not in rejected:
        rejected.append(message)
