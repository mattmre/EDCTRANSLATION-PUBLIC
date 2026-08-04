"""PHASE-30 external review acceptance packet validators.

This module validates a local, typed acceptance packet for the strict
production/live BHS gate and manual review path. It is shape-only: it requires
current HEAD/range binding and all external-review refs, but it does not
authenticate artifacts, create production evidence, perform manual review, or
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
TEMPLATE_ARTIFACT_TYPE = "phase30_external_review_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase30_external_review_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase30.external_review_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase30.external_review_acceptance_packet.v1"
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
    "product_live_smoke_refs",
    "production_live_requirement_refs",
    "manual_review_refs",
    "reviewer_identity",
    "review_decision_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "retention_source_tier_refs",
    "blocker_closure_refs",
    "command_transcripts_digests",
    "nonclaimable_local_boundaries",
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
    "manifest_ref",
    "manifest_sha256",
    "command_ref",
    "command_sha256",
    "manifest_review_ref",
    "manifest_review_sha256",
    "claimable_100",
    "official_score",
    "local_score",
    "product_e2e_score",
    "production_live_score",
    "evidence_artifact_refs",
    "blockers",
)

REQUIRED_STRICT_BHS_EVIDENCE_REFS = (
    "local_evidence_ref",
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
    "command_ref",
    "command_sha256",
    "review_ref",
    "review_sha256",
    "environment_ref",
    "deployment_ref",
    "rollback_ref",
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

REQUIRED_MANUAL_REVIEW_FIELDS = (
    "status",
    "artifact_ref",
    "artifact_sha256",
    "review_record_ref",
    "validation_ref",
    "reviewer_independence_ref",
    "disproof_attempt_ref",
    "reviewer_separation_ref",
)

REQUIRED_REVIEWER_IDENTITY_FIELDS = (
    "status",
    "reviewer_id",
    "reviewer_name",
    "reviewer_organization",
    "reviewer_role",
    "authority_ref",
    "authority_scope",
    "independence_ref",
    "separation_ref",
    "identity_verification_ref",
    "candidate_implementer_id",
)

REQUIRED_REVIEW_DECISION_FIELDS = (
    "status",
    "acceptance_decision_ref",
    "acceptance_decision_sha256",
    "decision_rationale_ref",
    "decision_scope_ref",
    "reviewer_signature_ref",
    "decision_boundaries_ref",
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
    "aggregate_claimable_100",
    "aggregate_official_score",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_integrity_ref",
    "ledger_review_ref",
    "score_movement_ref",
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
    "closure_review_ref",
    "final_review_package_ref",
    "unresolved_blockers_ref",
    "closure_validation_ref",
    "closure_statement",
    "open_blockers",
)

REQUIRED_COMMAND_TRANSCRIPT_DIGEST_FIELDS = (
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

REQUIRED_NONCLAIMABLE_BOUNDARY_FIELDS = (
    "official_bhs_score",
    "claimable_bhs_100",
    "current_repo_claimable",
    "helper_claims_strict_bhs_run",
    "helper_claims_production_or_live_evidence",
    "helper_claims_manual_review",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "no_official_bhs_movement",
    "no_production_evidence_created",
    "no_manual_review_created",
    "no_external_review_created",
    "template_is_not_evidence",
    "synthetic_packets_validate_shape_only",
)

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}

PACKET_STATUSES = {
    "closure_refs_supplied",
    "decision_refs_supplied",
    "external_review_pending",
    "real_ref_supplied",
    "shape_ready_for_external_review",
    "transcript_digest_refs_supplied",
}

CLAIMING_STATUSES = {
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

FORBIDDEN_SECRET_KEYS = {
    "api_key",
    "authorization",
    "bearer",
    "credential",
    "credentials",
    "password",
    "secret",
    "token",
}

LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)

FAKE_CLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(accepted|approved|claimable|score[-_ ]?100|bhs[-_ ]?100)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "Local PHASE-30 external-review acceptance validation is shape-only and "
    "cannot raise official BHS.",
    "A real strict bhs-run manifest generated from the exact current HEAD must "
    "be externally authenticated.",
    "Product/live smoke refs and every production/live requirement ref must be "
    "reviewed against real production or approved-staging artifacts.",
    "Independent reviewer identity, authority, and separation must be "
    "authenticated outside this helper.",
    "Manual review and review-decision refs must be externally accepted.",
    "Aggregate breakdown and BHS ledger refs must be current, retained, and "
    "externally reviewed.",
    "PR/check refs, strict BHK gate refs, retention refs, source-tier refs, "
    "command transcripts, and digests must be reviewed.",
    "Blocker closure refs must be externally accepted before PHASE-30 can close.",
)


@dataclass(frozen=True)
class Phase30ExternalReviewAcceptancePacketResult:
    """Structured result for PHASE-30 external review acceptance validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_acceptance_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    reviewer_id: str
    strict_bhs_run_manifest_ref: str
    strict_bhs_manifest_claimable_100: bool
    product_live_smoke_artifact_ref: str
    production_live_requirement_refs: list[str]
    manual_review_artifact_ref: str
    review_decision_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_check_refs: dict[str, str]
    retention_source_tier_refs: dict[str, str]
    blocker_closure_refs: dict[str, str]
    command_transcript_refs: dict[str, str]
    validated_production_live_classes: list[str]
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    helper_claims_strict_bhs_run: bool
    helper_claims_production_or_live_evidence: bool
    helper_claims_manual_review: bool
    official_bhs_score: int
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_external_review_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-30 external review acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "strict_production_live_bhs_gate_external_review_acceptance",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "requires_current_head_binding": True,
        "requires_current_range_binding": True,
        "requires_strict_bhs_manifest_refs": True,
        "requires_product_live_smoke_refs": True,
        "requires_production_live_requirement_refs": True,
        "requires_independent_reviewer_identity_authority_separation": True,
        "requires_review_decision_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_retention_source_tier_refs": True,
        "requires_blocker_closure_refs": True,
        "requires_command_transcripts_and_digests": True,
        "requires_nonclaimable_local_boundaries": True,
        "template_must_be_non_evidence": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_as_evidence": True,
        "rejects_stale_commit_or_range": True,
        "rejects_self_review": True,
        "rejects_fake_approved_score100_claimable_language": True,
        "rejects_localhost_mock_dev_refs": True,
        "rejects_missing_blocker_closure": True,
        "rejects_secret_like_keys": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_bhs_without_external_evidence_authentication": 0,
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "packet_shape_statuses": sorted(PACKET_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase30_external_review_acceptance_packet_blockers()
        ),
    }


