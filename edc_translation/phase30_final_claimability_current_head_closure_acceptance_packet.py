"""PHASE-30 final claimability current-head closure packet validators.

This module validates a local, typed PHASE-30 acceptance packet for the final
strict production/live and manual-review gate. It is deliberately fail-closed:
it can check current HEAD/range binding, strict claimability ``bhs-run`` refs,
manual reviewed score refs, product/live smoke refs, production/live artifact
coverage, external reviewer authority/separation, aggregate/ledger refs,
PR/check refs, retention/source-tier refs, externally accepted blocker closure
refs, freshness, placeholders, secret-like data, and overclaims.

The validator does not authenticate external systems, perform manual review,
accept blocker closure, update score artifacts, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)


PHASE_ID = "PHASE-30"
CURRENT_PHASE30_SCORE_CONTEXT = 82
CURRENT_PRODUCT_E2E_SCORE_CONTEXT = 50
CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT = 0
FULL_SCORE = 100
MAX_EVIDENCE_AGE_DAYS = 14

TEMPLATE_ARTIFACT_TYPE = (
    "phase30_final_claimability_current_head_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase30_final_claimability_current_head_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase30.final_claimability_current_head_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase30.final_claimability_current_head_closure_acceptance_packet.v1"
)

REQUIRED_BLOCKER_IDS = (
    "valid_independent_manual_reviewed_score_artifact",
    "strict_claimable_bhs_run",
    "product_live_smoke",
    "production_live_artifacts",
    "external_reviewer_authority_separation",
    "aggregate_ledger_refs",
    "pr_checks",
    "retention_source_tier_refs",
    "stale_data",
    "placeholders",
    "secret_like_values",
    "current_commit_range_binding",
    "overclaim_rejection",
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
    "strict_claimable_bhs_run",
    "manual_reviewed_score_artifact",
    "product_live_smoke",
    "production_live_artifacts",
    "external_reviewer_authority_separation",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "retention_source_tier_refs",
    "blocker_closure_acceptance",
    "command_transcripts",
    "digest_coverage",
    "redaction_secret_scan",
    "nonclaiming_guardrails",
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
REQUIRED_STRICT_CLAIMABLE_BHS_RUN_FIELDS = (
    "status",
    "runner",
    "strict_mode",
    "claimability_gate",
    "current",
    "manifest_ref",
    "manifest_sha256",
    "result_ref",
    "result_sha256",
    "command_ref",
    "command_sha256",
    "strict_gate_ref",
    "strict_gate_sha256",
    "blockers_ref",
    "blockers_sha256",
    "manifest_review_ref",
    "manifest_review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "run_started_at",
    "run_completed_at",
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "local_bhs_score",
    "product_e2e_score",
    "production_live_score",
    "blocker_count",
    "blocker_ids",
)
REQUIRED_MANUAL_REVIEWED_SCORE_FIELDS = (
    "status",
    "score_artifact_ref",
    "score_artifact_sha256",
    "reviewed_score_ref",
    "reviewed_score_sha256",
    "review_record_ref",
    "review_record_sha256",
    "manual_review_transcript_ref",
    "manual_review_transcript_sha256",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "score_artifact_current_head_sha",
    "score_artifact_reviewed_commit_range",
    "independent_manual_reviewed",
    "same_agent_review",
    "reviewed_official_bhs_score",
    "reviewed_claimable_100",
    "reviewed_at",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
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
    "provider_id",
    "approved_live_environment",
    "mock_provider",
    "smoke_passed",
    "reviewed_at",
)
REQUIRED_PRODUCTION_LIVE_ARTIFACTS_FIELDS = (
    "status",
    "matrix_ref",
    "matrix_sha256",
    "environment_ref",
    "environment_sha256",
    "artifact_refs",
)
REQUIRED_PRODUCTION_LIVE_ARTIFACT_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "artifact_ref",
    "artifact_sha256",
    "review_ref",
    "review_sha256",
    "collected_at",
    "source_tier",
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
    "separation_method",
    "decision_timestamp",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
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
    "reviewed_head_sha",
    "reviewed_commit_range",
    "generated_at",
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
    "strict_bhk_gate_ref",
    "strict_bhk_gate_sha256",
    "pr_body_ref",
    "pr_body_sha256",
    "review_ref",
    "review_sha256",
    "reviewed_head_sha",
    "reviewed_commit_range",
    "checked_at",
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
    "reviewed_at",
)
REQUIRED_BLOCKER_CLOSURE_FIELDS = (
    "status",
    "blocker_inventory_ref",
    "blocker_inventory_sha256",
    "closure_acceptance_matrix_ref",
    "closure_acceptance_matrix_sha256",
    "external_closure_review_ref",
    "external_closure_review_sha256",
    "still_open_blockers_ref",
    "still_open_blockers_sha256",
    "accepted_blocker_ids",
    "unaccepted_blocker_ids",
    "closure_refs",
)
REQUIRED_CLOSURE_REF_FIELDS = (
    "blocker_id",
    "blocker_ref",
    "blocker_sha256",
    "closure_evidence_ref",
    "closure_evidence_sha256",
    "external_acceptance_ref",
    "external_acceptance_sha256",
    "external_review_ref",
    "external_review_sha256",
    "accepted_by_reviewer_id",
    "accepted_at",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
)
REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "status",
    "strict_claimable_bhs_run_command_ref",
    "strict_claimable_bhs_run_command_sha256",
    "manual_review_score_validation_command_ref",
    "manual_review_score_validation_command_sha256",
    "product_live_smoke_validation_command_ref",
    "product_live_smoke_validation_command_sha256",
    "production_live_artifact_validation_command_ref",
    "production_live_artifact_validation_command_sha256",
    "aggregate_ledger_validation_command_ref",
    "aggregate_ledger_validation_command_sha256",
    "pr_check_validation_command_ref",
    "pr_check_validation_command_sha256",
    "retention_source_tier_validation_command_ref",
    "retention_source_tier_validation_command_sha256",
    "blocker_closure_validation_command_ref",
    "blocker_closure_validation_command_sha256",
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
REQUIRED_REDACTION_SECRET_SCAN_FIELDS = (
    "status",
    "scan_ref",
    "scan_sha256",
    "scan_scope_ref",
    "scan_scope_sha256",
    "finding_summary_ref",
    "finding_summary_sha256",
    "review_ref",
    "review_sha256",
    "scan_completed_at",
    "high_findings",
    "restricted_pattern_findings",
    "secret_like_findings",
    "unredacted_final_artifacts",
)
REQUIRED_NONCLAIMING_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "production_live_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_complete",
    "helper_claims_strict_claimable_bhs_run",
    "helper_claims_manual_reviewed_score",
    "helper_claims_product_live_smoke",
    "helper_claims_production_live_artifacts",
    "helper_claims_external_reviewer_acceptance",
    "helper_claims_aggregate_ledger",
    "helper_claims_pr_checks",
    "helper_claims_retention_source_tier",
    "helper_claims_blocker_closure",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "no_scorecard_update",
    "no_aggregate_update",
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
        "command_transcripts_supplied",
        "current_head_binding_refs_supplied",
        "digest_coverage_supplied",
        "external_reviewer_authority_refs_supplied",
        "local_shape_only_not_official",
        "manual_reviewed_score_refs_supplied",
        "pr_check_refs_supplied",
        "production_live_artifacts_refs_supplied",
        "product_live_smoke_refs_supplied",
        "redaction_secret_scan_refs_supplied",
        "retention_source_tier_refs_supplied",
        "strict_claimable_bhs_run_refs_supplied",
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
        "production_complete",
        "ready_for_bhs_100",
        "ready_for_claim",
        "score100",
        "validated",
    }
)
ALLOWED_REVIEWER_SEPARATION = frozenset(
    {
        "different-model",
        "different-platform",
        "external-reviewer",
        "independent-organization",
    }
)
ALLOWED_SOURCE_TIERS = frozenset(
    {
        "approved_live",
        "approved_staging",
        "production",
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
        "refresh_token",
        "secret",
        "session_token",
        "token",
    }
)
ALLOWED_SECRET_AUDIT_KEYS = frozenset(
    {
        "redaction_secret_scan",
        "secret_like_findings",
    }
)
BLOCKED_REVIEWER_IDENTITIES = frozenset(
    {
        "candidate",
        "codex-worker-phase30",
        "implementer",
        "same-agent",
        "self",
        "self-review",
    }
)

PLACEHOLDER_PATTERN = re.compile(
    r"(<[^>]+>|path-to|sha256-of|placeholder|replace[-_ ]?me|todo|tbd)",
    re.IGNORECASE,
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|127\.0\.0\.1|::1|0\.0\.0\.0|local|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake|"
    r"tmp|test|tests|template|evidence-templates)($|[/\\_.:@-])",
    re.IGNORECASE,
)
VALID_REF_PATTERN = re.compile(
    r"^(https|s3|gs|az|oci|artifact|evidence)://[^\s<>]+$",
    re.IGNORECASE,
)
SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")
SHA40_PATTERN = re.compile(r"^[a-f0-9]{40}$")
SECRET_VALUE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{12,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._-]{12,}", re.IGNORECASE),
)
FAKE_CLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(accepted|approved|claimable|score[-_ ]?100|bhs[-_ ]?100|"
    r"production\s+complete)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "PHASE-30 final claimability current-head closure packet validation is "
    "local shape-only and cannot raise official BHS.",
    "A real strict claimability bhs-run must be generated from the exact "
    "current HEAD and reviewed range.",
    "A valid independent manual reviewed score artifact must be externally "
    "authenticated and tied to the current commit range.",
    "Product/live smoke and every production/live artifact class must be "
    "externally authenticated from production or approved-live sources.",
    "External reviewer identity, authority, independence, and implementer "
    "separation must be authenticated outside this helper.",
    "Aggregate/ledger refs, PR/check refs, and retention/source-tier refs must "
    "be current and externally reviewed.",
    "Every remaining blocker must have externally accepted closure evidence.",
    "Freshness, placeholder, redaction, secret-like value, and overclaim "
    "rejection scans must be reviewed outside this helper.",
    "No scorecard, aggregate, ledger, PR body, production-complete, or "
    "claimable BHS 100 update is made by this helper.",
)


@dataclass(frozen=True)
class Phase30FinalClaimabilityCurrentHeadClosureAcceptancePacketResult:
    """Structured result for PHASE-30 final claimability closure validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_final_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    strict_bhs_run_result_ref: str
    manual_reviewed_score_artifact_ref: str
    product_live_smoke_ref: str
    production_live_artifact_refs: list[str]
    external_reviewer_acceptance_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    retention_policy_ref: str
    accepted_blocker_ids: list[str]
    missing_blocker_ids: list[str]
    validated_production_live_classes: list[str]
    redaction_scan_ref: str
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    official_bhs_score: int
    production_live_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_final_claimability_current_head_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-30 final claimability current-head closure contract."""

    return {
        "phase": PHASE_ID,
        "scope": "final_claimability_current_head_closure_shape_only",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_phase30_score_context": CURRENT_PHASE30_SCORE_CONTEXT,
        "current_product_e2e_score_context": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "current_production_live_score_context": (
            CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT
        ),
        "max_evidence_age_days": MAX_EVIDENCE_AGE_DAYS,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_blocker_ids": list(REQUIRED_BLOCKER_IDS),
        "required_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "requires_current_head_binding": True,
        "requires_reviewed_commit_range_binding": True,
        "requires_valid_independent_manual_reviewed_score_artifact": True,
        "requires_strict_claimable_bhs_run": True,
        "requires_product_live_smoke": True,
        "requires_production_live_artifacts": True,
        "requires_external_reviewer_authority_and_separation": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_retention_source_tier_refs": True,
        "requires_externally_accepted_blocker_closure_for_every_blocker": True,
        "rejects_templates_as_evidence": True,
        "rejects_stale_data": True,
        "rejects_placeholders": True,
        "rejects_local_mock_dev_refs": True,
        "rejects_secret_like_keys": True,
        "rejects_secret_like_values": True,
        "rejects_bhs_100_overclaims": True,
        "rejects_production_completion_overclaims": True,
        "official_bhs_without_external_authentication": 0,
        "production_live_without_external_authentication": 0,
        "claimable_100_without_external_authentication": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase30_final_claimability_current_head_closure_acceptance_packet_blockers()
        ),
    }


def load_phase30_final_claimability_current_head_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in final closure packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return (
        validate_phase30_final_claimability_current_head_closure_acceptance_packet_template(
            payload
        )
    )


def validate_phase30_final_claimability_current_head_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
        current_time=None,
    )


def validate_phase30_final_claimability_current_head_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase30",
    current_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 final claimability closure packet.

    A valid packet only means the local refs are internally complete, fresh,
    and bound to the supplied commit context. The helper always returns
    ``official_bhs_score=0`` and ``claimable_100=false`` because it does not
    authenticate external evidence, perform manual review, or close blockers.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        current_time=current_time,
    )


def phase30_final_claimability_current_head_closure_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase30",
    current_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Return a nonclaiming summary for a final closure packet."""

    result = validate_phase30_final_claimability_current_head_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        current_time=current_time,
    )
    return {
        "phase": PHASE_ID,
        "status": "final_claimability_current_head_closure_refs_supplied"
        if result["packet_shape_valid"]
        else "blocked",
        "supplied_final_closure_refs_complete": result[
            "supplied_final_closure_refs_complete"
        ],
        "official_bhs_score": 0,
        "production_live_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "validation": result,
        "remaining_blockers_for_bhs_100": (
            phase30_final_claimability_current_head_closure_acceptance_packet_blockers()
        ),
    }


