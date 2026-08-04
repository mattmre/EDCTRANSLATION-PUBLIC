"""PHASE-45 current-head manual score acceptance packet validation.

This module validates local packet shape for a manual score review acceptance
packet bound to the current HEAD and reviewed commit range. It does not
authenticate a human reviewer, execute commands, inspect external systems,
record credentials, update scorecards, or make official BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION


PHASE_ID = "PHASE-45"
ARTIFACT_TYPE = "phase45_manual_score_current_head_acceptance_packet"
TEMPLATE_ARTIFACT_TYPE = (
    "phase45_manual_score_current_head_acceptance_packet_template"
)
SCHEMA_VERSION = "phase45.manual_score_current_head_acceptance_packet.v1"
TEMPLATE_SCHEMA_VERSION = (
    "phase45.manual_score_current_head_acceptance_packet_template.v1"
)
FULL_SCORE = 100

ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_current_head_acceptance_shape_only",
        "synthetic_current_head_acceptance_shape_only",
    }
)
ACCEPTED_REVIEWER_ROLES = frozenset(
    {"external-reviewer", "human-reviewer", "manual-score-reviewer", "tier-b-reviewer"}
)
ACCEPTED_REVIEWER_SOURCES = frozenset(
    {
        "different-model-agent",
        "different-platform-agent",
        "external-review-record",
        "human-independent-reviewer",
        "tier-b-reviewer",
    }
)
ACCEPTED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
)
ACCEPTED_AUTHORITY_TYPES = frozenset(
    {
        "current-head-manual-score-acceptance-authority",
        "external-score-acceptance-authority",
        "tier-b-review-authority",
    }
)
ACCEPTED_DISPROOF_OUTCOMES = frozenset(
    {"blocked", "confirmed_blocker", "failed_to_disprove", "rejected_claim"}
)
ACCEPTED_FINAL_BOUNDARY_STATUSES = frozenset(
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
        "accepted",
        "approved",
        "bhs100",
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
        "dev",
        "development",
        "example",
        "fake",
        "fake-reviewer",
        "fixture",
        "independent-reviewer",
        "local",
        "mock",
        "placeholder",
        "reviewer",
        "same-agent",
        "sample",
        "self",
        "tbd",
        "todo",
        "unknown",
    }
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "api_key",
        "apikey",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "credentials",
        "password",
        "secret",
        "token",
    }
)
SECRET_VALUE_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(password|passwd|pwd)\s*[:=]\s*\S+",
        r"\b(api[_-]?key|secret|token)\s*[:=]\s*[A-Za-z0-9_./+=-]{8,}",
        r"\bauthorization\s*[:=]\s*bearer\s+[A-Za-z0-9._~+/=-]{16,}",
        r"\bbearer\s+[A-Za-z0-9._~+/=-]{16,}",
        r"\bsk-[A-Za-z0-9]{20,}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"REDACTED_TEST_MARKER",
    )
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "evidence_status",
    "review_subject",
    "brutal_honesty_kit",
    "reviewed_score_artifact_refs",
    "reviewer",
    "reviewer_authority",
    "conflict_of_interest",
    "disproof_attempts",
    "command_transcripts",
    "blockers",
    "aggregate_refs",
    "ledger_refs",
    "pr_check_refs",
    "final_boundary",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "commit_sha",
    "commit_range",
    "current_commit_ref",
    "reviewed_range_ref",
)
REQUIRED_REVIEWED_SCORE_ARTIFACT_FIELDS = (
    "artifact_ref",
    "artifact_digest",
    "artifact_reviewed_at",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "reviewer_identity_ref",
    "reviewer_authority_ref",
    "reviewer_separation_ref",
    "scorecard_ref",
    "score_rationale_ref",
    "local_score",
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
    "accepted_for_claim",
)
REQUIRED_REVIEWER_FIELDS = (
    "id",
    "role",
    "source",
    "independent",
    "separation",
    "reviewed_at",
    "identity_ref",
    "authority_ref",
    "separation_ref",
)
REQUIRED_REVIEWER_AUTHORITY_FIELDS = (
    "authority_type",
    "authority_ref",
    "review_policy_ref",
    "scope",
    "granted_by",
    "can_accept_current_head_manual_score",
)
REQUIRED_CONFLICT_FIELDS = (
    "statement",
    "reviewer_has_conflict",
    "implementer_id",
    "source_ref",
)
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
        "current_head_resolution",
        "phase45_current_head_acceptance_packet_tests",
        "pr_body_validator",
        "redaction_and_secret_scan",
        "strict_bhs_run_expected_fail",
    }
)
REQUIRED_BLOCKER_FIELDS = (
    "acknowledged",
    "blockers",
    "source_ref",
    "reviewed_by",
    "unresolved",
)
REQUIRED_AGGREGATE_REF_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_manifest_ref",
    "weakest_phase_ref",
    "aggregate_local_ref",
)
REQUIRED_LEDGER_REF_FIELDS = (
    "bhs_ledger_ref",
    "latest_phase45_ledger_ref",
    "official_score_ledger_ref",
    "reviewer_agent",
    "crc32",
)
REQUIRED_PR_CHECK_REF_FIELDS = (
    "pr_ref",
    "branch_ref",
    "head_sha_ref",
    "required_checks_ref",
    "bhs_run_manifest_ref",
    "check_suite_ref",
)
REQUIRED_FINAL_BOUNDARY_FIELDS = (
    "status",
    "boundary_ref",
    "reviewer_id",
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
    "bhs_100_claimed",
    "review_approved",
    "acceptance_can_raise_score",
    "production_live_claimed",
    "template_used_as_evidence",
)
REQUIRED_TEMPLATE_SECTIONS = (
    "review_subject",
    "reviewed_score_artifact_refs",
    "reviewer",
    "reviewer_authority",
    "conflict_of_interest",
    "disproof_attempts",
    "command_transcripts",
    "blockers",
    "aggregate_refs",
    "ledger_refs",
    "pr_check_refs",
    "final_boundary",
)
REQUIRED_TEMPLATE_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

BHS_100_BLOCKERS = (
    "No real current independent human/Tier-B reviewed score artifact is authenticated locally.",
    "Reviewer identity, authority, and separation require current external proof.",
    "Reviewed score artifact must bind to the current HEAD SHA and reviewed range.",
    "Command transcripts must be real, redacted, current, and reviewer-attested.",
    "Conflict-of-interest and disproof evidence must be independently reviewed.",
    "Remaining blockers must stay unresolved until real score-100 evidence exists.",
    "Aggregate, ledger, PR/check, and strict bhs-run refs must bind to current HEAD.",
    "Templates, local refs, mock/dev refs, and placeholders are not score evidence.",
    "Official BHS, claimable_100, and BHS_100 flags must remain nonclaiming.",
)


@dataclass(frozen=True)
class ManualScoreCurrentHeadAcceptancePacketResult:
    """Structured result for PHASE-45 current-head acceptance validation."""

    phase: str
    scope: str
    artifact_type: str
    schema_version: str
    packet_shape_valid: bool
    shape_only_valid: bool
    real_current_head_manual_score_review_authenticated: bool
    reviewer_id: str
    reviewer_role: str
    reviewer_separation: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    reviewed_artifact_count: int
    final_boundary_status: str
    acknowledged_blockers: list[str]
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase45_manual_score_current_head_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-45 current-head acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "scope": "manual_score_current_head_acceptance_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "authenticates_real_reviewer": False,
        "official_bhs_without_real_current_head_review": 0,
        "claimable_100_without_real_current_head_review": False,
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "review_subject": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
            "reviewed_score_artifact_ref": list(
                REQUIRED_REVIEWED_SCORE_ARTIFACT_FIELDS
            ),
            "reviewer": list(REQUIRED_REVIEWER_FIELDS),
            "reviewer_authority": list(REQUIRED_REVIEWER_AUTHORITY_FIELDS),
            "conflict_of_interest": list(REQUIRED_CONFLICT_FIELDS),
            "disproof_attempt": list(REQUIRED_DISPROOF_ATTEMPT_FIELDS),
            "command_transcript": list(REQUIRED_COMMAND_FIELDS),
            "blockers": list(REQUIRED_BLOCKER_FIELDS),
            "aggregate_refs": list(REQUIRED_AGGREGATE_REF_FIELDS),
            "ledger_refs": list(REQUIRED_LEDGER_REF_FIELDS),
            "pr_check_refs": list(REQUIRED_PR_CHECK_REF_FIELDS),
            "final_boundary": list(REQUIRED_FINAL_BOUNDARY_FIELDS),
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "rejections": [
            "template files or template refs used as evidence",
            "stale or mismatched current HEAD SHA and reviewed commit range",
            "placeholder, local, mock, sample, fixture, localhost, or dev refs",
            "self-review or same-agent reviewer identity",
            "missing reviewer identity, authority, or separation refs",
            "missing reviewed score artifact refs or sha256 digests",
            "raw credential or secret-looking values",
            "official BHS greater than 0",
            "claimable_100 or BHS_100 overclaims",
        ],
        "remaining_blockers_for_bhs_100": (
            phase45_manual_score_current_head_acceptance_packet_blockers()
        ),
    }


def load_manual_score_current_head_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-45 current-head acceptance packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_score_current_head_acceptance_packet(payload, **kwargs)


def load_manual_score_current_head_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the non-evidence PHASE-45 current-head template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_score_current_head_acceptance_packet_template(payload)


def validate_phase45_manual_score_current_head_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Compatibility wrapper for current-head acceptance packet validation."""

    return validate_manual_score_current_head_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )


