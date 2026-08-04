"""PHASE-30 claimability review acceptance packet validators.

This module validates a local, typed PHASE-30 claimability review packet for
the strict production/live BHS gate and manual review path. It is deliberately
fail-closed: it checks shape, current HEAD/range binding, real-ref hygiene,
reviewer authority/separation, strict bhs-run review refs, production/live
closure refs, aggregate/ledger refs, PR/check refs, unresolved blocker
disposition, transcripts, and digests. It does not authenticate external
systems, perform manual review, create production/live evidence, raise official
BHS, or make BHS 100 claimable.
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
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 76
CURRENT_PRODUCT_E2E_SCORE_CONTEXT = 50
CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT = 0
FULL_SCORE = 100

TEMPLATE_ARTIFACT_TYPE = "phase30_claimability_review_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase30_claimability_review_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase30.claimability_review_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase30.claimability_review_acceptance_packet.v1"

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "strict_bhs_run_review",
    "production_live_closure",
    "manual_review_acceptance",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "unresolved_blocker_disposition",
    "command_transcripts",
    "digest_coverage",
    "claimability_guardrails",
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
REQUIRED_STRICT_BHS_RUN_REVIEW_FIELDS = (
    "status",
    "runner",
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "result_ref",
    "result_sha256",
    "command_ref",
    "command_sha256",
    "review_ref",
    "review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "official_bhs_score_claimed",
    "product_e2e_score_claimed",
    "production_live_score_claimed",
    "claimable_100_claimed",
    "blocker_count",
    "blockers_ref",
    "blockers_sha256",
)
REQUIRED_PRODUCTION_LIVE_CLOSURE_FIELDS = (
    "status",
    "closure_artifact_ref",
    "closure_artifact_sha256",
    "production_live_bundle_ref",
    "production_live_bundle_sha256",
    "product_live_smoke_ref",
    "product_live_smoke_sha256",
    "environment_ref",
    "environment_sha256",
    "closure_review_ref",
    "closure_review_sha256",
    "reviewer_id",
    "production_live_score_claimed",
    "closed_production_live_classes",
    "open_production_live_blockers",
)
REQUIRED_MANUAL_REVIEW_ACCEPTANCE_FIELDS = (
    "status",
    "review_artifact_ref",
    "review_artifact_sha256",
    "review_record_ref",
    "review_record_sha256",
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "candidate_implementer_id",
    "independent_manual_reviewed",
    "same_agent_review",
    "decision_ref",
    "decision_sha256",
    "decision_timestamp",
    "reviewer_accepts_claimability",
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
    "score_movement_ref",
    "score_movement_sha256",
    "reviewed_head_sha",
    "reviewed_commit_range",
    "aggregate_official_bhs_score_claimed",
    "aggregate_claimable_100_claimed",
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
    "reviewed_head_sha",
    "reviewed_commit_range",
)
REQUIRED_BLOCKER_DISPOSITION_FIELDS = (
    "status",
    "blocker_inventory_ref",
    "blocker_inventory_sha256",
    "unresolved_blockers_ref",
    "unresolved_blockers_sha256",
    "disposition_ref",
    "disposition_sha256",
    "disposition_review_ref",
    "disposition_review_sha256",
    "closure_required_before_claimable_100",
    "open_blockers",
    "accepted_unresolved_blockers",
    "reviewer_disposition",
)
REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "status",
    "strict_bhs_run_transcript_ref",
    "strict_bhs_run_transcript_sha256",
    "production_live_closure_transcript_ref",
    "production_live_closure_transcript_sha256",
    "manual_review_transcript_ref",
    "manual_review_transcript_sha256",
    "aggregate_recompute_transcript_ref",
    "aggregate_recompute_transcript_sha256",
    "pr_check_transcript_ref",
    "pr_check_transcript_sha256",
    "blocker_disposition_transcript_ref",
    "blocker_disposition_transcript_sha256",
)
REQUIRED_DIGEST_COVERAGE_FIELDS = (
    "status",
    "algorithm",
    "digest_manifest_ref",
    "digest_manifest_sha256",
    "covered_ref_count",
    "missing_digest_fields",
    "all_required_refs_covered",
)
REQUIRED_CLAIMABILITY_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "helper_claims_strict_bhs_run",
    "helper_claims_production_or_live_evidence",
    "helper_claims_independent_manual_review",
    "helper_claims_pr_checks",
    "helper_claims_aggregate_ledger",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "rejects_template_as_evidence",
    "requires_real_reviewed_artifacts_for_score_claims",
    "no_official_bhs_movement",
    "no_global_scorecard_update",
    "no_aggregate_json_update",
    "no_ledger_update",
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
        "blockers_disposition_reviewed",
        "claimability_review_shape_supplied",
        "digest_coverage_supplied",
        "independent_review_accepted",
        "pr_check_refs_supplied",
        "production_live_closure_reviewed",
        "strict_bhs_run_reviewed",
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
    {
        "candidate",
        "codex-worker-phase30",
        "implementer",
        "same-agent",
        "self",
        "self-review",
    }
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"local|mock|mocks|dev|development|fixture|fixtures|sample|samples|"
    r"fake|out|tmp|test|tests)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)
FAKE_CLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(accepted|approved|claimable|score[-_ ]?100|bhs[-_ ]?100)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "PHASE-30 claimability review acceptance packet validation is local "
    "shape-only evidence and cannot raise official BHS.",
    "A real strict bhs-run result must be generated from the exact current "
    "HEAD and reviewed commit range.",
    "Strict bhs-run 100 and production/live 100 claims require reviewed real "
    "artifacts, transcripts, digests, and closure records.",
    "Production/live closure must cover every required production evidence "
    "class and must have no open production/live blockers.",
    "Independent manual review must authenticate reviewer identity, authority, "
    "independence, and implementer separation.",
    "Aggregate breakdown, BHS ledger, PR/check refs, command transcripts, "
    "digest coverage, and unresolved-blocker disposition must be current and "
    "reviewed.",
    "This helper must not update the global scorecard, aggregate JSON, ledger, "
    "PR body, official BHS score, production/live score, or claimable_100 flag.",
)


@dataclass(frozen=True)
class Phase30ClaimabilityReviewAcceptancePacketResult:
    """Structured PHASE-30 claimability review packet validation result."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_review_refs_complete: bool
    reviewed_score_claims_shape_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    strict_bhs_run_manifest_ref: str
    strict_official_bhs_score_claimed: int | None
    strict_production_live_score_claimed: int | None
    strict_claimable_100_claimed: bool
    production_live_closure_ref: str
    production_live_score_claimed: int | None
    manual_review_artifact_ref: str
    reviewer_id: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    unresolved_blockers_ref: str
    accepted_unresolved_blockers: list[str]
    command_transcript_refs: dict[str, str]
    digest_coverage_ref: str
    validated_production_live_classes: list[str]
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    helper_claims_strict_bhs_run: bool
    helper_claims_production_or_live_evidence: bool
    helper_claims_independent_manual_review: bool
    official_bhs_score: int
    production_live_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_claimability_review_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-30 claimability review packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "current_product_e2e_score_context": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "current_production_live_score_context": (
            CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT
        ),
        "scope": "strict_production_live_claimability_review_shape_only",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "requires_current_head_binding": True,
        "requires_reviewed_commit_range_binding": True,
        "requires_strict_bhs_run_review": True,
        "requires_production_live_closure": True,
        "requires_independent_reviewer_authority_separation": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_unresolved_blocker_disposition": True,
        "requires_command_transcripts": True,
        "requires_digest_coverage": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholder_refs": True,
        "rejects_local_mock_dev_refs": True,
        "rejects_stale_commit_or_range": True,
        "rejects_self_review": True,
        "rejects_secret_like_keys": True,
        "rejects_score_claims_without_real_reviewed_artifacts": True,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_without_external_authentication": 0,
        "production_live_without_external_authentication": 0,
        "claimable_100_without_external_authentication": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "packet_shape_statuses": sorted(PACKET_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase30_claimability_review_acceptance_packet_blockers()
        ),
    }


