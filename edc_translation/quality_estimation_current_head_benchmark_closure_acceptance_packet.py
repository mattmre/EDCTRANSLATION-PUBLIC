"""PHASE-27 current-HEAD benchmark closure acceptance packet validation.

This module validates a local-only packet shape for closing the remaining
PHASE-27 quality-estimation evidence blockers at the current HEAD. It checks
that a supplied packet binds approved QE provider/model refs, representative
benchmark corpus refs, dataset license proof, threshold policy approval,
quality report artifacts, aggregate/ledger refs, PR/check refs, command
transcripts, and independent reviewer acceptance to the same commit/range.

It deliberately does not authenticate external evidence, run benchmarks, update
shared BHS artifacts, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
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
    "phase27_quality_estimation_current_head_benchmark_closure_"
    "acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase27.quality_estimation_current_head_benchmark_closure_"
    "acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase27.quality_estimation_current_head_benchmark_closure_"
    "acceptance_packet.v1"
)

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_current_head_benchmark_closure_shape_only"
FRESHNESS_WINDOW_DAYS = 14
MIN_REPRESENTATIVE_SAMPLE_COUNT = 100
MIN_LANGUAGE_PAIRS = 2
MIN_DOCUMENT_CLASSES = 3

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
        "phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_tests",
        "quality_report_schema_validation",
        "threshold_policy_validation",
        "provider_model_approval_validation",
        "benchmark_corpus_representativeness_validation",
        "dataset_license_validation",
        "current_head_range_binding_validation",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "provider_model_evidence",
    "benchmark_corpus_evidence",
    "dataset_license_evidence",
    "threshold_policy_evidence",
    "quality_report_artifacts",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "command_transcripts",
    "independent_reviewer_acceptance",
    "closure_decision",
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
REQUIRED_PROVIDER_FIELDS = (
    "status",
    "provider_ref",
    "provider_sha256",
    "model_ref",
    "model_sha256",
    "model_version_ref",
    "model_version_sha256",
    "approval_status",
    "approval_ref",
    "approval_sha256",
    "approval_authority_ref",
    "provider_terms_ref",
    "calibration_report_ref",
    "quality_evidence_ref",
    "approved_for_quality_estimation",
    "captured_at",
    "current_head_sha",
    "reviewed_commit_range",
)
REQUIRED_CORPUS_FIELDS = (
    "status",
    "corpus_id",
    "corpus_version",
    "corpus_ref",
    "corpus_sha256",
    "manifest_ref",
    "manifest_sha256",
    "benchmark_run_ref",
    "benchmark_run_sha256",
    "metric_report_ref",
    "metric_report_sha256",
    "human_reference_policy_ref",
    "representative_sample_count",
    "language_pairs",
    "document_classes",
    "metric_set",
    "captured_at",
    "current_head_sha",
    "reviewed_commit_range",
)
REQUIRED_LICENSE_FIELDS = (
    "status",
    "dataset_license_ref",
    "license_sha256",
    "license_review_ref",
    "license_review_sha256",
    "allowed_use_ref",
    "data_origin_ref",
    "redistribution_policy_ref",
    "commercial_or_internal_use_allowed",
    "contains_restricted_phi",
    "captured_at",
)
REQUIRED_THRESHOLD_FIELDS = (
    "status",
    "policy_ref",
    "policy_sha256",
    "document_class_thresholds",
    "approval_ref",
    "approval_sha256",
    "approval_authority_ref",
    "threshold_review_ref",
    "threshold_policy_approved",
    "captured_at",
    "current_head_sha",
    "reviewed_commit_range",
)
REQUIRED_REPORT_FIELDS = (
    "status",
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
    "current_head_sha",
    "reviewed_commit_range",
    "reviewed_by",
    "conforms_to_schema",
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
    "current_head_sha",
    "reviewed_commit_range",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "pr_body_ref",
    "required_checks_ref",
    "check_suite_ref",
    "quality_gate_ref",
    "hosted_ci_ref",
    "head_sha",
    "reviewed_commit_range",
    "checks_bind_current_commit",
)
REQUIRED_COMMAND_FIELDS = (
    "name",
    "command_ref",
    "command_sha256",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "captured_at",
    "reviewed_by",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "identity_ref",
    "identity_sha256",
    "authority_ref",
    "authority_sha256",
    "independence_ref",
    "independence_sha256",
    "acceptance_ref",
    "acceptance_sha256",
    "acceptance_scope_ref",
    "reviewed_at",
    "authority_current_as_of",
    "current_head_sha",
    "reviewed_commit_range",
    "independent",
    "no_self_review",
    "reviewer_accepts_shape_only",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
)
REQUIRED_CLOSURE_FIELDS = (
    "status",
    "provider_model_ref",
    "benchmark_corpus_ref",
    "dataset_license_ref",
    "threshold_policy_ref",
    "quality_report_refs",
    "aggregate_ref",
    "ledger_ref",
    "pr_ref",
    "reviewer_id",
    "current_head_sha",
    "reviewed_commit_range",
    "all_required_refs_present",
    "stale_data_rejected",
    "placeholders_rejected",
    "secret_like_values_rejected",
    "overclaim_rejected",
    "official_bhs_score",
    "claimable_100",
    "closure_can_raise_official_bhs",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "helper_claims_real_qe_provider_model_evidence",
    "helper_claims_representative_benchmark_corpus",
    "helper_claims_dataset_license_approval",
    "helper_claims_threshold_policy_approval",
    "helper_claims_quality_report_acceptance",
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
    "rejects_stale_data",
    "rejects_placeholders",
    "rejects_secret_like_values",
    "rejects_overclaims",
    "no_official_bhs_movement",
    "no_global_scorecard_update",
    "no_aggregate_json_update",
    "no_ledger_update",
    "no_pr_body_update",
    "template_is_not_evidence",
    "synthetic_packet_only",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "provider_model_evidence": REQUIRED_PROVIDER_FIELDS,
    "benchmark_corpus_evidence": REQUIRED_CORPUS_FIELDS,
    "dataset_license_evidence": REQUIRED_LICENSE_FIELDS,
    "threshold_policy_evidence": REQUIRED_THRESHOLD_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "independent_reviewer_acceptance": REQUIRED_REVIEWER_FIELDS,
    "closure_decision": REQUIRED_CLOSURE_FIELDS,
    "nonclaimable_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}
REF_FIELDS_BY_SECTION = {
    "provider_model_evidence": (
        "provider_ref",
        "model_ref",
        "model_version_ref",
        "approval_ref",
        "approval_authority_ref",
        "provider_terms_ref",
        "calibration_report_ref",
        "quality_evidence_ref",
    ),
    "benchmark_corpus_evidence": (
        "corpus_ref",
        "manifest_ref",
        "benchmark_run_ref",
        "metric_report_ref",
        "human_reference_policy_ref",
    ),
    "dataset_license_evidence": (
        "dataset_license_ref",
        "license_review_ref",
        "allowed_use_ref",
        "data_origin_ref",
        "redistribution_policy_ref",
    ),
    "threshold_policy_evidence": (
        "policy_ref",
        "approval_ref",
        "approval_authority_ref",
        "threshold_review_ref",
    ),
    "aggregate_ledger_refs": (
        "aggregate_ref",
        "ledger_ref",
        "phase_scorecard_ref",
        "bhs_manifest_ref",
    ),
    "pr_check_refs": (
        "pr_ref",
        "pr_body_ref",
        "required_checks_ref",
        "check_suite_ref",
        "quality_gate_ref",
        "hosted_ci_ref",
    ),
    "independent_reviewer_acceptance": (
        "identity_ref",
        "authority_ref",
        "independence_ref",
        "acceptance_ref",
        "acceptance_scope_ref",
    ),
}
DIGEST_FIELDS_BY_SECTION = {
    "provider_model_evidence": (
        "provider_sha256",
        "model_sha256",
        "model_version_sha256",
        "approval_sha256",
    ),
    "benchmark_corpus_evidence": (
        "corpus_sha256",
        "manifest_sha256",
        "benchmark_run_sha256",
        "metric_report_sha256",
    ),
    "dataset_license_evidence": ("license_sha256", "license_review_sha256"),
    "threshold_policy_evidence": ("policy_sha256", "approval_sha256"),
    "aggregate_ledger_refs": ("aggregate_sha256", "ledger_sha256"),
    "independent_reviewer_acceptance": (
        "identity_sha256",
        "authority_sha256",
        "independence_sha256",
        "acceptance_sha256",
    ),
}
HEAD_RANGE_FIELDS_BY_SECTION = {
    "review_subject": ("current_head_sha", "reviewed_commit_range"),
    "provider_model_evidence": ("current_head_sha", "reviewed_commit_range"),
    "benchmark_corpus_evidence": ("current_head_sha", "reviewed_commit_range"),
    "threshold_policy_evidence": ("current_head_sha", "reviewed_commit_range"),
    "aggregate_ledger_refs": ("current_head_sha", "reviewed_commit_range"),
    "pr_check_refs": ("head_sha", "reviewed_commit_range"),
    "independent_reviewer_acceptance": ("current_head_sha", "reviewed_commit_range"),
    "closure_decision": ("current_head_sha", "reviewed_commit_range"),
}

TEMPLATE_STATUSES = frozenset(
    {"template_required", "missing_real_evidence", "placeholder_non_evidence"}
)
PACKET_STATUSES = frozenset(
    {
        "aggregate_ledger_refs_supplied",
        "benchmark_corpus_refs_supplied",
        "command_transcripts_supplied",
        "current_head_benchmark_closure_refs_supplied",
        "dataset_license_refs_supplied",
        "nonclaiming_reviewer_acceptance_supplied",
        "pr_check_refs_supplied",
        "provider_model_refs_supplied",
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
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "apikey",
        "auth_token",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "credentials",
        "password",
        "private_key",
        "raw_secret",
        "refresh_token",
        "secret",
        "secret_key",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset(
    {
        "rejects_secret_like_values",
        "secret_like_values_rejected",
    }
)
SECRET_VALUE_MARKERS = (
    "-----BEGIN ",
    "AKIA",
    "Bearer ",
    "ghp_",
    "sk-",
    "xoxb-",
)
PLACEHOLDER_MARKERS = ("<", ">", "placeholder", "replace-me", "tbd", "todo")
CLAIM_TEXT_MARKERS = (
    "bhs 100 achieved",
    "claimable_100=true",
    "claimable bhs 100 achieved",
    "official bhs 100 achieved",
    "official score 100",
    "production complete",
    "score100",
    "score_100",
)
SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
SHA256_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")

BHS_100_BLOCKERS = (
    "PHASE-27 current-HEAD benchmark closure validation is local shape-only.",
    "Real approved QE provider/model evidence must be externally authenticated.",
    "Representative benchmark corpus and dataset license proof must be "
    "externally reviewed.",
    "Threshold policy approval and conforming quality report artifacts must be "
    "accepted outside this helper.",
    "Aggregate/ledger refs, PR/check refs, and command transcripts must be "
    "bound to the current commit and reviewed.",
    "Independent reviewer identity, authority, independence, and no-self-review "
    "acceptance must be externally authenticated.",
    "Stale data, placeholders, secret-like values, and BHS 100 overclaims remain "
    "fail-closed rejection conditions.",
    "This helper cannot update scorecard, aggregate JSON, ledger, PR body, "
    "official BHS score, or claimable_100.",
)


@dataclass(frozen=True)
class Phase27QualityEstimationCurrentHeadBenchmarkClosureResult:
    """Structured result for PHASE-27 current-HEAD benchmark closure validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    current_head_benchmark_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    provider_model_ref: str
    benchmark_corpus_ref: str
    dataset_license_ref: str
    threshold_policy_ref: str
    quality_report_artifact_refs: list[str]
    aggregate_ref: str
    ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the fail-closed PHASE-27 current-HEAD closure contract."""

    return {
        "phase": PHASE_ID,
        "scope": "quality_estimation_current_head_benchmark_closure_shape_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_metrics": sorted(REQUIRED_METRICS),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "freshness_window_days": FRESHNESS_WINDOW_DAYS,
        "minimum_representative_sample_count": MIN_REPRESENTATIVE_SAMPLE_COUNT,
        "minimum_language_pairs": MIN_LANGUAGE_PAIRS,
        "minimum_document_classes": MIN_DOCUMENT_CLASSES,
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
        "rejects_placeholders_tbd": True,
        "rejects_stale_data": True,
        "rejects_secret_like_values": True,
        "rejects_official_bhs_or_bhs100_overclaims": True,
        "official_bhs_without_external_authentication": 0,
        "claimable_100_without_external_authentication": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_blockers()
        ),
    }


def phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain after local current-HEAD closure validation."""

    return list(BHS_100_BLOCKERS)


