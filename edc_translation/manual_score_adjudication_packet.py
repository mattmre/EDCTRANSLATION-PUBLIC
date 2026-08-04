"""PHASE-45 manual score adjudication packet validation.

This module validates the local shape of a manual score adjudication packet.
It does not authenticate a human reviewer, execute commands, inspect external
systems, use credentials, or raise official BHS. Complete synthetic packets can
pass as shape-only evidence while remaining nonclaimable.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION


PHASE_ID = "PHASE-45"
ARTIFACT_TYPE = "phase45_manual_score_adjudication_packet"
TEMPLATE_ARTIFACT_TYPE = "phase45_manual_score_adjudication_packet_template"
SCHEMA_VERSION = "phase45.manual_score_adjudication_packet.v1"
TEMPLATE_SCHEMA_VERSION = "phase45.manual_score_adjudication_packet_template.v1"
FULL_SCORE = 100

ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_adjudication_shape_only",
        "synthetic_adjudication_shape_only",
    }
)
ACCEPTED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
)
ACCEPTED_REVIEWER_ROLES = frozenset(
    {"external-reviewer", "human-reviewer", "manual-reviewer", "tier-b-reviewer"}
)
ACCEPTED_REVIEWER_SOURCES = frozenset(
    {
        "different-model-agent",
        "different-platform-agent",
        "external-review-record",
        "human-independent-reviewer",
    }
)
ACCEPTED_AUTHORITY_TYPES = frozenset(
    {
        "external-review-authority",
        "manual-score-adjudicator",
        "tier-b-review-authority",
    }
)
ACCEPTED_DISPROOF_OUTCOMES = frozenset(
    {"blocked", "confirmed_blocker", "failed_to_disprove"}
)
ACCEPTED_FINAL_ADJUDICATION_STATUSES = frozenset(
    {
        "blocked_pending_real_review",
        "external_shape_only_nonclaiming",
        "shape_only_valid_nonclaiming",
        "synthetic_shape_only_nonclaiming",
    }
)
TEMPLATE_STATUSES = frozenset(
    {"template_required", "missing_real_evidence", "placeholder"}
)
CLAIMING_STATUSES = frozenset(
    {
        "approved",
        "claimable",
        "claimable_100",
        "complete",
        "current",
        "passed",
        "ready_for_claim",
        "reviewed-approved",
        "reviewed-pass",
        "satisfied",
        "score100",
        "validated",
    }
)
BLOCKED_PLACEHOLDER_VALUES = frozenset(
    {
        "fake",
        "fake-reviewer",
        "independent-reviewer",
        "placeholder",
        "reviewer",
        "self",
        "tbd",
        "todo",
        "unknown",
    }
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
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

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "evidence_status",
    "review_subject",
    "brutal_honesty_kit",
    "reviewer",
    "reviewer_authority",
    "conflict_of_interest",
    "disproof_attempts",
    "reviewed_command_transcripts",
    "scored_phase_rows",
    "blockers_acknowledged",
    "score_delta",
    "ledger_refs",
    "aggregate_refs",
    "pr_check_refs",
    "retention_source_tier_refs",
    "final_adjudication",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = ("commit_sha", "commit_range")
REQUIRED_REVIEWER_FIELDS = (
    "id",
    "role",
    "source",
    "independent",
    "separation",
    "reviewed_at",
    "identity_ref",
)
REQUIRED_REVIEWER_AUTHORITY_FIELDS = (
    "authority_type",
    "authority_ref",
    "review_policy_ref",
    "scope",
    "granted_by",
    "can_adjudicate_phase45",
)
REQUIRED_CONFLICT_FIELDS = ("statement", "reviewer_has_conflict", "source_ref")
REQUIRED_DISPROOF_ATTEMPT_FIELDS = (
    "claim_checked",
    "method",
    "evidence_ref",
    "outcome",
)
REQUIRED_COMMAND_FIELDS = (
    "name",
    "command",
    "transcript_ref",
    "digest",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "reviewed_by",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "aggregate_breakdown_validator",
        "bhs_ledger_validator",
        "phase30_manual_review_contract_tests",
        "phase45_adjudication_packet_tests",
        "phase45_independence_attestation_tests",
        "phase45_manual_score_artifact_tests",
        "phase45_manual_score_review_package_tests",
        "pr_body_validator",
        "strict_bhs_run_expected_fail",
    }
)
REQUIRED_SCORED_PHASE_ROW_FIELDS = (
    "phase_id",
    "scorecard_ref",
    "local_score",
    "product_e2e_score",
    "production_live_score",
    "official_score",
    "pass_status",
    "evidence_ref",
    "blocker_ref",
    "reviewed_by",
)
REQUIRED_SCORED_PHASE_IDS = frozenset({"PHASE-30", PHASE_ID})
REQUIRED_BLOCKER_FIELDS = ("acknowledged", "blockers", "source_ref", "reviewed_by")
REQUIRED_SCORE_DELTA_FIELDS = (
    "phase_id",
    "delta_from",
    "delta_to",
    "suggested_local_score_ceiling",
    "rationale_ref",
    "reviewed_by",
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
)
REQUIRED_LEDGER_REF_FIELDS = (
    "bhs_ledger_ref",
    "ledger_line",
    "criterion",
    "evidence_ref",
    "pr_ref",
    "reviewer_agent",
    "crc32",
)
REQUIRED_AGGREGATE_REF_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_manifest_ref",
    "weakest_phase_ref",
    "aggregate_local_ref",
)
REQUIRED_PR_CHECK_REF_FIELDS = (
    "pr_ref",
    "required_checks_ref",
    "bhs_run_manifest_ref",
    "check_suite_ref",
)
REQUIRED_RETENTION_SOURCE_TIER_REF_FIELDS = (
    "retention_policy_ref",
    "source_tier_ref",
    "tier_b_review_policy_ref",
    "artifact_retention_ref",
)
REQUIRED_FINAL_ADJUDICATION_FIELDS = (
    "status",
    "adjudicated_at",
    "adjudicator_id",
    "status_ref",
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
    "bhs_100_claimed",
    "review_approved",
    "adjudication_can_raise_score",
)

REQUIRED_TEMPLATE_SECTIONS = (
    "review_subject",
    "reviewer",
    "reviewer_authority",
    "conflict_of_interest",
    "disproof_attempts",
    "reviewed_command_transcripts",
    "scored_phase_rows",
    "blockers_acknowledged",
    "score_delta",
    "ledger_refs",
    "aggregate_refs",
    "pr_check_refs",
    "retention_source_tier_refs",
    "final_adjudication",
)
REQUIRED_TEMPLATE_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

BHS_100_BLOCKERS = (
    "No real current independent human/Tier-B adjudication is authenticated locally.",
    "Reviewer identity, separation, and adjudication authority require real evidence.",
    "Current HEAD and reviewed range must be checked by a real independent reviewer.",
    "Command transcript refs and digests must come from real redacted executions.",
    "Disproof attempts and conflict-of-interest evidence must be reviewed.",
    "Scored phase rows and blockers must remain acknowledged below BHS 100.",
    "Score delta, ledger, aggregate, PR/check, retention, and source-tier refs must be current.",
    "Final adjudication must remain nonclaiming until real independent review exists.",
    "Templates and local shape validation must not be used as BHS 100 evidence.",
)


@dataclass(frozen=True)
class ManualScoreAdjudicationPacketResult:
    """Structured result for PHASE-45 adjudication packet validation."""

    phase: str
    scope: str
    artifact_type: str
    schema_version: str
    packet_shape_valid: bool
    shape_only_valid: bool
    real_independent_adjudication_authenticated: bool
    reviewer_id: str
    reviewer_role: str
    reviewer_source: str
    reviewer_separation: str
    reviewer_authority_type: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    final_adjudication_status: str
    acknowledged_blockers: list[str]
    scored_phase_ids: list[str]
    suggested_local_score_ceiling: int | None
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase45_manual_score_adjudication_packet_contract() -> dict[str, Any]:
    """Return the PHASE-45 manual score adjudication packet contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "scope": "manual_score_adjudication_packet_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "authenticates_real_reviewer": False,
        "official_bhs_without_real_independent_review": 0,
        "claimable_bhs_100_without_real_independent_review": False,
        "accepted_packet_evidence_statuses": sorted(
            ACCEPTED_PACKET_EVIDENCE_STATUSES
        ),
        "accepted_final_adjudication_statuses": sorted(
            ACCEPTED_FINAL_ADJUDICATION_STATUSES
        ),
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "review_subject": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
            "reviewer": list(REQUIRED_REVIEWER_FIELDS),
            "reviewer_authority": list(REQUIRED_REVIEWER_AUTHORITY_FIELDS),
            "conflict_of_interest": list(REQUIRED_CONFLICT_FIELDS),
            "disproof_attempt": list(REQUIRED_DISPROOF_ATTEMPT_FIELDS),
            "reviewed_command_transcript": list(REQUIRED_COMMAND_FIELDS),
            "scored_phase_row": list(REQUIRED_SCORED_PHASE_ROW_FIELDS),
            "blockers_acknowledged": list(REQUIRED_BLOCKER_FIELDS),
            "score_delta": list(REQUIRED_SCORE_DELTA_FIELDS),
            "ledger_refs": list(REQUIRED_LEDGER_REF_FIELDS),
            "aggregate_refs": list(REQUIRED_AGGREGATE_REF_FIELDS),
            "pr_check_refs": list(REQUIRED_PR_CHECK_REF_FIELDS),
            "retention_source_tier_refs": list(
                REQUIRED_RETENTION_SOURCE_TIER_REF_FIELDS
            ),
            "final_adjudication": list(REQUIRED_FINAL_ADJUDICATION_FIELDS),
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_scored_phase_ids": sorted(REQUIRED_SCORED_PHASE_IDS),
        "rejections": [
            "templates as evidence",
            "fake approved, score100, or claimable flags",
            "self-review masquerading as independent review",
            "stale commit SHA or reviewed range",
            "placeholder refs in supplied packets",
            "missing disproof, conflict-of-interest, or blocker refs",
            "secret-like keys",
        ],
        "remaining_blockers_for_bhs_100": (
            phase45_manual_score_adjudication_packet_blockers()
        ),
    }