def validate_manual_score_current_head_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate a current-head acceptance packet as shape-only evidence."""

    if not isinstance(payload, Mapping):
        return _packet_result(
            packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=[
                "manual score current-head acceptance packet must be a JSON object"
            ],
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload or _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("schema_version") == TEMPLATE_SCHEMA_VERSION
        or payload.get("template_only") is True
    ):
        rejected.append("template files must not be used as acceptance evidence")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in acceptance evidence")

    evidence_status = str(payload.get("evidence_status", "")).strip()
    if evidence_status not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be external_current_head_acceptance_shape_only "
            "or synthetic_current_head_acceptance_shape_only"
        )
    if _is_claiming_status(evidence_status):
        rejected.append("evidence_status must not claim current evidence")

    reviewer = _mapping(payload.get("reviewer"))
    reviewer_id = str(reviewer.get("id", "")).strip()

    _validate_review_subject(
        _mapping(payload.get("review_subject")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_bhk_version(
        _mapping(payload.get("brutal_honesty_kit")),
        expected_bhk_version=expected_bhk_version,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewed_score_artifact_refs(
        payload.get("reviewed_score_artifact_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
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
        _mapping(payload.get("reviewer_authority")),
        missing=missing,
        rejected=rejected,
    )
    _validate_conflict_of_interest(
        _mapping(payload.get("conflict_of_interest")),
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_disproof_attempts(
        payload.get("disproof_attempts"),
        missing=missing,
        rejected=rejected,
    )
    _validate_command_transcripts(
        payload.get("command_transcripts"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_blockers(
        _mapping(payload.get("blockers")),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_named_refs(
        _mapping(payload.get("aggregate_refs")),
        REQUIRED_AGGREGATE_REF_FIELDS,
        "aggregate_refs",
        missing=missing,
        rejected=rejected,
    )
    _validate_ledger_refs(
        _mapping(payload.get("ledger_refs")),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_named_refs(
        _mapping(payload.get("pr_check_refs")),
        REQUIRED_PR_CHECK_REF_FIELDS,
        "pr_check_refs",
        missing=missing,
        rejected=rejected,
    )
    _validate_final_boundary(
        _mapping(payload.get("final_boundary")),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _reject_recursive_template_refs(payload, rejected=rejected)
    _reject_recursive_placeholder_values(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_content(payload, rejected=rejected)

    return _packet_result(
        packet_shape_valid=not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
    )


def validate_phase45_manual_score_current_head_acceptance_packet_template(
    payload: Any,
    *,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Compatibility wrapper for PHASE-45 current-head template validation."""

    return validate_manual_score_current_head_acceptance_packet_template(
        payload,
        expected_bhk_version=expected_bhk_version,
    )