def phase30_final_claimability_current_head_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain after local final closure validation."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    current_time: datetime | str | None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_production_live_classes: list[str] = []
    missing_blocker_ids: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_final_closure_refs_complete=False,
            current_head_sha="",
            reviewed_commit_range="",
            validated_production_live_classes=[],
            missing_blocker_ids=[],
            missing=[],
            rejected=[
                "PHASE-30 final claimability current-head closure acceptance "
                "packet must be a JSON object"
            ],
            packet={},
            scope=f"phase30_final_claimability_current_head_closure_{mode}",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)
    _require_template_sections(payload, missing)

    review_subject = _mapping(payload.get("review_subject"))
    if mode == "template":
        valid = not missing and not rejected
        return _result(
            template_shape_valid=valid,
            packet_shape_valid=False,
            supplied_final_closure_refs_complete=False,
            current_head_sha=str(review_subject.get("current_head_sha", "")),
            reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
            validated_production_live_classes=[],
            missing_blocker_ids=[],
            missing=missing,
            rejected=rejected,
            packet=payload,
            scope=(
                "phase30_final_claimability_current_head_closure_template_validation"
            ),
        )

    now = _coerce_current_time(current_time)
    _reject_recursive_secret_like_data(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_fake_claim_language(payload, rejected=rejected)

    _validate_review_subject(
        review_subject,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    strict_complete = _validate_strict_claimable_bhs_run(
        _mapping(payload.get("strict_claimable_bhs_run")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    manual_complete = _validate_manual_reviewed_score_artifact(
        _mapping(payload.get("manual_reviewed_score_artifact")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    smoke_complete = _validate_product_live_smoke(
        _mapping(payload.get("product_live_smoke")),
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    production_complete, validated_production_live_classes = (
        _validate_production_live_artifacts(
            _mapping(payload.get("production_live_artifacts")),
            current_time=now,
            missing=missing,
            rejected=rejected,
        )
    )
    reviewer_complete = _validate_external_reviewer_authority_separation(
        _mapping(payload.get("external_reviewer_authority_separation")),
        implementer_id=implementer_id,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    retention_complete = _validate_retention_source_tier_refs(
        _mapping(payload.get("retention_source_tier_refs")),
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    blocker_complete, missing_blocker_ids = _validate_blocker_closure_acceptance(
        _mapping(payload.get("blocker_closure_acceptance")),
        implementer_id=implementer_id,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    commands_complete = _validate_command_transcripts(
        _mapping(payload.get("command_transcripts")),
        missing=missing,
        rejected=rejected,
    )
    digest_complete = _validate_digest_coverage(
        _mapping(payload.get("digest_coverage")),
        missing=missing,
        rejected=rejected,
    )
    redaction_complete = _validate_redaction_secret_scan(
        _mapping(payload.get("redaction_secret_scan")),
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    _validate_nonclaiming_guardrails(
        _mapping(payload.get("nonclaiming_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    refs_complete = all(
        (
            strict_complete,
            manual_complete,
            smoke_complete,
            production_complete,
            reviewer_complete,
            aggregate_complete,
            pr_complete,
            retention_complete,
            blocker_complete,
            commands_complete,
            digest_complete,
            redaction_complete,
        )
    )
    packet_valid = refs_complete and not missing and not rejected
    return _result(
        template_shape_valid=False,
        packet_shape_valid=packet_valid,
        supplied_final_closure_refs_complete=refs_complete,
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing_blocker_ids=missing_blocker_ids,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope="phase30_final_claimability_current_head_closure_packet_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload or _is_blank(payload.get(field)):
            if field in {"remaining_blockers"} and payload.get(field) == []:
                missing.append(field)
            elif field not in {"remaining_blockers"}:
                missing.append(field)

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append("artifact_type must be the PHASE-30 final template type")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append("schema_version must be the PHASE-30 final template version")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for the template")
        if payload.get("evidence_status") != "template_non_evidence":
            rejected.append("evidence_status must be template_non_evidence")
    else:
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append("artifact_type must be the PHASE-30 final packet type")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append("schema_version must be the PHASE-30 final packet version")
        if payload.get("template_only") is not False:
            rejected.append("template_only must be false for evidence packets")
        if payload.get("evidence_status") != "local_shape_only_not_official":
            rejected.append("evidence_status must be local_shape_only_not_official")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-30")


def _validate_bhk(
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields("brutal_honesty_kit", section, REQUIRED_BHK_FIELDS, missing)
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match Brutal Honesty Kit")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must match the required version")


def _require_template_sections(payload: Mapping[str, Any], missing: list[str]) -> None:
    section_requirements = {
        "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
        "strict_claimable_bhs_run": REQUIRED_STRICT_CLAIMABLE_BHS_RUN_FIELDS,
        "manual_reviewed_score_artifact": REQUIRED_MANUAL_REVIEWED_SCORE_FIELDS,
        "product_live_smoke": REQUIRED_PRODUCT_LIVE_SMOKE_FIELDS,
        "production_live_artifacts": REQUIRED_PRODUCTION_LIVE_ARTIFACTS_FIELDS,
        "external_reviewer_authority_separation": REQUIRED_EXTERNAL_REVIEWER_FIELDS,
        "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
        "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
        "retention_source_tier_refs": REQUIRED_RETENTION_SOURCE_TIER_FIELDS,
        "blocker_closure_acceptance": REQUIRED_BLOCKER_CLOSURE_FIELDS,
        "command_transcripts": REQUIRED_COMMAND_TRANSCRIPT_FIELDS,
        "digest_coverage": REQUIRED_DIGEST_COVERAGE_FIELDS,
        "redaction_secret_scan": REQUIRED_REDACTION_SECRET_SCAN_FIELDS,
        "nonclaiming_guardrails": REQUIRED_NONCLAIMING_GUARDRAIL_FIELDS,
    }
    for section_name, fields in section_requirements.items():
        _require_fields(
            section_name,
            _mapping(payload.get(section_name)),
            fields,
            missing,
            allow_empty=(
                "accepted_blocker_ids",
                "artifact_refs",
                "blocker_ids",
                "closure_refs",
                "missing_digest_fields",
                "required_digest_fields",
                "unaccepted_blocker_ids",
                "unredacted_final_artifacts",
            ),
        )


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "review_subject"
    _require_fields(prefix, section, REQUIRED_REVIEW_SUBJECT_FIELDS, missing)
    _validate_status(prefix, section.get("binding_status"), rejected)
    _validate_commit_values(
        prefix,
        section.get("current_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "review_subject.generated_at",
        section.get("generated_at"),
        current_time=current_time,
        rejected=rejected,
    )


def _validate_strict_claimable_bhs_run(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_claimable_bhs_run"
    _require_fields(prefix, section, REQUIRED_STRICT_CLAIMABLE_BHS_RUN_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            "manifest_ref",
            "result_ref",
            "command_ref",
            "strict_gate_ref",
            "blockers_ref",
            "manifest_review_ref",
        ),
        rejected,
    )
    if section.get("runner") != "bhs-run":
        rejected.append("strict_claimable_bhs_run.runner must be bhs-run")
    if section.get("strict_mode") is not True:
        rejected.append("strict_claimable_bhs_run.strict_mode must be true")
    if section.get("claimability_gate") is not True:
        rejected.append("strict_claimable_bhs_run.claimability_gate must be true")
    if section.get("current") is not True:
        rejected.append("strict_claimable_bhs_run.current must be true")
    _validate_commit_values(
        prefix,
        section.get("current_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "strict_claimable_bhs_run.run_started_at",
        section.get("run_started_at"),
        current_time=current_time,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "strict_claimable_bhs_run.run_completed_at",
        section.get("run_completed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    _validate_score(prefix, "official_bhs_score", section, 0, rejected)
    _validate_score(
        prefix,
        "local_bhs_score",
        section,
        CURRENT_PHASE30_SCORE_CONTEXT,
        rejected,
    )
    _validate_score(
        prefix,
        "product_e2e_score",
        section,
        CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        rejected,
    )
    _validate_score(
        prefix,
        "production_live_score",
        section,
        CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
        rejected,
    )
    _validate_false(f"{prefix}.claimable_100", section.get("claimable_100"), rejected)
    _validate_false(
        f"{prefix}.claimable_bhs_100",
        section.get("claimable_bhs_100"),
        rejected,
    )
    blocker_ids = sorted(set(_string_list(section.get("blocker_ids"))))
    missing_ids = sorted(set(REQUIRED_BLOCKER_IDS) - set(blocker_ids))
    if missing_ids:
        missing.append(f"{prefix}.blocker_ids.{','.join(missing_ids)}")
    if _int_value(section.get("blocker_count")) != len(blocker_ids):
        rejected.append(
            "strict_claimable_bhs_run.blocker_count must match blocker_ids length"
        )
    return refs_complete


def _validate_manual_reviewed_score_artifact(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "manual_reviewed_score_artifact"
    _require_fields(prefix, section, REQUIRED_MANUAL_REVIEWED_SCORE_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            "score_artifact_ref",
            "reviewed_score_ref",
            "review_record_ref",
            "manual_review_transcript_ref",
            "reviewer_identity_ref",
            "reviewer_authority_ref",
            "reviewer_independence_ref",
            "reviewer_separation_ref",
        ),
        rejected,
    )
    _validate_reviewer_separation(
        section,
        prefix=prefix,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    _validate_commit_values(
        prefix,
        section.get("score_artifact_current_head_sha"),
        section.get("score_artifact_reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if section.get("independent_manual_reviewed") is not True:
        rejected.append(f"{prefix}.independent_manual_reviewed must be true")
    _validate_false(f"{prefix}.same_agent_review", section.get("same_agent_review"), rejected)
    _validate_score(prefix, "reviewed_official_bhs_score", section, 0, rejected)
    _validate_false(
        f"{prefix}.reviewed_claimable_100",
        section.get("reviewed_claimable_100"),
        rejected,
    )
    _validate_false(
        f"{prefix}.decision_claims_official_bhs",
        section.get("decision_claims_official_bhs"),
        rejected,
    )
    _validate_false(
        f"{prefix}.decision_claims_claimable_100",
        section.get("decision_claims_claimable_100"),
        rejected,
    )
    _validate_fresh_timestamp(
        f"{prefix}.reviewed_at",
        section.get("reviewed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return refs_complete


def _validate_product_live_smoke(
    section: Mapping[str, Any],
    *,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "product_live_smoke"
    _require_fields(prefix, section, REQUIRED_PRODUCT_LIVE_SMOKE_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            "smoke_artifact_ref",
            "command_transcript_ref",
            "request_response_transcript_ref",
            "environment_ref",
            "deployment_ref",
            "rollback_ref",
            "review_ref",
        ),
        rejected,
    )
    if section.get("approved_live_environment") is not True:
        rejected.append("product_live_smoke.approved_live_environment must be true")
    _validate_false("product_live_smoke.mock_provider", section.get("mock_provider"), rejected)
    if section.get("smoke_passed") is not True:
        rejected.append("product_live_smoke.smoke_passed must be true")
    _validate_fresh_timestamp(
        "product_live_smoke.reviewed_at",
        section.get("reviewed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return refs_complete


def _validate_production_live_artifacts(
    section: Mapping[str, Any],
    *,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> tuple[bool, list[str]]:
    prefix = "production_live_artifacts"
    _require_fields(
        prefix,
        section,
        REQUIRED_PRODUCTION_LIVE_ARTIFACTS_FIELDS,
        missing,
        allow_empty=("artifact_refs",),
    )
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        ("matrix_ref", "environment_ref"),
        rejected,
    )
    artifact_refs = section.get("artifact_refs")
    if not isinstance(artifact_refs, list) or not artifact_refs:
        missing.append("production_live_artifacts.artifact_refs")
        return False, []

    seen_classes: set[str] = set()
    for index, item in enumerate(artifact_refs):
        path = f"{prefix}.artifact_refs[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{path} must be a JSON object")
            refs_complete = False
            continue
        _require_fields(
            path,
            item,
            REQUIRED_PRODUCTION_LIVE_ARTIFACT_FIELDS,
            missing,
        )
        evidence_class = str(item.get("evidence_class", "")).strip()
        spec = PRODUCTION_EVIDENCE_REQUIREMENTS.get(evidence_class)
        if spec is None:
            rejected.append(f"{path}.evidence_class is not required by PHASE-30")
        else:
            seen_classes.add(evidence_class)
            if item.get("env_var") != spec["env"]:
                rejected.append(f"{path}.env_var must match {spec['env']}")
            if item.get("artifact_kind") != spec["kind"]:
                rejected.append(f"{path}.artifact_kind must match {spec['kind']}")
        for ref_field in ("artifact_ref", "review_ref"):
            if not _validate_ref(path, ref_field, item.get(ref_field), rejected):
                refs_complete = False
        for digest_field in ("artifact_sha256", "review_sha256"):
            if not _validate_digest(path, digest_field, item.get(digest_field), rejected):
                refs_complete = False
        if str(item.get("source_tier", "")).strip() not in ALLOWED_SOURCE_TIERS:
            rejected.append(f"{path}.source_tier must be production or approved live")
        _validate_fresh_timestamp(
            f"{path}.collected_at",
            item.get("collected_at"),
            current_time=current_time,
            rejected=rejected,
        )

    missing_classes = sorted(set(PRODUCTION_EVIDENCE_REQUIREMENTS) - seen_classes)
    for evidence_class in missing_classes:
        missing.append(f"production_live_artifacts.artifact_refs.{evidence_class}")
    return refs_complete and not missing_classes, sorted(seen_classes)


def _validate_external_reviewer_authority_separation(
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "external_reviewer_authority_separation"
    _require_fields(prefix, section, REQUIRED_EXTERNAL_REVIEWER_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            "identity_ref",
            "authority_ref",
            "authority_scope_ref",
            "independence_ref",
            "separation_ref",
            "acceptance_decision_ref",
        ),
        rejected,
    )
    _validate_reviewer_separation(
        section,
        prefix=prefix,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    separation_method = str(section.get("separation_method", "")).strip()
    if separation_method not in ALLOWED_REVIEWER_SEPARATION:
        rejected.append(
            f"{prefix}.separation_method must prove different model, platform, "
            "external reviewer, or independent organization"
        )
    _validate_false(
        f"{prefix}.decision_claims_official_bhs",
        section.get("decision_claims_official_bhs"),
        rejected,
    )
    _validate_false(
        f"{prefix}.decision_claims_claimable_100",
        section.get("decision_claims_claimable_100"),
        rejected,
    )
    _validate_fresh_timestamp(
        f"{prefix}.decision_timestamp",
        section.get("decision_timestamp"),
        current_time=current_time,
        rejected=rejected,
    )
    return refs_complete


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_refs"
    _require_fields(prefix, section, REQUIRED_AGGREGATE_LEDGER_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            "aggregate_breakdown_ref",
            "aggregate_recompute_ref",
            "aggregate_review_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "ledger_review_ref",
        ),
        rejected,
    )
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "aggregate_ledger_refs.generated_at",
        section.get("generated_at"),
        current_time=current_time,
        rejected=rejected,
    )
    _validate_score(prefix, "aggregate_official_bhs_score", section, 0, rejected)
    _validate_false(
        "aggregate_ledger_refs.aggregate_claimable_100",
        section.get("aggregate_claimable_100"),
        rejected,
    )
    return refs_complete


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "pr_check_refs"
    _require_fields(prefix, section, REQUIRED_PR_CHECK_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            "hosted_ci_check_ref",
            "check_suite_ref",
            "strict_bhk_gate_ref",
            "pr_body_ref",
            "review_ref",
        ),
        rejected,
    )
    if not _validate_special_ref(prefix, "pr_ref", section.get("pr_ref"), rejected):
        refs_complete = False
    branch = str(section.get("branch_ref", "")).strip()
    if not branch.startswith("refs/heads/") or _has_placeholder_or_local_ref(branch):
        rejected.append("pr_check_refs.branch_ref must be a current branch ref")
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "pr_check_refs.checked_at",
        section.get("checked_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return refs_complete


def _validate_retention_source_tier_refs(
    section: Mapping[str, Any],
    *,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "retention_source_tier_refs"
    _require_fields(prefix, section, REQUIRED_RETENTION_SOURCE_TIER_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            "retention_policy_ref",
            "source_tier_ref",
            "source_tier_backing_ref",
            "evidence_retention_manifest_ref",
            "research_source_ledger_ref",
            "review_ref",
        ),
        rejected,
    )
    _validate_fresh_timestamp(
        "retention_source_tier_refs.reviewed_at",
        section.get("reviewed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return refs_complete


def _validate_blocker_closure_acceptance(
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> tuple[bool, list[str]]:
    prefix = "blocker_closure_acceptance"
    _require_fields(
        prefix,
        section,
        REQUIRED_BLOCKER_CLOSURE_FIELDS,
        missing,
        allow_empty=("accepted_blocker_ids", "closure_refs", "unaccepted_blocker_ids"),
    )
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            "blocker_inventory_ref",
            "closure_acceptance_matrix_ref",
            "external_closure_review_ref",
            "still_open_blockers_ref",
        ),
        rejected,
    )

    accepted_ids = sorted(set(_string_list(section.get("accepted_blocker_ids"))))
    unaccepted_ids = sorted(set(_string_list(section.get("unaccepted_blocker_ids"))))
    missing_ids = sorted(set(REQUIRED_BLOCKER_IDS) - set(accepted_ids))
    unexpected_ids = sorted(set(accepted_ids) - set(REQUIRED_BLOCKER_IDS))
    if missing_ids:
        missing.append(f"blocker_closure_acceptance.accepted_blocker_ids.{','.join(missing_ids)}")
    if unexpected_ids:
        rejected.append(
            "blocker_closure_acceptance.accepted_blocker_ids contains unknown "
            f"blockers: {', '.join(unexpected_ids)}"
        )
    if unaccepted_ids:
        rejected.append("blocker_closure_acceptance.unaccepted_blocker_ids must be empty")

    closure_refs = section.get("closure_refs")
    if not isinstance(closure_refs, list) or not closure_refs:
        missing.append("blocker_closure_acceptance.closure_refs")
        return False, missing_ids

    closure_ids: set[str] = set()
    for index, item in enumerate(closure_refs):
        path = f"{prefix}.closure_refs[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{path} must be a JSON object")
            refs_complete = False
            continue
        _require_fields(path, item, REQUIRED_CLOSURE_REF_FIELDS, missing)
        blocker_id = str(item.get("blocker_id", "")).strip()
        closure_ids.add(blocker_id)
        if blocker_id not in REQUIRED_BLOCKER_IDS:
            rejected.append(f"{path}.blocker_id is not a PHASE-30 required blocker")
        for ref_field in (
            "blocker_ref",
            "closure_evidence_ref",
            "external_acceptance_ref",
            "external_review_ref",
        ):
            if not _validate_ref(path, ref_field, item.get(ref_field), rejected):
                refs_complete = False
        for digest_field in (
            "blocker_sha256",
            "closure_evidence_sha256",
            "external_acceptance_sha256",
            "external_review_sha256",
        ):
            if not _validate_digest(path, digest_field, item.get(digest_field), rejected):
                refs_complete = False
        accepted_by = str(item.get("accepted_by_reviewer_id", "")).strip()
        if accepted_by.casefold() == implementer_id.casefold():
            rejected.append(f"{path}.accepted_by_reviewer_id must not match implementer_id")
        _validate_false(
            f"{path}.decision_claims_official_bhs",
            item.get("decision_claims_official_bhs"),
            rejected,
        )
        _validate_false(
            f"{path}.decision_claims_claimable_100",
            item.get("decision_claims_claimable_100"),
            rejected,
        )
        _validate_fresh_timestamp(
            f"{path}.accepted_at",
            item.get("accepted_at"),
            current_time=current_time,
            rejected=rejected,
        )

    missing_closure_ids = sorted(set(REQUIRED_BLOCKER_IDS) - closure_ids)
    if missing_closure_ids:
        missing.append(f"blocker_closure_acceptance.closure_refs.{','.join(missing_closure_ids)}")
    missing_ids = sorted(set(missing_ids) | set(missing_closure_ids))
    return refs_complete and not missing_ids and not unaccepted_ids, missing_ids


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "command_transcripts"
    _require_fields(prefix, section, REQUIRED_COMMAND_TRANSCRIPT_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    ref_fields = tuple(
        field for field in REQUIRED_COMMAND_TRANSCRIPT_FIELDS if field.endswith("_ref")
    )
    return _validate_ref_digest_pairs(prefix, section, ref_fields, rejected)


def _validate_digest_coverage(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "digest_coverage"
    _require_fields(
        prefix,
        section,
        REQUIRED_DIGEST_COVERAGE_FIELDS,
        missing,
        allow_empty=("missing_digest_fields",),
    )
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        ("digest_manifest_ref",),
        rejected,
    )
    if str(section.get("algorithm", "")).strip().lower() != "sha256":
        rejected.append("digest_coverage.algorithm must be sha256")
    covered_count = _int_value(section.get("covered_ref_count"))
    if covered_count is None or covered_count <= 0:
        rejected.append("digest_coverage.covered_ref_count must be a positive integer")
    if not _string_list(section.get("required_digest_fields")):
        rejected.append("digest_coverage.required_digest_fields must be non-empty")
    if _string_list(section.get("missing_digest_fields")):
        rejected.append("digest_coverage.missing_digest_fields must be empty")
    if section.get("all_required_refs_covered") is not True:
        rejected.append("digest_coverage.all_required_refs_covered must be true")
    return refs_complete


def _validate_redaction_secret_scan(
    section: Mapping[str, Any],
    *,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "redaction_secret_scan"
    _require_fields(
        prefix,
        section,
        REQUIRED_REDACTION_SECRET_SCAN_FIELDS,
        missing,
        allow_empty=("unredacted_final_artifacts",),
    )
    _validate_status(prefix, section.get("status"), rejected)
    refs_complete = _validate_ref_digest_pairs(
        prefix,
        section,
        ("scan_ref", "scan_scope_ref", "finding_summary_ref", "review_ref"),
        rejected,
    )
    for field in ("high_findings", "restricted_pattern_findings", "secret_like_findings"):
        if _int_value(section.get(field)) != 0:
            rejected.append(f"{prefix}.{field} must be 0")
    if _string_list(section.get("unredacted_final_artifacts")):
        rejected.append(f"{prefix}.unredacted_final_artifacts must be empty")
    _validate_fresh_timestamp(
        "redaction_secret_scan.scan_completed_at",
        section.get("scan_completed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return refs_complete


def _validate_nonclaiming_guardrails(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "nonclaiming_guardrails"
    _require_fields(prefix, section, REQUIRED_NONCLAIMING_GUARDRAIL_FIELDS, missing)
    _validate_score(prefix, "official_bhs_score", section, 0, rejected)
    _validate_score(prefix, "production_live_score", section, 0, rejected)
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "production_complete",
        "helper_claims_strict_claimable_bhs_run",
        "helper_claims_manual_reviewed_score",
        "helper_claims_product_live_smoke",
        "helper_claims_production_live_artifacts",
        "helper_claims_external_reviewer_acceptance",
        "helper_claims_aggregate_ledger",
        "helper_claims_pr_checks",
        "helper_claims_retention_source_tier",
        "helper_claims_blocker_closure",
        "local_shape_validation_can_raise_official_bhs",
    )
    for field in false_fields:
        _validate_false(f"{prefix}.{field}", section.get(field), rejected)
    true_fields = (
        "local_shape_validation_only",
        "no_scorecard_update",
        "no_aggregate_update",
        "no_ledger_update",
        "no_pr_body_update",
        "template_is_not_evidence",
        "synthetic_packet_only",
    )
    for field in true_fields:
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    blockers = _string_list(value)
    if not blockers:
        rejected.append("remaining_blockers must document external authentication limits")
        return
    if not any("external" in blocker.lower() for blocker in blockers):
        rejected.append("remaining_blockers must include external authentication limits")


def _require_fields(
    prefix: str,
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    missing: list[str],
    *,
    allow_empty: tuple[str, ...] = (),
) -> None:
    for field in fields:
        if field not in section:
            missing.append(f"{prefix}.{field}")
            continue
        if field in allow_empty:
            continue
        value = section.get(field)
        if _is_blank(value):
            if field in {
                "aggregate_official_bhs_score",
                "blocker_count",
                "covered_ref_count",
                "high_findings",
                "official_bhs_score",
                "production_live_score",
                "restricted_pattern_findings",
                "secret_like_findings",
            } and value in {0, False}:
                continue
            missing.append(f"{prefix}.{field}")


def _validate_status(prefix: str, status: Any, rejected: list[str]) -> None:
    status_value = str(status).strip()
    if status_value in CLAIMING_STATUSES:
        rejected.append(f"{prefix}.status must not claim approval or completion")
    if status_value and status_value not in PACKET_STATUSES:
        rejected.append(f"{prefix}.status is not an accepted fail-closed status")


def _validate_ref_digest_pairs(
    prefix: str,
    section: Mapping[str, Any],
    ref_fields: tuple[str, ...],
    rejected: list[str],
) -> bool:
    refs_complete = True
    for ref_field in ref_fields:
        digest_field = f"{ref_field.removesuffix('_ref')}_sha256"
        if not _validate_ref(prefix, ref_field, section.get(ref_field), rejected):
            refs_complete = False
        if not _validate_digest(
            prefix,
            digest_field,
            section.get(digest_field),
            rejected,
        ):
            refs_complete = False
    return refs_complete


def _validate_ref(
    prefix: str,
    field: str,
    value: Any,
    rejected: list[str],
) -> bool:
    path = f"{prefix}.{field}"
    ref = str(value or "").strip()
    if not ref:
        return False
    if _has_placeholder_or_local_ref(ref) or not VALID_REF_PATTERN.fullmatch(ref):
        rejected.append(f"{path} must reference a real current artifact")
        return False
    return True


def _validate_special_ref(
    prefix: str,
    field: str,
    value: Any,
    rejected: list[str],
) -> bool:
    path = f"{prefix}.{field}"
    ref = str(value or "").strip()
    if not ref:
        return False
    if _has_placeholder_or_local_ref(ref):
        rejected.append(f"{path} must reference a real current artifact")
        return False
    if not ref.startswith("https://") and not VALID_REF_PATTERN.fullmatch(ref):
        rejected.append(f"{path} must reference a hosted current artifact")
        return False
    return True


def _validate_digest(
    prefix: str,
    field: str,
    value: Any,
    rejected: list[str],
) -> bool:
    digest = str(value or "").strip()
    if not SHA256_PATTERN.fullmatch(digest):
        rejected.append(f"{prefix}.{field} must be a 64-character hex SHA-256")
        return False
    return True


def _validate_commit_values(
    prefix: str,
    head_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head = str(head_sha).strip()
    reviewed_range = str(commit_range).strip()
    if not SHA40_PATTERN.fullmatch(head):
        rejected.append(f"{prefix}.current_head_sha must be a 40-character hex SHA")
    if current_commit_sha and head != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if ".." not in reviewed_range:
        rejected.append(f"{prefix}.reviewed_commit_range must contain '..'")
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append(
            f"{prefix}.reviewed_commit_range does not match reviewed range"
        )


def _validate_fresh_timestamp(
    path: str,
    value: Any,
    *,
    current_time: datetime,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if parsed > current_time + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
        return
    if current_time - parsed > timedelta(days=MAX_EVIDENCE_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-30 final closure acceptance")


def _validate_reviewer_separation(
    section: Mapping[str, Any],
    *,
    prefix: str,
    implementer_id: str,
    rejected: list[str],
) -> None:
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if reviewer_id and candidate_id and reviewer_id.casefold() == candidate_id.casefold():
        rejected.append(f"{prefix}.reviewer_id must not match candidate_implementer_id")
    if reviewer_id and implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append(f"{prefix}.reviewer_id must not match implementer_id")
    if reviewer_id.casefold() in BLOCKED_REVIEWER_IDENTITIES:
        rejected.append(f"{prefix}.reviewer_id must not be a self-review sentinel")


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


def _validate_false(path: str, value: Any, rejected: list[str]) -> None:
    if value is not False:
        rejected.append(f"{path} must be false")


def _has_placeholder_or_local_ref(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    text = value.strip()
    return (
        not text
        or PLACEHOLDER_PATTERN.search(text) is not None
        or LOCAL_DEV_REF_PATTERN.search(text) is not None
    )


def _reject_recursive_secret_like_data(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.lower()
            if (
                lowered not in ALLOWED_SECRET_AUDIT_KEYS
                and any(secret_key in lowered for secret_key in FORBIDDEN_SECRET_KEYS)
            ):
                rejected.append(f"{child_path} must not appear in final closure packet")
            _reject_recursive_secret_like_data(
                nested,
                rejected=rejected,
                path=child_path,
            )
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_secret_like_data(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            if pattern.search(value):
                rejected.append(f"{path} must not contain secret-like values")
                return


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in _boolean_claim_keys() and nested is True:
                rejected.append(f"{child_path} must not overclaim BHS 100")
            if lowered in _score_claim_keys() and nested == FULL_SCORE:
                rejected.append(f"{child_path} must not overclaim current repo BHS 100")
            if lowered == "production_complete" and nested is True:
                rejected.append(f"{child_path} must not claim production completion")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(
                    f"{child_path} must not claim approval, completion, or BHS 100"
                )
            _reject_recursive_overclaims(nested, rejected=rejected, path=child_path)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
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
            child_path = f"{path}.{key_text}" if path else key_text
            if _should_scan_fake_claim_language(key_text) and isinstance(nested, str):
                if FAKE_CLAIM_LANGUAGE_PATTERN.search(nested):
                    rejected.append(
                        f"{child_path} must not contain fake accepted, approved, "
                        "score100, BHS 100, production complete, or claimable language"
                    )
            _reject_fake_claim_language(nested, rejected=rejected, path=child_path)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_fake_claim_language(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _coerce_current_time(value: datetime | str | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    parsed = _parse_timestamp(value)
    if parsed is None:
        return datetime.now(UTC)
    return parsed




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
        "helper_claims_aggregate_ledger",
        "helper_claims_blocker_closure",
        "helper_claims_external_reviewer_acceptance",
        "helper_claims_manual_reviewed_score",
        "helper_claims_pr_checks",
        "helper_claims_product_live_smoke",
        "helper_claims_production_live_artifacts",
        "helper_claims_retention_source_tier",
        "helper_claims_strict_claimable_bhs_run",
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
        "closure_status",
        "evidence_status",
        "review_status",
        "status",
    }


def _should_scan_fake_claim_language(key: str) -> bool:
    return key.casefold() in {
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


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_final_closure_refs_complete: bool,
    current_head_sha: str,
    reviewed_commit_range: str,
    validated_production_live_classes: list[str],
    missing_blocker_ids: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_claimable_bhs_run"))
    manual = _mapping(packet.get("manual_reviewed_score_artifact"))
    smoke = _mapping(packet.get("product_live_smoke"))
    production = _mapping(packet.get("production_live_artifacts"))
    reviewer = _mapping(packet.get("external_reviewer_authority_separation"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    retention = _mapping(packet.get("retention_source_tier_refs"))
    closure = _mapping(packet.get("blocker_closure_acceptance"))
    redaction = _mapping(packet.get("redaction_secret_scan"))
    blockers = [*missing, *rejected, *missing_blocker_ids]
    return Phase30FinalClaimabilityCurrentHeadClosureAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_final_closure_refs_complete=supplied_final_closure_refs_complete,
        current_head_sha=current_head_sha,
        reviewed_commit_range=reviewed_commit_range,
        strict_bhs_run_result_ref=str(strict.get("result_ref", "")),
        manual_reviewed_score_artifact_ref=str(
            manual.get("score_artifact_ref", "")
        ),
        product_live_smoke_ref=str(smoke.get("smoke_artifact_ref", "")),
        production_live_artifact_refs=_production_artifact_refs(
            production.get("artifact_refs")
        ),
        external_reviewer_acceptance_ref=str(
            reviewer.get("acceptance_decision_ref", "")
        ),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        retention_policy_ref=str(retention.get("retention_policy_ref", "")),
        accepted_blocker_ids=sorted(
            set(_string_list(closure.get("accepted_blocker_ids")))
        ),
        missing_blocker_ids=sorted(set(missing_blocker_ids)),
        validated_production_live_classes=validated_production_live_classes,
        redaction_scan_ref=str(redaction.get("scan_ref", "")),
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        blockers=sorted(set(blockers)),
        official_bhs_score=0,
        production_live_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()