def load_phase30_external_review_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-30 acceptance packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase30_external_review_acceptance_packet_template(payload)


def validate_phase30_external_review_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in PHASE-30 acceptance template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase30_external_review_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 external review acceptance packet.

    A valid packet means required refs, digests, identity metadata, decision
    refs, and blocker-closure refs are present for external review. This helper
    still returns ``official_bhs_score=0`` and ``claimable_bhs_100=false``.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase30_external_review_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-30 acceptance packet."""

    result = validate_phase30_external_review_acceptance_packet(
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
        "supplied_acceptance_refs_complete": result[
            "supplied_acceptance_refs_complete"
        ],
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "helper_claims_strict_bhs_run": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_manual_review": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "acceptance_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase30_external_review_acceptance_packet_blockers()
        ),
    }


def phase30_external_review_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local acceptance shape validation."""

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
            supplied_acceptance_refs_complete=False,
            current_head_sha="",
            reviewed_commit_range="",
            reviewer_id="",
            validated_production_live_classes=[],
            missing=[],
            rejected=[
                "PHASE-30 external review acceptance packet must be a JSON object"
            ],
            packet={},
            scope=f"phase30_external_review_acceptance_packet_{mode}_validation",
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
    strict_complete = _validate_strict_bhs_run_manifest_refs(
        _mapping(payload.get("strict_bhs_run_manifest_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    product_smoke_complete = _validate_product_live_smoke_refs(
        _mapping(payload.get("product_live_smoke_refs")),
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
    manual_complete = _validate_manual_review_refs(
        _mapping(payload.get("manual_review_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    reviewer_complete = _validate_reviewer_identity(
        _mapping(payload.get("reviewer_identity")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    decision_complete = _validate_review_decision_refs(
        _mapping(payload.get("review_decision_refs")),
        mode=mode,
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
    blocker_closure_complete = _validate_blocker_closure_refs(
        _mapping(payload.get("blocker_closure_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    command_complete = _validate_command_transcripts_digests(
        _mapping(payload.get("command_transcripts_digests")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_nonclaimable_local_boundaries(
        _mapping(payload.get("nonclaimable_local_boundaries")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    suffix = (
        "in a PHASE-30 external review acceptance packet template"
        if mode == "template"
        else "in a PHASE-30 external review acceptance packet"
    )
    _reject_recursive_overclaims(payload, rejected=rejected, message_suffix=suffix)
    _reject_fake_claim_language(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_acceptance_refs_complete = (
        mode == "packet"
        and valid
        and strict_complete
        and product_smoke_complete
        and production_complete
        and manual_complete
        and reviewer_complete
        and decision_complete
        and aggregate_complete
        and pr_complete
        and retention_complete
        and blocker_closure_complete
        and command_complete
    )
    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_acceptance_refs_complete=supplied_acceptance_refs_complete,
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        reviewer_id=str(_mapping(payload.get("reviewer_identity")).get("reviewer_id", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=f"phase30_external_review_acceptance_packet_{mode}_validation",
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
        "template_non_evidence" if mode == "template" else "shape_only_not_official"
    )

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == "template_non_evidence"
    ):
        rejected.append(
            "external review acceptance packet template must not be used as evidence"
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
    binding = str(review_subject.get("binding_status", "")).strip()
    if binding != expected_binding:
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


def _validate_strict_bhs_run_manifest_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_bhs_run_manifest_refs"
    for field in REQUIRED_STRICT_BHS_RUN_FIELDS:
        if field in {
            "blockers",
            "claimable_100",
            "official_score",
            "local_score",
            "product_e2e_score",
            "production_live_score",
        }:
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("manifest_ref", "command_ref", "manifest_review_ref"):
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    for field in ("manifest_sha256", "command_sha256", "manifest_review_sha256"):
        if not _validate_digest(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False

    if mode == "packet":
        if section.get("claimable_100") is not True:
            rejected.append(f"{prefix}.claimable_100 must be true")
        for field in (
            "official_score",
            "local_score",
            "product_e2e_score",
            "production_live_score",
        ):
            if _int_value(section.get(field)) != FULL_SCORE:
                rejected.append(f"{prefix}.{field} must be 100")
        if _string_list(section.get("blockers")):
            rejected.append(f"{prefix}.blockers must be empty")
    else:
        if section.get("claimable_100") is not False:
            rejected.append(f"{prefix}.claimable_100 must be false in the template")
        for field in (
            "official_score",
            "local_score",
            "product_e2e_score",
            "production_live_score",
        ):
            if section.get(field) not in (None, 0):
                rejected.append(f"{prefix}.{field} must be null or 0 in the template")
        if not _string_list(section.get("blockers")):
            rejected.append(f"{prefix}.blockers must keep template blockers explicit")

    evidence_refs = _mapping(section.get("evidence_artifact_refs"))
    for field in REQUIRED_STRICT_BHS_EVIDENCE_REFS:
        if _is_blank(evidence_refs.get(field)):
            missing.append(f"{prefix}.evidence_artifact_refs.{field}")
        if not _validate_ref(
            f"{prefix}.evidence_artifact_refs",
            field,
            evidence_refs.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    return refs_complete


def _validate_product_live_smoke_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "product_live_smoke_refs",
        section,
        REQUIRED_PRODUCT_LIVE_SMOKE_FIELDS,
        (
            "smoke_artifact_ref",
            "command_ref",
            "review_ref",
            "environment_ref",
            "deployment_ref",
            "rollback_ref",
        ),
        ("smoke_artifact_sha256", "command_sha256", "review_sha256"),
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
            rejected.append(
                f"production_live_requirement_refs[{index}] must be a JSON object"
            )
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
        if not _validate_ref(
            prefix,
            field,
            item.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    for field in ("artifact_sha256", "review_sha256", "validation_sha256"):
        if not _validate_digest(
            prefix,
            field,
            item.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    return refs_complete


def _validate_manual_review_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "manual_review_refs",
        section,
        REQUIRED_MANUAL_REVIEW_FIELDS,
        (
            "artifact_ref",
            "review_record_ref",
            "validation_ref",
            "reviewer_independence_ref",
            "disproof_attempt_ref",
            "reviewer_separation_ref",
        ),
        ("artifact_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_reviewer_identity(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "reviewer_identity"
    for field in REQUIRED_REVIEWER_IDENTITY_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "authority_ref",
        "independence_ref",
        "separation_ref",
        "identity_verification_ref",
    ):
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False

    if mode == "template":
        for field in (
            "reviewer_id",
            "reviewer_name",
            "reviewer_organization",
            "reviewer_role",
            "authority_scope",
            "candidate_implementer_id",
        ):
            value = str(section.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"template {prefix}.{field} must remain a placeholder")
        return refs_complete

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
    for field in ("reviewer_name", "reviewer_organization", "reviewer_role", "authority_scope"):
        value = str(section.get(field, "")).strip()
        if value and _is_placeholder(value):
            rejected.append(f"{prefix}.{field} must be concrete reviewer metadata")
    return refs_complete


def _validate_review_decision_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "review_decision_refs"
    for field in REQUIRED_REVIEW_DECISION_FIELDS:
        if field in {"decision_claims_official_bhs", "decision_claims_claimable_100"}:
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "acceptance_decision_ref",
        "decision_rationale_ref",
        "decision_scope_ref",
        "reviewer_signature_ref",
        "decision_boundaries_ref",
    ):
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    if not _validate_digest(
        prefix,
        "acceptance_decision_sha256",
        section.get("acceptance_decision_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ):
        refs_complete = False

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
    for field in REQUIRED_AGGREGATE_LEDGER_FIELDS:
        if field in {"aggregate_claimable_100", "aggregate_official_score"}:
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "aggregate_breakdown_ref",
        "aggregate_recompute_ref",
        "aggregate_review_ref",
        "bhs_ledger_ref",
        "ledger_integrity_ref",
        "ledger_review_ref",
        "score_movement_ref",
    ):
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    for field in (
        "aggregate_breakdown_sha256",
        "aggregate_recompute_sha256",
        "bhs_ledger_sha256",
    ):
        if not _validate_digest(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False

    if mode == "packet":
        if section.get("aggregate_claimable_100") is not True:
            rejected.append(f"{prefix}.aggregate_claimable_100 must be true")
        if _int_value(section.get("aggregate_official_score")) != FULL_SCORE:
            rejected.append(f"{prefix}.aggregate_official_score must be 100")
    else:
        if section.get("aggregate_claimable_100") is not False:
            rejected.append(f"{prefix}.aggregate_claimable_100 must be false in the template")
        if section.get("aggregate_official_score") not in (None, 0):
            rejected.append(f"{prefix}.aggregate_official_score must be null or 0 in the template")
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
    for field in REQUIRED_BLOCKER_CLOSURE_FIELDS:
        if field == "open_blockers":
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "blocker_inventory_ref",
        "blocker_closure_ref",
        "closure_review_ref",
        "final_review_package_ref",
        "unresolved_blockers_ref",
        "closure_validation_ref",
    ):
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    if not _validate_digest(
        prefix,
        "blocker_inventory_sha256",
        section.get("blocker_inventory_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ):
        refs_complete = False

    statement = str(section.get("closure_statement", "")).strip()
    if mode == "packet" and len(statement) < 20:
        rejected.append(f"{prefix}.closure_statement must describe blocker closure refs")
    if mode == "packet" and _string_list(section.get("open_blockers")):
        rejected.append(f"{prefix}.open_blockers must be empty")
    if mode == "template" and not _string_list(section.get("open_blockers")):
        rejected.append(f"{prefix}.open_blockers must keep template blockers explicit")
    return refs_complete


def _validate_command_transcripts_digests(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "command_transcripts_digests"
    for field in REQUIRED_COMMAND_TRANSCRIPT_DIGEST_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "strict_bhs_run_transcript_ref",
        "product_live_smoke_transcript_ref",
        "production_live_validation_bundle_ref",
        "manual_review_validation_transcript_ref",
        "aggregate_recompute_transcript_ref",
        "pr_check_transcript_ref",
        "blocker_closure_validation_transcript_ref",
    ):
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    for field in (
        "strict_bhs_run_transcript_sha256",
        "product_live_smoke_transcript_sha256",
        "production_live_validation_bundle_sha256",
        "manual_review_validation_transcript_sha256",
        "aggregate_recompute_transcript_sha256",
        "pr_check_transcript_sha256",
        "blocker_closure_validation_transcript_sha256",
    ):
        if not _validate_digest(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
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
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ref_fields:
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    for field in digest_fields:
        if not _validate_digest(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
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
            f"{path} must not reference localhost, mock, dev, fixture, or "
            "sample evidence"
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


def _validate_nonclaimable_local_boundaries(
    boundaries: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_NONCLAIMABLE_BOUNDARY_FIELDS:
        if field not in boundaries:
            missing.append(f"nonclaimable_local_boundaries.{field}")

    for field in (
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_strict_bhs_run",
        "helper_claims_production_or_live_evidence",
        "helper_claims_manual_review",
        "local_shape_validation_can_raise_official_bhs",
    ):
        if boundaries.get(field) is not False:
            rejected.append(f"nonclaimable_local_boundaries.{field} must be false")
    if boundaries.get("official_bhs_score") not in (None, 0):
        rejected.append("nonclaimable_local_boundaries.official_bhs_score must be null or 0")
    for field in (
        "local_shape_validation_only",
        "no_official_bhs_movement",
        "no_production_evidence_created",
        "no_manual_review_created",
        "no_external_review_created",
        "template_is_not_evidence",
        "synthetic_packets_validate_shape_only",
    ):
        if boundaries.get(field) is not True:
            rejected.append(f"nonclaimable_local_boundaries.{field} must be true")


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
            if _is_allowed_supplied_manifest_claim(nested_path):
                _reject_recursive_overclaims(
                    nested,
                    rejected=rejected,
                    message_suffix=message_suffix,
                    path=nested_path,
                )
                continue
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
                    f"{nested_path} must not appear in acceptance packet metadata"
                )
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_acceptance_refs_complete: bool,
    current_head_sha: str,
    reviewed_commit_range: str,
    reviewer_id: str,
    validated_production_live_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_bhs_run_manifest_refs"))
    product_smoke = _mapping(packet.get("product_live_smoke_refs"))
    manual = _mapping(packet.get("manual_review_refs"))
    decision = _mapping(packet.get("review_decision_refs"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    retention = _mapping(packet.get("retention_source_tier_refs"))
    blocker_closure = _mapping(packet.get("blocker_closure_refs"))
    commands = _mapping(packet.get("command_transcripts_digests"))
    blockers = [*missing, *rejected]
    return Phase30ExternalReviewAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_acceptance_refs_complete=supplied_acceptance_refs_complete,
        current_head_sha=current_head_sha,
        reviewed_commit_range=reviewed_commit_range,
        reviewer_id=reviewer_id,
        strict_bhs_run_manifest_ref=str(strict.get("manifest_ref", "")),
        strict_bhs_manifest_claimable_100=strict.get("claimable_100") is True,
        product_live_smoke_artifact_ref=str(product_smoke.get("smoke_artifact_ref", "")),
        production_live_requirement_refs=_production_artifact_refs(
            packet.get("production_live_requirement_refs")
        ),
        manual_review_artifact_ref=str(manual.get("artifact_ref", "")),
        review_decision_ref=str(decision.get("acceptance_decision_ref", "")),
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
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        blockers=blockers,
        helper_claims_strict_bhs_run=False,
        helper_claims_production_or_live_evidence=False,
        helper_claims_manual_review=False,
        official_bhs_score=0,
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
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _is_allowed_supplied_manifest_claim(path: str) -> bool:
    return path in {
        "strict_bhs_run_manifest_refs.claimable_100",
        "strict_bhs_run_manifest_refs.official_score",
        "strict_bhs_run_manifest_refs.local_score",
        "strict_bhs_run_manifest_refs.product_e2e_score",
        "strict_bhs_run_manifest_refs.production_live_score",
        "aggregate_ledger_refs.aggregate_claimable_100",
        "aggregate_ledger_refs.aggregate_official_score",
    }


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
        "aggregate_claimable_100",
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "decision_claims_claimable_100",
        "decision_claims_official_bhs",
        "final_claimable",
        "helper_claims_manual_review",
        "helper_claims_production_or_live_evidence",
        "helper_claims_strict_bhs_run",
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