def load_manual_score_adjudication_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-45 manual score adjudication packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_score_adjudication_packet(payload, **kwargs)


def load_manual_score_adjudication_packet_template(path: str | Path) -> dict[str, Any]:
    """Load and validate the non-evidence PHASE-45 adjudication template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_score_adjudication_packet_template(payload)


def validate_phase45_manual_score_adjudication_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Compatibility wrapper for PHASE-45 adjudication packet validation."""

    return validate_manual_score_adjudication_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )


def validate_manual_score_adjudication_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate a manual score adjudication packet as shape-only evidence."""

    if not isinstance(payload, Mapping):
        return _packet_result(
            packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["manual score adjudication packet must be a JSON object"],
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload:
            missing.append(field)

    if payload.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is True:
        rejected.append("template files must not be used as adjudication evidence")
    if payload.get("evidence_status") not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be external_adjudication_shape_only "
            "or synthetic_adjudication_shape_only"
        )
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in adjudication evidence")

    review_subject = _mapping(payload.get("review_subject"))
    kit = _mapping(payload.get("brutal_honesty_kit"))
    reviewer = _mapping(payload.get("reviewer"))
    authority = _mapping(payload.get("reviewer_authority"))
    conflict = _mapping(payload.get("conflict_of_interest"))
    blockers = _mapping(payload.get("blockers_acknowledged"))
    score_delta = _mapping(payload.get("score_delta"))
    ledger_refs = _mapping(payload.get("ledger_refs"))
    aggregate_refs = _mapping(payload.get("aggregate_refs"))
    pr_check_refs = _mapping(payload.get("pr_check_refs"))
    retention_refs = _mapping(payload.get("retention_source_tier_refs"))
    final_adjudication = _mapping(payload.get("final_adjudication"))
    reviewer_id = str(reviewer.get("id", "")).strip()

    _validate_review_subject(
        review_subject,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_bhk_version(
        kit,
        expected_bhk_version=expected_bhk_version,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer(
        reviewer,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer_authority(
        authority,
        missing=missing,
        rejected=rejected,
    )
    _validate_conflict_of_interest(conflict, missing=missing, rejected=rejected)
    _validate_disproof_attempts(
        payload.get("disproof_attempts"),
        missing=missing,
        rejected=rejected,
    )
    _validate_command_transcripts(
        payload.get("reviewed_command_transcripts"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_scored_phase_rows(
        payload.get("scored_phase_rows"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_blockers_acknowledged(
        blockers,
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_score_delta(
        score_delta,
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_ledger_refs(
        ledger_refs,
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_named_refs(
        aggregate_refs,
        REQUIRED_AGGREGATE_REF_FIELDS,
        "aggregate_refs",
        missing=missing,
        rejected=rejected,
    )
    _validate_named_refs(
        pr_check_refs,
        REQUIRED_PR_CHECK_REF_FIELDS,
        "pr_check_refs",
        missing=missing,
        rejected=rejected,
    )
    _validate_named_refs(
        retention_refs,
        REQUIRED_RETENTION_SOURCE_TIER_REF_FIELDS,
        "retention_source_tier_refs",
        missing=missing,
        rejected=rejected,
    )
    _validate_final_adjudication(
        final_adjudication,
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _reject_recursive_placeholder_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return _packet_result(
        packet_shape_valid=not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
    )


def validate_phase45_manual_score_adjudication_packet_template(
    payload: Any,
    *,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Compatibility wrapper for PHASE-45 adjudication template validation."""

    return validate_manual_score_adjudication_packet_template(
        payload,
        expected_bhk_version=expected_bhk_version,
    )


