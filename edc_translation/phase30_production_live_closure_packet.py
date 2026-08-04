"""PHASE-30 production/live closure packet validators.

This module validates a local, typed closure packet for PHASE-30 production/live
BHS closure. It is fail-closed and shape-only: it requires current strict
``bhs-run`` refs, product/live smoke refs, production/live requirement refs,
independent manual review refs, external reviewer acceptance refs, aggregate and
ledger refs, PR/check refs, retention/source-tier refs, blocker closure refs,
command transcripts, and digest coverage. It does not authenticate artifacts,
perform manual review, run production smoke, or raise official BHS.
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
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 57
TEMPLATE_ARTIFACT_TYPE = "phase30_production_live_closure_packet_template"
PACKET_ARTIFACT_TYPE = "phase30_production_live_closure_packet"
TEMPLATE_SCHEMA_VERSION = "phase30.production_live_closure_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase30.production_live_closure_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "shape_only_not_official"
SHA1_LENGTH = 40
SHA256_LENGTH = 64

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "strict_current_bhs_run_evidence",
    "product_live_smoke_evidence",
    "production_live_requirement_refs",
    "independent_manual_review",
    "external_reviewer_acceptance",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "retention_source_tier_refs",
    "blocker_closure_refs",
    "command_transcripts",
    "digest_coverage",
    "nonclaimable_summary",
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

REQUIRED_STRICT_BHS_RUN_FIELDS = (
    "status",
    "bhs_run_manifest_ref",
    "bhs_run_manifest_sha256",
    "bhs_run_transcript_ref",
    "bhs_run_transcript_sha256",
    "bhs_run_review_ref",
    "bhs_run_review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "strict_mode",
    "local_bhs_score",
    "official_bhs_score_claimed",
    "claimable_100_claimed",
    "evidence_refs",
)

REQUIRED_STRICT_BHS_EVIDENCE_REFS = (
    "current_evidence_ref",
    "product_live_smoke_ref",
    "production_live_bundle_ref",
    "manual_review_ref",
    "aggregate_breakdown_ref",
    "bhs_ledger_ref",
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
    "deployment_ref",
    "rollback_ref",
    "reviewer_ref",
)

REQUIRED_PRODUCTION_LIVE_REQUIREMENT_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "status",
    "artifact_ref",
    "artifact_sha256",
    "review_ref",
    "review_sha256",
    "validation_ref",
    "validation_sha256",
    "requirement_ref",
)

REQUIRED_INDEPENDENT_MANUAL_REVIEW_FIELDS = (
    "status",
    "artifact_ref",
    "artifact_sha256",
    "review_record_ref",
    "review_record_sha256",
    "reviewer_independence_ref",
    "reviewer_separation_ref",
    "disproof_attempt_ref",
    "manual_review_transcript_ref",
    "manual_review_transcript_sha256",
    "reviewer_id",
    "candidate_implementer_id",
)

REQUIRED_EXTERNAL_REVIEWER_ACCEPTANCE_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_organization",
    "authority_ref",
    "authority_sha256",
    "identity_verification_ref",
    "independence_ref",
    "separation_ref",
    "acceptance_decision_ref",
    "acceptance_decision_sha256",
    "acceptance_scope_ref",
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
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_integrity_ref",
    "ledger_review_ref",
    "score_movement_ref",
    "aggregate_claims_official_bhs",
    "aggregate_claims_claimable_100",
)

REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "pr_body_validation_ref",
    "strict_bhk_gate_check_ref",
    "branch_policy_ref",
    "review_ref",
)

REQUIRED_RETENTION_SOURCE_TIER_FIELDS = (
    "status",
    "retention_policy_ref",
    "retention_mapping_ref",
    "source_tier_ref",
    "source_tier_backing_ref",
    "research_source_ledger_ref",
    "evidence_retention_manifest_ref",
    "review_ref",
)

REQUIRED_BLOCKER_CLOSURE_FIELDS = (
    "status",
    "blocker_inventory_ref",
    "blocker_inventory_sha256",
    "blocker_closure_ref",
    "blocker_closure_sha256",
    "closure_review_ref",
    "final_review_package_ref",
    "unresolved_blockers_ref",
    "closure_validation_ref",
    "closure_validation_sha256",
    "closure_statement",
    "open_blockers",
)

REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "status",
    "strict_bhs_run_transcript_ref",
    "strict_bhs_run_transcript_sha256",
    "product_live_smoke_transcript_ref",
    "product_live_smoke_transcript_sha256",
    "production_live_validation_bundle_ref",
    "production_live_validation_bundle_sha256",
    "manual_review_validation_transcript_ref",
    "manual_review_validation_transcript_sha256",
    "aggregate_recompute_transcript_ref",
    "aggregate_recompute_transcript_sha256",
    "pr_check_transcript_ref",
    "pr_check_transcript_sha256",
    "blocker_closure_validation_transcript_ref",
    "blocker_closure_validation_transcript_sha256",
)

REQUIRED_DIGEST_COVERAGE_FIELDS = (
    "status",
    "algorithm",
    "coverage_manifest_ref",
    "coverage_manifest_sha256",
    "covered_sections",
    "missing_digest_refs",
    "all_required_refs_have_sha256",
)

REQUIRED_DIGEST_COVERAGE_SECTIONS = frozenset(
    {
        "strict_current_bhs_run_evidence",
        "product_live_smoke_evidence",
        "production_live_requirement_refs",
        "independent_manual_review",
        "external_reviewer_acceptance",
        "aggregate_ledger_refs",
        "pr_check_refs",
        "blocker_closure_refs",
        "command_transcripts",
    }
)

REQUIRED_NONCLAIMABLE_SUMMARY_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "helper_claims_strict_bhs_run",
    "helper_claims_production_or_live_evidence",
    "helper_claims_manual_review",
    "helper_claims_external_reviewer_acceptance",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "no_official_bhs_movement",
    "no_production_evidence_created",
    "no_manual_review_created",
    "no_external_review_created",
    "template_is_not_evidence",
    "synthetic_packet_only",
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {
        "acceptance_refs_supplied",
        "closure_refs_supplied",
        "digest_coverage_supplied",
        "external_review_pending",
        "real_ref_supplied",
        "shape_ready_for_external_review",
        "transcript_digest_refs_supplied",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "claimable",
        "claimable_100",
        "complete",
        "current",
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
        "api_key",
        "authorization",
        "bearer",
        "credential",
        "credentials",
        "password",
        "secret",
        "token",
    }
)

LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|local|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)
FAKE_CLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(accepted|approved|claimable|score[-_ ]?100|bhs[-_ ]?100)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "Local PHASE-30 production/live closure packet validation is shape-only "
    "and cannot raise official BHS.",
    "A real strict bhs-run manifest generated from the exact current HEAD must "
    "be externally authenticated.",
    "Product/live smoke evidence must come from a reviewed production or "
    "approved live environment, not localhost, mock, fixture, or dev proof.",
    "Every production/live requirement class must have reviewed current refs "
    "and valid SHA-256 digests where required.",
    "Independent manual review must be performed by a reviewer separated from "
    "the implementer and externally authenticated.",
    "External reviewer acceptance refs must be attached without local official "
    "BHS or claimable-100 assertions.",
    "Aggregate breakdown, BHS ledger, PR/check, retention/source-tier, command "
    "transcript, digest coverage, and blocker closure refs must be reviewed.",
    "Open blocker closure must be externally accepted before PHASE-30 can close.",
)


@dataclass(frozen=True)
class Phase30ProductionLiveClosurePacketResult:
    """Structured result for PHASE-30 production/live closure validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    strict_bhs_run_manifest_ref: str
    strict_bhs_run_local_bhs_score: int | None
    product_live_smoke_artifact_ref: str
    production_live_requirement_refs: list[str]
    independent_manual_review_ref: str
    external_reviewer_acceptance_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_check_refs: dict[str, str]
    retention_source_tier_refs: dict[str, str]
    blocker_closure_refs: dict[str, str]
    command_transcript_refs: dict[str, str]
    digest_coverage_ref: str
    validated_production_live_classes: list[str]
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    helper_claims_strict_bhs_run: bool
    helper_claims_production_or_live_evidence: bool
    helper_claims_manual_review: bool
    helper_claims_external_reviewer_acceptance: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_production_live_closure_packet_contract() -> dict[str, Any]:
    """Return the PHASE-30 production/live closure packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "scope": "strict_production_live_closure_packet",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "requires_current_head_binding": True,
        "requires_current_range_binding": True,
        "requires_strict_current_bhs_run_evidence": True,
        "requires_product_live_smoke_evidence": True,
        "requires_production_live_requirement_refs": True,
        "requires_independent_manual_review": True,
        "requires_external_reviewer_acceptance": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_retention_source_tier_refs": True,
        "requires_blocker_closure_refs": True,
        "requires_command_transcripts": True,
        "requires_digest_coverage": True,
        "template_must_be_non_evidence": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_as_evidence": True,
        "rejects_stale_commit_or_range": True,
        "rejects_fake_approved_score100_claimable_language": True,
        "rejects_local_mock_dev_localhost_refs": True,
        "rejects_missing_production_classes": True,
        "rejects_invalid_digests": True,
        "rejects_secret_like_keys": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_bhs_without_external_evidence_authentication": 0,
        "claimable_100_without_external_evidence_authentication": False,
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "packet_shape_statuses": sorted(PACKET_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase30_production_live_closure_packet_blockers()
        ),
    }


def load_phase30_production_live_closure_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-30 closure packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase30_production_live_closure_packet_template(payload)


def validate_phase30_production_live_closure_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in PHASE-30 closure template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase30_production_live_closure_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 production/live closure packet.

    A valid packet means required current refs and digests are present for
    external review. This helper still returns ``official_bhs_score=0`` and
    ``claimable_100=false``.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase30_production_live_closure_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-30 closure packet."""

    result = validate_phase30_production_live_closure_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": "shape_ready_for_external_review"
        if result["packet_shape_valid"]
        else "blocked",
        "supplied_closure_refs_complete": result["supplied_closure_refs_complete"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_strict_bhs_run": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_manual_review": False,
        "helper_claims_external_reviewer_acceptance": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "closure_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase30_production_live_closure_packet_blockers()
        ),
    }