def load_phase30_claimability_review_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in claimability review template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase30_claimability_review_acceptance_packet_template(payload)


def validate_phase30_claimability_review_acceptance_packet_template(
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


def validate_phase30_claimability_review_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 claimability review packet.

    A valid result means all required local refs are internally complete and
    bound to the supplied commit context. The helper still returns
    ``official_bhs_score=0``, ``production_live_score=0``, and
    ``claimable_100=false`` because it does not authenticate external artifacts
    or perform the independent manual review.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase30_claimability_review_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase30",
) -> dict[str, Any]:
    """Return a fail-closed summary for a claimability review packet."""

    result = validate_phase30_claimability_review_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": "claimability_review_shape_supplied"
        if result["packet_shape_valid"]
        else "blocked",
        "supplied_review_refs_complete": result["supplied_review_refs_complete"],
        "reviewed_score_claims_shape_complete": result[
            "reviewed_score_claims_shape_complete"
        ],
        "official_bhs_score": 0,
        "production_live_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_strict_bhs_run": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_independent_manual_review": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "claimability_review_acceptance_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase30_claimability_review_acceptance_packet_blockers()
        ),
    }


def phase30_claimability_review_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local claimability review validation."""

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

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_review_refs_complete=False,
            reviewed_score_claims_shape_complete=False,
            current_head_sha="",
            reviewed_commit_range="",
            validated_production_live_classes=[],
            missing=[],
            rejected=[
                "PHASE-30 claimability review acceptance packet must be a JSON object"
            ],
            packet={},
            scope=f"phase30_claimability_review_acceptance_packet_{mode}_validation",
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

    strict_complete = _validate_strict_bhs_run_review(
        _mapping(payload.get("strict_bhs_run_review")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    production_complete, validated_classes = _validate_production_live_closure(
        _mapping(payload.get("production_live_closure")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    manual_complete = _validate_manual_review_acceptance(
        _mapping(payload.get("manual_review_acceptance")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    blocker_complete = _validate_unresolved_blocker_disposition(
        _mapping(payload.get("unresolved_blocker_disposition")),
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
    _validate_claimability_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)

    complete_flags = (
        strict_complete,
        production_complete,
        manual_complete,
        aggregate_complete,
        pr_complete,
        blocker_complete,
        command_complete,
        digest_complete,
    )
    _validate_reviewed_score_claims(
        payload,
        mode=mode,
        all_review_refs_complete=all(complete_flags),
        missing=missing,
        rejected=rejected,
    )

    suffix = (
        "in a PHASE-30 claimability review template"
        if mode == "template"
        else "in a PHASE-30 claimability review packet"
    )
    _reject_recursive_overclaims(payload, rejected=rejected, message_suffix=suffix)
    _reject_fake_claim_language(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_review_refs_complete = mode == "packet" and valid and all(complete_flags)
    reviewed_score_claims_shape_complete = (
        supplied_review_refs_complete
        and _strict_score_claims_are_100(_mapping(payload.get("strict_bhs_run_review")))
        and _production_live_claims_are_100(
            _mapping(payload.get("production_live_closure"))
        )
        and _manual_review_accepts_claimability(
            _mapping(payload.get("manual_review_acceptance"))
        )
        and _aggregate_claims_are_100(_mapping(payload.get("aggregate_ledger_refs")))
        and not _string_list(
            _mapping(payload.get("unresolved_blocker_disposition")).get(
                "open_blockers"
            )
        )
    )

    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_review_refs_complete=supplied_review_refs_complete,
        reviewed_score_claims_shape_complete=reviewed_score_claims_shape_complete,
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_production_live_classes=validated_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=f"phase30_claimability_review_acceptance_packet_{mode}_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload:
            missing.append(field)
        elif _is_blank(payload.get(field)) and field != "remaining_blockers":
            missing.append(field)

    template = mode == "template"
    expected_artifact_type = TEMPLATE_ARTIFACT_TYPE if template else PACKET_ARTIFACT_TYPE
    expected_schema = TEMPLATE_SCHEMA_VERSION if template else PACKET_SCHEMA_VERSION
    expected_status = "template_non_evidence" if template else "local_shape_only_not_official"

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
    ):
        rejected.append(
            "claimability review acceptance packet template must not be used as evidence"
        )
    if payload.get("artifact_type") != expected_artifact_type:
        rejected.append(f"artifact_type must be {expected_artifact_type}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not template:
        rejected.append(f"template_only must be {template}")
    if payload.get("evidence_status") != expected_status:
        rejected.append(f"evidence_status must be {expected_status}")


def _validate_bhk(
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("name", "version"):
        if _is_blank(section.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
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
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"review_subject.{field}")

    _validate_status("review_subject", section.get("binding_status"), mode, rejected)
    if mode == "packet":
        _validate_timestamp(
            "review_subject.generated_at",
            section.get("generated_at"),
            rejected,
        )
    if mode == "packet":
        _validate_commit_values(
            "review_subject",
            section.get("current_head_sha"),
            section.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )


def _validate_strict_bhs_run_review(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_bhs_run_review"
    for field in REQUIRED_STRICT_BHS_RUN_REVIEW_FIELDS:
        if _is_blank(section.get(field)) and field != "blocker_count":
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode, rejected)
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        ref_fields=(
            "manifest_ref",
            "result_ref",
            "command_ref",
            "review_ref",
            "blockers_ref",
        ),
        digest_fields=(
            "manifest_sha256",
            "result_sha256",
            "command_sha256",
            "review_sha256",
            "blockers_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        if section.get("runner") != "bhs-run":
            rejected.append(f"{prefix}.runner must be bhs-run")
        if section.get("strict_mode") is not True:
            rejected.append(f"{prefix}.strict_mode must be true")
        _validate_commit_values(
            prefix,
            section.get("current_head_sha"),
            section.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        if _int_value(section.get("blocker_count")) != 0:
            rejected.append(f"{prefix}.blocker_count must be 0 for reviewed claim")
    return refs_complete


def _validate_production_live_closure(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> tuple[bool, list[str]]:
    prefix = "production_live_closure"
    for field in REQUIRED_PRODUCTION_LIVE_CLOSURE_FIELDS:
        if field in {"closed_production_live_classes", "open_production_live_blockers"}:
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode, rejected)
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        ref_fields=(
            "closure_artifact_ref",
            "production_live_bundle_ref",
            "product_live_smoke_ref",
            "environment_ref",
            "closure_review_ref",
        ),
        digest_fields=(
            "closure_artifact_sha256",
            "production_live_bundle_sha256",
            "product_live_smoke_sha256",
            "environment_sha256",
            "closure_review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )

    classes = _string_list(section.get("closed_production_live_classes"))
    required = sorted(PRODUCTION_EVIDENCE_REQUIREMENTS)
    for evidence_class in required:
        if evidence_class not in classes:
            missing.append(f"{prefix}.closed_production_live_classes.{evidence_class}")
    if mode == "packet" and _string_list(section.get("open_production_live_blockers")):
        rejected.append(f"{prefix}.open_production_live_blockers must be empty")
    return refs_complete and set(classes) >= set(required), sorted(classes)


def _validate_manual_review_acceptance(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "manual_review_acceptance"
    for field in REQUIRED_MANUAL_REVIEW_ACCEPTANCE_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode, rejected)
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        ref_fields=(
            "review_artifact_ref",
            "review_record_ref",
            "reviewer_identity_ref",
            "reviewer_authority_ref",
            "reviewer_independence_ref",
            "reviewer_separation_ref",
            "decision_ref",
        ),
        digest_fields=(
            "review_artifact_sha256",
            "review_record_sha256",
            "reviewer_identity_sha256",
            "reviewer_authority_sha256",
            "reviewer_independence_sha256",
            "reviewer_separation_sha256",
            "decision_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        _validate_timestamp(
            f"{prefix}.decision_timestamp",
            section.get("decision_timestamp"),
            rejected,
        )
        reviewer_id = str(section.get("reviewer_id", "")).strip()
        candidate_id = str(section.get("candidate_implementer_id", "")).strip()
        if reviewer_id and _is_placeholder(reviewer_id):
            rejected.append(f"{prefix}.reviewer_id must identify an external reviewer")
        if candidate_id and _is_placeholder(candidate_id):
            rejected.append(f"{prefix}.candidate_implementer_id must identify a candidate")
        if reviewer_id and candidate_id and reviewer_id.casefold() == candidate_id.casefold():
            rejected.append(f"{prefix}.reviewer_id must not match candidate_implementer_id")
        if reviewer_id and implementer_id and reviewer_id.casefold() == implementer_id.casefold():
            rejected.append(f"{prefix}.reviewer_id must not match implementer_id")
        if reviewer_id.casefold() in BLOCKED_REVIEWER_IDENTITIES:
            rejected.append(f"{prefix}.reviewer_id must not be a self-review sentinel")
        if section.get("independent_manual_reviewed") is not True:
            rejected.append(f"{prefix}.independent_manual_reviewed must be true")
        if section.get("same_agent_review") is not False:
            rejected.append(f"{prefix}.same_agent_review must be false")
    return refs_complete


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_refs"
    for field in REQUIRED_AGGREGATE_LEDGER_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode, rejected)
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        ref_fields=(
            "aggregate_breakdown_ref",
            "aggregate_recompute_ref",
            "aggregate_review_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "ledger_review_ref",
            "score_movement_ref",
        ),
        digest_fields=(
            "aggregate_breakdown_sha256",
            "aggregate_recompute_sha256",
            "aggregate_review_sha256",
            "bhs_ledger_sha256",
            "ledger_integrity_sha256",
            "ledger_review_sha256",
            "score_movement_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        _validate_commit_values(
            prefix,
            section.get("reviewed_head_sha"),
            section.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    return refs_complete


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "pr_check_refs"
    for field in REQUIRED_PR_CHECK_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode, rejected)
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        ref_fields=(
            "pr_ref",
            "branch_ref",
            "hosted_ci_check_ref",
            "check_suite_ref",
            "pr_body_ref",
            "strict_bhk_gate_ref",
            "review_ref",
        ),
        digest_fields=(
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
    if mode == "packet":
        _validate_commit_values(
            prefix,
            section.get("reviewed_head_sha"),
            section.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    return refs_complete


def _validate_unresolved_blocker_disposition(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "unresolved_blocker_disposition"
    for field in REQUIRED_BLOCKER_DISPOSITION_FIELDS:
        if field in {"open_blockers", "accepted_unresolved_blockers"}:
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode, rejected)
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        ref_fields=(
            "blocker_inventory_ref",
            "unresolved_blockers_ref",
            "disposition_ref",
            "disposition_review_ref",
        ),
        digest_fields=(
            "blocker_inventory_sha256",
            "unresolved_blockers_sha256",
            "disposition_sha256",
            "disposition_review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        if section.get("closure_required_before_claimable_100") is not False:
            rejected.append(f"{prefix}.closure_required_before_claimable_100 must be false")
        if _string_list(section.get("open_blockers")):
            rejected.append(f"{prefix}.open_blockers must be empty for BHS 100 review")
    return refs_complete


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "command_transcripts"
    for field in REQUIRED_COMMAND_TRANSCRIPT_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode, rejected)
    return _validate_ref_digest_section(
        prefix,
        section,
        ref_fields=(
            "strict_bhs_run_transcript_ref",
            "production_live_closure_transcript_ref",
            "manual_review_transcript_ref",
            "aggregate_recompute_transcript_ref",
            "pr_check_transcript_ref",
            "blocker_disposition_transcript_ref",
        ),
        digest_fields=(
            "strict_bhs_run_transcript_sha256",
            "production_live_closure_transcript_sha256",
            "manual_review_transcript_sha256",
            "aggregate_recompute_transcript_sha256",
            "pr_check_transcript_sha256",
            "blocker_disposition_transcript_sha256",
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
    for field in REQUIRED_DIGEST_COVERAGE_FIELDS:
        if field in {"missing_digest_fields"}:
            if field not in section:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode, rejected)
    refs_complete = _validate_ref_digest_section(
        prefix,
        section,
        ref_fields=("digest_manifest_ref",),
        digest_fields=("digest_manifest_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        if section.get("algorithm") != "sha256":
            rejected.append(f"{prefix}.algorithm must be sha256")
        if not isinstance(section.get("covered_ref_count"), int):
            rejected.append(f"{prefix}.covered_ref_count must be an integer")
        if _string_list(section.get("missing_digest_fields")):
            rejected.append(f"{prefix}.missing_digest_fields must be empty")
        if section.get("all_required_refs_covered") is not True:
            rejected.append(f"{prefix}.all_required_refs_covered must be true")
    return refs_complete


def _validate_claimability_guardrails(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "claimability_guardrails"
    for field in REQUIRED_CLAIMABILITY_GUARDRAIL_FIELDS:
        if field not in section:
            missing.append(f"{prefix}.{field}")

    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "helper_claims_strict_bhs_run",
        "helper_claims_production_or_live_evidence",
        "helper_claims_independent_manual_review",
        "helper_claims_pr_checks",
        "helper_claims_aggregate_ledger",
        "local_shape_validation_can_raise_official_bhs",
    )
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"{prefix}.{field} must be false")
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(f"{prefix}.official_bhs_score must be null or 0")

    true_fields = (
        "local_shape_validation_only",
        "rejects_template_as_evidence",
        "requires_real_reviewed_artifacts_for_score_claims",
        "no_official_bhs_movement",
        "no_global_scorecard_update",
        "no_aggregate_json_update",
        "no_ledger_update",
        "template_is_not_evidence",
        "synthetic_packet_only",
    )
    for field in true_fields:
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")


def _validate_reviewed_score_claims(
    payload: Mapping[str, Any],
    *,
    mode: str,
    all_review_refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    strict = _mapping(payload.get("strict_bhs_run_review"))
    production = _mapping(payload.get("production_live_closure"))
    manual = _mapping(payload.get("manual_review_acceptance"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))

    if not _strict_score_claims_are_100(strict):
        rejected.append("strict_bhs_run_review must claim reviewed BHS 100 shape")
    if not _production_live_claims_are_100(production):
        rejected.append(
            "production_live_closure must claim reviewed production_live_score 100 shape"
        )
    if not _manual_review_accepts_claimability(manual):
        rejected.append(
            "manual_review_acceptance.reviewer_accepts_claimability must be true"
        )
    if not _aggregate_claims_are_100(aggregate):
        rejected.append("aggregate_ledger_refs must claim reviewed BHS 100 shape")
    if not all_review_refs_complete:
        rejected.append(
            "official BHS 100 and production-live 100 claims require complete "
            "real reviewed strict-run, production/live, manual review, "
            "aggregate/ledger, PR/check, transcript, digest, and blocker refs"
        )


def _strict_score_claims_are_100(section: Mapping[str, Any]) -> bool:
    return (
        _int_value(section.get("official_bhs_score_claimed")) == FULL_SCORE
        and _int_value(section.get("product_e2e_score_claimed")) == FULL_SCORE
        and _int_value(section.get("production_live_score_claimed")) == FULL_SCORE
        and section.get("claimable_100_claimed") is True
        and _int_value(section.get("blocker_count")) == 0
    )


def _production_live_claims_are_100(section: Mapping[str, Any]) -> bool:
    return _int_value(section.get("production_live_score_claimed")) == FULL_SCORE


def _manual_review_accepts_claimability(section: Mapping[str, Any]) -> bool:
    return (
        section.get("independent_manual_reviewed") is True
        and section.get("same_agent_review") is False
        and section.get("reviewer_accepts_claimability") is True
    )


def _aggregate_claims_are_100(section: Mapping[str, Any]) -> bool:
    return (
        _int_value(section.get("aggregate_official_bhs_score_claimed")) == FULL_SCORE
        and section.get("aggregate_claimable_100_claimed") is True
    )


def _validate_ref_digest_section(
    prefix: str,
    section: Mapping[str, Any],
    *,
    ref_fields: tuple[str, ...],
    digest_fields: tuple[str, ...],
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    refs_complete = True
    for field in ref_fields:
        if not _validate_ref(prefix, field, section.get(field), mode, missing, rejected):
            refs_complete = False
    for field in digest_fields:
        if not _validate_digest(
            prefix,
            field,
            section.get(field),
            mode,
            missing,
            rejected,
        ):
            refs_complete = False
    return refs_complete


def _validate_status(
    prefix: str,
    value: Any,
    mode: str,
    rejected: list[str],
) -> None:
    status = str(value or "").strip()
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
        rejected.append(f"{path} must reference a real current reviewed artifact")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
        return False
    if _is_local_or_mock_ref(ref):
        rejected.append(
            f"{path} must not reference local, localhost, mock, dev, test, tmp, "
            "fixture, sample, or fake evidence"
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


def _validate_commit_values(
    path: str,
    commit_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if not isinstance(commit_sha, str) or not _is_full_sha(commit_sha):
        rejected.append(f"{path}.current_head_sha must be a full git SHA")
    if not isinstance(commit_range, str) or ".." not in commit_range:
        rejected.append(f"{path}.reviewed_commit_range must be a base..head range")
    if isinstance(commit_sha, str) and commit_sha != current_commit_sha:
        rejected.append(f"{path}.current_head_sha does not match current HEAD")
    if isinstance(commit_range, str) and commit_range != current_commit_range:
        rejected.append(f"{path}.reviewed_commit_range does not match reviewed range")
    if isinstance(commit_range, str) and ".." in commit_range:
        if isinstance(commit_sha, str) and _range_head(commit_range) != commit_sha:
            rejected.append(f"{path}.reviewed_commit_range head must match HEAD")


def _validate_timestamp(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or _parse_timestamp(value) is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")


def _validate_remaining_blockers(value: Any, rejected: list[str]) -> None:
    blockers = _string_list(value)
    if len(blockers) < 3:
        rejected.append("remaining_blockers must list unresolved BHS 100 blockers")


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
            if _is_allowed_reviewed_claim_path(nested_path):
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
                    f"{nested_path} must not appear in claimability review metadata"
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
    reviewed_score_claims_shape_complete: bool,
    current_head_sha: str,
    reviewed_commit_range: str,
    validated_production_live_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_bhs_run_review"))
    production = _mapping(packet.get("production_live_closure"))
    manual = _mapping(packet.get("manual_review_acceptance"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    blockers_section = _mapping(packet.get("unresolved_blocker_disposition"))
    commands = _mapping(packet.get("command_transcripts"))
    digest = _mapping(packet.get("digest_coverage"))
    blockers = [*missing, *rejected]
    return Phase30ClaimabilityReviewAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_review_refs_complete=supplied_review_refs_complete,
        reviewed_score_claims_shape_complete=reviewed_score_claims_shape_complete,
        current_head_sha=current_head_sha,
        reviewed_commit_range=reviewed_commit_range,
        strict_bhs_run_manifest_ref=str(strict.get("manifest_ref", "")),
        strict_official_bhs_score_claimed=_int_value(
            strict.get("official_bhs_score_claimed")
        ),
        strict_production_live_score_claimed=_int_value(
            strict.get("production_live_score_claimed")
        ),
        strict_claimable_100_claimed=strict.get("claimable_100_claimed") is True,
        production_live_closure_ref=str(production.get("closure_artifact_ref", "")),
        production_live_score_claimed=_int_value(
            production.get("production_live_score_claimed")
        ),
        manual_review_artifact_ref=str(manual.get("review_artifact_ref", "")),
        reviewer_id=str(manual.get("reviewer_id", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        unresolved_blockers_ref=str(blockers_section.get("unresolved_blockers_ref", "")),
        accepted_unresolved_blockers=_string_list(
            blockers_section.get("accepted_unresolved_blockers")
        ),
        command_transcript_refs=_section_ref_map(
            commands,
            (
                "strict_bhs_run_transcript_ref",
                "production_live_closure_transcript_ref",
                "manual_review_transcript_ref",
                "aggregate_recompute_transcript_ref",
                "pr_check_transcript_ref",
                "blocker_disposition_transcript_ref",
            ),
        ),
        digest_coverage_ref=str(digest.get("digest_manifest_ref", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        blockers=blockers,
        helper_claims_strict_bhs_run=False,
        helper_claims_production_or_live_evidence=False,
        helper_claims_independent_manual_review=False,
        official_bhs_score=0,
        production_live_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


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
    lowered = value.strip().casefold().replace("\\", "/")
    return (
        ".template." in lowered
        or lowered.endswith(".template.json")
        or "/templates/" in lowered
        or "/evidence-templates/" in lowered
    )


def _is_local_or_mock_ref(value: str) -> bool:
    return LOCAL_DEV_REF_PATTERN.search(value.strip()) is not None


def _is_full_sha(value: str) -> bool:
    if len(value.strip()) != 40:
        return False
    try:
        int(value.strip(), 16)
    except ValueError:
        return False
    return True


def _is_sha256(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) != 64:
        return False
    try:
        int(stripped, 16)
    except ValueError:
        return False
    return True


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _parse_timestamp(value: str) -> datetime | None:
    normalized = value.strip()
    if not normalized or _is_placeholder(normalized):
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


def _is_allowed_reviewed_claim_path(path: str) -> bool:
    return path in {
        "strict_bhs_run_review.official_bhs_score_claimed",
        "strict_bhs_run_review.product_e2e_score_claimed",
        "strict_bhs_run_review.production_live_score_claimed",
        "strict_bhs_run_review.claimable_100_claimed",
        "production_live_closure.production_live_score_claimed",
        "manual_review_acceptance.reviewer_accepts_claimability",
        "aggregate_ledger_refs.aggregate_official_bhs_score_claimed",
        "aggregate_ledger_refs.aggregate_claimable_100_claimed",
    }


def _boolean_claim_keys() -> set[str]:
    return {
        "aggregate_claimable_100",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_aggregate_ledger",
        "helper_claims_independent_manual_review",
        "helper_claims_pr_checks",
        "helper_claims_production_or_live_evidence",
        "helper_claims_strict_bhs_run",
        "local_shape_validation_can_raise_official_bhs",
        "official_bhs_100_claimed",
        "production_live_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "aggregate_official_bhs_score",
        "official_bhs_score",
        "production_live_score",
        "reviewed_official_score",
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