def quality_estimation_current_head_benchmark_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return a fresh non-evidence PHASE-27 current-HEAD closure template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_template(
        payload
    )


def validate_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a PHASE-27 current-HEAD benchmark closure template."""

    return _validate(payload, mode="template")


def validate_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase27",
    current_time: str | datetime | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-27 current-HEAD benchmark closure packet.

    A valid packet proves only local shape completeness. It does not
    authenticate the referenced evidence and always remains nonclaiming.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        current_time=current_time,
    )


def phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase27",
    current_time: str | datetime | None = None,
) -> dict[str, Any]:
    """Return a compact nonclaiming summary for a supplied closure packet."""

    result = (
        validate_phase27_quality_estimation_current_head_benchmark_closure_acceptance_packet(
            payload,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
            current_time=current_time,
        )
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "current_head_benchmark_closure_refs_supplied"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "current_head_benchmark_closure_refs_complete": result[
            "current_head_benchmark_closure_refs_complete"
        ],
        "current_head_sha": result["current_head_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "provider_model_ref": result["provider_model_ref"],
        "benchmark_corpus_ref": result["benchmark_corpus_ref"],
        "dataset_license_ref": result["dataset_license_ref"],
        "threshold_policy_ref": result["threshold_policy_ref"],
        "quality_report_artifact_refs": result["quality_report_artifact_refs"],
        "aggregate_ref": result["aggregate_ref"],
        "ledger_ref": result["ledger_ref"],
        "pr_ref": result["pr_ref"],
        "reviewer_id": result["reviewer_id"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing_count": len(result["missing"]),
        "rejected_count": len(result["rejected"]),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
    current_time: str | datetime | None = None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase27_current_head_benchmark_closure_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            refs_complete=False,
            missing=[],
            rejected=[
                "PHASE-27 current-HEAD benchmark closure packet must be an object"
            ],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(
        _mapping(payload.get("brutal_honesty_kit")),
        missing=missing,
        rejected=rejected,
    )

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing=missing)
        _validate_section_status(section_name, section, mode=mode, rejected=rejected)
        _validate_section_refs(section_name, section, mode=mode, rejected=rejected)
        _validate_section_digests(section_name, section, mode=mode, rejected=rejected)

    reports = _validate_quality_reports(
        payload.get("quality_report_artifacts"),
        mode=mode,
        provider_model_ref=_text(
            sections.get("provider_model_evidence", {}).get("model_version_ref")
        ),
        benchmark_corpus_ref=_text(
            sections.get("benchmark_corpus_evidence", {}).get("corpus_ref")
        ),
        dataset_license_ref=_text(
            sections.get("dataset_license_evidence", {}).get("dataset_license_ref")
        ),
        threshold_policy_ref=_text(
            sections.get("threshold_policy_evidence", {}).get("policy_ref")
        ),
        reviewer_id=_text(
            sections.get("independent_reviewer_acceptance", {}).get("reviewer_id")
        ),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_command_transcripts(
        payload.get("command_transcripts"),
        mode=mode,
        reviewer_id=_text(
            sections.get("independent_reviewer_acceptance", {}).get("reviewer_id")
        ),
        current_time=current_time,
        missing=missing,
        rejected=rejected,
    )

    if mode == "packet":
        _validate_current_bindings(
            sections,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_freshness(
            payload,
            current_time=current_time,
            rejected=rejected,
        )
        _validate_provider(sections.get("provider_model_evidence", {}), rejected)
        _validate_corpus(sections.get("benchmark_corpus_evidence", {}), rejected)
        _validate_license(sections.get("dataset_license_evidence", {}), rejected)
        _validate_thresholds(sections.get("threshold_policy_evidence", {}), rejected)
        _validate_aggregate_ledger(
            sections.get("aggregate_ledger_refs", {}),
            rejected,
        )
        _validate_pr_checks(sections.get("pr_check_refs", {}), rejected)
        _validate_reviewer(
            sections.get("independent_reviewer_acceptance", {}),
            implementer_id=implementer_id,
            rejected=rejected,
        )
        _validate_closure_decision(
            sections.get("closure_decision", {}),
            sections=sections,
            report_refs=[_text(report.get("artifact_ref")) for report in reports],
            rejected=rejected,
        )
        _validate_guardrails(sections.get("nonclaimable_guardrails", {}), rejected)
        _reject_placeholders(payload, rejected=rejected)
        _reject_template_refs(payload, rejected=rejected)
        _reject_local_mock_refs(payload, rejected=rejected)
        _reject_secret_like_metadata(payload, rejected=rejected)
        _reject_overclaims(payload, rejected=rejected)
        _reject_claim_text(payload, rejected=rejected)

    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase27_current_head_benchmark_closure_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        refs_complete=packet_shape_valid,
        missing=missing,
        rejected=rejected,
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    expected_artifact = (
        TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    )
    expected_schema = (
        TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    )
    expected_template_only = mode == "template"
    expected_evidence_status = (
        TEMPLATE_EVIDENCE_STATUS if mode == "template" else PACKET_EVIDENCE_STATUS
    )
    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        rejected.append(f"template_only must be {str(expected_template_only).lower()}")
    if payload.get("evidence_status") != expected_evidence_status:
        rejected.append(f"evidence_status must be {expected_evidence_status}")


def _validate_bhk(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not section:
        missing.append("brutal_honesty_kit")
        return
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match Brutal Honesty Kit")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_section_status(
    section_name: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    status = _text(section.get("status"))
    if not status:
        return
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_STATUSES
    if status not in allowed:
        rejected.append(f"{section_name}.status must be one of {sorted(allowed)}")
    if mode == "packet" and _is_claiming_status(status):
        rejected.append(f"{section_name}.status must not claim acceptance or score100")


def _validate_section_refs(
    section_name: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    for field in REF_FIELDS_BY_SECTION.get(section_name, ()):
        path = f"{section_name}.{field}"
        value = _text(section.get(field))
        if mode == "template":
            if value and not _is_placeholder(value):
                rejected.append(f"{path} must be a placeholder in the template")
            continue
        reason = _invalid_ref_reason(value)
        if reason:
            rejected.append(f"{path} {reason}")


def _validate_section_digests(
    section_name: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    for field in DIGEST_FIELDS_BY_SECTION.get(section_name, ()):
        path = f"{section_name}.{field}"
        value = _text(section.get(field))
        if mode == "template":
            if value and not _is_placeholder(value):
                rejected.append(f"{path} must be a placeholder in the template")
            continue
        if not _is_sha256(value):
            rejected.append(f"{path} must be a SHA-256 digest")


def _validate_quality_reports(
    value: Any,
    *,
    mode: str,
    provider_model_ref: str,
    benchmark_corpus_ref: str,
    dataset_license_ref: str,
    threshold_policy_ref: str,
    reviewer_id: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> list[Mapping[str, Any]]:
    if not isinstance(value, list) or not value:
        missing.append("quality_report_artifacts")
        return []

    reports: list[Mapping[str, Any]] = []
    for index, item in enumerate(value):
        prefix = f"quality_report_artifacts[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be an object")
            continue
        reports.append(item)
        _require_fields(item, REQUIRED_REPORT_FIELDS, prefix, missing=missing)
        _validate_section_status(prefix, item, mode=mode, rejected=rejected)
        if mode == "template":
            continue
        for field in (
            "artifact_ref",
            "report_schema_ref",
            "provider_model_ref",
            "benchmark_corpus_ref",
            "dataset_license_ref",
            "threshold_policy_ref",
        ):
            reason = _invalid_ref_reason(_text(item.get(field)))
            if reason:
                rejected.append(f"{prefix}.{field} {reason}")
        if not _is_sha256(_text(item.get("artifact_sha256"))):
            rejected.append(f"{prefix}.artifact_sha256 must be a SHA-256 digest")
        metric_set = set(_string_list(item.get("metric_set")))
        if not REQUIRED_METRICS.issubset(metric_set):
            rejected.append(f"{prefix}.metric_set missing required metrics")
        schema_fields = set(_string_list(item.get("required_schema_fields")))
        if not set(QUALITY_REPORT_SCHEMA_FIELDS).issubset(schema_fields):
            missing.append(f"{prefix}.required_schema_fields")
        score = _float_value(item.get("score"))
        if score is None or not 0 <= score <= 1:
            rejected.append(f"{prefix}.score must be between 0 and 1")
        segment_count = _int_value(item.get("segment_count"))
        below_threshold_count = _int_value(item.get("below_threshold_count"))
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
        if item.get("document_class") not in DOCUMENT_CLASS_THRESHOLDS:
            rejected.append(f"{prefix}.document_class is not configured")
        if item.get("conforms_to_schema") is not True:
            rejected.append(f"{prefix}.conforms_to_schema must be true")
        if _text(item.get("provider_model_ref")) != provider_model_ref:
            rejected.append(f"{prefix}.provider_model_ref must match provider evidence")
        if _text(item.get("benchmark_corpus_ref")) != benchmark_corpus_ref:
            rejected.append(
                f"{prefix}.benchmark_corpus_ref must match benchmark corpus evidence"
            )
        if _text(item.get("dataset_license_ref")) != dataset_license_ref:
            rejected.append(
                f"{prefix}.dataset_license_ref must match dataset license evidence"
            )
        if _text(item.get("threshold_policy_ref")) != threshold_policy_ref:
            rejected.append(
                f"{prefix}.threshold_policy_ref must match threshold policy evidence"
            )
        if reviewer_id and _text(item.get("reviewed_by")) != reviewer_id:
            rejected.append(f"{prefix}.reviewed_by must match independent reviewer")
        _validate_head_range_values(
            prefix,
            _text(item.get("current_head_sha")),
            _text(item.get("reviewed_commit_range")),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    return reports


def _validate_command_transcripts(
    value: Any,
    *,
    mode: str,
    reviewer_id: str,
    current_time: str | datetime | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(value, list) or not value:
        missing.append("command_transcripts")
        return
    names: set[str] = set()
    for index, item in enumerate(value):
        prefix = f"command_transcripts[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be an object")
            continue
        _require_fields(item, REQUIRED_COMMAND_FIELDS, prefix, missing=missing)
        name = _text(item.get("name"))
        if name:
            names.add(name)
        if mode == "template":
            continue
        if name and name not in REQUIRED_COMMAND_NAMES:
            rejected.append(f"{prefix}.name is not a required command")
        reason = _invalid_ref_reason(_text(item.get("command_ref")))
        if reason:
            rejected.append(f"{prefix}.command_ref {reason}")
        if not _is_sha256(_text(item.get("command_sha256"))):
            rejected.append(f"{prefix}.command_sha256 must be a SHA-256 digest")
        if item.get("expected_exit_code") != item.get("actual_exit_code"):
            rejected.append(f"{prefix}.expected_exit_code must match actual_exit_code")
        if item.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
        if reviewer_id and _text(item.get("reviewed_by")) != reviewer_id:
            rejected.append(f"{prefix}.reviewed_by must match independent reviewer")
        _reject_stale_timestamp(
            _text(item.get("captured_at")),
            f"{prefix}.captured_at",
            current_time=current_time,
            rejected=rejected,
        )
    if mode == "packet":
        missing_commands = sorted(REQUIRED_COMMAND_NAMES - names)
        if missing_commands:
            rejected.append(
                "command_transcripts missing required commands: "
                + ", ".join(missing_commands)
            )


def _validate_current_bindings(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if not SHA40_RE.fullmatch(current_commit_sha):
        rejected.append("current_commit_sha must be a full 40-character SHA")
    if _range_head(current_commit_range) != current_commit_sha:
        rejected.append("current_commit_range must end at current_commit_sha")
    for section_name, fields in HEAD_RANGE_FIELDS_BY_SECTION.items():
        section = sections.get(section_name, {})
        _validate_head_range_values(
            section_name,
            _text(section.get(fields[0])),
            _text(section.get(fields[1])),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )


def _validate_head_range_values(
    prefix: str,
    head_sha: str,
    commit_range: str,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if head_sha != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if commit_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match reviewed range")
    if _range_head(commit_range) != head_sha:
        rejected.append(f"{prefix}.reviewed_commit_range must end at current HEAD")


def _validate_freshness(
    payload: Mapping[str, Any],
    *,
    current_time: str | datetime | None,
    rejected: list[str],
) -> None:
    timestamp_fields = (
        ("review_subject", "generated_at"),
        ("provider_model_evidence", "captured_at"),
        ("benchmark_corpus_evidence", "captured_at"),
        ("dataset_license_evidence", "captured_at"),
        ("threshold_policy_evidence", "captured_at"),
        ("independent_reviewer_acceptance", "reviewed_at"),
        ("independent_reviewer_acceptance", "authority_current_as_of"),
    )
    for section_name, field in timestamp_fields:
        section = _mapping(payload.get(section_name))
        _reject_stale_timestamp(
            _text(section.get(field)),
            f"{section_name}.{field}",
            current_time=current_time,
            rejected=rejected,
        )
    reports = payload.get("quality_report_artifacts")
    if isinstance(reports, list):
        for index, item in enumerate(reports):
            if isinstance(item, Mapping):
                _reject_stale_timestamp(
                    _text(item.get("generated_at")),
                    f"quality_report_artifacts[{index}].generated_at",
                    current_time=current_time,
                    rejected=rejected,
                )


def _validate_provider(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("approved_for_quality_estimation") is not True:
        rejected.append(
            "provider_model_evidence.approved_for_quality_estimation must be true"
        )
    if section.get("approval_status") != "approved_for_quality_estimation":
        rejected.append(
            "provider_model_evidence.approval_status must be "
            "approved_for_quality_estimation"
        )


def _validate_corpus(section: Mapping[str, Any], rejected: list[str]) -> None:
    sample_count = _int_value(section.get("representative_sample_count"))
    if sample_count is None or sample_count < MIN_REPRESENTATIVE_SAMPLE_COUNT:
        rejected.append(
            "benchmark_corpus_evidence.representative_sample_count must be at "
            f"least {MIN_REPRESENTATIVE_SAMPLE_COUNT}"
        )
    language_pairs = _string_list(section.get("language_pairs"))
    if len(language_pairs) < MIN_LANGUAGE_PAIRS:
        rejected.append(
            f"benchmark_corpus_evidence.language_pairs must include at least "
            f"{MIN_LANGUAGE_PAIRS} pairs"
        )
    document_classes = _string_list(section.get("document_classes"))
    if len(document_classes) < MIN_DOCUMENT_CLASSES:
        rejected.append(
            "benchmark_corpus_evidence.document_classes must include at least "
            f"{MIN_DOCUMENT_CLASSES} classes"
        )
    unknown_classes = sorted(set(document_classes) - set(DOCUMENT_CLASS_THRESHOLDS))
    if unknown_classes:
        rejected.append(
            "benchmark_corpus_evidence.document_classes contains unknown classes: "
            + ", ".join(unknown_classes)
        )
    metric_set = set(_string_list(section.get("metric_set")))
    if not REQUIRED_METRICS.issubset(metric_set):
        rejected.append("benchmark_corpus_evidence.metric_set missing required metrics")


def _validate_license(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("commercial_or_internal_use_allowed") is not True:
        rejected.append(
            "dataset_license_evidence.commercial_or_internal_use_allowed must be true"
        )
    if section.get("contains_restricted_phi") is not False:
        rejected.append("dataset_license_evidence.contains_restricted_phi must be false")


def _validate_thresholds(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("threshold_policy_approved") is not True:
        rejected.append("threshold_policy_evidence.threshold_policy_approved must be true")
    thresholds = section.get("document_class_thresholds")
    if not isinstance(thresholds, Mapping):
        rejected.append("threshold_policy_evidence.document_class_thresholds must be an object")
        return
    missing_classes = sorted(set(DOCUMENT_CLASS_THRESHOLDS) - set(thresholds))
    if missing_classes:
        rejected.append(
            "threshold_policy_evidence.document_class_thresholds missing classes: "
            + ", ".join(missing_classes)
        )
    for document_class, values in thresholds.items():
        if document_class not in DOCUMENT_CLASS_THRESHOLDS:
            rejected.append(
                "threshold_policy_evidence.document_class_thresholds contains "
                f"unknown class {document_class}"
            )
            continue
        if not isinstance(values, Mapping):
            rejected.append(
                "threshold_policy_evidence.document_class_thresholds."
                f"{document_class} must be an object"
            )
            continue
        minimum = _float_value(values.get("minimum_score"))
        review_below = _float_value(values.get("review_below"))
        block_below = _float_value(values.get("block_below"))
        if minimum is None or review_below is None or block_below is None:
            rejected.append(
                "threshold_policy_evidence.document_class_thresholds."
                f"{document_class} values must be numeric"
            )
            continue
        if not 0 <= block_below <= minimum <= review_below <= 1:
            rejected.append(
                "threshold_policy_evidence.document_class_thresholds."
                f"{document_class} must satisfy "
                "0 <= block_below <= minimum_score <= review_below <= 1"
            )


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    if _int_value(section.get("ledger_line")) is None:
        rejected.append("aggregate_ledger_refs.ledger_line must be an integer")


def _validate_pr_checks(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("checks_bind_current_commit") is not True:
        rejected.append("pr_check_refs.checks_bind_current_commit must be true")
    pr_ref = _text(section.get("pr_ref"))
    if not pr_ref.startswith("https://"):
        rejected.append("pr_check_refs.pr_ref must be an https URL")


def _validate_reviewer(
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    rejected: list[str],
) -> None:
    reviewer_id = _text(section.get("reviewer_id"))
    candidate_id = _text(section.get("candidate_implementer_id"))
    if section.get("independent") is not True:
        rejected.append("independent_reviewer_acceptance.independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append("independent_reviewer_acceptance.no_self_review must be true")
    if section.get("reviewer_accepts_shape_only") is not True:
        rejected.append(
            "independent_reviewer_acceptance.reviewer_accepts_shape_only must be true"
        )
    if section.get("decision_claims_official_bhs") is not False:
        rejected.append(
            "independent_reviewer_acceptance.decision_claims_official_bhs must be false"
        )
    if section.get("decision_claims_claimable_100") is not False:
        rejected.append(
            "independent_reviewer_acceptance.decision_claims_claimable_100 must be false"
        )
    if implementer_id and candidate_id != implementer_id:
        rejected.append(
            "independent_reviewer_acceptance.candidate_implementer_id must match "
            "implementer_id"
        )
    if implementer_id and reviewer_id == implementer_id:
        rejected.append("independent_reviewer_acceptance.reviewer_id must not self-review")


def _validate_closure_decision(
    section: Mapping[str, Any],
    *,
    sections: Mapping[str, Mapping[str, Any]],
    report_refs: list[str],
    rejected: list[str],
) -> None:
    provider = sections.get("provider_model_evidence", {})
    corpus = sections.get("benchmark_corpus_evidence", {})
    license_section = sections.get("dataset_license_evidence", {})
    threshold = sections.get("threshold_policy_evidence", {})
    aggregate = sections.get("aggregate_ledger_refs", {})
    pr_checks = sections.get("pr_check_refs", {})
    reviewer = sections.get("independent_reviewer_acceptance", {})
    expected_refs = {
        "provider_model_ref": _text(provider.get("model_version_ref")),
        "benchmark_corpus_ref": _text(corpus.get("corpus_ref")),
        "dataset_license_ref": _text(license_section.get("dataset_license_ref")),
        "threshold_policy_ref": _text(threshold.get("policy_ref")),
        "aggregate_ref": _text(aggregate.get("aggregate_ref")),
        "ledger_ref": _text(aggregate.get("ledger_ref")),
        "pr_ref": _text(pr_checks.get("pr_ref")),
        "reviewer_id": _text(reviewer.get("reviewer_id")),
    }
    for field, expected in expected_refs.items():
        if _text(section.get(field)) != expected:
            rejected.append(f"closure_decision.{field} must match supplied evidence refs")
    if sorted(_string_list(section.get("quality_report_refs"))) != sorted(report_refs):
        rejected.append("closure_decision.quality_report_refs must match report artifacts")
    true_fields = (
        "all_required_refs_present",
        "stale_data_rejected",
        "placeholders_rejected",
        "secret_like_values_rejected",
        "overclaim_rejected",
    )
    for field in true_fields:
        if section.get(field) is not True:
            rejected.append(f"closure_decision.{field} must be true")
    if section.get("official_bhs_score") != 0:
        rejected.append("closure_decision.official_bhs_score must be 0")
    if section.get("claimable_100") is not False:
        rejected.append("closure_decision.claimable_100 must be false")
    if section.get("closure_can_raise_official_bhs") is not False:
        rejected.append("closure_decision.closure_can_raise_official_bhs must be false")


def _validate_guardrails(section: Mapping[str, Any], rejected: list[str]) -> None:
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "helper_claims_real_qe_provider_model_evidence",
        "helper_claims_representative_benchmark_corpus",
        "helper_claims_dataset_license_approval",
        "helper_claims_threshold_policy_approval",
        "helper_claims_quality_report_acceptance",
        "helper_claims_external_artifact_authentication",
        "helper_claims_production_or_live_evidence",
        "local_shape_validation_can_raise_official_bhs",
    )
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"nonclaimable_guardrails.{field} must be false")
    if section.get("official_bhs_score") != 0:
        rejected.append("nonclaimable_guardrails.official_bhs_score must be 0")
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
        "rejects_stale_data",
        "rejects_placeholders",
        "rejects_secret_like_values",
        "rejects_overclaims",
        "no_official_bhs_movement",
        "no_global_scorecard_update",
        "no_aggregate_json_update",
        "no_ledger_update",
        "no_pr_body_update",
        "template_is_not_evidence",
        "synthetic_packet_only",
    )
    for field in true_fields:
        if section.get(field) is not True:
            rejected.append(f"nonclaimable_guardrails.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


def _section(
    payload: Mapping[str, Any],
    name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    if name not in payload:
        missing.append(name)
        return None
    section = payload[name]
    if not isinstance(section, Mapping):
        rejected.append(f"{name} must be a JSON object")
        return None
    return section


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if _is_blank(payload.get(field)):
            missing.append(f"{prefix}.{field}")


def _reject_stale_timestamp(
    value: str,
    path: str,
    *,
    current_time: str | datetime | None,
    rejected: list[str],
) -> None:
    timestamp = _parse_datetime(value)
    if timestamp is None:
        rejected.append(f"{path} must be ISO-8601")
        return
    now = _coerce_current_time(current_time)
    if timestamp > now + timedelta(hours=1):
        rejected.append(f"{path} is in the future")
    if now - timestamp > timedelta(days=FRESHNESS_WINDOW_DAYS):
        rejected.append(
            f"{path} is stale for PHASE-27 current-HEAD benchmark closure packet"
        )


def _coerce_current_time(value: str | datetime | None) -> datetime:
    if value is None:
        return datetime.now(tz=UTC)
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    parsed = _parse_datetime(value)
    if parsed is None:
        return datetime.now(tz=UTC)
    return parsed


def _parse_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _invalid_ref_reason(value: str) -> str:
    if not value:
        return "must not be blank"
    if _is_placeholder(value):
        return "must not contain placeholders"
    lowered = value.casefold()
    if ".template." in lowered or "evidence-templates" in lowered:
        return "must not reference template evidence"
    if lowered.startswith("file://"):
        return "must not use local file refs"
    if _is_local_mock_ref(value):
        return "must not reference local/mock/dev evidence"
    if not _has_allowed_ref_scheme(value):
        return "must use an approved evidence ref scheme"
    return ""


def _has_allowed_ref_scheme(value: str) -> bool:
    parsed = urlparse(value)
    if parsed.scheme in {"artifact", "evidence", "https", "review"}:
        return True
    return value.startswith("out/") or value.startswith("docs/")


def _looks_like_ref(value: str) -> bool:
    lowered = value.casefold()
    return (
        "://" in lowered
        or lowered.startswith(("docs/", "out/"))
        or lowered.endswith((".json", ".jsonl", ".md", ".txt"))
    )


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


def _reject_template_refs(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_template_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_refs(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if ".template." in lowered or "evidence-templates" in lowered:
            _add_rejection(rejected, f"{path} must not reference template evidence")


def _reject_local_mock_refs(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_local_mock_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_local_mock_refs(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _looks_like_ref(value) and _is_local_mock_ref(value):
        _add_rejection(rejected, f"{path} must not reference local/mock/dev evidence")


def _reject_secret_like_metadata(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and any(
                secret in lowered for secret in FORBIDDEN_SECRET_KEYS
            ):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not contain secret-like metadata",
                )
            _reject_secret_like_metadata(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_metadata(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and any(marker in value for marker in SECRET_VALUE_MARKERS):
        _add_rejection(rejected, f"{path} must not contain secret-like values")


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
            if _is_status_key(lowered) and _is_claiming_status(nested):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not claim completion or score100",
                )
            _reject_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_claim_text(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_claim_text(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_claim_text(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in CLAIM_TEXT_MARKERS):
            _add_rejection(rejected, f"{path} contains BHS 100 or claimable wording")


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def _is_local_mock_ref(value: str) -> bool:
    normalized = (
        value.casefold()
        .replace("non-mock", "nonruntime")
        .replace("non_mock", "nonruntime")
    )
    if any(marker in normalized for marker in ("localhost", "127.0.0.1", "::1")):
        return True
    tokens = {token for token in re.split(r"[^a-z0-9]+", normalized) if token}
    return bool(tokens & {"dev", "development", "fake", "fixture", "local", "mock", "sample", "stub"})


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in CLAIMING_STATUSES


def _is_status_key(value: str) -> bool:
    return value == "status" or value.endswith("_status") or value == "evidence_status"


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs_100_claimed",
        "claimable",
        "claimable_100",
        "claimable_bhs_100",
        "closure_can_raise_official_bhs",
        "decision_claims_claimable_100",
        "decision_claims_official_bhs",
        "helper_claims_dataset_license_approval",
        "helper_claims_external_artifact_authentication",
        "helper_claims_production_or_live_evidence",
        "helper_claims_quality_report_acceptance",
        "helper_claims_real_qe_provider_model_evidence",
        "helper_claims_representative_benchmark_corpus",
        "helper_claims_threshold_policy_approval",
        "local_shape_validation_can_raise_official_bhs",
        "official_bhs_100_claimed",
        "score_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "official_bhs_score",
        "official_score",
        "reviewed_official_score",
    }


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    subject = _mapping(payload.get("review_subject"))
    provider = _mapping(payload.get("provider_model_evidence"))
    corpus = _mapping(payload.get("benchmark_corpus_evidence"))
    license_section = _mapping(payload.get("dataset_license_evidence"))
    threshold = _mapping(payload.get("threshold_policy_evidence"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    reviewer = _mapping(payload.get("independent_reviewer_acceptance"))
    return Phase27QualityEstimationCurrentHeadBenchmarkClosureResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        current_head_benchmark_closure_refs_complete=refs_complete,
        current_head_sha=_text(subject.get("current_head_sha")),
        reviewed_commit_range=_text(subject.get("reviewed_commit_range")),
        provider_model_ref=_text(provider.get("model_version_ref")),
        benchmark_corpus_ref=_text(corpus.get("corpus_ref")),
        dataset_license_ref=_text(license_section.get("dataset_license_ref")),
        threshold_policy_ref=_text(threshold.get("policy_ref")),
        quality_report_artifact_refs=_quality_report_refs(
            payload.get("quality_report_artifacts")
        ),
        aggregate_ref=_text(aggregate.get("aggregate_ref")),
        ledger_ref=_text(aggregate.get("ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_id=_text(reviewer.get("reviewer_id")),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=missing,
        rejected=rejected,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _quality_report_refs(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    refs: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            ref = _text(item.get("artifact_ref"))
            if ref:
                refs.append(ref)
    return refs




def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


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


def _is_sha256(value: str) -> bool:
    return bool(SHA256_RE.fullmatch(value))


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    return value if isinstance(value, int) else None


def _float_value(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _add_rejection(rejected: list[str], message: str) -> None:
    if message not in rejected:
        rejected.append(message)


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This PHASE-27 current-HEAD benchmark closure acceptance packet is a "
        "template only. It is not approved QE provider/model proof, benchmark "
        "proof, dataset license proof, threshold policy proof, quality report "
        "proof, reviewer acceptance, official BHS proof, or BHS 100 proof."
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
    "provider_model_evidence": {
        "status": "missing_real_evidence",
        "provider_ref": "<approved-qe-provider-ref>",
        "provider_sha256": "<sha256-of-approved-provider-evidence>",
        "model_ref": "<approved-qe-model-ref>",
        "model_sha256": "<sha256-of-approved-qe-model-evidence>",
        "model_version_ref": "<approved-qe-model-version-ref>",
        "model_version_sha256": "<sha256-of-approved-qe-model-version-evidence>",
        "approval_status": "<approved-for-quality-estimation>",
        "approval_ref": "<qe-provider-model-approval-ref>",
        "approval_sha256": "<sha256-of-qe-provider-model-approval>",
        "approval_authority_ref": "<qe-approval-authority-ref>",
        "provider_terms_ref": "<qe-provider-terms-ref>",
        "calibration_report_ref": "<qe-calibration-report-ref>",
        "quality_evidence_ref": "<qe-provider-quality-evidence-ref>",
        "approved_for_quality_estimation": False,
        "captured_at": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
    },
    "benchmark_corpus_evidence": {
        "status": "missing_real_evidence",
        "corpus_id": "<representative-corpus-id>",
        "corpus_version": "<representative-corpus-version>",
        "corpus_ref": "<representative-corpus-ref>",
        "corpus_sha256": "<sha256-of-representative-corpus>",
        "manifest_ref": "<representative-corpus-manifest-ref>",
        "manifest_sha256": "<sha256-of-representative-corpus-manifest>",
        "benchmark_run_ref": "<benchmark-run-ref>",
        "benchmark_run_sha256": "<sha256-of-benchmark-run>",
        "metric_report_ref": "<benchmark-metric-report-ref>",
        "metric_report_sha256": "<sha256-of-benchmark-metric-report>",
        "human_reference_policy_ref": "<human-reference-policy-ref>",
        "representative_sample_count": "<representative-sample-count>",
        "language_pairs": ["<language-pair>"],
        "document_classes": ["<document-class>"],
        "metric_set": ["<benchmark-metric>"],
        "captured_at": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
    },
    "dataset_license_evidence": {
        "status": "missing_real_evidence",
        "dataset_license_ref": "<dataset-license-ref>",
        "license_sha256": "<sha256-of-dataset-license-proof>",
        "license_review_ref": "<dataset-license-review-ref>",
        "license_review_sha256": "<sha256-of-dataset-license-review>",
        "allowed_use_ref": "<allowed-use-policy-ref>",
        "data_origin_ref": "<dataset-origin-ref>",
        "redistribution_policy_ref": "<redistribution-policy-ref>",
        "commercial_or_internal_use_allowed": False,
        "contains_restricted_phi": False,
        "captured_at": "<iso-8601-timestamp>",
    },
    "threshold_policy_evidence": {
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
        "approval_sha256": "<sha256-of-threshold-policy-approval>",
        "approval_authority_ref": "<threshold-policy-approval-authority-ref>",
        "threshold_review_ref": "<threshold-review-ref>",
        "threshold_policy_approved": False,
        "captured_at": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
    },
    "quality_report_artifacts": [
        {
            "status": "missing_real_evidence",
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
            "current_head_sha": "<current-head-sha>",
            "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
            "reviewed_by": "<independent-reviewer-id>",
            "conforms_to_schema": False,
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
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
    },
    "pr_check_refs": {
        "status": "template_required",
        "pr_ref": "<current-pr-ref>",
        "pr_body_ref": "<current-pr-body-validation-ref>",
        "required_checks_ref": "<required-checks-ref>",
        "check_suite_ref": "<check-suite-ref>",
        "quality_gate_ref": "<quality-gate-ref>",
        "hosted_ci_ref": "<hosted-ci-ref>",
        "head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
        "checks_bind_current_commit": False,
    },
    "command_transcripts": [
        {
            "name": (
                "phase27_quality_estimation_current_head_benchmark_closure_"
                "acceptance_packet_tests"
            ),
            "command_ref": "<phase27-current-head-closure-test-command-ref>",
            "command_sha256": "<sha256-of-test-command-transcript>",
            "expected_exit_code": "<expected-exit-code>",
            "actual_exit_code": "<actual-exit-code>",
            "redacted": False,
            "captured_at": "<iso-8601-timestamp>",
            "reviewed_by": "<independent-reviewer-id>",
        }
    ],
    "independent_reviewer_acceptance": {
        "status": "missing_real_evidence",
        "reviewer_id": "<independent-reviewer-id>",
        "candidate_implementer_id": "<candidate-implementer-id>",
        "identity_ref": "<reviewer-identity-ref>",
        "identity_sha256": "<sha256-of-reviewer-identity>",
        "authority_ref": "<reviewer-authority-ref>",
        "authority_sha256": "<sha256-of-reviewer-authority>",
        "independence_ref": "<reviewer-independence-ref>",
        "independence_sha256": "<sha256-of-reviewer-independence>",
        "acceptance_ref": "<reviewer-nonclaiming-acceptance-ref>",
        "acceptance_sha256": "<sha256-of-reviewer-acceptance>",
        "acceptance_scope_ref": "<reviewer-acceptance-scope-ref>",
        "reviewed_at": "<iso-8601-review-time>",
        "authority_current_as_of": "<iso-8601-authority-time>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
        "independent": False,
        "no_self_review": False,
        "reviewer_accepts_shape_only": False,
        "decision_claims_official_bhs": False,
        "decision_claims_claimable_100": False,
    },
    "closure_decision": {
        "status": "template_required",
        "provider_model_ref": "<approved-qe-model-version-ref>",
        "benchmark_corpus_ref": "<representative-corpus-ref>",
        "dataset_license_ref": "<dataset-license-ref>",
        "threshold_policy_ref": "<threshold-policy-ref>",
        "quality_report_refs": ["<quality-report-artifact-ref>"],
        "aggregate_ref": "<current-aggregate-breakdown-ref>",
        "ledger_ref": "<current-bhs-ledger-ref>",
        "pr_ref": "<current-pr-ref>",
        "reviewer_id": "<independent-reviewer-id>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
        "all_required_refs_present": False,
        "stale_data_rejected": True,
        "placeholders_rejected": True,
        "secret_like_values_rejected": True,
        "overclaim_rejected": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "closure_can_raise_official_bhs": False,
    },
    "nonclaimable_guardrails": {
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
    },
    "remaining_blockers": list(BHS_100_BLOCKERS),
}