def validate_manual_score_adjudication_packet_template(
    payload: Any,
    *,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate the non-evidence PHASE-45 adjudication packet template."""

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    if not isinstance(payload, Mapping):
        return _template_result(
            template_shape_valid=False,
            missing=[],
            rejected=[
                "manual score adjudication packet template must be a JSON object"
            ],
            validated_sections=[],
        )

    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "template_only",
        "evidence_status",
        "template_notice",
        "brutal_honesty_kit",
        "sections",
        "claimability_guardrails",
        "required_before_real_review",
    ):
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true")
    if payload.get("evidence_status") != "template_non_evidence":
        rejected.append("evidence_status must be template_non_evidence")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")

    sections = _mapping(payload.get("sections"))
    for section_name in REQUIRED_TEMPLATE_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        validated_sections.append(section_name)
        _validate_template_section(
            section_name,
            section,
            missing=missing,
            rejected=rejected,
        )

    _validate_template_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(payload.get("required_before_real_review")):
        rejected.append("required_before_real_review must be a non-empty list")

    _reject_recursive_template_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return _template_result(
        template_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase45_manual_score_adjudication_packet_summary(
    packet: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase45",
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Return a local PHASE-45 adjudication summary that always fails closed."""

    result = validate_manual_score_adjudication_packet(
        packet,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )
    return {
        "phase": PHASE_ID,
        "status": "shape_only_valid" if result["shape_only_valid"] else "blocked",
        "adjudication_packet_validation": result,
        "helper_claims_manual_review": False,
        "helper_claims_production_or_live_evidence": False,
        "real_independent_adjudication_authenticated": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase45_manual_score_adjudication_packet_blockers()
        ),
    }