def phase30_production_live_closure_packet_blockers() -> list[str]:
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

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_closure_refs_complete=False,
            current_head_sha="",
            reviewed_commit_range="",
            validated_production_live_classes=[],
            missing=[],
            rejected=["PHASE-30 production/live closure packet must be a JSON object"],
            packet={},
            scope=f"phase30_production_live_closure_packet_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing=missing, rejected=rejected)
    review_subject = _mapping(payload.get("review_subject"))
    _validate_review_subject(
        review_subject,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    strict_complete = _validate_strict_current_bhs_run_evidence(
        _mapping(payload.get("strict_current_bhs_run_evidence")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    smoke_complete = _validate_product_live_smoke_evidence(
        _mapping(payload.get("product_live_smoke_evidence")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    production_complete = _validate_production_live_requirement_refs(
        payload.get("production_live_requirement_refs"),
        mode=mode,
        missing=missing,
        rejected=rejected,
        validated_production_live_classes=validated_production_live_classes,
    )
    manual_complete = _validate_independent_manual_review(
        _mapping(payload.get("independent_manual_review")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    acceptance_complete = _validate_external_reviewer_acceptance(
        _mapping(payload.get("external_reviewer_acceptance")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    retention_complete = _validate_retention_source_tier_refs(
        _mapping(payload.get("retention_source_tier_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    blocker_complete = _validate_blocker_closure_refs(
        _mapping(payload.get("blocker_closure_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    command_complete = _validate_command_transcripts(
        _mapping(payload.get("command_transcripts")),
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
    _validate_nonclaimable_summary(
        _mapping(payload.get("nonclaimable_summary")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    suffix = (
        "in a PHASE-30 production/live closure packet template"
        if mode == "template"
        else "in a PHASE-30 production/live closure packet"
    )
    _reject_recursive_overclaims(payload, rejected=rejected, message_suffix=suffix)
    _reject_fake_claim_language(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_closure_refs_complete = (
        mode == "packet"
        and valid
        and strict_complete
        and smoke_complete
        and production_complete
        and manual_complete
        and acceptance_complete
        and aggregate_complete
        and pr_complete
        and retention_complete
        and blocker_complete
        and command_complete
        and digest_complete
    )
    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_closure_refs_complete=supplied_closure_refs_complete,
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=f"phase30_production_live_closure_packet_{mode}_validation",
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
    expected_status = (
        TEMPLATE_EVIDENCE_STATUS if mode == "template" else PACKET_EVIDENCE_STATUS
    )

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == TEMPLATE_EVIDENCE_STATUS
    ):
        rejected.append(
            "production/live closure packet template must not be used as evidence"
        )
    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        rejected.append(f"template_only must be {str(expected_template_only).lower()}")
    if payload.get("evidence_status") != expected_status:
        rejected.append(f"evidence_status must be {expected_status}")


def _validate_bhk(
    kit: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("name", "version"):
        if _is_blank(kit.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    review_subject: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(review_subject.get(field)):
            missing.append(f"review_subject.{field}")

    expected_binding = (
        "template_placeholder" if mode == "template" else "current_head_range_bound"
    )
    if str(review_subject.get("binding_status", "")).strip() != expected_binding:
        rejected.append(f"review_subject.binding_status must be {expected_binding}")

    if mode == "template":
        for field in (
            "branch",
            "current_head_sha",
            "reviewed_commit_range",
            "generated_at",
        ):
            value = str(review_subject.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(
                    f"template review_subject.{field} must remain a placeholder"
                )
        return

    head_sha = str(review_subject.get("current_head_sha", "")).strip()
    commit_range = str(review_subject.get("reviewed_commit_range", "")).strip()
    if head_sha and not _is_full_sha(head_sha):
        rejected.append("review_subject.current_head_sha must be a 40-character hex SHA")
    if head_sha and head_sha != current_commit_sha:
        rejected.append("review_subject.current_head_sha does not match current HEAD")
    if commit_range and commit_range != current_commit_range:
        rejected.append("review_subject.reviewed_commit_range does not match reviewed range")
    if commit_range and ".." not in commit_range:
        rejected.append("review_subject.reviewed_commit_range must contain '..'")
    if commit_range and head_sha and _range_head(commit_range) != head_sha:
        rejected.append("review_subject.reviewed_commit_range must end at current_head_sha")
    generated_at = str(review_subject.get("generated_at", "")).strip()
    if generated_at and not _parse_timestamp(generated_at):
        rejected.append("review_subject.generated_at must be an ISO-8601 timestamp")


def _validate_strict_current_bhs_run_evidence(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_current_bhs_run_evidence"
    for field in REQUIRED_STRICT_BHS_RUN_FIELDS:
        if field in {
            "strict_mode",
            "local_bhs_score",
            "official_bhs_score_claimed",
            "claimable_100_claimed",
        }:
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("bhs_run_manifest_ref", "bhs_run_transcript_ref", "bhs_run_review_ref"):
        if not _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False
    for field in (
        "bhs_run_manifest_sha256",
        "bhs_run_transcript_sha256",
        "bhs_run_review_sha256",
    ):
        if not _validate_digest(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False

    evidence_refs = _mapping(section.get("evidence_refs"))
    for field in REQUIRED_STRICT_BHS_EVIDENCE_REFS:
        if _is_blank(evidence_refs.get(field)):
            missing.append(f"{prefix}.evidence_refs.{field}")
        if not _validate_ref(
            f"{prefix}.evidence_refs",
            field,
            evidence_refs.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False

    if mode == "template":
        for field in ("current_head_sha", "reviewed_commit_range"):
            value = str(section.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"template {prefix}.{field} must remain a placeholder")
        if section.get("strict_mode") is not False:
            rejected.append(f"{prefix}.strict_mode must be false in the template")
        if section.get("local_bhs_score") not in (None, 0):
            rejected.append(f"{prefix}.local_bhs_score must be null or 0 in the template")
        return refs_complete

    head_sha = str(section.get("current_head_sha", "")).strip()
    commit_range = str(section.get("reviewed_commit_range", "")).strip()
    if head_sha and not _is_full_sha(head_sha):
        rejected.append(f"{prefix}.current_head_sha must be a 40-character hex SHA")
    if head_sha and head_sha != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match reviewed range")
    if commit_range and head_sha and _range_head(commit_range) != head_sha:
        rejected.append(f"{prefix}.reviewed_commit_range must end at current_head_sha")
    if section.get("strict_mode") is not True:
        rejected.append(f"{prefix}.strict_mode must be true")
    local_score = section.get("local_bhs_score")
    if not isinstance(local_score, int) or isinstance(local_score, bool):
        rejected.append(f"{prefix}.local_bhs_score must be an integer")
    elif not 0 <= local_score < 100:
        rejected.append(f"{prefix}.local_bhs_score must be below 100 for local closure")
    if section.get("official_bhs_score_claimed") is not False:
        rejected.append(f"{prefix}.official_bhs_score_claimed must be false")
    if section.get("claimable_100_claimed") is not False:
        rejected.append(f"{prefix}.claimable_100_claimed must be false")
    return refs_complete


def _validate_product_live_smoke_evidence(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "product_live_smoke_evidence",
        section,
        REQUIRED_PRODUCT_LIVE_SMOKE_FIELDS,
        (
            "smoke_artifact_ref",
            "command_transcript_ref",
            "request_response_transcript_ref",
            "environment_ref",
            "deployment_ref",
            "rollback_ref",
            "reviewer_ref",
        ),
        (
            "smoke_artifact_sha256",
            "command_transcript_sha256",
            "request_response_transcript_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_production_live_requirement_refs(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_production_live_classes: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("production_live_requirement_refs must be a list")
        return False

    by_class: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"production_live_requirement_refs[{index}] must be a JSON object")
            continue
        evidence_class = str(item.get("evidence_class", "")).strip()
        if not evidence_class:
            missing.append(f"production_live_requirement_refs[{index}].evidence_class")
            continue
        if evidence_class in by_class:
            rejected.append(f"duplicate production/live requirement ref: {evidence_class}")
        by_class[evidence_class] = item

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = set(by_class)
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_live_requirement_refs.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production/live requirement ref: {evidence_class}")

    refs_complete = len(expected) == len(observed & expected)
    for evidence_class in sorted(expected & observed):
        item = by_class[evidence_class]
        validated_production_live_classes.append(evidence_class)
        if not _validate_production_live_requirement_ref(
            evidence_class,
            item,
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    return refs_complete


def _validate_production_live_requirement_ref(
    evidence_class: str,
    item: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = f"production_live_requirement_refs.{evidence_class}"
    for field in REQUIRED_PRODUCTION_LIVE_REQUIREMENT_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")

    spec = PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class]
    if item.get("env_var") != spec["env"]:
        rejected.append(f"{prefix}.env_var must be {spec['env']}")
    if item.get("artifact_kind") != spec["kind"]:
        rejected.append(f"{prefix}.artifact_kind must be {spec['kind']}")

    _validate_status(prefix, item.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("artifact_ref", "review_ref", "validation_ref", "requirement_ref"):
        if not _validate_ref(prefix, field, item.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False
    for field in ("artifact_sha256", "review_sha256", "validation_sha256"):
        if not _validate_digest(prefix, field, item.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False
    return refs_complete


def _validate_independent_manual_review(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "independent_manual_review"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_INDEPENDENT_MANUAL_REVIEW_FIELDS,
        (
            "artifact_ref",
            "review_record_ref",
            "reviewer_independence_ref",
            "reviewer_separation_ref",
            "disproof_attempt_ref",
            "manual_review_transcript_ref",
        ),
        (
            "artifact_sha256",
            "review_record_sha256",
            "manual_review_transcript_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer_separation(section, prefix=prefix, mode=mode, implementer_id=implementer_id, rejected=rejected)
    return refs_complete


def _validate_external_reviewer_acceptance(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "external_reviewer_acceptance"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_EXTERNAL_REVIEWER_ACCEPTANCE_FIELDS,
        (
            "authority_ref",
            "identity_verification_ref",
            "independence_ref",
            "separation_ref",
            "acceptance_decision_ref",
            "acceptance_scope_ref",
        ),
        ("authority_sha256", "acceptance_decision_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer_separation(section, prefix=prefix, mode=mode, implementer_id=implementer_id, rejected=rejected)
    timestamp = str(section.get("decision_timestamp", "")).strip()
    if mode == "template":
        if timestamp and not _is_placeholder(timestamp):
            rejected.append(f"template {prefix}.decision_timestamp must remain a placeholder")
    elif timestamp and not _parse_timestamp(timestamp):
        rejected.append(f"{prefix}.decision_timestamp must be an ISO-8601 timestamp")
    if section.get("decision_claims_official_bhs") is not False:
        rejected.append(f"{prefix}.decision_claims_official_bhs must be false")
    if section.get("decision_claims_claimable_100") is not False:
        rejected.append(f"{prefix}.decision_claims_claimable_100 must be false")
    return refs_complete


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
            "score_movement_ref",
        ),
        (
            "aggregate_breakdown_sha256",
            "aggregate_recompute_sha256",
            "bhs_ledger_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if section.get("aggregate_claims_official_bhs") is not False:
        rejected.append(f"{prefix}.aggregate_claims_official_bhs must be false")
    if section.get("aggregate_claims_claimable_100") is not False:
        rejected.append(f"{prefix}.aggregate_claims_claimable_100 must be false")
    return refs_complete


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "pr_check_refs",
        section,
        REQUIRED_PR_CHECK_FIELDS,
        (
            "pr_ref",
            "hosted_ci_check_ref",
            "pr_body_validation_ref",
            "strict_bhk_gate_check_ref",
            "branch_policy_ref",
            "review_ref",
        ),
        ("hosted_ci_check_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_retention_source_tier_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "retention_source_tier_refs",
        section,
        REQUIRED_RETENTION_SOURCE_TIER_FIELDS,
        (
            "retention_policy_ref",
            "retention_mapping_ref",
            "source_tier_ref",
            "source_tier_backing_ref",
            "research_source_ledger_ref",
            "evidence_retention_manifest_ref",
            "review_ref",
        ),
        (),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_blocker_closure_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "blocker_closure_refs"
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        REQUIRED_BLOCKER_CLOSURE_FIELDS,
        (
            "blocker_inventory_ref",
            "blocker_closure_ref",
            "closure_review_ref",
            "final_review_package_ref",
            "unresolved_blockers_ref",
            "closure_validation_ref",
        ),
        (
            "blocker_inventory_sha256",
            "blocker_closure_sha256",
            "closure_validation_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    statement = str(section.get("closure_statement", "")).strip()
    if mode == "packet" and len(statement) < 20:
        rejected.append(f"{prefix}.closure_statement must describe blocker closure refs")
    if mode == "packet" and _string_list(section.get("open_blockers")):
        rejected.append(f"{prefix}.open_blockers must be empty")
    if mode == "template" and not _string_list(section.get("open_blockers")):
        rejected.append(f"{prefix}.open_blockers must keep template blockers explicit")
    return refs_complete


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "command_transcripts",
        section,
        REQUIRED_COMMAND_TRANSCRIPT_FIELDS,
        (
            "strict_bhs_run_transcript_ref",
            "product_live_smoke_transcript_ref",
            "production_live_validation_bundle_ref",
            "manual_review_validation_transcript_ref",
            "aggregate_recompute_transcript_ref",
            "pr_check_transcript_ref",
            "blocker_closure_validation_transcript_ref",
        ),
        (
            "strict_bhs_run_transcript_sha256",
            "product_live_smoke_transcript_sha256",
            "production_live_validation_bundle_sha256",
            "manual_review_validation_transcript_sha256",
            "aggregate_recompute_transcript_sha256",
            "pr_check_transcript_sha256",
            "blocker_closure_validation_transcript_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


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
        ("coverage_manifest_ref",),
        ("coverage_manifest_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if str(section.get("algorithm", "")).strip().casefold() != "sha256":
        rejected.append(f"{prefix}.algorithm must be sha256")
    covered_sections = _string_list(section.get("covered_sections"))
    for required in sorted(REQUIRED_DIGEST_COVERAGE_SECTIONS - set(covered_sections)):
        missing.append(f"{prefix}.covered_sections.{required}")
    if mode == "packet":
        if section.get("all_required_refs_have_sha256") is not True:
            rejected.append(f"{prefix}.all_required_refs_have_sha256 must be true")
        if _string_list(section.get("missing_digest_refs")):
            rejected.append(f"{prefix}.missing_digest_refs must be empty")
    elif section.get("all_required_refs_have_sha256") is not False:
        rejected.append(f"{prefix}.all_required_refs_have_sha256 must be false in the template")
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
        if field == "open_blockers":
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif field == "missing_digest_refs":
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif field == "all_required_refs_have_sha256":
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ref_fields:
        if not _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False
    for field in digest_fields:
        if not _validate_digest(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False
    return refs_complete


def _validate_status(
    prefix: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> None:
    status = str(value).strip()
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_STATUSES
    if status and status not in allowed:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed)}")
    if _is_claiming_status(status):
        rejected.append(
            f"{prefix}.status must not claim acceptance, approval, score100, "
            "or claimability"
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
            f"{path} must not reference local, localhost, mock, dev, fixture, "
            "sample, or fake evidence"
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


def _validate_reviewer_separation(
    section: Mapping[str, Any],
    *,
    prefix: str,
    mode: str,
    implementer_id: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        for field in ("reviewer_id", "candidate_implementer_id", "reviewer_organization"):
            value = str(section.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"template {prefix}.{field} must remain a placeholder")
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
    if _looks_like_self_review(reviewer_id):
        rejected.append(f"{prefix} must not use self-review sentinel identities")


def _validate_nonclaimable_summary(
    summary: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_NONCLAIMABLE_SUMMARY_FIELDS:
        if field not in summary:
            missing.append(f"nonclaimable_summary.{field}")

    if summary.get("official_bhs_score") != 0:
        rejected.append("nonclaimable_summary.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "helper_claims_strict_bhs_run",
        "helper_claims_production_or_live_evidence",
        "helper_claims_manual_review",
        "helper_claims_external_reviewer_acceptance",
        "local_shape_validation_can_raise_official_bhs",
    ):
        if summary.get(field) is not False:
            rejected.append(f"nonclaimable_summary.{field} must be false")
    for field in (
        "local_shape_validation_only",
        "no_official_bhs_movement",
        "no_production_evidence_created",
        "no_manual_review_created",
        "no_external_review_created",
        "template_is_not_evidence",
        "synthetic_packet_only",
    ):
        if summary.get(field) is not True:
            rejected.append(f"nonclaimable_summary.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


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
            if lowered in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100 {message_suffix}")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim acceptance, approval, "
                    f"score100, or claimability {message_suffix}"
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
            _reject_fake_claim_language(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if any(secret_key in lowered for secret_key in FORBIDDEN_SECRET_KEYS):
                rejected.append(
                    f"{nested_path} must not appear in closure packet metadata"
                )
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_closure_refs_complete: bool,
    current_head_sha: str,
    reviewed_commit_range: str,
    validated_production_live_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_current_bhs_run_evidence"))
    product_smoke = _mapping(packet.get("product_live_smoke_evidence"))
    manual = _mapping(packet.get("independent_manual_review"))
    acceptance = _mapping(packet.get("external_reviewer_acceptance"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    retention = _mapping(packet.get("retention_source_tier_refs"))
    blocker_closure = _mapping(packet.get("blocker_closure_refs"))
    commands = _mapping(packet.get("command_transcripts"))
    digest = _mapping(packet.get("digest_coverage"))
    blockers = [*missing, *rejected]
    return Phase30ProductionLiveClosurePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_closure_refs_complete=supplied_closure_refs_complete,
        current_head_sha=current_head_sha,
        reviewed_commit_range=reviewed_commit_range,
        strict_bhs_run_manifest_ref=str(strict.get("bhs_run_manifest_ref", "")),
        strict_bhs_run_local_bhs_score=_int_value(strict.get("local_bhs_score")),
        product_live_smoke_artifact_ref=str(product_smoke.get("smoke_artifact_ref", "")),
        production_live_requirement_refs=_production_artifact_refs(
            packet.get("production_live_requirement_refs")
        ),
        independent_manual_review_ref=str(manual.get("artifact_ref", "")),
        external_reviewer_acceptance_ref=str(acceptance.get("acceptance_decision_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_check_refs=_section_ref_map(
            pr_checks,
            (
                "pr_ref",
                "hosted_ci_check_ref",
                "pr_body_validation_ref",
                "strict_bhk_gate_check_ref",
                "branch_policy_ref",
                "review_ref",
            ),
        ),
        retention_source_tier_refs=_section_ref_map(
            retention,
            (
                "retention_policy_ref",
                "retention_mapping_ref",
                "source_tier_ref",
                "source_tier_backing_ref",
                "research_source_ledger_ref",
                "evidence_retention_manifest_ref",
                "review_ref",
            ),
        ),
        blocker_closure_refs=_section_ref_map(
            blocker_closure,
            (
                "blocker_inventory_ref",
                "blocker_closure_ref",
                "closure_review_ref",
                "final_review_package_ref",
                "unresolved_blockers_ref",
                "closure_validation_ref",
            ),
        ),
        command_transcript_refs=_section_ref_map(
            commands,
            (
                "strict_bhs_run_transcript_ref",
                "product_live_smoke_transcript_ref",
                "production_live_validation_bundle_ref",
                "manual_review_validation_transcript_ref",
                "aggregate_recompute_transcript_ref",
                "pr_check_transcript_ref",
                "blocker_closure_validation_transcript_ref",
            ),
        ),
        digest_coverage_ref=str(digest.get("coverage_manifest_ref", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        blockers=blockers,
        helper_claims_strict_bhs_run=False,
        helper_claims_production_or_live_evidence=False,
        helper_claims_manual_review=False,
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
        for marker in ("placeholder", "path-to-", "todo", "tbd", "example")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template." in lowered
        or "/templates/" in lowered
        or "\\templates\\" in lowered
        or "/evidence-templates/" in lowered
        or "\\evidence-templates\\" in lowered
    )


def _is_local_or_mock_ref(value: str) -> bool:
    return LOCAL_DEV_REF_PATTERN.search(value.strip()) is not None


def _is_full_sha(value: str) -> bool:
    if len(value) != SHA1_LENGTH:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _is_sha256(value: str) -> bool:
    if len(value) != SHA256_LENGTH:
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
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _looks_like_self_review(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {
        "candidate",
        "codex-worker-phase30",
        "implementer",
        "self",
        "self-audit",
        "self-review",
        "same-agent",
    }


def _should_scan_fake_claim_language(key: str) -> bool:
    lowered = key.casefold()
    return lowered in {
        "approval_language",
        "claim_language",
        "closure_statement",
        "decision_statement",
        "operator_statement",
        "review_statement",
        "statement",
        "summary",
    }


def _boolean_claim_keys() -> set[str]:
    return {
        "aggregate_claims_claimable_100",
        "aggregate_claims_official_bhs",
        "bhs_100_claimed",
        "claimable_100",
        "claimable_100_claimed",
        "claimable_bhs_100",
        "current_repo_claimable",
        "decision_claims_claimable_100",
        "decision_claims_official_bhs",
        "final_claimable",
        "helper_claims_external_reviewer_acceptance",
        "helper_claims_manual_review",
        "helper_claims_production_or_live_evidence",
        "helper_claims_strict_bhs_run",
        "manual_review_claimed",
        "official_bhs_100_claimed",
        "official_bhs_score_claimed",
        "production_or_live_evidence_claimed",
        "score_100_claimed",
        "strict_bhs_run_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "aggregate_official_score",
        "official_bhs_score",
        "official_score",
        "local_bhs_score",
        "local_score",
        "local_score_claimed",
        "product_e2e_score",
        "product_e2e_score_claimed",
        "production_live_score",
        "production_live_score_claimed",
    }


def _status_claim_keys() -> set[str]:
    return {
        "binding_status",
        "claim_status",
        "evidence_status",
        "review_status",
        "status",
    }
