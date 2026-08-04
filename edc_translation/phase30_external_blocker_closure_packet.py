"""PHASE-30 external blocker closure packet validators.

This module validates a local, typed PHASE-30 packet for external blocker
closure acceptance. It is intentionally shape-only and fail-closed: it can
check current commit binding, required refs, blocker class coverage, reviewer
separation, digest shape, and nonclaimable guardrails, but it cannot
authenticate external artifacts, accept blockers, perform manual review, or
raise official BHS.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)


PHASE_ID = "PHASE-30"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 72
CURRENT_PRODUCT_E2E_SCORE_CONTEXT = 50
CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT = 0
FULL_SCORE = 100
TEMPLATE_ARTIFACT_TYPE = "phase30_external_blocker_closure_packet_template"
PACKET_ARTIFACT_TYPE = "phase30_external_blocker_closure_packet"
TEMPLATE_SCHEMA_VERSION = "phase30.external_blocker_closure_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase30.external_blocker_closure_packet.v1"

REQUIRED_BLOCKER_CLASSES = frozenset(
    {
        "strict_current_bhs_run",
        "product_live_smoke",
        "production_live_artifact_matrix",
        "external_reviewer_authority_separation",
        "current_aggregate_ledger_refs",
        "pr_check_refs",
        "source_tier_retention_refs",
        "independent_manual_reviewed_score",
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
    "strict_current_bhs_run",
    "product_live_smoke_refs",
    "production_live_artifact_matrix",
    "external_reviewer_authority",
    "blocker_closure_acceptance",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "retention_source_tier_refs",
    "independent_manual_reviewed_score",
    "command_transcripts",
    "digest_coverage",
    "redaction_scan_refs",
    "nonclaimable_guardrails",
    "remaining_blockers",
)

REQUIRED_BHK_FIELDS = ("name", "version")
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)
REQUIRED_STRICT_BHS_RUN_FIELDS = (
    "status",
    "runner",
    "strict_mode",
    "current",
    "manifest_ref",
    "manifest_sha256",
    "command_ref",
    "command_sha256",
    "manifest_review_ref",
    "manifest_review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "local_bhs_score",
    "product_e2e_score",
    "production_live_score",
    "blockers_ref",
    "blockers_ref_sha256",
    "blockers",
)
REQUIRED_PRODUCT_LIVE_SMOKE_FIELDS = (
    "status",
    "smoke_artifact_ref",
    "smoke_artifact_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "request_response_transcript_ref",
    "request_response_transcript_sha256",
    "environment_ref",
    "environment_sha256",
    "deployment_ref",
    "deployment_sha256",
    "rollback_ref",
    "rollback_sha256",
    "review_ref",
    "review_sha256",
)
REQUIRED_PRODUCTION_MATRIX_FIELDS = (
    "status",
    "matrix_ref",
    "matrix_sha256",
    "environment_ref",
    "environment_sha256",
    "production_live_artifact_refs",
)
REQUIRED_PRODUCTION_ARTIFACT_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "artifact_ref",
    "artifact_sha256",
    "review_ref",
    "review_sha256",
)
REQUIRED_EXTERNAL_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_organization",
    "identity_ref",
    "identity_sha256",
    "authority_ref",
    "authority_sha256",
    "authority_scope_ref",
    "authority_scope_sha256",
    "independence_ref",
    "independence_sha256",
    "separation_ref",
    "separation_sha256",
    "acceptance_decision_ref",
    "acceptance_decision_sha256",
    "decision_timestamp",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
)
REQUIRED_BLOCKER_CLOSURE_FIELDS = (
    "status",
    "blocker_inventory_ref",
    "blocker_inventory_sha256",
    "still_open_blockers_ref",
    "still_open_blockers_sha256",
    "closure_acceptance_matrix_ref",
    "closure_acceptance_matrix_sha256",
    "external_closure_review_ref",
    "external_closure_review_sha256",
    "accepted_blocker_classes",
    "unaccepted_blocker_classes",
    "accepted_closure_refs",
)
REQUIRED_ACCEPTED_CLOSURE_REF_FIELDS = (
    "blocker_class",
    "blocker_ref",
    "blocker_sha256",
    "closure_acceptance_ref",
    "closure_acceptance_sha256",
    "closure_evidence_ref",
    "closure_evidence_sha256",
    "external_review_ref",
    "external_review_sha256",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_recompute_ref",
    "aggregate_recompute_sha256",
    "aggregate_review_ref",
    "aggregate_review_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_integrity_ref",
    "ledger_integrity_sha256",
    "ledger_review_ref",
    "ledger_review_sha256",
    "aggregate_official_bhs_score",
    "aggregate_claimable_100",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "branch_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "check_suite_ref",
    "check_suite_sha256",
    "pr_body_ref",
    "pr_body_sha256",
    "strict_bhk_gate_ref",
    "strict_bhk_gate_sha256",
    "review_ref",
    "review_sha256",
)
REQUIRED_RETENTION_SOURCE_TIER_FIELDS = (
    "status",
    "retention_policy_ref",
    "retention_policy_sha256",
    "source_tier_ref",
    "source_tier_sha256",
    "source_tier_backing_ref",
    "source_tier_backing_sha256",
    "evidence_retention_manifest_ref",
    "evidence_retention_manifest_sha256",
    "research_source_ledger_ref",
    "research_source_ledger_sha256",
    "review_ref",
    "review_sha256",
)
REQUIRED_MANUAL_REVIEWED_SCORE_FIELDS = (
    "status",
    "score_artifact_ref",
    "score_artifact_sha256",
    "review_record_ref",
    "review_record_sha256",
    "manual_review_transcript_ref",
    "manual_review_transcript_sha256",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "score_artifact_current_head_sha",
    "score_artifact_reviewed_commit_range",
    "reviewed_official_bhs_score",
    "reviewed_claimable_100",
)
REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "status",
    "strict_bhs_run_transcript_ref",
    "strict_bhs_run_transcript_sha256",
    "product_live_smoke_transcript_ref",
    "product_live_smoke_transcript_sha256",
    "production_live_matrix_validation_transcript_ref",
    "production_live_matrix_validation_transcript_sha256",
    "blocker_closure_validation_transcript_ref",
    "blocker_closure_validation_transcript_sha256",
    "manual_reviewed_score_validation_transcript_ref",
    "manual_reviewed_score_validation_transcript_sha256",
    "aggregate_recompute_transcript_ref",
    "aggregate_recompute_transcript_sha256",
    "pr_check_transcript_ref",
    "pr_check_transcript_sha256",
    "retention_source_tier_transcript_ref",
    "retention_source_tier_transcript_sha256",
)
REQUIRED_DIGEST_COVERAGE_FIELDS = (
    "status",
    "algorithm",
    "digest_manifest_ref",
    "digest_manifest_sha256",
    "covered_ref_count",
    "required_digest_fields",
    "missing_digest_fields",
    "all_required_refs_covered",
)
REQUIRED_REDACTION_SCAN_FIELDS = (
    "status",
    "scan_ref",
    "scan_sha256",
    "command_ref",
    "command_sha256",
    "scan_scope_ref",
    "scan_scope_sha256",
    "finding_summary_ref",
    "finding_summary_sha256",
    "redaction_review_ref",
    "redaction_review_sha256",
    "high_findings",
    "restricted_pattern_findings",
    "unredacted_final_artifacts",
)
REQUIRED_NONCLAIMABLE_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "helper_claims_strict_bhs_run",
    "helper_claims_product_live_smoke",
    "helper_claims_production_or_live_evidence",
    "helper_claims_external_blocker_closure",
    "helper_claims_independent_manual_reviewed_score",
    "helper_claims_external_reviewer_acceptance",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "requires_real_current_strict_bhs_run",
    "requires_product_live_smoke",
    "requires_production_live_artifact_matrix",
    "requires_external_reviewer_authority_separation",
    "requires_accepted_blocker_closure_for_each_open_blocker",
    "requires_current_aggregate_ledger_refs",
    "requires_current_pr_check_refs",
    "requires_source_tier_retention_refs",
    "requires_independent_manual_reviewed_score",
    "no_official_bhs_movement",
    "no_global_scorecard_update",
    "no_aggregate_json_update",
    "no_ledger_update",
    "no_pr_body_update",
    "template_is_not_evidence",
    "synthetic_packet_only",
)

TEMPLATE_STATUSES = frozenset(
    {
        "missing_real_evidence",
        "placeholder_non_evidence",
        "template_non_evidence",
        "template_required",
    }
)
PACKET_STATUSES = frozenset(
    {
        "aggregate_ledger_refs_supplied",
        "blocker_closure_acceptance_refs_supplied",
        "digest_coverage_supplied",
        "external_reviewer_refs_supplied",
        "local_shape_only_not_official",
        "manual_reviewed_score_refs_supplied",
        "pr_check_refs_supplied",
        "production_live_matrix_refs_supplied",
        "product_live_smoke_refs_supplied",
        "redaction_scan_refs_supplied",
        "retention_source_tier_refs_supplied",
        "strict_run_refs_supplied",
        "transcripts_supplied",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "production_validated",
        "ready_for_claim",
        "reviewed-approved",
        "reviewed-pass",
        "satisfied",
        "score-100",
        "score100",
        "score_100",
        "validated",
    }
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "api_key",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "credentials",
        "password",
        "private_key",
        "secret",
        "token",
    }
)
BLOCKED_REVIEWER_IDENTITIES = frozenset(
    {"candidate", "codex-worker-phase30", "implementer", "same-agent", "self", "self-review"}
)

LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"local|mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)
FAKE_CLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(accepted|approved|claimable|score[-_ ]?100|bhs[-_ ]?100)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "Local PHASE-30 external blocker closure packet validation is shape-only "
    "and cannot raise official BHS.",
    "A real current strict bhs-run manifest must be independently reviewed "
    "against the exact current HEAD and reviewed range.",
    "Product/live smoke refs must come from a reviewed production or approved "
    "live environment.",
    "Every production/live artifact class must have reviewed real production "
    "or approved-live refs.",
    "External reviewer authority, identity, independence, and separation must "
    "be authenticated outside this helper.",
    "Every still-open blocker class must have an externally accepted closure "
    "ref before PHASE-30 can be complete.",
    "Current aggregate, BHS ledger, PR/check, retention/source-tier, command "
    "transcript, digest, and redaction refs must be reviewed.",
    "An independent manual reviewed score artifact tied to current HEAD must "
    "exist before BHS 100 can be claimed.",
)


@dataclass(frozen=True)
class Phase30ExternalBlockerClosurePacketResult:
    """Structured result for PHASE-30 external blocker closure validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_external_blocker_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    strict_bhs_run_manifest_ref: str
    product_live_smoke_artifact_ref: str
    production_live_artifact_refs: list[str]
    external_reviewer_acceptance_ref: str
    accepted_blocker_classes: list[str]
    missing_blocker_classes: list[str]
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    retention_policy_ref: str
    source_tier_ref: str
    independent_manual_reviewed_score_ref: str
    validated_production_live_classes: list[str]
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    helper_claims_strict_bhs_run: bool
    helper_claims_product_live_smoke: bool
    helper_claims_production_or_live_evidence: bool
    helper_claims_external_blocker_closure: bool
    helper_claims_independent_manual_reviewed_score: bool
    helper_claims_external_reviewer_acceptance: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_external_blocker_closure_packet_contract() -> dict[str, Any]:
    """Return the PHASE-30 external blocker closure packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "current_product_e2e_score_context": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "current_production_live_score_context": CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
        "scope": "external_blocker_closure_acceptance_shape_only",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "required_blocker_classes": sorted(REQUIRED_BLOCKER_CLASSES),
        "requires_current_head_binding": True,
        "requires_current_range_binding": True,
        "requires_real_current_strict_bhs_run": True,
        "requires_product_live_smoke": True,
        "requires_production_live_artifact_matrix": True,
        "requires_external_reviewer_authority_separation": True,
        "requires_accepted_blocker_closure_for_each_open_blocker": True,
        "requires_current_aggregate_ledger_refs": True,
        "requires_current_pr_check_refs": True,
        "requires_source_tier_retention_refs": True,
        "requires_independent_manual_reviewed_score": True,
        "requires_digest_coverage": True,
        "requires_redaction_scan_refs": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_stale_commit_or_range": True,
        "rejects_same_agent_self_review": True,
        "rejects_fake_approved_score100_claimable_language": True,
        "rejects_local_mock_dev_localhost_final_production_proof": True,
        "rejects_missing_blocker_classes": True,
        "rejects_missing_production_classes": True,
        "rejects_invalid_digests": True,
        "rejects_secret_like_keys": True,
        "official_bhs_without_external_authentication": 0,
        "claimable_100_without_external_authentication": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "packet_shape_statuses": sorted(PACKET_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase30_external_blocker_closure_packet_blockers()
        ),
    }


def load_phase30_external_blocker_closure_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in external blocker closure template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase30_external_blocker_closure_packet_template(payload)


def validate_phase30_external_blocker_closure_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase30_external_blocker_closure_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 external blocker closure packet.

    A valid packet means local refs are internally complete and bound to the
    supplied commit. The result still returns ``official_bhs_score=0`` and
    ``claimable_100=false`` because this helper cannot authenticate external
    blocker acceptance or production/live evidence.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase30_external_blocker_closure_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Return a fail-closed summary for an external blocker closure packet."""

    result = validate_phase30_external_blocker_closure_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": "external_blocker_closure_refs_shape_supplied"
        if result["packet_shape_valid"]
        else "blocked",
        "supplied_external_blocker_closure_refs_complete": result[
            "supplied_external_blocker_closure_refs_complete"
        ],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "external_blocker_closure_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase30_external_blocker_closure_packet_blockers()
        ),
    }