def validate_manual_score_current_head_acceptance_packet_template(
    payload: Any,
    *,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate the local template shape without treating it as evidence."""

    if not isinstance(payload, Mapping):
        return _template_result(
            template_shape_valid=False,
            missing=[],
            rejected=[
                "manual score current-head acceptance template must be a JSON object"
            ],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true")
    if _is_claiming_status(payload.get("evidence_status")):
        rejected.append("evidence_status must not claim evidence")

    _validate_bhk_version(
        _mapping(payload.get("brutal_honesty_kit")),
        expected_bhk_version=expected_bhk_version,
        missing=missing,
        rejected=rejected,
    )

    sections = _mapping(payload.get("sections"))
    if not sections:
        missing.append("sections")
    for section_name in REQUIRED_TEMPLATE_SECTIONS:
        section = _mapping(sections.get(section_name))
        if not section:
            missing.append(f"sections.{section_name}")
            continue
        _validate_template_section(
            section_name,
            section,
            missing=missing,
            rejected=rejected,
        )
        validated_sections.append(section_name)

    _validate_template_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _reject_recursive_template_overclaims(payload, rejected=rejected)

    return _template_result(
        template_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase45_manual_score_current_head_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Return a nonclaiming summary for a current-head acceptance packet."""

    validation = validate_manual_score_current_head_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )
    status = "shape_only_valid" if validation["shape_only_valid"] else "rejected"
    return {
        "phase": PHASE_ID,
        "status": status,
        "helper_claims_manual_review": False,
        "helper_claims_production_or_live_evidence": False,
        "real_current_head_manual_score_review_authenticated": False,
        "current_head_acceptance_packet_validation": validation,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase45_manual_score_current_head_acceptance_packet_blockers()
        ),
    }


