"""PHASE-30 manual review score-binding packet validators.

This module validates a typed, local PHASE-30 packet that binds the current
strict ``bhs-run`` score lanes to independent manual review references. It is
intentionally fail-closed: it checks shape, refs, digests, commit/range binding,
reviewer separation, production/live proof refs, blocker/disproof refs, and
nonclaimable guardrails, but it does not authenticate external artifacts,
perform human review, update global score artifacts, or make BHS 100 claimable.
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
TEMPLATE_ARTIFACT_TYPE = "phase30_manual_review_score_binding_packet_template"
PACKET_ARTIFACT_TYPE = "phase30_manual_review_score_binding_packet"
TEMPLATE_SCHEMA_VERSION = "phase30.manual_review_score_binding_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase30.manual_review_score_binding_packet.v1"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 64
CURRENT_LOCAL_SCORE = CURRENT_LOCAL_BHS_SCORE_CONTEXT
CURRENT_PRODUCT_E2E_SCORE_CONTEXT = 25
CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT = 0
FULL_SCORE = 100

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "strict_bhs_run_manifest_refs",
    "lane_score_binding",
    "manual_reviewed_score_artifact_refs",
    "reviewer_identity_authority_separation_refs",
    "reviewed_commit_range_refs",
    "score_rationale_refs",
    "disproof_blocker_inventory_refs",
    "production_live_artifact_bundle_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "retention_source_tier_refs",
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
    "manifest_generated_at",
    "command_ref",
    "command_sha256",
    "manifest_review_ref",
    "manifest_review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "claimable_100",
    "official_score",
    "local_score",
    "product_e2e_score",
    "production_live_score",
    "blocker_count",
    "blockers_ref",
    "blockers_ref_sha256",
    "blockers",
)

REQUIRED_LANE_SCORE_BINDING_FIELDS = (
    "status",
    "manifest_ref",
    "manifest_sha256",
    "official_score",
    "claimable_100",
    "local_score",
    "local_score_ref",
    "local_score_sha256",
    "product_e2e_score",
    "product_e2e_score_ref",
    "product_e2e_score_sha256",
    "production_live_score",
    "production_live_score_ref",
    "production_live_score_sha256",
    "binding_review_ref",
    "binding_review_sha256",
)

REQUIRED_MANUAL_REVIEWED_SCORE_FIELDS = (
    "status",
    "artifact_ref",
    "artifact_sha256",
    "reviewed_score_ref",
    "reviewed_score_sha256",
    "score_artifact_review_ref",
    "score_artifact_review_sha256",
    "manual_review_transcript_ref",
    "manual_review_transcript_sha256",
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "independent_manual_reviewed",
)

REQUIRED_REVIEWER_IDENTITY_AUTHORITY_SEPARATION_FIELDS = (
    "status",
    "reviewer_id",
    "reviewer_name",
    "reviewer_organization",
    "reviewer_role",
    "identity_ref",
    "identity_sha256",
    "authority_ref",
    "authority_sha256",
    "authority_scope_ref",
    "authority_scope_sha256",
    "independence_ref",
    "independence_sha256",
    "separation",
    "separation_ref",
    "separation_sha256",
    "candidate_implementer_id",
    "reviewer_is_independent",
    "reviewer_is_candidate_implementer",
    "same_agent_review",
)

REQUIRED_REVIEWED_COMMIT_RANGE_FIELDS = (
    "status",
    "current_head_sha",
    "reviewed_commit_range",
    "current_head_ref",
    "current_head_sha256",
    "reviewed_range_ref",
    "reviewed_range_sha256",
    "range_diff_ref",
    "range_diff_sha256",
    "range_review_ref",
    "range_review_sha256",
)

REQUIRED_SCORE_RATIONALE_FIELDS = (
    "status",
    "local_score_rationale_ref",
    "local_score_rationale_sha256",
    "product_e2e_score_rationale_ref",
    "product_e2e_score_rationale_sha256",
    "production_live_score_rationale_ref",
    "production_live_score_rationale_sha256",
    "blocker_rationale_ref",
    "blocker_rationale_sha256",
    "nonclaimable_rationale_ref",
    "nonclaimable_rationale_sha256",
    "score_review_ref",
    "score_review_sha256",
    "rationale_statement",
)

REQUIRED_DISPROOF_BLOCKER_FIELDS = (
    "status",
    "disproof_attempt_ref",
    "disproof_attempt_sha256",
    "disproof_result_ref",
    "disproof_result_sha256",
    "blocker_inventory_ref",
    "blocker_inventory_sha256",
    "open_blockers_ref",
    "open_blockers_sha256",
    "blocker_closure_plan_ref",
    "blocker_closure_plan_sha256",
    "blocker_review_ref",
    "blocker_review_sha256",
    "unresolved_blockers_ref",
    "unresolved_blockers_sha256",
    "disproof_outcome",
    "open_blockers",
    "unresolved_blockers",
)

REQUIRED_PRODUCTION_LIVE_BUNDLE_FIELDS = (
    "status",
    "bundle_ref",
    "bundle_sha256",
    "environment_ref",
    "environment_sha256",
    "evidence_manifest_ref",
    "evidence_manifest_sha256",
    "product_e2e_artifact_ref",
    "product_e2e_artifact_sha256",
    "production_live_artifact_refs",
)

REQUIRED_PRODUCTION_LIVE_ARTIFACT_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "artifact_ref",
    "artifact_sha256",
    "review_ref",
    "review_sha256",
)

REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_review_ref",
    "aggregate_review_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_integrity_ref",
    "ledger_integrity_sha256",
    "ledger_review_ref",
    "ledger_review_sha256",
    "score_movement_ref",
    "score_movement_sha256",
    "recompute_transcript_ref",
    "recompute_transcript_sha256",
    "aggregate_official_score",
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

REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "status",
    "bhs_run_command_ref",
    "bhs_run_command_sha256",
    "manual_review_validation_command_ref",
    "manual_review_validation_command_sha256",
    "reviewer_authority_validation_command_ref",
    "reviewer_authority_validation_command_sha256",
    "score_binding_validation_command_ref",
    "score_binding_validation_command_sha256",
    "production_live_bundle_validation_command_ref",
    "production_live_bundle_validation_command_sha256",
    "aggregate_recompute_command_ref",
    "aggregate_recompute_command_sha256",
    "redaction_scan_command_ref",
    "redaction_scan_command_sha256",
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
    "helper_claims_official_bhs",
    "helper_claims_manual_review_complete",
    "helper_claims_production_live_complete",
    "local_review_only",
    "local_review_can_raise_official_bhs",
    "requires_real_independent_manual_review",
    "requires_production_live_evidence",
    "no_official_bhs_movement",
    "no_global_scorecard_update",
    "no_aggregate_json_update",
    "no_ledger_update",
    "no_pr_body_update",
    "template_is_not_evidence",
    "guardrail_statement",
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {
        "aggregate_ledger_refs_supplied",
        "blocker_disproof_refs_supplied",
        "digest_coverage_supplied",
        "lane_scores_bound",
        "manual_review_refs_supplied",
        "pr_check_refs_supplied",
        "production_live_refs_supplied",
        "redaction_scan_refs_supplied",
        "retention_refs_supplied",
        "reviewed_commit_range_refs_supplied",
        "reviewer_identity_authority_separation_refs_supplied",
        "score_rationale_refs_supplied",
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
BLOCKED_REVIEWER_SEPARATIONS = frozenset(
    {"candidate", "implementer", "same-agent", "same-session", "self", "self-review"}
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
    "PHASE-30 manual review score-binding packet validation is local shape-only "
    "evidence and cannot raise official BHS.",
    "A strict current bhs-run manifest must be externally authenticated against "
    "the exact current HEAD and reviewed range.",
    "Local, product_e2e, and production_live lane scores must remain bound to "
    "the strict manifest, aggregate refs, and ledger refs.",
    "Independent manual reviewed score artifacts, reviewer authority, and "
    "reviewer separation must be real external/manual review proof.",
    "Production/live artifact bundle refs must be real production or approved "
    "live proof, not local/mock/dev proof.",
    "Disproof attempts, blocker inventory, command transcripts, digest "
    "coverage, retention/source-tier refs, and redaction scans must be reviewed.",
    "Global scorecard, aggregate JSON, ledger, and PR body must not be updated "
    "from this local packet alone.",
)


@dataclass(frozen=True)
class Phase30ManualReviewScoreBindingPacketResult:
    """Structured result for PHASE-30 score-binding packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_review_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    strict_bhs_run_manifest_ref: str
    manifest_official_score: int | None
    manifest_claimable_100: bool
    local_score: int | None
    product_e2e_score: int | None
    production_live_score: int | None
    manual_reviewed_score_artifact_ref: str
    reviewer_id: str
    reviewer_authority_ref: str
    reviewer_separation_ref: str
    score_rationale_ref: str
    disproof_attempt_ref: str
    blocker_inventory_ref: str
    production_live_bundle_ref: str
    production_live_artifact_refs: list[str]
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    retention_policy_ref: str
    command_transcript_refs: dict[str, str]
    digest_coverage_ref: str
    redaction_scan_ref: str
    validated_production_live_classes: list[str]
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_review_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_manual_review_score_binding_packet_contract() -> dict[str, Any]:
    """Return the PHASE-30 manual review score-binding packet contract."""

    return {
        "phase": PHASE_ID,
        "scope": "manual_review_score_binding_packet_shape_only",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "current_product_e2e_score_context": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "current_production_live_score_context": CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "requires_strict_bhs_run_manifest_refs": True,
        "requires_lane_score_binding": True,
        "requires_current_local_product_e2e_production_live_lane_binding": True,
        "requires_manual_reviewed_score_artifact_refs": True,
        "requires_reviewer_identity_authority_separation_refs": True,
        "requires_reviewed_commit_range_refs": True,
        "requires_score_rationale_refs": True,
        "requires_disproof_and_blocker_inventory_refs": True,
        "requires_production_live_artifact_bundle_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_retention_source_tier_refs": True,
        "requires_command_transcripts_and_digests": True,
        "requires_redaction_scan_refs": True,
        "requires_explicit_nonclaimable_guardrails": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_stale_commit_or_range": True,
        "rejects_same_agent_self_review": True,
        "rejects_fake_approved_score100_claimable_language": True,
        "rejects_lane_score_mismatches": True,
        "rejects_missing_blocker_disproof_refs": True,
        "rejects_local_mock_dev_localhost_final_production_proof": True,
        "rejects_invalid_digests": True,
        "rejects_secret_like_keys": True,
        "official_bhs_without_real_independent_manual_review": 0,
        "claimable_100_without_real_production_live_evidence": False,
        "local_review_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase30_manual_review_score_binding_packet_blockers()
        ),
    }