def phase30_external_blocker_closure_packet_blockers() -> list[str]:
    """Return blockers that remain after local closure packet validation."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_production_live_classes: list[str] = []
    missing_blocker_classes: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_external_blocker_closure_refs_complete=False,
            current_head_sha="",
            reviewed_commit_range="",
            validated_production_live_classes=[],
            missing_blocker_classes=[],
            missing=[],
            rejected=[
                "PHASE-30 external blocker closure packet must be a JSON object"
            ],
            packet={},
            scope=f"phase30_external_blocker_closure_packet_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(
        _mapping(payload.get("brutal_honesty_kit")),
        missing=missing,
        rejected=rejected,
    )
    review_subject = _mapping(payload.get("review_subject"))
    _validate_review_subject(
        review_subject,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    strict_complete = _validate_strict_current_bhs_run(
        _mapping(payload.get("strict_current_bhs_run")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    smoke_complete = _validate_ref_digest_section(
        "product_live_smoke_refs",
        _mapping(payload.get("product_live_smoke_refs")),
        REQUIRED_PRODUCT_LIVE_SMOKE_FIELDS,
        (
            "smoke_artifact_ref",
            "command_transcript_ref",
            "request_response_transcript_ref",
            "environment_ref",
            "deployment_ref",
            "rollback_ref",
            "review_ref",
        ),
        (
            "smoke_artifact_sha256",
            "command_transcript_sha256",
            "request_response_transcript_sha256",
            "environment_sha256",
            "deployment_sha256",
            "rollback_sha256",
            "review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    production_complete = _validate_production_live_artifact_matrix(
        _mapping(payload.get("production_live_artifact_matrix")),
        mode=mode,
        missing=missing,
        rejected=rejected,
        validated_production_live_classes=validated_production_live_classes,
    )
    external_complete = _validate_external_reviewer_authority(
        _mapping(payload.get("external_reviewer_authority")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    blocker_complete = _validate_blocker_closure_acceptance(
        _mapping(payload.get("blocker_closure_acceptance")),
        mode=mode,
        missing=missing,
        rejected=rejected,
        missing_blocker_classes=missing_blocker_classes,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_ref_digest_section(
        "pr_check_refs",
        _mapping(payload.get("pr_check_refs")),
        REQUIRED_PR_CHECK_FIELDS,
        (
            "pr_ref",
            "branch_ref",
            "hosted_ci_check_ref",
            "check_suite_ref",
            "pr_body_ref",
            "strict_bhk_gate_ref",
            "review_ref",
        ),
        (
            "hosted_ci_check_sha256",
            "check_suite_sha256",
            "pr_body_sha256",
            "strict_bhk_gate_sha256",
            "review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    retention_complete = _validate_ref_digest_section(
        "retention_source_tier_refs",
        _mapping(payload.get("retention_source_tier_refs")),
        REQUIRED_RETENTION_SOURCE_TIER_FIELDS,
        (
            "retention_policy_ref",
            "source_tier_ref",
            "source_tier_backing_ref",
            "evidence_retention_manifest_ref",
            "research_source_ledger_ref",
            "review_ref",
        ),
        (
            "retention_policy_sha256",
            "source_tier_sha256",
            "source_tier_backing_sha256",
            "evidence_retention_manifest_sha256",
            "research_source_ledger_sha256",
            "review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    manual_complete = _validate_independent_manual_reviewed_score(
        _mapping(payload.get("independent_manual_reviewed_score")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    command_complete = _validate_ref_digest_section(
        "command_transcripts",
        _mapping(payload.get("command_transcripts")),
        REQUIRED_COMMAND_TRANSCRIPT_FIELDS,
        (
            "strict_bhs_run_transcript_ref",
            "product_live_smoke_transcript_ref",
            "production_live_matrix_validation_transcript_ref",
            "blocker_closure_validation_transcript_ref",
            "manual_reviewed_score_validation_transcript_ref",
            "aggregate_recompute_transcript_ref",
            "pr_check_transcript_ref",
            "retention_source_tier_transcript_ref",
        ),
        (
            "strict_bhs_run_transcript_sha256",
            "product_live_smoke_transcript_sha256",
            "production_live_matrix_validation_transcript_sha256",
            "blocker_closure_validation_transcript_sha256",
            "manual_reviewed_score_validation_transcript_sha256",
            "aggregate_recompute_transcript_sha256",
            "pr_check_transcript_sha256",
            "retention_source_tier_transcript_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    digest_complete = _validate_digest_coverage(
        _mapping(payload.get("digest_coverage")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    redaction_complete = _validate_redaction_scan_refs(
        _mapping(payload.get("redaction_scan_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_nonclaimable_guardrails(
        _mapping(payload.get("nonclaimable_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    suffix = (
        "in a PHASE-30 external blocker closure template"
        if mode == "template"
        else "in a PHASE-30 external blocker closure packet"
    )
    _reject_placeholders_recursive(payload, rejected=rejected) if mode == "packet" else None
    _reject_recursive_overclaims(payload, rejected=rejected, message_suffix=suffix)
    _reject_fake_claim_language(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected and not missing_blocker_classes
    supplied_external_blocker_closure_refs_complete = (
        mode == "packet"
        and valid
        and strict_complete
        and smoke_complete
        and production_complete
        and external_complete
        and blocker_complete
        and aggregate_complete
        and pr_complete
        and retention_complete
        and manual_complete
        and command_complete
        and digest_complete
        and redaction_complete
    )
    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_external_blocker_closure_refs_complete=(
            supplied_external_blocker_closure_refs_complete
        ),
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing_blocker_classes=missing_blocker_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=f"phase30_external_blocker_closure_packet_{mode}_validation",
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

    expected_artifact = TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    expected_schema = TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    expected_template_only = mode == "template"
    expected_status = "template_non_evidence" if mode == "template" else "local_shape_only_not_official"

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == "template_non_evidence"
    ):
        rejected.append("external blocker closure template must not be used as evidence")
    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        rejected.append(f"template_only must be {expected_template_only}")
    if payload.get("evidence_status") != expected_status:
        rejected.append(f"evidence_status must be {expected_status}")


def _validate_bhk(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_BHK_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "review_subject"
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("binding_status"), mode=mode, rejected=rejected)
    generated_at = str(section.get("generated_at", "")).strip()
    if generated_at and mode == "packet" and _parse_timestamp(generated_at) is None:
        rejected.append(f"{prefix}.generated_at must be an ISO-8601 timestamp")
    if mode == "template":
        return

    current_head = str(section.get("current_head_sha", "")).strip()
    reviewed_range = str(section.get("reviewed_commit_range", "")).strip()
    if not _is_full_sha(current_head):
        rejected.append(f"{prefix}.current_head_sha must be a full 40-character SHA")
    if current_head != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if reviewed_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match reviewed range")
    if reviewed_range and _range_head(reviewed_range) != current_head:
        rejected.append(f"{prefix}.reviewed_commit_range must end at current_head_sha")


def _validate_strict_current_bhs_run(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_current_bhs_run"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_STRICT_BHS_RUN_FIELDS,
        ("manifest_ref", "command_ref", "manifest_review_ref", "blockers_ref"),
        (
            "manifest_sha256",
            "command_sha256",
            "manifest_review_sha256",
            "blockers_ref_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return refs_complete

    if section.get("runner") != "bhs-run":
        rejected.append(f"{prefix}.runner must be bhs-run")
    if section.get("strict_mode") is not True:
        rejected.append(f"{prefix}.strict_mode must be true")
    if section.get("current") is not True:
        rejected.append(f"{prefix}.current must be true")
    current_head = str(section.get("current_head_sha", "")).strip()
    reviewed_range = str(section.get("reviewed_commit_range", "")).strip()
    if current_head != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if reviewed_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match reviewed range")
    _validate_score(prefix, "official_bhs_score", section, 0, rejected)
    _validate_score(prefix, "local_bhs_score", section, CURRENT_LOCAL_BHS_SCORE_CONTEXT, rejected)
    _validate_score(prefix, "product_e2e_score", section, CURRENT_PRODUCT_E2E_SCORE_CONTEXT, rejected)
    _validate_score(prefix, "production_live_score", section, CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT, rejected)
    if section.get("claimable_100") is not False:
        rejected.append(f"{prefix}.claimable_100 must be false")
    if section.get("claimable_bhs_100") is not False:
        rejected.append(f"{prefix}.claimable_bhs_100 must be false")
    if not _string_list(section.get("blockers")):
        rejected.append(f"{prefix}.blockers must list current blockers")
    return refs_complete


def _validate_production_live_artifact_matrix(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_production_live_classes: list[str],
) -> bool:
    prefix = "production_live_artifact_matrix"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_PRODUCTION_MATRIX_FIELDS,
        ("matrix_ref", "environment_ref"),
        ("matrix_sha256", "environment_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    refs = section.get("production_live_artifact_refs")
    if not isinstance(refs, list) or not refs:
        rejected.append(f"{prefix}.production_live_artifact_refs must be a non-empty list")
        return False

    observed: set[str] = set()
    for index, item in enumerate(refs):
        item_prefix = f"{prefix}.production_live_artifact_refs[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{item_prefix} must be a JSON object")
            refs_complete = False
            continue
        for field in REQUIRED_PRODUCTION_ARTIFACT_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"{item_prefix}.{field}")
        evidence_class = str(item.get("evidence_class", "")).strip()
        if evidence_class:
            observed.add(evidence_class)
            if evidence_class in PRODUCTION_EVIDENCE_REQUIREMENTS:
                validated_production_live_classes.append(evidence_class)
                spec = PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class]
                if item.get("env_var") != spec["env"]:
                    rejected.append(f"{item_prefix}.env_var must be {spec['env']}")
                if item.get("artifact_kind") != spec["kind"]:
                    rejected.append(f"{item_prefix}.artifact_kind must be {spec['kind']}")
            elif mode == "packet":
                rejected.append(f"{item_prefix}.evidence_class is not required")
        for field in ("artifact_ref", "review_ref"):
            refs_complete = _validate_ref(
                item_prefix,
                field,
                item.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ) and refs_complete
        for field in ("artifact_sha256", "review_sha256"):
            refs_complete = _validate_digest(
                item_prefix,
                field,
                item.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ) and refs_complete

    if mode == "packet":
        for evidence_class in sorted(set(PRODUCTION_EVIDENCE_REQUIREMENTS) - observed):
            missing.append(f"{prefix}.production_live_artifact_refs.{evidence_class}")
            refs_complete = False
    validated_production_live_classes[:] = sorted(set(validated_production_live_classes))
    return refs_complete


def _validate_external_reviewer_authority(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "external_reviewer_authority"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_EXTERNAL_REVIEWER_FIELDS,
        (
            "identity_ref",
            "authority_ref",
            "authority_scope_ref",
            "independence_ref",
            "separation_ref",
            "acceptance_decision_ref",
        ),
        (
            "identity_sha256",
            "authority_sha256",
            "authority_scope_sha256",
            "independence_sha256",
            "separation_sha256",
            "acceptance_decision_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer_separation(
        section,
        prefix=prefix,
        mode=mode,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    if mode == "packet":
        if section.get("decision_claims_official_bhs") is not False:
            rejected.append(f"{prefix}.decision_claims_official_bhs must be false")
        if section.get("decision_claims_claimable_100") is not False:
            rejected.append(f"{prefix}.decision_claims_claimable_100 must be false")
        timestamp = str(section.get("decision_timestamp", "")).strip()
        if timestamp and _parse_timestamp(timestamp) is None:
            rejected.append(f"{prefix}.decision_timestamp must be ISO-8601")
    return refs_complete


def _validate_blocker_closure_acceptance(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    missing_blocker_classes: list[str],
) -> bool:
    prefix = "blocker_closure_acceptance"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_BLOCKER_CLOSURE_FIELDS,
        (
            "blocker_inventory_ref",
            "still_open_blockers_ref",
            "closure_acceptance_matrix_ref",
            "external_closure_review_ref",
        ),
        (
            "blocker_inventory_sha256",
            "still_open_blockers_sha256",
            "closure_acceptance_matrix_sha256",
            "external_closure_review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    accepted_classes = set(_string_list(section.get("accepted_blocker_classes")))
    unaccepted_classes = _string_list(section.get("unaccepted_blocker_classes"))
    closure_refs = section.get("accepted_closure_refs")
    if not isinstance(closure_refs, list) or not closure_refs:
        rejected.append(f"{prefix}.accepted_closure_refs must be a non-empty list")
        return False

    closure_ref_classes: set[str] = set()
    for index, item in enumerate(closure_refs):
        item_prefix = f"{prefix}.accepted_closure_refs[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{item_prefix} must be a JSON object")
            refs_complete = False
            continue
        for field in REQUIRED_ACCEPTED_CLOSURE_REF_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"{item_prefix}.{field}")
        blocker_class = str(item.get("blocker_class", "")).strip()
        if blocker_class:
            closure_ref_classes.add(blocker_class)
        for field in ("blocker_ref", "closure_acceptance_ref", "closure_evidence_ref", "external_review_ref"):
            refs_complete = _validate_ref(
                item_prefix,
                field,
                item.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ) and refs_complete
        for field in (
            "blocker_sha256",
            "closure_acceptance_sha256",
            "closure_evidence_sha256",
            "external_review_sha256",
        ):
            refs_complete = _validate_digest(
                item_prefix,
                field,
                item.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ) and refs_complete

    if mode == "packet":
        missing_from_accepted = REQUIRED_BLOCKER_CLASSES - accepted_classes
        missing_from_refs = REQUIRED_BLOCKER_CLASSES - closure_ref_classes
        for blocker_class in sorted(missing_from_accepted | missing_from_refs):
            missing_blocker_classes.append(blocker_class)
            missing.append(f"{prefix}.accepted_blocker_classes.{blocker_class}")
        if unaccepted_classes:
            rejected.append(f"{prefix}.unaccepted_blocker_classes must be empty")
        unexpected = (accepted_classes | closure_ref_classes) - REQUIRED_BLOCKER_CLASSES
        for blocker_class in sorted(unexpected):
            rejected.append(f"{prefix}.accepted_blocker_classes.{blocker_class} is not required")
    return refs_complete and not missing_blocker_classes


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_refs"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        (
            "aggregate_breakdown_ref",
            "aggregate_recompute_ref",
            "aggregate_review_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "ledger_review_ref",
        ),
        (
            "aggregate_breakdown_sha256",
            "aggregate_recompute_sha256",
            "aggregate_review_sha256",
            "bhs_ledger_sha256",
            "ledger_integrity_sha256",
            "ledger_review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        _validate_score(prefix, "aggregate_official_bhs_score", section, 0, rejected)
        if section.get("aggregate_claimable_100") is not False:
            rejected.append(f"{prefix}.aggregate_claimable_100 must be false")
    return refs_complete


def _validate_independent_manual_reviewed_score(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "independent_manual_reviewed_score"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_MANUAL_REVIEWED_SCORE_FIELDS,
        (
            "score_artifact_ref",
            "review_record_ref",
            "manual_review_transcript_ref",
            "reviewer_authority_ref",
            "reviewer_separation_ref",
        ),
        (
            "score_artifact_sha256",
            "review_record_sha256",
            "manual_review_transcript_sha256",
            "reviewer_authority_sha256",
            "reviewer_separation_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer_separation(
        section,
        prefix=prefix,
        mode=mode,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    if mode == "packet":
        if section.get("score_artifact_current_head_sha") != current_commit_sha:
            rejected.append(f"{prefix}.score_artifact_current_head_sha does not match current HEAD")
        if section.get("score_artifact_reviewed_commit_range") != current_commit_range:
            rejected.append(
                f"{prefix}.score_artifact_reviewed_commit_range does not match reviewed range"
            )
        _validate_score(prefix, "reviewed_official_bhs_score", section, 0, rejected)
        if section.get("reviewed_claimable_100") is not False:
            rejected.append(f"{prefix}.reviewed_claimable_100 must be false")
    return refs_complete


def _validate_digest_coverage(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "digest_coverage"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_DIGEST_COVERAGE_FIELDS,
        ("digest_manifest_ref",),
        ("digest_manifest_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        if str(section.get("algorithm", "")).strip().casefold() != "sha256":
            rejected.append(f"{prefix}.algorithm must be sha256")
        if _int_value(section.get("covered_ref_count")) is None:
            rejected.append(f"{prefix}.covered_ref_count must be an integer")
        if not _string_list(section.get("required_digest_fields")):
            rejected.append(f"{prefix}.required_digest_fields must be non-empty")
        if _string_list(section.get("missing_digest_fields")):
            rejected.append(f"{prefix}.missing_digest_fields must be empty")
        if section.get("all_required_refs_covered") is not True:
            rejected.append(f"{prefix}.all_required_refs_covered must be true")
    return refs_complete


def _validate_redaction_scan_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "redaction_scan_refs"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_REDACTION_SCAN_FIELDS,
        ("scan_ref", "command_ref", "scan_scope_ref", "finding_summary_ref", "redaction_review_ref"),
        (
            "scan_sha256",
            "command_sha256",
            "scan_scope_sha256",
            "finding_summary_sha256",
            "redaction_review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        for field in ("high_findings", "restricted_pattern_findings"):
            if _int_value(section.get(field)) != 0:
                rejected.append(f"{prefix}.{field} must be 0")
        if _string_list(section.get("unredacted_final_artifacts")):
            rejected.append(f"{prefix}.unredacted_final_artifacts must be empty")
    return refs_complete


def _validate_ref_digest_section(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    ref_fields: tuple[str, ...],
    digest_fields: tuple[str, ...],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    for field in required_fields:
        if field in {
            "accepted_blocker_classes",
            "accepted_closure_refs",
            "blockers",
            "missing_digest_fields",
            "production_live_artifact_refs",
            "required_digest_fields",
            "unaccepted_blocker_classes",
            "unredacted_final_artifacts",
        }:
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ref_fields:
        refs_complete = _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
    for field in digest_fields:
        refs_complete = _validate_digest(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
    return refs_complete


def _validate_reviewer_separation(
    section: Mapping[str, Any],
    *,
    prefix: str,
    mode: str,
    implementer_id: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if reviewer_id and _is_placeholder(reviewer_id):
        rejected.append(f"{prefix}.reviewer_id must identify an external reviewer")
    if candidate_id and _is_placeholder(candidate_id):
        rejected.append(f"{prefix}.candidate_implementer_id must identify the candidate")
    if reviewer_id and candidate_id and reviewer_id.casefold() == candidate_id.casefold():
        rejected.append(f"{prefix}.reviewer_id must not match candidate_implementer_id")
    if reviewer_id and implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append(f"{prefix}.reviewer_id must not match implementer_id")
    if reviewer_id.casefold() in BLOCKED_REVIEWER_IDENTITIES:
        rejected.append(f"{prefix}.reviewer_id must not be a self-review sentinel")


def _validate_nonclaimable_guardrails(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "nonclaimable_guardrails"
    for field in REQUIRED_NONCLAIMABLE_GUARDRAIL_FIELDS:
        if field not in section:
            missing.append(f"{prefix}.{field}")

    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "helper_claims_strict_bhs_run",
        "helper_claims_product_live_smoke",
        "helper_claims_production_or_live_evidence",
        "helper_claims_external_blocker_closure",
        "helper_claims_independent_manual_reviewed_score",
        "helper_claims_external_reviewer_acceptance",
        "local_shape_validation_can_raise_official_bhs",
    )
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"{prefix}.{field} must be false")
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(f"{prefix}.official_bhs_score must be null or 0")

    true_fields = (
        "local_shape_validation_only",
        "requires_real_current_strict_bhs_run",
        "requires_product_live_smoke",
        "requires_production_live_artifact_matrix",
        "requires_external_reviewer_authority_separation",
        "requires_accepted_blocker_closure_for_each_open_blocker",
        "requires_current_aggregate_ledger_refs",
        "requires_current_pr_check_refs",
        "requires_source_tier_retention_refs",
        "requires_independent_manual_reviewed_score",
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
            rejected.append(f"{prefix}.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


def _validate_status(
    prefix: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> None:
    status = str(value or "").strip()
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_STATUSES
    if status and status not in allowed:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed)}")
    if _is_claiming_status(status):
        rejected.append(
            f"{prefix}.status must not claim acceptance, approval, score100, or claimability"
        )


def _validate_ref(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    ref = str(value or "").strip()
    path = f"{prefix}.{field}"
    if not ref:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(ref):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if _is_placeholder(ref):
        rejected.append(f"{path} must reference a real current artifact")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
        return False
    if _is_local_or_mock_ref(ref):
        rejected.append(
            f"{path} must not reference local, localhost, mock, dev, fixture, sample, or fake evidence"
        )
        return False
    return True


def _validate_digest(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    digest = str(value or "").strip()
    path = f"{prefix}.{field}"
    if not digest:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(digest):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if not _is_sha256(digest):
        rejected.append(f"{path} must be a 64-character hex SHA-256")
        return False
    return True


def _validate_score(
    prefix: str,
    field: str,
    section: Mapping[str, Any],
    expected: int,
    rejected: list[str],
) -> None:
    value = _int_value(section.get(field))
    if value is None:
        rejected.append(f"{prefix}.{field} must be an integer")
    elif value != expected:
        rejected.append(f"{prefix}.{field} must be {expected}")


def _reject_placeholders_recursive(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_placeholders_recursive(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_placeholders_recursive(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not contain placeholders, TODO, or TBD")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    message_suffix: str,
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true {message_suffix}")
            if lowered in _score_claim_keys() and nested == FULL_SCORE:
                rejected.append(f"{nested_path} must not be 100 {message_suffix}")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim acceptance, approval, score100, "
                    f"or claimability {message_suffix}"
                )
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                message_suffix=message_suffix,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                message_suffix=message_suffix,
                path=f"{path}[{index}]",
            )


def _reject_fake_claim_language(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if _should_scan_fake_claim_language(key_text) and isinstance(nested, str):
                if FAKE_CLAIM_LANGUAGE_PATTERN.search(nested):
                    rejected.append(
                        f"{nested_path} must not contain fake accepted, approved, "
                        "score100, BHS 100, or claimable language"
                    )
            _reject_fake_claim_language(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_fake_claim_language(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if any(secret_key in lowered for secret_key in FORBIDDEN_SECRET_KEYS):
                rejected.append(
                    f"{nested_path} must not appear in external blocker closure metadata"
                )
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_external_blocker_closure_refs_complete: bool,
    current_head_sha: str,
    reviewed_commit_range: str,
    validated_production_live_classes: list[str],
    missing_blocker_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_current_bhs_run"))
    smoke = _mapping(packet.get("product_live_smoke_refs"))
    production = _mapping(packet.get("production_live_artifact_matrix"))
    reviewer = _mapping(packet.get("external_reviewer_authority"))
    closure = _mapping(packet.get("blocker_closure_acceptance"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    retention = _mapping(packet.get("retention_source_tier_refs"))
    manual = _mapping(packet.get("independent_manual_reviewed_score"))
    blockers = [*missing, *rejected, *missing_blocker_classes]
    return Phase30ExternalBlockerClosurePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_external_blocker_closure_refs_complete=(
            supplied_external_blocker_closure_refs_complete
        ),
        current_head_sha=current_head_sha,
        reviewed_commit_range=reviewed_commit_range,
        strict_bhs_run_manifest_ref=str(strict.get("manifest_ref", "")),
        product_live_smoke_artifact_ref=str(smoke.get("smoke_artifact_ref", "")),
        production_live_artifact_refs=_production_artifact_refs(
            production.get("production_live_artifact_refs")
        ),
        external_reviewer_acceptance_ref=str(
            reviewer.get("acceptance_decision_ref", "")
        ),
        accepted_blocker_classes=sorted(
            set(_string_list(closure.get("accepted_blocker_classes")))
        ),
        missing_blocker_classes=sorted(set(missing_blocker_classes)),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        retention_policy_ref=str(retention.get("retention_policy_ref", "")),
        source_tier_ref=str(retention.get("source_tier_ref", "")),
        independent_manual_reviewed_score_ref=str(manual.get("score_artifact_ref", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        blockers=blockers,
        helper_claims_strict_bhs_run=False,
        helper_claims_product_live_smoke=False,
        helper_claims_production_or_live_evidence=False,
        helper_claims_external_blocker_closure=False,
        helper_claims_independent_manual_reviewed_score=False,
        helper_claims_external_reviewer_acceptance=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _production_artifact_refs(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    refs: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            ref = str(item.get("artifact_ref", "")).strip()
            if ref:
                refs.append(ref)
    return refs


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


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(
        marker in lowered
        for marker in ("placeholder", "path-to-", "todo", "tbd", "replace-me")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template." in lowered
        or lowered.endswith(".template.json")
        or "/templates/" in lowered
        or "\\templates\\" in lowered
        or "/evidence-templates/" in lowered
        or "\\evidence-templates\\" in lowered
    )


def _is_local_or_mock_ref(value: str) -> bool:
    return LOCAL_DEV_REF_PATTERN.search(value.strip()) is not None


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


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _parse_timestamp(value: str) -> datetime | None:
    normalized = value.strip()
    if not normalized:
        return None
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in CLAIMING_STATUSES


def _boolean_claim_keys() -> set[str]:
    return {
        "aggregate_claimable_100",
        "claimable_100",
        "claimable_bhs_100",
        "decision_claims_claimable_100",
        "decision_claims_official_bhs",
        "helper_claims_external_blocker_closure",
        "helper_claims_external_reviewer_acceptance",
        "helper_claims_independent_manual_reviewed_score",
        "helper_claims_product_live_smoke",
        "helper_claims_production_or_live_evidence",
        "helper_claims_strict_bhs_run",
        "local_shape_validation_can_raise_official_bhs",
        "official_bhs_100_claimed",
        "reviewed_claimable_100",
    }


def _score_claim_keys() -> set[str]:
    return {
        "aggregate_official_bhs_score",
        "official_bhs_score",
        "reviewed_official_bhs_score",
    }


def _status_claim_keys() -> set[str]:
    return {
        "binding_status",
        "claim_status",
        "evidence_status",
        "review_status",
        "status",
    }


def _should_scan_fake_claim_language(key: str) -> bool:
    lowered = key.casefold()
    return lowered in {
        "approval_language",
        "claim_language",
        "closure_statement",
        "decision_statement",
        "guardrail_statement",
        "operator_statement",
        "review_statement",
        "statement",
        "summary",
    }