def phase45_manual_score_current_head_acceptance_packet_blockers() -> list[str]:
    """Return the remaining blockers that keep PHASE-45 below BHS 100."""

    return list(BHS_100_BLOCKERS)


def _validate_review_subject(
    subject: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(subject.get(field)):
            missing.append(f"review_subject.{field}")

    commit_sha = str(subject.get("commit_sha", "")).strip()
    commit_range = str(subject.get("commit_range", "")).strip()
    if not _is_full_sha(current_commit_sha):
        rejected.append("current_commit_sha validation context must be a full SHA")
    if not current_commit_range or ".." not in current_commit_range:
        rejected.append("current_commit_range validation context must be a range")
    if not _is_full_sha(commit_sha):
        rejected.append("review_subject.commit_sha must be a full SHA")
    elif commit_sha != current_commit_sha:
        rejected.append("review_subject.commit_sha does not match current HEAD")
    if commit_range != current_commit_range:
        rejected.append("review_subject.commit_range does not match reviewed range")
    if commit_range and not commit_range.endswith(commit_sha):
        rejected.append("review_subject.commit_range must end at commit_sha")
    _validate_ref("review_subject.current_commit_ref", subject.get("current_commit_ref"), rejected)
    _validate_ref("review_subject.reviewed_range_ref", subject.get("reviewed_range_ref"), rejected)


def _validate_bhk_version(
    kit: Mapping[str, Any],
    *,
    expected_bhk_version: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if _is_blank(kit.get("version")):
        missing.append("brutal_honesty_kit.version")
    if kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")


def _validate_reviewed_score_artifact_refs(
    value: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    refs = value if isinstance(value, list) else []
    if not refs:
        rejected.append("reviewed_score_artifact_refs must be a non-empty list")
        return
    for index, ref_value in enumerate(refs):
        ref = _mapping(ref_value)
        for field in REQUIRED_REVIEWED_SCORE_ARTIFACT_FIELDS:
            if field not in ref or _is_blank(ref.get(field)):
                missing.append(f"reviewed_score_artifact_refs[{index}].{field}")

        if not _is_sha256_digest(str(ref.get("artifact_digest", "")).strip()):
            rejected.append(
                f"reviewed_score_artifact_refs[{index}].artifact_digest "
                "must be sha256:<64 hex>"
            )
        if ref.get("reviewed_commit_sha") != current_commit_sha:
            rejected.append(
                f"reviewed_score_artifact_refs[{index}].reviewed_commit_sha "
                "does not match current HEAD"
            )
        if ref.get("reviewed_commit_range") != current_commit_range:
            rejected.append(
                f"reviewed_score_artifact_refs[{index}].reviewed_commit_range "
                "does not match reviewed range"
            )
        local_score = _int_value(ref.get("local_score"))
        if local_score is None:
            rejected.append(
                f"reviewed_score_artifact_refs[{index}].local_score must be an integer"
            )
        elif local_score >= FULL_SCORE:
            rejected.append(
                f"reviewed_score_artifact_refs[{index}].local_score must be below 100"
            )
        if ref.get("official_bhs_score") not in (None, 0):
            rejected.append(
                f"reviewed_score_artifact_refs[{index}].official_bhs_score "
                "must be null or 0"
            )
        for field in ("claimable_100", "score_claimed", "accepted_for_claim"):
            if ref.get(field) is not False:
                rejected.append(
                    f"reviewed_score_artifact_refs[{index}].{field} must be false"
                )
        for field in (
            "artifact_ref",
            "reviewer_identity_ref",
            "reviewer_authority_ref",
            "reviewer_separation_ref",
            "scorecard_ref",
            "score_rationale_ref",
        ):
            _validate_ref(
                f"reviewed_score_artifact_refs[{index}].{field}",
                ref.get(field),
                rejected,
            )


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
    if reviewer_id == implementer_id:
        rejected.append("reviewer.id must differ from implementer_id")
    if _is_placeholder_or_fake_text(reviewer_id):
        rejected.append("reviewer.id must not be fake, placeholder, local, or mock")
    if reviewer.get("role") not in ACCEPTED_REVIEWER_ROLES:
        rejected.append("reviewer.role is not accepted")
    if reviewer.get("source") not in ACCEPTED_REVIEWER_SOURCES:
        rejected.append("reviewer.source is not accepted")
    if reviewer.get("independent") is not True:
        rejected.append("reviewer.independent must be true")
    if reviewer.get("separation") not in ACCEPTED_REVIEWER_SEPARATIONS:
        rejected.append(
            "reviewer.separation must be different-model, different-platform, "
            "or human-independent-reviewer"
        )
    for field in ("identity_ref", "authority_ref", "separation_ref"):
        _validate_ref(f"reviewer.{field}", reviewer.get(field), rejected)


def _validate_reviewer_authority(
    authority: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEWER_AUTHORITY_FIELDS:
        if _is_blank(authority.get(field)):
            missing.append(f"reviewer_authority.{field}")

    if authority.get("authority_type") not in ACCEPTED_AUTHORITY_TYPES:
        rejected.append("reviewer_authority.authority_type is not accepted")
    scope = _string_list(authority.get("scope"))
    if PHASE_ID not in scope:
        rejected.append("reviewer_authority.scope must include PHASE-45")
    if "current-head-manual-score-review" not in scope:
        rejected.append(
            "reviewer_authority.scope must include current-head-manual-score-review"
        )
    if authority.get("can_accept_current_head_manual_score") is not True:
        rejected.append(
            "reviewer_authority.can_accept_current_head_manual_score must be true"
        )
    for field in ("authority_ref", "review_policy_ref"):
        _validate_ref(f"reviewer_authority.{field}", authority.get(field), rejected)


def _validate_conflict_of_interest(
    conflict: Mapping[str, Any],
    *,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_CONFLICT_FIELDS:
        if _is_blank(conflict.get(field)):
            missing.append(f"conflict_of_interest.{field}")

    statement = str(conflict.get("statement", "")).strip()
    if len(statement) < 40 or "conflict" not in statement.casefold():
        rejected.append(
            "conflict_of_interest.statement must describe independence and conflicts"
        )
    if conflict.get("reviewer_has_conflict") is not False:
        rejected.append("conflict_of_interest.reviewer_has_conflict must be false")
    if conflict.get("implementer_id") != implementer_id:
        rejected.append("conflict_of_interest.implementer_id must match implementer_id")
    _validate_ref("conflict_of_interest.source_ref", conflict.get("source_ref"), rejected)


def _validate_disproof_attempts(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    attempts = value if isinstance(value, list) else []
    if not attempts:
        rejected.append("disproof_attempts must be a non-empty list")
        return
    for index, attempt_value in enumerate(attempts):
        attempt = _mapping(attempt_value)
        for field in REQUIRED_DISPROOF_ATTEMPT_FIELDS:
            if _is_blank(attempt.get(field)):
                missing.append(f"disproof_attempts[{index}].{field}")
        if attempt.get("outcome") not in ACCEPTED_DISPROOF_OUTCOMES:
            rejected.append(f"disproof_attempts[{index}].outcome is not accepted")
        _validate_ref(
            f"disproof_attempts[{index}].evidence_ref",
            attempt.get("evidence_ref"),
            rejected,
        )


def _validate_command_transcripts(
    value: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    commands = value if isinstance(value, list) else []
    if not commands:
        rejected.append("command_transcripts must be a non-empty list")
        return
    seen_names: set[str] = set()
    for index, command_value in enumerate(commands):
        command = _mapping(command_value)
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(command.get(field)):
                missing.append(f"command_transcripts[{index}].{field}")
        name = str(command.get("name", "")).strip()
        seen_names.add(name)
        if name and name not in REQUIRED_COMMAND_NAMES:
            rejected.append(f"command_transcripts[{index}].name is not recognized")
        if not _is_sha256_digest(str(command.get("digest", "")).strip()):
            rejected.append(
                f"command_transcripts[{index}].digest must be sha256:<64 hex>"
            )
        if command.get("redacted") is not True:
            rejected.append(f"command_transcripts[{index}].redacted must be true")
        if command.get("reviewed_by") != reviewer_id:
            rejected.append(
                f"command_transcripts[{index}].reviewed_by must match reviewer.id"
            )
        expected = _int_value(command.get("expected_exit_code"))
        actual = _int_value(command.get("actual_exit_code"))
        if expected is None:
            rejected.append(
                f"command_transcripts[{index}].expected_exit_code must be an integer"
            )
        if actual is None:
            rejected.append(
                f"command_transcripts[{index}].actual_exit_code must be an integer"
            )
        if expected is not None and actual is not None and expected != actual:
            rejected.append(
                f"command_transcripts[{index}].actual_exit_code must equal "
                "expected_exit_code"
            )
        _validate_ref(
            f"command_transcripts[{index}].transcript_ref",
            command.get("transcript_ref"),
            rejected,
        )
    for missing_name in sorted(REQUIRED_COMMAND_NAMES - seen_names):
        missing.append(f"command_transcripts.{missing_name}")


def _validate_blockers(
    blockers: Mapping[str, Any],
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_BLOCKER_FIELDS:
        if _is_blank(blockers.get(field)):
            missing.append(f"blockers.{field}")
    if blockers.get("acknowledged") is not True:
        rejected.append("blockers.acknowledged must be true")
    if not _string_list(blockers.get("blockers")):
        rejected.append("blockers.blockers must be non-empty")
    if blockers.get("reviewed_by") != reviewer_id:
        rejected.append("blockers.reviewed_by must match reviewer.id")
    if blockers.get("unresolved") is not True:
        rejected.append("blockers.unresolved must be true")
    _validate_ref("blockers.source_ref", blockers.get("source_ref"), rejected)


def _validate_ledger_refs(
    refs: Mapping[str, Any],
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_LEDGER_REF_FIELDS:
        if _is_blank(refs.get(field)):
            missing.append(f"ledger_refs.{field}")
    for field in (
        "bhs_ledger_ref",
        "latest_phase45_ledger_ref",
        "official_score_ledger_ref",
    ):
        _validate_ref(f"ledger_refs.{field}", refs.get(field), rejected)
    if refs.get("reviewer_agent") != reviewer_id:
        rejected.append("ledger_refs.reviewer_agent must match reviewer.id")
    if not _is_crc32(str(refs.get("crc32", "")).strip()):
        rejected.append("ledger_refs.crc32 must be 8 hex characters")


def _validate_final_boundary(
    boundary: Mapping[str, Any],
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_FINAL_BOUNDARY_FIELDS:
        if field not in boundary or _is_blank(boundary.get(field)):
            missing.append(f"final_boundary.{field}")

    status = str(boundary.get("status", "")).strip()
    if status and status not in ACCEPTED_FINAL_BOUNDARY_STATUSES:
        rejected.append("final_boundary.status must be a nonclaiming shape-only status")
    if _is_claiming_status(status):
        rejected.append("final_boundary.status must not claim current evidence")
    if boundary.get("reviewer_id") != reviewer_id:
        rejected.append("final_boundary.reviewer_id must match reviewer.id")
    if boundary.get("official_bhs_score") not in (None, 0):
        rejected.append("final_boundary.official_bhs_score must be null or 0")
    for field in (
        "claimable_100",
        "score_claimed",
        "bhs_100_claimed",
        "review_approved",
        "acceptance_can_raise_score",
        "production_live_claimed",
        "template_used_as_evidence",
    ):
        if boundary.get(field) is not False:
            rejected.append(f"final_boundary.{field} must be false")
    _validate_ref("final_boundary.boundary_ref", boundary.get("boundary_ref"), rejected)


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
        rejected.append(f"sections.{section_name}.status must be a template status")
    if _is_claiming_status(status):
        rejected.append(f"sections.{section_name}.status must not claim evidence")
    artifact_ref = str(section.get("artifact_ref", "")).strip()
    if artifact_ref and not _is_placeholder_ref(artifact_ref):
        rejected.append(
            f"sections.{section_name}.artifact_ref must be a placeholder, not evidence"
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
        "acceptance_can_raise_score",
        "production_live_claimed",
        "template_used_as_evidence",
        "reject_template_as_evidence",
        "reject_score_100_overclaim",
        "reject_local_mock_dev_refs",
        "reject_raw_credentials",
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
        "acceptance_can_raise_score",
        "production_live_claimed",
        "template_used_as_evidence",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in (
        "reject_template_as_evidence",
        "reject_score_100_overclaim",
        "reject_local_mock_dev_refs",
        "reject_raw_credentials",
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
        _add_rejection(
            rejected,
            f"{path} must be a real reference, not a placeholder/local/mock/dev ref",
        )
    if (
        "docs/evidence-templates" in lowered
        or ".template.json" in lowered
        or lowered.startswith("template://")
    ):
        _add_rejection(rejected, f"{path} must not reference a template as evidence")


def _reject_recursive_template_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if key_text.casefold().endswith("_ref") and isinstance(nested, str):
                _validate_ref(nested_path, nested, rejected)
            _reject_recursive_template_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_template_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_recursive_placeholder_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            _reject_recursive_placeholder_values(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_placeholder_values(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder_ref(value):
        _add_rejection(
            rejected,
            f"{path} must not be a placeholder/local/mock/dev value",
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
            if lowered in _score_claim_keys():
                score = _int_value(nested)
                if lowered in {"official_bhs_score", "official_score"}:
                    if score is not None and score > 0:
                        _add_rejection(rejected, f"{nested_path} must not be above 0")
                elif score == FULL_SCORE:
                    _add_rejection(rejected, f"{nested_path} must not be 100")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                _add_rejection(rejected, f"{nested_path} must not claim current evidence")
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


def _reject_secret_like_content(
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
            if any(token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not appear in acceptance packet data",
                )
            _reject_secret_like_content(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_content(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            if pattern.search(value):
                _add_rejection(
                    rejected,
                    f"{path} must not contain raw credentials or secret-looking values",
                )
                break


def _packet_result(
    *,
    packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    reviewer = _mapping(payload.get("reviewer"))
    blockers = _mapping(payload.get("blockers"))
    final_boundary = _mapping(payload.get("final_boundary"))
    artifact_refs = payload.get("reviewed_score_artifact_refs")
    return ManualScoreCurrentHeadAcceptancePacketResult(
        phase=PHASE_ID,
        scope="manual_score_current_head_acceptance_shape_validation",
        artifact_type=ARTIFACT_TYPE,
        schema_version=SCHEMA_VERSION,
        packet_shape_valid=packet_shape_valid,
        shape_only_valid=packet_shape_valid,
        real_current_head_manual_score_review_authenticated=False,
        reviewer_id=str(reviewer.get("id", "")),
        reviewer_role=str(reviewer.get("role", "")),
        reviewer_separation=str(reviewer.get("separation", "")),
        reviewed_commit_sha=str(review_subject.get("commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("commit_range", "")),
        reviewed_artifact_count=(
            len(artifact_refs) if isinstance(artifact_refs, list) else 0
        ),
        final_boundary_status=str(final_boundary.get("status", "")),
        acknowledged_blockers=_string_list(blockers.get("blockers")),
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=(
            phase45_manual_score_current_head_acceptance_packet_blockers()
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
        "scope": "manual_score_current_head_acceptance_template_validation",
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "validated_sections": sorted(set(validated_sections)),
        "missing": sorted(set(missing)),
        "rejected": sorted(set(rejected)),
        "helper_claims_manual_review": False,
        "helper_claims_production_or_live_evidence": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase45_manual_score_current_head_acceptance_packet_blockers()
        ),
    }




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


def _is_crc32(value: str) -> bool:
    if len(value) != 8:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _is_placeholder_ref(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    if not text:
        return True
    if text.startswith("<") and text.endswith(">"):
        return True
    local_tokens = (
        "://dev",
        "://fixture",
        "://local",
        "://mock",
        "://sample",
        "127.0.0.1",
        "dev://",
        "fixture://",
        "local://",
        "localhost",
        "mock://",
        "sample://",
    )
    return (
        lowered in BLOCKED_PLACEHOLDER_VALUES
        or lowered.startswith("example://")
        or lowered.startswith("placeholder://")
        or lowered.startswith("tbd:")
        or lowered.startswith("todo:")
        or any(token in lowered for token in local_tokens)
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
        "accepted_for_claim",
        "acceptance_can_raise_score",
        "approved",
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "packet_can_raise_score",
        "production_live_claimed",
        "review_approved",
        "score_claimed",
        "template_used_as_evidence",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "local_score",
        "official_bhs_score",
        "official_score",
        "product_e2e_score",
        "production_live_score",
        "score",
        "suggested_local_score_ceiling",
    }


def _status_claim_keys() -> set[str]:
    return {"acceptance_status", "evidence_status", "review_status", "status"}


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _add_rejection(rejected: list[str], message: str) -> None:
    if message not in rejected:
        rejected.append(message)