def phase45_manual_score_adjudication_packet_blockers() -> list[str]:
    """Return blockers that keep this adjudication packet from BHS 100."""

    return list(BHS_100_BLOCKERS)


def _validate_review_subject(
    review_subject: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(review_subject.get(field)):
            missing.append(f"review_subject.{field}")
    commit_sha = str(review_subject.get("commit_sha", "")).strip()
    commit_range = str(review_subject.get("commit_range", "")).strip()
    if commit_sha and not _is_full_sha(commit_sha):
        rejected.append("review_subject.commit_sha must be a 40-character hex SHA")
    if commit_sha and commit_sha != current_commit_sha:
        rejected.append("review_subject.commit_sha does not match current HEAD")
    if commit_range and commit_range != current_commit_range:
        rejected.append("review_subject.commit_range does not match reviewed range")
    if commit_range and ".." not in commit_range:
        rejected.append("review_subject.commit_range must contain '..'")


def _validate_bhk_version(
    kit: Mapping[str, Any],
    *,
    expected_bhk_version: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if _is_blank(kit.get("version")):
        missing.append("brutal_honesty_kit.version")
    elif kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")


def _validate_reviewer(
    reviewer: Mapping[str, Any],
    *,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEWER_FIELDS:
        if _is_blank(reviewer.get(field)):
            missing.append(f"reviewer.{field}")

    reviewer_id = str(reviewer.get("id", "")).strip()
    role = str(reviewer.get("role", "")).strip()
    source = str(reviewer.get("source", "")).strip()
    separation = str(reviewer.get("separation", "")).strip()

    if reviewer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append("reviewer.id must differ from implementer_id")
    if _is_placeholder_or_fake_text(reviewer_id):
        rejected.append("reviewer.id must be a real independent reviewer identity")
    if reviewer.get("independent") is not True:
        rejected.append("reviewer.independent must be true")
    if role and role not in ACCEPTED_REVIEWER_ROLES:
        rejected.append(
            "reviewer.role must be external-reviewer, human-reviewer, "
            "manual-reviewer, or tier-b-reviewer"
        )
    if source and source not in ACCEPTED_REVIEWER_SOURCES:
        rejected.append(
            "reviewer.source must be different-model-agent, "
            "different-platform-agent, external-review-record, or "
            "human-independent-reviewer"
        )
    if separation not in ACCEPTED_REVIEWER_SEPARATIONS:
        rejected.append(
            "reviewer.separation must be different-model, different-platform, "
            "or human-independent-reviewer"
        )
    _validate_ref("reviewer.identity_ref", reviewer.get("identity_ref"), rejected)


def _validate_reviewer_authority(
    authority: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEWER_AUTHORITY_FIELDS:
        if _is_blank(authority.get(field)):
            missing.append(f"reviewer_authority.{field}")

    authority_type = str(authority.get("authority_type", "")).strip()
    scope = _string_list(authority.get("scope"))

    if authority_type and authority_type not in ACCEPTED_AUTHORITY_TYPES:
        rejected.append(
            "reviewer_authority.authority_type must be "
            "external-review-authority, manual-score-adjudicator, or "
            "tier-b-review-authority"
        )
    if authority.get("can_adjudicate_phase45") is not True:
        rejected.append("reviewer_authority.can_adjudicate_phase45 must be true")
    if scope and PHASE_ID not in scope:
        rejected.append("reviewer_authority.scope must include PHASE-45")
    _validate_ref(
        "reviewer_authority.authority_ref",
        authority.get("authority_ref"),
        rejected,
    )
    _validate_ref(
        "reviewer_authority.review_policy_ref",
        authority.get("review_policy_ref"),
        rejected,
    )


def _validate_conflict_of_interest(
    conflict: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_CONFLICT_FIELDS:
        if _is_blank(conflict.get(field)):
            missing.append(f"conflict_of_interest.{field}")

    statement = str(conflict.get("statement", "")).strip()
    if statement and len(statement) < 20:
        rejected.append(
            "conflict_of_interest.statement must describe independence and conflicts"
        )
    if conflict.get("reviewer_has_conflict") is not False:
        rejected.append("conflict_of_interest.reviewer_has_conflict must be false")
    _validate_ref(
        "conflict_of_interest.source_ref",
        conflict.get("source_ref"),
        rejected,
    )


def _validate_disproof_attempts(
    attempts: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(attempts, list) or not attempts:
        rejected.append("disproof_attempts must be a non-empty list")
        return
    for index, attempt in enumerate(attempts):
        if not isinstance(attempt, Mapping):
            rejected.append(f"disproof_attempts[{index}] must be a JSON object")
            continue
        for field in REQUIRED_DISPROOF_ATTEMPT_FIELDS:
            if _is_blank(attempt.get(field)):
                missing.append(f"disproof_attempts[{index}].{field}")
        outcome = str(attempt.get("outcome", "")).strip()
        if outcome and outcome not in ACCEPTED_DISPROOF_OUTCOMES:
            rejected.append(
                f"disproof_attempts[{index}].outcome must be one of "
                f"{sorted(ACCEPTED_DISPROOF_OUTCOMES)}"
            )
        _validate_ref(
            f"disproof_attempts[{index}].evidence_ref",
            attempt.get("evidence_ref"),
            rejected,
        )


def _validate_command_transcripts(
    command_transcripts: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(command_transcripts, list) or not command_transcripts:
        rejected.append("reviewed_command_transcripts must be a non-empty list")
        return

    seen: set[str] = set()
    for index, item in enumerate(command_transcripts):
        if not isinstance(item, Mapping):
            rejected.append(
                f"reviewed_command_transcripts[{index}] must be a JSON object"
            )
            continue
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"reviewed_command_transcripts[{index}].{field}")

        name = str(item.get("name", "")).strip()
        expected = _int_value(item.get("expected_exit_code"))
        actual = _int_value(item.get("actual_exit_code"))
        reviewed_by = str(item.get("reviewed_by", "")).strip()

        if name:
            seen.add(name)
        if expected is None:
            rejected.append(
                "reviewed_command_transcripts"
                f"[{index}].expected_exit_code must be an integer"
            )
        if actual is None:
            rejected.append(
                "reviewed_command_transcripts"
                f"[{index}].actual_exit_code must be an integer"
            )
        if expected is not None and actual is not None and expected != actual:
            rejected.append(
                "reviewed_command_transcripts"
                f"[{index}].actual_exit_code must equal expected_exit_code"
            )
        if item.get("redacted") is not True:
            rejected.append(f"reviewed_command_transcripts[{index}].redacted must be true")
        if reviewer_id and reviewed_by and reviewed_by != reviewer_id:
            rejected.append(
                "reviewed_command_transcripts"
                f"[{index}].reviewed_by must match reviewer.id"
            )
        if not _is_sha256_digest(str(item.get("digest", "")).strip()):
            rejected.append(
                f"reviewed_command_transcripts[{index}].digest must be sha256:<64 hex>"
            )
        _validate_ref(
            f"reviewed_command_transcripts[{index}].transcript_ref",
            item.get("transcript_ref"),
            rejected,
        )

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"reviewed_command_transcripts.{required_name}")


def _validate_scored_phase_rows(
    rows: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(rows, list) or not rows:
        rejected.append("scored_phase_rows must be a non-empty list")
        return

    seen: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            rejected.append(f"scored_phase_rows[{index}] must be a JSON object")
            continue
        for field in REQUIRED_SCORED_PHASE_ROW_FIELDS:
            if _is_blank(row.get(field)):
                missing.append(f"scored_phase_rows[{index}].{field}")

        phase_id = str(row.get("phase_id", "")).strip()
        reviewed_by = str(row.get("reviewed_by", "")).strip()
        if phase_id:
            seen.add(phase_id)
        if reviewer_id and reviewed_by and reviewed_by != reviewer_id:
            rejected.append(f"scored_phase_rows[{index}].reviewed_by must match reviewer.id")
        for score_field in (
            "local_score",
            "product_e2e_score",
            "production_live_score",
            "official_score",
        ):
            score = _int_value(row.get(score_field))
            if score is None:
                rejected.append(
                    f"scored_phase_rows[{index}].{score_field} must be an integer"
                )
            elif score >= FULL_SCORE:
                rejected.append(
                    f"scored_phase_rows[{index}].{score_field} must be below 100"
                )
        _validate_ref(
            f"scored_phase_rows[{index}].scorecard_ref",
            row.get("scorecard_ref"),
            rejected,
        )
        _validate_ref(
            f"scored_phase_rows[{index}].evidence_ref",
            row.get("evidence_ref"),
            rejected,
        )
        _validate_ref(
            f"scored_phase_rows[{index}].blocker_ref",
            row.get("blocker_ref"),
            rejected,
        )

    for phase_id in sorted(REQUIRED_SCORED_PHASE_IDS - seen):
        missing.append(f"scored_phase_rows.{phase_id}")


def _validate_blockers_acknowledged(
    blockers: Mapping[str, Any],
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_BLOCKER_FIELDS:
        if field == "blockers":
            if field not in blockers:
                missing.append(f"blockers_acknowledged.{field}")
        elif _is_blank(blockers.get(field)):
            missing.append(f"blockers_acknowledged.{field}")
    if blockers.get("acknowledged") is not True:
        rejected.append("blockers_acknowledged.acknowledged must be true")
    if not _string_list(blockers.get("blockers")):
        rejected.append("blockers_acknowledged.blockers must be non-empty")
    reviewed_by = str(blockers.get("reviewed_by", "")).strip()
    if reviewer_id and reviewed_by and reviewed_by != reviewer_id:
        rejected.append("blockers_acknowledged.reviewed_by must match reviewer.id")
    _validate_ref(
        "blockers_acknowledged.source_ref",
        blockers.get("source_ref"),
        rejected,
    )


def _validate_score_delta(
    score_delta: Mapping[str, Any],
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_SCORE_DELTA_FIELDS:
        if field not in score_delta:
            missing.append(f"score_delta.{field}")

    delta_from = _int_value(score_delta.get("delta_from"))
    delta_to = _int_value(score_delta.get("delta_to"))
    suggested_score = _int_value(score_delta.get("suggested_local_score_ceiling"))
    official_score = _int_value(score_delta.get("official_bhs_score"))
    reviewed_by = str(score_delta.get("reviewed_by", "")).strip()

    if score_delta.get("phase_id") != PHASE_ID:
        rejected.append("score_delta.phase_id must be PHASE-45")
    if delta_from is None:
        rejected.append("score_delta.delta_from must be an integer")
    if delta_to is None:
        rejected.append("score_delta.delta_to must be an integer")
    elif delta_to >= FULL_SCORE:
        rejected.append("score_delta.delta_to must be below 100")
    if delta_from is not None and delta_to is not None:
        if delta_to < delta_from:
            rejected.append("score_delta.delta_to must not decrease")
        if abs(delta_to - delta_from) > 10:
            rejected.append("score_delta delta must not exceed 10")
    if suggested_score is None:
        rejected.append("score_delta.suggested_local_score_ceiling must be an integer")
    elif suggested_score >= FULL_SCORE:
        rejected.append("score_delta.suggested_local_score_ceiling must be below 100")
    if (
        suggested_score is not None
        and delta_to is not None
        and suggested_score < delta_to
    ):
        rejected.append(
            "score_delta.suggested_local_score_ceiling must not be below delta_to"
        )
    if official_score not in (None, 0):
        rejected.append("score_delta.official_bhs_score must be null or 0")
    if score_delta.get("claimable_100") is not False:
        rejected.append("score_delta.claimable_100 must be false")
    if score_delta.get("score_claimed") is not False:
        rejected.append("score_delta.score_claimed must be false")
    if reviewer_id and reviewed_by and reviewed_by != reviewer_id:
        rejected.append("score_delta.reviewed_by must match reviewer.id")
    _validate_ref("score_delta.rationale_ref", score_delta.get("rationale_ref"), rejected)


def _validate_ledger_refs(
    ledger_refs: Mapping[str, Any],
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_LEDGER_REF_FIELDS:
        if _is_blank(ledger_refs.get(field)):
            missing.append(f"ledger_refs.{field}")

    line = _int_value(ledger_refs.get("ledger_line"))
    reviewer_agent = str(ledger_refs.get("reviewer_agent", "")).strip()

    if line is None or line < 1:
        rejected.append("ledger_refs.ledger_line must be a positive integer")
    if ledger_refs.get("criterion") != "bhs_official":
        rejected.append("ledger_refs.criterion must be bhs_official")
    if reviewer_id and reviewer_agent and reviewer_agent != reviewer_id:
        rejected.append("ledger_refs.reviewer_agent must match reviewer.id")
    _validate_ref(
        "ledger_refs.bhs_ledger_ref",
        ledger_refs.get("bhs_ledger_ref"),
        rejected,
    )
    _validate_ref(
        "ledger_refs.evidence_ref",
        ledger_refs.get("evidence_ref"),
        rejected,
    )
    _validate_ref("ledger_refs.pr_ref", ledger_refs.get("pr_ref"), rejected)


def _validate_named_refs(
    refs: Mapping[str, Any],
    required_fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in required_fields:
        ref = refs.get(field)
        if _is_blank(ref):
            missing.append(f"{prefix}.{field}")
            continue
        _validate_ref(f"{prefix}.{field}", ref, rejected)


def _validate_final_adjudication(
    adjudication: Mapping[str, Any],
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_FINAL_ADJUDICATION_FIELDS:
        if field not in adjudication:
            missing.append(f"final_adjudication.{field}")

    status = str(adjudication.get("status", "")).strip()
    official_score = _int_value(adjudication.get("official_bhs_score"))
    adjudicator_id = str(adjudication.get("adjudicator_id", "")).strip()

    if status and status not in ACCEPTED_FINAL_ADJUDICATION_STATUSES:
        rejected.append(
            "final_adjudication.status must be a nonclaiming shape-only status"
        )
    if _is_claiming_status(status):
        rejected.append("final_adjudication.status must not claim current evidence")
    if reviewer_id and adjudicator_id and adjudicator_id != reviewer_id:
        rejected.append("final_adjudication.adjudicator_id must match reviewer.id")
    if official_score not in (None, 0):
        rejected.append("final_adjudication.official_bhs_score must be null or 0")
    for field in (
        "claimable_100",
        "score_claimed",
        "bhs_100_claimed",
        "review_approved",
        "adjudication_can_raise_score",
    ):
        if adjudication.get(field) is not False:
            rejected.append(f"final_adjudication.{field} must be false")
    _validate_ref(
        "final_adjudication.status_ref",
        adjudication.get("status_ref"),
        rejected,
    )


def _validate_template_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TEMPLATE_SECTION_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    if status not in TEMPLATE_STATUSES:
        rejected.append(
            f"sections.{section_name}.status must be one of "
            f"{sorted(TEMPLATE_STATUSES)}"
        )
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"sections.{section_name}.status must not claim evidence")

    artifact_ref = str(section.get("artifact_ref", "")).strip()
    if artifact_ref and not _is_placeholder_ref(artifact_ref):
        rejected.append(
            f"sections.{section_name}.artifact_ref must be a placeholder, "
            "not evidence"
        )
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must be non-empty"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(f"sections.{section_name}.acceptance_checks must be non-empty")


def _validate_template_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "official_bhs_score",
        "score_claimed",
        "bhs_100_claimed",
        "review_approved",
        "adjudication_can_raise_score",
        "reject_template_as_evidence",
        "reject_score_100",
        "requires_real_independent_review",
        "requires_current_head_range",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")
    if guardrails.get("claimable_100") is not False:
        rejected.append("claimability_guardrails.claimable_100 must be false")
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be null or 0")
    for field in (
        "score_claimed",
        "bhs_100_claimed",
        "review_approved",
        "adjudication_can_raise_score",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in (
        "reject_template_as_evidence",
        "reject_score_100",
        "requires_real_independent_review",
        "requires_current_head_range",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    lowered = text.casefold()
    if not text:
        return
    if _is_placeholder_ref(text):
        _add_rejection(rejected, f"{path} must be a real reference, not a placeholder")
    if "docs/evidence-templates" in lowered or ".template.json" in lowered:
        _add_rejection(rejected, f"{path} must not reference a template as evidence")
    if lowered.startswith("template://") or lowered == "template_non_evidence":
        _add_rejection(rejected, f"{path} must not reference template evidence")


def _reject_recursive_placeholder_refs(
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
            if lowered.endswith("_ref") and isinstance(nested, str):
                _validate_ref(nested_path, nested, rejected)
            _reject_recursive_placeholder_refs(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_placeholder_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_recursive_overclaims(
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
            if lowered in _boolean_claim_keys() and nested is True:
                _add_rejection(rejected, f"{nested_path} must not be true")
            if lowered in _score_claim_keys() and _int_value(nested) == FULL_SCORE:
                _add_rejection(rejected, f"{nested_path} must not be 100")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not claim current evidence",
                )
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_recursive_template_overclaims(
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
            if lowered in _boolean_claim_keys() and nested is True:
                _add_rejection(
                    rejected,
                    f"{nested_path} must not be true in the template",
                )
            if lowered in _score_claim_keys() and _int_value(nested) == FULL_SCORE:
                _add_rejection(
                    rejected,
                    f"{nested_path} must not be 100 in the template",
                )
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not claim current evidence in the template",
                )
            _reject_recursive_template_overclaims(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_template_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_like_keys(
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
            if lowered in FORBIDDEN_SECRET_KEY_TOKENS or any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not appear in adjudication packet data",
                )
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _packet_result(
    *,
    packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    reviewer = _mapping(payload.get("reviewer"))
    authority = _mapping(payload.get("reviewer_authority"))
    blockers = _mapping(payload.get("blockers_acknowledged"))
    score_delta = _mapping(payload.get("score_delta"))
    final_adjudication = _mapping(payload.get("final_adjudication"))
    return ManualScoreAdjudicationPacketResult(
        phase=PHASE_ID,
        scope="manual_score_adjudication_packet_shape_validation",
        artifact_type=ARTIFACT_TYPE,
        schema_version=SCHEMA_VERSION,
        packet_shape_valid=packet_shape_valid,
        shape_only_valid=packet_shape_valid,
        real_independent_adjudication_authenticated=False,
        reviewer_id=str(reviewer.get("id", "")),
        reviewer_role=str(reviewer.get("role", "")),
        reviewer_source=str(reviewer.get("source", "")),
        reviewer_separation=str(reviewer.get("separation", "")),
        reviewer_authority_type=str(authority.get("authority_type", "")),
        reviewed_commit_sha=str(review_subject.get("commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("commit_range", "")),
        final_adjudication_status=str(final_adjudication.get("status", "")),
        acknowledged_blockers=_string_list(blockers.get("blockers")),
        scored_phase_ids=_scored_phase_ids(payload.get("scored_phase_rows")),
        suggested_local_score_ceiling=_int_value(
            score_delta.get("suggested_local_score_ceiling")
        ),
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=(
            phase45_manual_score_adjudication_packet_blockers()
        ),
    ).to_dict()


def _template_result(
    *,
    template_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "manual_score_adjudication_packet_template_validation",
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_manual_review": False,
        "helper_claims_production_or_live_evidence": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase45_manual_score_adjudication_packet_blockers()
        ),
    }




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _scored_phase_ids(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [
        str(item.get("phase_id", "")).strip()
        for item in value
        if isinstance(item, Mapping) and str(item.get("phase_id", "")).strip()
    ]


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


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _is_sha256_digest(value: str) -> bool:
    if not value.startswith("sha256:"):
        return False
    digest = value.removeprefix("sha256:")
    if len(digest) != 64:
        return False
    try:
        int(digest, 16)
    except ValueError:
        return False
    return True


def _is_placeholder_ref(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    if text.startswith("<") and text.endswith(">"):
        return True
    return (
        lowered in BLOCKED_PLACEHOLDER_VALUES
        or lowered.startswith("placeholder://")
        or lowered.startswith("example://")
        or lowered.startswith("todo:")
        or lowered.startswith("tbd:")
    )


def _is_placeholder_or_fake_text(value: str) -> bool:
    lowered = value.strip().casefold()
    if not lowered:
        return True
    if _is_placeholder_ref(value):
        return True
    return lowered.startswith("fake-") or "placeholder" in lowered


def _boolean_claim_keys() -> set[str]:
    return {
        "adjudication_can_raise_score",
        "approved",
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "packet_can_raise_score",
        "review_approved",
        "score_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "delta_to",
        "local_score",
        "official_bhs_score",
        "official_score",
        "product_e2e_score",
        "production_live_score",
        "score",
        "suggested_local_score_ceiling",
    }


def _status_claim_keys() -> set[str]:
    return {"adjudication_status", "evidence_status", "review_status", "status"}


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _add_rejection(rejected: list[str], message: str) -> None:
    if message not in rejected:
        rejected.append(message)