def load_phase30_manual_review_score_binding_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in score-binding template as non-evidence."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase30_manual_review_score_binding_packet_template(payload)


def validate_phase30_manual_review_score_binding_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the template shape while preserving its non-evidence status."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase30_manual_review_score_binding_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 manual review score-binding packet.

    A valid result means the local refs are complete and internally bound. The
    result still returns ``official_bhs_score=0`` and ``claimable_100=false``
    because this helper does not authenticate real manual review or production
    evidence.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase30_manual_review_score_binding_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Return a fail-closed summary for a score-binding packet."""

    result = validate_phase30_manual_review_score_binding_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": "local_review_packet_valid"
        if result["packet_shape_valid"]
        else "blocked",
        "supplied_review_refs_complete": result["supplied_review_refs_complete"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_review_can_raise_official_bhs": False,
        "manual_review_score_binding_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase30_manual_review_score_binding_packet_blockers()
        ),
    }


def phase30_manual_review_score_binding_packet_blockers() -> list[str]:
    """Return blockers that remain after local score-binding validation."""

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

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_review_refs_complete=False,
            current_head_sha="",
            reviewed_commit_range="",
            validated_production_live_classes=[],
            missing=[],
            rejected=["PHASE-30 manual review score-binding packet must be a JSON object"],
            packet={},
            scope=f"phase30_manual_review_score_binding_packet_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)

    review_subject = _mapping(payload.get("review_subject"))
    _validate_review_subject(
        review_subject,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )

    strict = _mapping(payload.get("strict_bhs_run_manifest_refs"))
    strict_complete = _validate_strict_bhs_run_manifest_refs(
        strict,
        review_subject=review_subject,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    lane_complete = _validate_lane_score_binding(
        _mapping(payload.get("lane_score_binding")),
        strict=strict,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    manual = _mapping(payload.get("manual_reviewed_score_artifact_refs"))
    manual_complete = _validate_manual_reviewed_score_artifact_refs(
        manual,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    reviewer = _mapping(payload.get("reviewer_identity_authority_separation_refs"))
    reviewer_complete = _validate_reviewer_identity_authority_separation_refs(
        reviewer,
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet" and manual.get("reviewer_id") and reviewer.get("reviewer_id"):
        if str(manual.get("reviewer_id")).strip() != str(reviewer.get("reviewer_id")).strip():
            rejected.append(
                "manual_reviewed_score_artifact_refs.reviewer_id must match reviewer_identity_authority_separation_refs.reviewer_id"
            )

    commit_complete = _validate_reviewed_commit_range_refs(
        _mapping(payload.get("reviewed_commit_range_refs")),
        review_subject=review_subject,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    rationale_complete = _validate_score_rationale_refs(
        _mapping(payload.get("score_rationale_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    disproof_complete = _validate_disproof_blocker_inventory_refs(
        _mapping(payload.get("disproof_blocker_inventory_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    production_complete = _validate_production_live_artifact_bundle_refs(
        _mapping(payload.get("production_live_artifact_bundle_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
        validated_production_live_classes=validated_production_live_classes,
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
    command_complete = _validate_ref_digest_section(
        "command_transcripts",
        _mapping(payload.get("command_transcripts")),
        REQUIRED_COMMAND_TRANSCRIPT_FIELDS,
        (
            "bhs_run_command_ref",
            "manual_review_validation_command_ref",
            "reviewer_authority_validation_command_ref",
            "score_binding_validation_command_ref",
            "production_live_bundle_validation_command_ref",
            "aggregate_recompute_command_ref",
            "redaction_scan_command_ref",
        ),
        (
            "bhs_run_command_sha256",
            "manual_review_validation_command_sha256",
            "reviewer_authority_validation_command_sha256",
            "score_binding_validation_command_sha256",
            "production_live_bundle_validation_command_sha256",
            "aggregate_recompute_command_sha256",
            "redaction_scan_command_sha256",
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
        "in a PHASE-30 manual review score-binding packet template"
        if mode == "template"
        else "in a PHASE-30 manual review score-binding packet"
    )
    if mode == "packet":
        _reject_placeholders_recursive(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected, message_suffix=suffix)
    _reject_fake_claim_language(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_review_refs_complete = (
        mode == "packet"
        and valid
        and strict_complete
        and lane_complete
        and manual_complete
        and reviewer_complete
        and commit_complete
        and rationale_complete
        and disproof_complete
        and production_complete
        and aggregate_complete
        and pr_complete
        and retention_complete
        and command_complete
        and digest_complete
        and redaction_complete
    )

    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_review_refs_complete=supplied_review_refs_complete,
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=f"phase30_manual_review_score_binding_packet_{mode}_validation",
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
    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    if mode == "template":
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for the template")
        if payload.get("evidence_status") != "template_non_evidence":
            rejected.append("evidence_status must be template_non_evidence")
        return

    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE or payload.get("template_only") is True:
        rejected.append(
            "manual review score-binding packet template must not be used as evidence"
        )
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for a supplied packet")
    if payload.get("evidence_status") != "local_review_only_not_official":
        rejected.append("evidence_status must be local_review_only_not_official")


def _validate_bhk(
    kit: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_BHK_FIELDS:
        if _is_blank(kit.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if kit.get("name") not in (None, "", BRUTAL_HONESTY_KIT_NAME):
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") not in (None, "", BRUTAL_HONESTY_KIT_VERSION):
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
    if mode == "template":
        return

    current_head_sha = str(section.get("current_head_sha", "")).strip()
    reviewed_range = str(section.get("reviewed_commit_range", "")).strip()
    if current_head_sha and not _is_full_sha(current_head_sha):
        rejected.append("review_subject.current_head_sha must be a 40-character hex SHA")
    if current_head_sha and current_head_sha != current_commit_sha:
        rejected.append("review_subject.current_head_sha does not match current HEAD")
    if reviewed_range and reviewed_range != current_commit_range:
        rejected.append("review_subject.reviewed_commit_range does not match reviewed range")
    if reviewed_range and ".." not in reviewed_range:
        rejected.append("review_subject.reviewed_commit_range must contain '..'")
    if reviewed_range and current_head_sha and _range_head(reviewed_range) != current_head_sha:
        rejected.append("review_subject.reviewed_commit_range must end at current HEAD")
    if _parse_timestamp(str(section.get("generated_at", ""))) is None:
        rejected.append("review_subject.generated_at must be ISO-8601")


def _validate_strict_bhs_run_manifest_refs(
    section: Mapping[str, Any],
    *,
    review_subject: Mapping[str, Any],
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_bhs_run_manifest_refs"
    for field in REQUIRED_STRICT_BHS_RUN_FIELDS:
        if field not in section or _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("manifest_ref", "command_ref", "manifest_review_ref", "blockers_ref"):
        refs_complete = _validate_ref(prefix, field, section.get(field), mode, missing, rejected) and refs_complete
    for field in ("manifest_sha256", "command_sha256", "manifest_review_sha256", "blockers_ref_sha256"):
        refs_complete = _validate_digest(prefix, field, section.get(field), mode, missing, rejected) and refs_complete

    if mode == "template":
        return refs_complete

    if section.get("runner") != "bhs-run":
        rejected.append("strict_bhs_run_manifest_refs.runner must be bhs-run")
    manifest_ref = str(section.get("manifest_ref", "")).strip().casefold()
    if manifest_ref and "bhs-run" not in manifest_ref:
        rejected.append("strict_bhs_run_manifest_refs.manifest_ref must reference bhs-run")
    if section.get("strict_mode") is not True:
        rejected.append("strict_bhs_run_manifest_refs.strict_mode must be true")
    if section.get("current") is not True:
        rejected.append("strict_bhs_run_manifest_refs.current must be true")
    if _parse_timestamp(str(section.get("manifest_generated_at", ""))) is None:
        rejected.append("strict_bhs_run_manifest_refs.manifest_generated_at must be ISO-8601")

    manifest_sha = str(section.get("current_head_sha", "")).strip()
    manifest_range = str(section.get("reviewed_commit_range", "")).strip()
    if manifest_sha and not _is_full_sha(manifest_sha):
        rejected.append("strict_bhs_run_manifest_refs.current_head_sha must be a 40-character hex SHA")
    if manifest_sha and manifest_sha != current_commit_sha:
        rejected.append("strict_bhs_run_manifest_refs.current_head_sha does not match current HEAD")
    if manifest_sha and manifest_sha != str(review_subject.get("current_head_sha", "")):
        rejected.append("strict_bhs_run_manifest_refs.current_head_sha must mirror review_subject")
    if manifest_range and manifest_range != current_commit_range:
        rejected.append("strict_bhs_run_manifest_refs.reviewed_commit_range does not match reviewed range")
    if manifest_range and manifest_range != str(review_subject.get("reviewed_commit_range", "")):
        rejected.append("strict_bhs_run_manifest_refs.reviewed_commit_range must mirror review_subject")
    if manifest_range and manifest_sha and _range_head(manifest_range) != manifest_sha:
        rejected.append("strict_bhs_run_manifest_refs.reviewed_commit_range must end at current HEAD")

    expected_scores = {
        "official_score": 0,
        "local_score": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "product_e2e_score": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "production_live_score": CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
    }
    for field, expected in expected_scores.items():
        if _int_value(section.get(field)) is None:
            rejected.append(f"{prefix}.{field} must be an integer")
        elif section.get(field) != expected:
            rejected.append(f"{prefix}.{field} must be {expected}")
    if section.get("claimable_100") is not False:
        rejected.append("strict_bhs_run_manifest_refs.claimable_100 must be false")
    blocker_count = _int_value(section.get("blocker_count"))
    if blocker_count is None:
        rejected.append("strict_bhs_run_manifest_refs.blocker_count must be an integer")
    elif blocker_count <= 0:
        rejected.append("strict_bhs_run_manifest_refs.blocker_count must be greater than 0")
    if not _string_list(section.get("blockers")):
        rejected.append("strict_bhs_run_manifest_refs.blockers must list remaining blockers")
    return refs_complete


def _validate_lane_score_binding(
    section: Mapping[str, Any],
    *,
    strict: Mapping[str, Any],
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "lane_score_binding"
    for field in REQUIRED_LANE_SCORE_BINDING_FIELDS:
        if field not in section or _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "manifest_ref",
        "local_score_ref",
        "product_e2e_score_ref",
        "production_live_score_ref",
        "binding_review_ref",
    ):
        refs_complete = _validate_ref(prefix, field, section.get(field), mode, missing, rejected) and refs_complete
    for field in (
        "manifest_sha256",
        "local_score_sha256",
        "product_e2e_score_sha256",
        "production_live_score_sha256",
        "binding_review_sha256",
    ):
        refs_complete = _validate_digest(prefix, field, section.get(field), mode, missing, rejected) and refs_complete

    if mode == "template":
        return refs_complete

    for field in ("official_score", "local_score", "product_e2e_score", "production_live_score"):
        if _int_value(section.get(field)) is None:
            rejected.append(f"{prefix}.{field} must be an integer")
        elif section.get(field) != strict.get(field):
            rejected.append(f"lane_score_binding.{field} must match strict bhs-run manifest")
    if section.get("claimable_100") != strict.get("claimable_100"):
        rejected.append("lane_score_binding.claimable_100 must match strict bhs-run manifest")
    if section.get("claimable_100") is not False:
        rejected.append("lane_score_binding.claimable_100 must be false")
    if section.get("manifest_ref") != strict.get("manifest_ref"):
        rejected.append("lane_score_binding.manifest_ref must match strict bhs-run manifest")
    if section.get("manifest_sha256") != strict.get("manifest_sha256"):
        rejected.append("lane_score_binding.manifest_sha256 must match strict bhs-run manifest")
    return refs_complete


def _validate_manual_reviewed_score_artifact_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    refs_complete = _validate_ref_digest_section(
        "manual_reviewed_score_artifact_refs",
        section,
        REQUIRED_MANUAL_REVIEWED_SCORE_FIELDS,
        (
            "artifact_ref",
            "reviewed_score_ref",
            "score_artifact_review_ref",
            "manual_review_transcript_ref",
            "reviewer_identity_ref",
            "reviewer_authority_ref",
            "reviewer_separation_ref",
            "reviewer_independence_ref",
        ),
        (
            "artifact_sha256",
            "reviewed_score_sha256",
            "score_artifact_review_sha256",
            "manual_review_transcript_sha256",
            "reviewer_identity_sha256",
            "reviewer_authority_sha256",
            "reviewer_separation_sha256",
            "reviewer_independence_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet" and section.get("independent_manual_reviewed") is not True:
        rejected.append(
            "manual_reviewed_score_artifact_refs.independent_manual_reviewed must be true"
        )
    return refs_complete


def _validate_reviewer_identity_authority_separation_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "reviewer_identity_authority_separation_refs"
    for field in REQUIRED_REVIEWER_IDENTITY_AUTHORITY_SEPARATION_FIELDS:
        if field not in section or _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)

    refs_complete = True
    for field in (
        "identity_ref",
        "authority_ref",
        "authority_scope_ref",
        "independence_ref",
        "separation_ref",
    ):
        refs_complete = _validate_ref(prefix, field, section.get(field), mode, missing, rejected) and refs_complete
    for field in (
        "identity_sha256",
        "authority_sha256",
        "authority_scope_sha256",
        "independence_sha256",
        "separation_sha256",
    ):
        refs_complete = _validate_digest(prefix, field, section.get(field), mode, missing, rejected) and refs_complete

    if mode == "template":
        return refs_complete

    reviewer_id = str(section.get("reviewer_id", "")).strip().casefold()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip().casefold()
    implementer = implementer_id.strip().casefold()
    separation = str(section.get("separation", "")).strip().casefold()
    if reviewer_id and candidate_id and reviewer_id == candidate_id:
        rejected.append(
            "reviewer_identity_authority_separation_refs.reviewer_id must not match candidate_implementer_id"
        )
    if reviewer_id and implementer and reviewer_id == implementer:
        rejected.append(
            "reviewer_identity_authority_separation_refs.reviewer_id must not match implementer_id"
        )
    if separation in BLOCKED_REVIEWER_SEPARATIONS:
        rejected.append(
            "reviewer_identity_authority_separation_refs.separation must prove independent reviewer separation"
        )
    if section.get("reviewer_is_independent") is not True:
        rejected.append(
            "reviewer_identity_authority_separation_refs.reviewer_is_independent must be true"
        )
    if section.get("reviewer_is_candidate_implementer") is not False:
        rejected.append(
            "reviewer_identity_authority_separation_refs.reviewer_is_candidate_implementer must be false"
        )
    if section.get("same_agent_review") is not False:
        rejected.append(
            "reviewer_identity_authority_separation_refs.same_agent_review must be false"
        )
    return refs_complete


def _validate_reviewed_commit_range_refs(
    section: Mapping[str, Any],
    *,
    review_subject: Mapping[str, Any],
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "reviewed_commit_range_refs"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_REVIEWED_COMMIT_RANGE_FIELDS,
        ("current_head_ref", "reviewed_range_ref", "range_diff_ref", "range_review_ref"),
        (
            "current_head_sha256",
            "reviewed_range_sha256",
            "range_diff_sha256",
            "range_review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return refs_complete

    commit_sha = str(section.get("current_head_sha", "")).strip()
    commit_range = str(section.get("reviewed_commit_range", "")).strip()
    if commit_sha and not _is_full_sha(commit_sha):
        rejected.append("reviewed_commit_range_refs.current_head_sha must be a 40-character hex SHA")
    if commit_sha and commit_sha != current_commit_sha:
        rejected.append("reviewed_commit_range_refs.current_head_sha does not match current HEAD")
    if commit_sha and commit_sha != str(review_subject.get("current_head_sha", "")):
        rejected.append("reviewed_commit_range_refs.current_head_sha must mirror review_subject")
    if commit_range and commit_range != current_commit_range:
        rejected.append("reviewed_commit_range_refs.reviewed_commit_range does not match reviewed range")
    if commit_range and commit_range != str(review_subject.get("reviewed_commit_range", "")):
        rejected.append("reviewed_commit_range_refs.reviewed_commit_range must mirror review_subject")
    if commit_range and commit_sha and _range_head(commit_range) != commit_sha:
        rejected.append("reviewed_commit_range_refs.reviewed_commit_range must end at current HEAD")
    return refs_complete


def _validate_score_rationale_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "score_rationale_refs",
        section,
        REQUIRED_SCORE_RATIONALE_FIELDS,
        (
            "local_score_rationale_ref",
            "product_e2e_score_rationale_ref",
            "production_live_score_rationale_ref",
            "blocker_rationale_ref",
            "nonclaimable_rationale_ref",
            "score_review_ref",
        ),
        (
            "local_score_rationale_sha256",
            "product_e2e_score_rationale_sha256",
            "production_live_score_rationale_sha256",
            "blocker_rationale_sha256",
            "nonclaimable_rationale_sha256",
            "score_review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_disproof_blocker_inventory_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "disproof_blocker_inventory_refs"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_DISPROOF_BLOCKER_FIELDS,
        (
            "disproof_attempt_ref",
            "disproof_result_ref",
            "blocker_inventory_ref",
            "open_blockers_ref",
            "blocker_closure_plan_ref",
            "blocker_review_ref",
            "unresolved_blockers_ref",
        ),
        (
            "disproof_attempt_sha256",
            "disproof_result_sha256",
            "blocker_inventory_sha256",
            "open_blockers_sha256",
            "blocker_closure_plan_sha256",
            "blocker_review_sha256",
            "unresolved_blockers_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return refs_complete
    if _is_claiming_status(section.get("disproof_outcome")):
        rejected.append(
            "disproof_blocker_inventory_refs.disproof_outcome must not claim acceptance, approval, score100, or claimability"
        )
    if not _string_list(section.get("open_blockers")):
        rejected.append("disproof_blocker_inventory_refs.open_blockers must list remaining blockers")
    if not _string_list(section.get("unresolved_blockers")):
        rejected.append("disproof_blocker_inventory_refs.unresolved_blockers must list remaining blockers")
    return refs_complete


def _validate_production_live_artifact_bundle_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_production_live_classes: list[str],
) -> bool:
    prefix = "production_live_artifact_bundle_refs"
    for field in REQUIRED_PRODUCTION_LIVE_BUNDLE_FIELDS:
        if field not in section or _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("bundle_ref", "environment_ref", "evidence_manifest_ref", "product_e2e_artifact_ref"):
        refs_complete = _validate_ref(
            prefix,
            field,
            section.get(field),
            mode,
            missing,
            rejected,
            production_final=True,
        ) and refs_complete
    for field in ("bundle_sha256", "environment_sha256", "evidence_manifest_sha256", "product_e2e_artifact_sha256"):
        refs_complete = _validate_digest(prefix, field, section.get(field), mode, missing, rejected) and refs_complete

    artifacts = section.get("production_live_artifact_refs")
    if not isinstance(artifacts, list):
        rejected.append("production_live_artifact_bundle_refs.production_live_artifact_refs must be a list")
        return False

    expected_classes = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    seen_classes: set[str] = set()
    for index, artifact in enumerate(artifacts):
        artifact_prefix = f"{prefix}.production_live_artifact_refs[{index}]"
        if not isinstance(artifact, Mapping):
            rejected.append(f"{artifact_prefix} must be a JSON object")
            refs_complete = False
            continue
        for field in REQUIRED_PRODUCTION_LIVE_ARTIFACT_FIELDS:
            if _is_blank(artifact.get(field)):
                missing.append(f"{artifact_prefix}.{field}")
        evidence_class = str(artifact.get("evidence_class", "")).strip()
        if evidence_class:
            seen_classes.add(evidence_class)
            expected = PRODUCTION_EVIDENCE_REQUIREMENTS.get(evidence_class)
            if expected is None:
                rejected.append(f"{artifact_prefix}.evidence_class is not recognized")
            else:
                if artifact.get("env_var") != expected["env"]:
                    rejected.append(f"{artifact_prefix}.env_var must match requirement")
                if artifact.get("artifact_kind") != expected["kind"]:
                    rejected.append(f"{artifact_prefix}.artifact_kind must match requirement")
        for field in ("artifact_ref", "review_ref"):
            refs_complete = _validate_ref(
                artifact_prefix,
                field,
                artifact.get(field),
                mode,
                missing,
                rejected,
                production_final=True,
            ) and refs_complete
        for field in ("artifact_sha256", "review_sha256"):
            refs_complete = _validate_digest(artifact_prefix, field, artifact.get(field), mode, missing, rejected) and refs_complete

    missing_classes = sorted(expected_classes - seen_classes)
    extra_classes = sorted(seen_classes - expected_classes)
    if missing_classes:
        rejected.append(
            "production_live_artifact_bundle_refs.production_live_artifact_refs "
            f"missing classes: {missing_classes}"
        )
    if extra_classes:
        rejected.append(
            "production_live_artifact_bundle_refs.production_live_artifact_refs "
            f"has unknown classes: {extra_classes}"
        )
    validated_production_live_classes.extend(sorted(seen_classes & expected_classes))
    return refs_complete and not missing_classes and not extra_classes


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    refs_complete = _validate_ref_digest_section(
        "aggregate_ledger_refs",
        section,
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        (
            "aggregate_breakdown_ref",
            "aggregate_review_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "ledger_review_ref",
            "score_movement_ref",
            "recompute_transcript_ref",
        ),
        (
            "aggregate_breakdown_sha256",
            "aggregate_review_sha256",
            "bhs_ledger_sha256",
            "ledger_integrity_sha256",
            "ledger_review_sha256",
            "score_movement_sha256",
            "recompute_transcript_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        if section.get("aggregate_official_score") != 0:
            rejected.append("aggregate_ledger_refs.aggregate_official_score must be 0")
        if section.get("aggregate_claimable_100") is not False:
            rejected.append("aggregate_ledger_refs.aggregate_claimable_100 must be false")
    return refs_complete


def _validate_digest_coverage(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "digest_coverage"
    for field in REQUIRED_DIGEST_COVERAGE_FIELDS:
        if field not in section or (field != "missing_digest_fields" and _is_blank(section.get(field))):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    refs_complete = _validate_ref(prefix, "digest_manifest_ref", section.get("digest_manifest_ref"), mode, missing, rejected) and refs_complete
    refs_complete = _validate_digest(prefix, "digest_manifest_sha256", section.get("digest_manifest_sha256"), mode, missing, rejected) and refs_complete
    if mode == "template":
        return refs_complete

    if str(section.get("algorithm", "")).strip().lower() != "sha256":
        rejected.append("digest_coverage.algorithm must be sha256")
    covered_ref_count = _int_value(section.get("covered_ref_count"))
    if covered_ref_count is None:
        rejected.append("digest_coverage.covered_ref_count must be an integer")
    elif covered_ref_count <= 0:
        rejected.append("digest_coverage.covered_ref_count must be greater than 0")
    if not _string_list(section.get("required_digest_fields")):
        rejected.append("digest_coverage.required_digest_fields must be non-empty")
    if _string_list(section.get("missing_digest_fields")):
        rejected.append("digest_coverage.missing_digest_fields must be empty")
    if section.get("all_required_refs_covered") is not True:
        rejected.append("digest_coverage.all_required_refs_covered must be true")
    return refs_complete


def _validate_redaction_scan_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "redaction_scan_refs"
    for field in REQUIRED_REDACTION_SCAN_FIELDS:
        if field not in section or (field != "unredacted_final_artifacts" and _is_blank(section.get(field))):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("scan_ref", "command_ref", "scan_scope_ref", "finding_summary_ref", "redaction_review_ref"):
        refs_complete = _validate_ref(prefix, field, section.get(field), mode, missing, rejected) and refs_complete
    for field in ("scan_sha256", "command_sha256", "scan_scope_sha256", "finding_summary_sha256", "redaction_review_sha256"):
        refs_complete = _validate_digest(prefix, field, section.get(field), mode, missing, rejected) and refs_complete
    if mode == "template":
        return refs_complete

    for field in ("high_findings", "restricted_pattern_findings"):
        if _int_value(section.get(field)) != 0:
            rejected.append(f"redaction_scan_refs.{field} must be 0")
    if _string_list(section.get("unredacted_final_artifacts")):
        rejected.append("redaction_scan_refs.unredacted_final_artifacts must be empty")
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
        if field not in section or _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ref_fields:
        refs_complete = _validate_ref(prefix, field, section.get(field), mode, missing, rejected) and refs_complete
    for field in digest_fields:
        refs_complete = _validate_digest(prefix, field, section.get(field), mode, missing, rejected) and refs_complete
    return refs_complete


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
        "helper_claims_official_bhs",
        "helper_claims_manual_review_complete",
        "helper_claims_production_live_complete",
        "local_review_can_raise_official_bhs",
    )
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"{prefix}.{field} must be false")
    if section.get("official_bhs_score") != 0:
        rejected.append("nonclaimable_guardrails.official_bhs_score must be 0")

    true_fields = (
        "local_review_only",
        "requires_real_independent_manual_review",
        "requires_production_live_evidence",
        "no_official_bhs_movement",
        "no_global_scorecard_update",
        "no_aggregate_json_update",
        "no_ledger_update",
        "no_pr_body_update",
        "template_is_not_evidence",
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
    mode: str,
    missing: list[str],
    rejected: list[str],
    *,
    production_final: bool = False,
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
    if production_final and _is_local_or_mock_ref(ref):
        rejected.append(
            f"{path} must not reference local, localhost, mock, dev, fixture, sample, or fake final production proof"
        )
        return False
    return True


def _validate_digest(
    prefix: str,
    field: str,
    value: Any,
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
                    f"{nested_path} must not appear in manual review score-binding packet metadata"
                )
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_review_refs_complete: bool,
    current_head_sha: str,
    reviewed_commit_range: str,
    validated_production_live_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_bhs_run_manifest_refs"))
    lanes = _mapping(packet.get("lane_score_binding"))
    manual = _mapping(packet.get("manual_reviewed_score_artifact_refs"))
    reviewer = _mapping(packet.get("reviewer_identity_authority_separation_refs"))
    rationale = _mapping(packet.get("score_rationale_refs"))
    disproof = _mapping(packet.get("disproof_blocker_inventory_refs"))
    production = _mapping(packet.get("production_live_artifact_bundle_refs"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    retention = _mapping(packet.get("retention_source_tier_refs"))
    commands = _mapping(packet.get("command_transcripts"))
    digest = _mapping(packet.get("digest_coverage"))
    redaction = _mapping(packet.get("redaction_scan_refs"))
    all_blockers = [*missing, *rejected]

    return Phase30ManualReviewScoreBindingPacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_review_refs_complete=supplied_review_refs_complete,
        current_head_sha=current_head_sha,
        reviewed_commit_range=reviewed_commit_range,
        strict_bhs_run_manifest_ref=str(strict.get("manifest_ref", "")),
        manifest_official_score=_int_value(strict.get("official_score")),
        manifest_claimable_100=strict.get("claimable_100") is True,
        local_score=_int_value(lanes.get("local_score")),
        product_e2e_score=_int_value(lanes.get("product_e2e_score")),
        production_live_score=_int_value(lanes.get("production_live_score")),
        manual_reviewed_score_artifact_ref=str(manual.get("artifact_ref", "")),
        reviewer_id=str(reviewer.get("reviewer_id", "")),
        reviewer_authority_ref=str(reviewer.get("authority_ref", "")),
        reviewer_separation_ref=str(reviewer.get("separation_ref", "")),
        score_rationale_ref=str(rationale.get("score_review_ref", "")),
        disproof_attempt_ref=str(disproof.get("disproof_attempt_ref", "")),
        blocker_inventory_ref=str(disproof.get("blocker_inventory_ref", "")),
        production_live_bundle_ref=str(production.get("bundle_ref", "")),
        production_live_artifact_refs=_production_artifact_refs(
            production.get("production_live_artifact_refs")
        ),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        retention_policy_ref=str(retention.get("retention_policy_ref", "")),
        command_transcript_refs=_section_ref_map(
            commands,
            (
                "bhs_run_command_ref",
                "manual_review_validation_command_ref",
                "reviewer_authority_validation_command_ref",
                "score_binding_validation_command_ref",
                "production_live_bundle_validation_command_ref",
                "aggregate_recompute_command_ref",
                "redaction_scan_command_ref",
            ),
        ),
        digest_coverage_ref=str(digest.get("digest_manifest_ref", "")),
        redaction_scan_ref=str(redaction.get("scan_ref", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        blockers=all_blockers,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_review_can_raise_official_bhs=False,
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


def _section_ref_map(section: Mapping[str, Any], fields: tuple[str, ...]) -> dict[str, str]:
    return {field: str(section.get(field, "")) for field in fields}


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
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "decision_claims_claimable_100",
        "decision_claims_official_bhs",
        "final_claimable",
        "helper_claims_manual_review_complete",
        "helper_claims_official_bhs",
        "helper_claims_production_live_complete",
        "manual_review_claimed",
        "official_bhs_100_claimed",
        "production_or_live_evidence_claimed",
        "score_100_claimed",
        "strict_bhs_run_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "aggregate_official_score",
        "official_bhs_score",
        "official_score",
        "reviewed_official_score",
    }


def _status_claim_keys() -> set[str]:
    return {"claim_status", "closure_status", "evidence_status", "review_status", "status"}


def _should_scan_fake_claim_language(key: str) -> bool:
    lowered = key.casefold()
    return lowered in {
        "approval_language",
        "claim_language",
        "closure_statement",
        "decision_statement",
        "guardrail_statement",
        "operator_statement",
        "rationale_statement",
        "review_statement",
        "statement",
        "summary",
    }
