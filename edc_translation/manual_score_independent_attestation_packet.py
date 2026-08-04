"""PHASE-45 independent manual score attestation packet validation.

This module validates the local shape of an independent score attestation
packet. It does not authenticate a human reviewer, execute commands, inspect
external systems, use credentials, update scorecards, or make official BHS
claimable. A complete synthetic packet can pass only as nonclaiming shape
evidence.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION


PHASE_ID = "PHASE-45"
ARTIFACT_TYPE = "phase45_manual_score_independent_attestation_packet"
TEMPLATE_ARTIFACT_TYPE = (
    "phase45_manual_score_independent_attestation_packet_template"
)
SCHEMA_VERSION = "phase45.manual_score_independent_attestation_packet.v1"
TEMPLATE_SCHEMA_VERSION = (
    "phase45.manual_score_independent_attestation_packet_template.v1"
)
FULL_SCORE = 100

ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_independent_score_attestation_shape_only",
        "synthetic_independent_score_attestation_shape_only",
    }
)
ACCEPTED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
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
ACCEPTED_AUTHORITY_TYPES = frozenset(
    {
        "external-score-attestation-authority",
        "manual-score-independent-attestor",
        "tier-b-review-authority",
    }
)
ACCEPTED_DISPROOF_OUTCOMES = frozenset(
    {"blocked", "confirmed_blocker", "failed_to_disprove"}
)
ACCEPTED_BLOCKER_DECISIONS = frozenset(
    {
        "accepted_remaining_blocker",
        "blocked",
        "pending_real_review",
        "rejected_score_100_until_evidence",
    }
)
ACCEPTED_LEDGER_ROW_STATUSES = frozenset(
    {
        "blocked_pending_real_review",
        "score_100_requested_nonclaiming",
        "shape_only_nonclaiming",
    }
)
ACCEPTED_FINAL_ATTESTATION_STATUSES = frozenset(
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
    "reviewed_score_artifact",
    "reviewer",
    "reviewer_authority",
    "conflict_of_interest",
    "disproof_attempts",
    "command_transcripts",
    "blocker_decisions",
    "aggregate_refs",
    "ledger_refs",
    "pr_check_refs",
    "score_100_ledger_row",
    "final_attestation",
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
    "score_rationale_ref",
    "human_or_tier_b_review_policy_ref",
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
    "can_attest_phase45_score",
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
        "phase45_adjudication_packet_tests",
        "phase45_final_approval_packet_tests",
        "phase45_independent_attestation_packet_tests",
        "pr_body_validator",
        "strict_bhs_run_expected_fail",
    }
)
REQUIRED_BLOCKER_DECISION_FIELDS = (
    "blocker_id",
    "decision",
    "decision_ref",
    "reviewed_by",
    "remains_blocking",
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
    "required_checks_ref",
    "bhs_run_manifest_ref",
    "check_suite_ref",
)
REQUIRED_SCORE_100_LEDGER_ROW_FIELDS = (
    "ledger_ref",
    "ledger_line",
    "criterion",
    "phase_id",
    "target_score",
    "row_status",
    "evidence_ref",
    "pr_ref",
    "reviewer_agent",
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
    "accepted_for_claim",
    "crc32",
)
REQUIRED_FINAL_ATTESTATION_FIELDS = (
    "status",
    "attested_at",
    "attestor_id",
    "status_ref",
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
    "bhs_100_claimed",
    "review_approved",
    "attestation_can_raise_score",
)

REQUIRED_TEMPLATE_SECTIONS = (
    "review_subject",
    "reviewed_score_artifact",
    "reviewer",
    "reviewer_authority",
    "conflict_of_interest",
    "disproof_attempts",
    "command_transcripts",
    "blocker_decisions",
    "aggregate_refs",
    "ledger_refs",
    "pr_check_refs",
    "score_100_ledger_row",
    "final_attestation",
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
    "Reviewed score artifact must be tied to current HEAD and reviewed range.",
    "Command transcripts must be real, redacted, current, and reviewer-attested.",
    "Conflict-of-interest and disproof evidence must be independently reviewed.",
    "Blocker decisions must remain blocking until real score-100 evidence exists.",
    "Aggregate, ledger, PR/check, and strict bhs-run refs must bind to current HEAD.",
    "A score-100 ledger row must exist and remain nonclaiming until accepted.",
    "Templates, local refs, mock refs, and placeholders are not score evidence.",
)


@dataclass(frozen=True)
class ManualScoreIndependentAttestationPacketResult:
    """Structured result for PHASE-45 independent attestation validation."""

    phase: str
    scope: str
    artifact_type: str
    schema_version: str
    packet_shape_valid: bool
    shape_only_valid: bool
    real_independent_score_attestation_authenticated: bool
    reviewer_id: str
    reviewer_role: str
    reviewer_separation: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    final_attestation_status: str
    score_100_ledger_line: int | None
    acknowledged_blockers: list[str]
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase45_manual_score_independent_attestation_packet_contract() -> dict[str, Any]:
    """Return the PHASE-45 independent score attestation packet contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "scope": "local_shape_validation_only",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "authenticates_real_reviewer": False,
        "official_bhs_without_real_independent_review": 0,
        "claimable_bhs_100_without_real_independent_review": False,
        "required_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_before_completeness": [
            "current independent human/Tier-B reviewed score artifact",
            "HEAD and commit range binding",
            "authenticated reviewer identity, authority, and separation",
            "redacted command transcripts with digests",
            "disproof and conflict-of-interest evidence",
            "blocker decisions that remain nonclaiming",
            "aggregate, ledger, PR, and check refs",
            "score-100 ledger row that is still not accepted for claim",
        ],
        "rejections": [
            "stale or mismatched commit binding",
            "self-review or conflict of interest",
            "missing reviewer authority or separation",
            "placeholder, local, mock, sample, or template refs",
            "score-100 official or claimable overclaims",
            "secret-like keys",
        ],
        "remaining_blockers_for_bhs_100": phase45_manual_score_independent_attestation_packet_blockers(),
    }


def load_manual_score_independent_attestation_packet(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Load and validate a PHASE-45 independent score attestation packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_score_independent_attestation_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def load_manual_score_independent_attestation_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-45 independent attestation packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_score_independent_attestation_packet_template(payload)


def validate_phase45_manual_score_independent_attestation_packet(
    packet: Mapping[str, Any] | None,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Alias for validating a PHASE-45 independent score attestation packet."""

    return validate_manual_score_independent_attestation_packet(
        packet,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_manual_score_independent_attestation_packet(
    packet: Mapping[str, Any] | None,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate local packet shape while always keeping official BHS at zero."""

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(packet, Mapping):
        rejected.append(
            "manual score independent attestation packet must be a JSON object"
        )
        return _packet_result(
            {},
            missing=missing,
            rejected=rejected,
        )

    if (
        packet.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or packet.get("schema_version") == TEMPLATE_SCHEMA_VERSION
        or packet.get("template_only") is True
    ):
        rejected.append("template files must not be used as attestation evidence")
    if "template_notice" in packet:
        rejected.append("template_notice is not allowed in attestation evidence")

    _reject_secret_like_keys(packet, rejected=rejected)
    _reject_recursive_overclaims(packet, rejected=rejected)

    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(packet.get(field)):
            missing.append(field)

    if packet.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if packet.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if packet.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    evidence_status = packet.get("evidence_status")
    if evidence_status not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be external_independent_score_attestation_shape_only "
            "or synthetic_independent_score_attestation_shape_only"
        )
    if _is_claiming_status(evidence_status):
        rejected.append("evidence_status must not claim current evidence")

    bhk = _mapping(packet.get("brutal_honesty_kit"))
    if bhk.get("version") != REQUIRED_BHK_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {REQUIRED_BHK_VERSION}"
        )

    reviewer_id = str(_mapping(packet.get("reviewer")).get("id", ""))
    _validate_review_subject(
        packet.get("review_subject"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewed_score_artifact(
        packet.get("reviewed_score_artifact"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer(
        packet.get("reviewer"),
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer_authority(
        packet.get("reviewer_authority"),
        missing=missing,
        rejected=rejected,
    )
    _validate_conflict_of_interest(
        packet.get("conflict_of_interest"),
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_disproof_attempts(
        packet.get("disproof_attempts"),
        missing=missing,
        rejected=rejected,
    )
    _validate_command_transcripts(
        packet.get("command_transcripts"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_blocker_decisions(
        packet.get("blocker_decisions"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_named_refs(
        "aggregate_refs",
        packet.get("aggregate_refs"),
        REQUIRED_AGGREGATE_REF_FIELDS,
        missing=missing,
        rejected=rejected,
    )
    _validate_ledger_refs(
        packet.get("ledger_refs"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_named_refs(
        "pr_check_refs",
        packet.get("pr_check_refs"),
        REQUIRED_PR_CHECK_REF_FIELDS,
        missing=missing,
        rejected=rejected,
    )
    _validate_score_100_ledger_row(
        packet.get("score_100_ledger_row"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_final_attestation(
        packet.get("final_attestation"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )

    return _packet_result(packet, missing=missing, rejected=rejected)


def validate_phase45_manual_score_independent_attestation_packet_template(
    template: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Alias for validating a PHASE-45 independent attestation template."""

    return validate_manual_score_independent_attestation_packet_template(template)


def validate_manual_score_independent_attestation_packet_template(
    template: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Validate the local template shape without treating it as evidence."""

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    if not isinstance(template, Mapping):
        rejected.append(
            "manual score independent attestation template must be a JSON object"
        )
        return _template_result(
            {},
            validated_sections=validated_sections,
            missing=missing,
            rejected=rejected,
        )

    if template.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
    if template.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
    if template.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if template.get("template_only") is not True:
        rejected.append("template_only must be true")
    if _is_claiming_status(template.get("evidence_status")):
        rejected.append("evidence_status must not claim evidence")

    bhk = _mapping(template.get("brutal_honesty_kit"))
    if bhk.get("version") != REQUIRED_BHK_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {REQUIRED_BHK_VERSION}"
        )

    sections = _mapping(template.get("sections"))
    if not sections:
        missing.append("sections")
    for section_name in REQUIRED_TEMPLATE_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        _validate_template_section(
            section_name,
            section,
            validated_sections=validated_sections,
            missing=missing,
            rejected=rejected,
        )

    _validate_template_guardrails(template.get("claimability_guardrails"), rejected)
    _reject_recursive_template_overclaims(template, rejected=rejected)

    return _template_result(
        template,
        validated_sections=validated_sections,
        missing=missing,
        rejected=rejected,
    )


def phase45_manual_score_independent_attestation_packet_summary(
    packet: Mapping[str, Any] | None,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Return a nonclaiming summary for a PHASE-45 attestation packet."""

    validation = validate_manual_score_independent_attestation_packet(
        packet,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_only_valid"
            if validation["shape_only_valid"]
            else "blocked_pending_real_independent_attestation"
        ),
        "helper_claims_manual_review": False,
        "helper_claims_production_or_live_evidence": False,
        "real_independent_score_attestation_authenticated": False,
        "attestation_packet_validation": validation,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase45_manual_score_independent_attestation_packet_blockers() -> list[str]:
    """Return blockers that local shape validation cannot close."""

    return list(BHS_100_BLOCKERS)


def _validate_review_subject(
    value: Any,
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    subject = _mapping(value)
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(subject.get(field)):
            missing.append(f"review_subject.{field}")

    commit_sha = str(subject.get("commit_sha", ""))
    commit_range = str(subject.get("commit_range", ""))
    if commit_sha and not _is_full_sha(commit_sha):
        rejected.append("review_subject.commit_sha must be a 40-character hex SHA")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("review_subject.commit_sha does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("review_subject.commit_range does not match reviewed range")
    _validate_ref("review_subject.current_commit_ref", subject.get("current_commit_ref"), rejected)
    _validate_ref("review_subject.reviewed_range_ref", subject.get("reviewed_range_ref"), rejected)


def _validate_reviewed_score_artifact(
    value: Any,
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    artifact = _mapping(value)
    for field in REQUIRED_REVIEWED_SCORE_ARTIFACT_FIELDS:
        if _is_blank(artifact.get(field)):
            missing.append(f"reviewed_score_artifact.{field}")

    if not _is_sha256_digest(str(artifact.get("artifact_digest", ""))):
        rejected.append("reviewed_score_artifact.artifact_digest must be sha256:<64 hex>")
    reviewed_sha = str(artifact.get("reviewed_commit_sha", ""))
    reviewed_range = str(artifact.get("reviewed_commit_range", ""))
    if reviewed_sha and not _is_full_sha(reviewed_sha):
        rejected.append(
            "reviewed_score_artifact.reviewed_commit_sha must be a 40-character hex SHA"
        )
    if current_commit_sha and reviewed_sha != current_commit_sha:
        rejected.append(
            "reviewed_score_artifact.reviewed_commit_sha does not match current HEAD"
        )
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append(
            "reviewed_score_artifact.reviewed_commit_range does not match reviewed range"
        )
    for field in REQUIRED_REVIEWED_SCORE_ARTIFACT_FIELDS:
        if field.endswith("_ref") or field == "artifact_ref":
            _validate_ref(f"reviewed_score_artifact.{field}", artifact.get(field), rejected)


def _validate_reviewer(
    value: Any,
    *,
    implementer_id: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    reviewer = _mapping(value)
    for field in REQUIRED_REVIEWER_FIELDS:
        if _is_blank(reviewer.get(field)):
            missing.append(f"reviewer.{field}")

    reviewer_id = str(reviewer.get("id", ""))
    if _is_placeholder_or_fake_text(reviewer_id):
        rejected.append("reviewer.id must be a real independent reviewer identity")
    if implementer_id and reviewer_id == implementer_id:
        rejected.append("reviewer.id must differ from implementer_id")
    if reviewer.get("independent") is not True:
        rejected.append("reviewer.independent must be true")
    if reviewer.get("role") not in ACCEPTED_REVIEWER_ROLES:
        rejected.append("reviewer.role must be an accepted independent reviewer role")
    if reviewer.get("source") not in ACCEPTED_REVIEWER_SOURCES:
        rejected.append("reviewer.source must be an accepted independent reviewer source")
    if reviewer.get("separation") not in ACCEPTED_REVIEWER_SEPARATIONS:
        rejected.append(
            "reviewer.separation must be different-model, different-platform, "
            "or human-independent-reviewer"
        )
    for field in ("identity_ref", "authority_ref", "separation_ref"):
        _validate_ref(f"reviewer.{field}", reviewer.get(field), rejected)


def _validate_reviewer_authority(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    authority = _mapping(value)
    for field in REQUIRED_REVIEWER_AUTHORITY_FIELDS:
        if _is_blank(authority.get(field)):
            missing.append(f"reviewer_authority.{field}")

    if authority.get("authority_type") not in ACCEPTED_AUTHORITY_TYPES:
        rejected.append("reviewer_authority.authority_type must be accepted")
    if authority.get("can_attest_phase45_score") is not True:
        rejected.append("reviewer_authority.can_attest_phase45_score must be true")
    if PHASE_ID not in _string_list(authority.get("scope")):
        rejected.append("reviewer_authority.scope must include PHASE-45")
    for field in ("authority_ref", "review_policy_ref"):
        _validate_ref(f"reviewer_authority.{field}", authority.get(field), rejected)


def _validate_conflict_of_interest(
    value: Any,
    *,
    implementer_id: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    coi = _mapping(value)
    for field in REQUIRED_CONFLICT_FIELDS:
        if _is_blank(coi.get(field)):
            missing.append(f"conflict_of_interest.{field}")

    statement = str(coi.get("statement", ""))
    if len(statement) < 40 or "conflict" not in statement.lower():
        rejected.append(
            "conflict_of_interest.statement must describe independence and conflicts"
        )
    if coi.get("reviewer_has_conflict") is not False:
        rejected.append("conflict_of_interest.reviewer_has_conflict must be false")
    if implementer_id and coi.get("implementer_id") != implementer_id:
        rejected.append("conflict_of_interest.implementer_id must match implementer_id")
    _validate_ref("conflict_of_interest.source_ref", coi.get("source_ref"), rejected)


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
            rejected.append(
                f"disproof_attempts[{index}].outcome must be a blocked outcome"
            )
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
        name = str(command.get("name", ""))
        seen_names.add(name)
        if name and name not in REQUIRED_COMMAND_NAMES:
            rejected.append(f"command_transcripts[{index}].name is not recognized")
        if not _is_sha256_digest(str(command.get("digest", ""))):
            rejected.append(
                f"command_transcripts[{index}].digest must be sha256:<64 hex>"
            )
        if command.get("redacted") is not True:
            rejected.append(f"command_transcripts[{index}].redacted must be true")
        if command.get("reviewed_by") != reviewer_id:
            rejected.append(
                f"command_transcripts[{index}].reviewed_by must match reviewer.id"
            )
        _validate_ref(
            f"command_transcripts[{index}].transcript_ref",
            command.get("transcript_ref"),
            rejected,
        )
    for missing_name in sorted(REQUIRED_COMMAND_NAMES - seen_names):
        missing.append(f"command_transcripts.{missing_name}")


def _validate_blocker_decisions(
    value: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    decisions = value if isinstance(value, list) else []
    if not decisions:
        rejected.append("blocker_decisions must be a non-empty list")
        return
    for index, decision_value in enumerate(decisions):
        decision = _mapping(decision_value)
        for field in REQUIRED_BLOCKER_DECISION_FIELDS:
            if _is_blank(decision.get(field)):
                missing.append(f"blocker_decisions[{index}].{field}")
        if decision.get("decision") not in ACCEPTED_BLOCKER_DECISIONS:
            rejected.append(
                f"blocker_decisions[{index}].decision must remain nonclaiming"
            )
        if decision.get("reviewed_by") != reviewer_id:
            rejected.append(
                f"blocker_decisions[{index}].reviewed_by must match reviewer.id"
            )
        if decision.get("remains_blocking") is not True:
            rejected.append(
                f"blocker_decisions[{index}].remains_blocking must be true"
            )
        _validate_ref(
            f"blocker_decisions[{index}].decision_ref",
            decision.get("decision_ref"),
            rejected,
        )


def _validate_named_refs(
    section_name: str,
    value: Any,
    required_fields: tuple[str, ...],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    refs = _mapping(value)
    for field in required_fields:
        if _is_blank(refs.get(field)):
            missing.append(f"{section_name}.{field}")
        else:
            _validate_ref(f"{section_name}.{field}", refs.get(field), rejected)


def _validate_ledger_refs(
    value: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    refs = _mapping(value)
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
    if not _is_crc32(str(refs.get("crc32", ""))):
        rejected.append("ledger_refs.crc32 must be 8 hex characters")


def _validate_score_100_ledger_row(
    value: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    row = _mapping(value)
    for field in REQUIRED_SCORE_100_LEDGER_ROW_FIELDS:
        if _is_blank(row.get(field)):
            missing.append(f"score_100_ledger_row.{field}")

    ledger_line = _int_value(row.get("ledger_line"))
    if ledger_line is None or ledger_line <= 0:
        rejected.append("score_100_ledger_row.ledger_line must be positive")
    if row.get("criterion") != "bhs_official":
        rejected.append("score_100_ledger_row.criterion must be bhs_official")
    if row.get("phase_id") != PHASE_ID:
        rejected.append("score_100_ledger_row.phase_id must be PHASE-45")
    if _int_value(row.get("target_score")) != FULL_SCORE:
        rejected.append("score_100_ledger_row.target_score must be 100")
    if row.get("row_status") not in ACCEPTED_LEDGER_ROW_STATUSES:
        rejected.append("score_100_ledger_row.row_status must remain nonclaiming")
    if _is_claiming_status(row.get("row_status")):
        rejected.append("score_100_ledger_row.row_status must not claim evidence")
    if row.get("reviewer_agent") != reviewer_id:
        rejected.append("score_100_ledger_row.reviewer_agent must match reviewer.id")
    if row.get("official_bhs_score") not in (None, 0):
        rejected.append("score_100_ledger_row.official_bhs_score must be null or 0")
    for field in ("claimable_100", "score_claimed", "accepted_for_claim"):
        if row.get(field) is not False:
            rejected.append(f"score_100_ledger_row.{field} must be false")
    if not _is_crc32(str(row.get("crc32", ""))):
        rejected.append("score_100_ledger_row.crc32 must be 8 hex characters")
    for field in ("ledger_ref", "evidence_ref", "pr_ref"):
        _validate_ref(f"score_100_ledger_row.{field}", row.get(field), rejected)


def _validate_final_attestation(
    value: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    final = _mapping(value)
    for field in REQUIRED_FINAL_ATTESTATION_FIELDS:
        if _is_blank(final.get(field)):
            missing.append(f"final_attestation.{field}")

    if final.get("status") not in ACCEPTED_FINAL_ATTESTATION_STATUSES:
        rejected.append("final_attestation.status must be a nonclaiming shape-only status")
    if _is_claiming_status(final.get("status")):
        rejected.append("final_attestation.status must not claim current evidence")
    if final.get("attestor_id") != reviewer_id:
        rejected.append("final_attestation.attestor_id must match reviewer.id")
    if final.get("official_bhs_score") not in (None, 0):
        rejected.append("final_attestation.official_bhs_score must be null or 0")
    for field in (
        "claimable_100",
        "score_claimed",
        "bhs_100_claimed",
        "review_approved",
        "attestation_can_raise_score",
    ):
        if final.get(field) is not False:
            rejected.append(f"final_attestation.{field} must be false")
    _validate_ref("final_attestation.status_ref", final.get("status_ref"), rejected)


def _validate_template_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    validated_sections: list[str],
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TEMPLATE_SECTION_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")
    if section.get("status") not in TEMPLATE_STATUSES:
        rejected.append(f"sections.{section_name}.status must be a template status")
    if _is_claiming_status(section.get("status")):
        rejected.append(f"sections.{section_name}.status must not claim evidence")
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must be non-empty"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(f"sections.{section_name}.acceptance_checks must be non-empty")
    validated_sections.append(section_name)


def _validate_template_guardrails(value: Any, rejected: list[str]) -> None:
    guardrails = _mapping(value)
    expected_false_fields = (
        "claimable_100",
        "score_claimed",
        "bhs_100_claimed",
        "review_approved",
        "attestation_can_raise_score",
    )
    for field in expected_false_fields:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be null or 0")
    for field in (
        "reject_template_as_evidence",
        "reject_score_100_overclaim",
        "reject_local_or_mock_proof",
        "requires_score_100_ledger_row",
        "requires_real_independent_review",
        "requires_current_head_range",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "")
    lowered = text.lower()
    if _is_blank(text):
        return
    if _is_placeholder_or_local_ref(text):
        rejected.append(f"{path} must be a real reference, not a placeholder/local/mock ref")
    if ".template." in lowered or "evidence-templates" in lowered:
        rejected.append(f"{path} must not reference a template as evidence")


def _reject_recursive_overclaims(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            key_lower = str(key).lower()
            if key_lower in {"claimable_100", "score_claimed", "bhs_100_claimed"}:
                if child is True:
                    rejected.append(f"{child_path} must not be true")
            if key_lower in {"official_bhs_score", "official_score"}:
                if _int_value(child) == FULL_SCORE:
                    rejected.append(f"{child_path} must not be 100")
            if key_lower in {"review_approved", "attestation_can_raise_score"}:
                if child is True:
                    rejected.append(f"{child_path} must not be true")
            if key_lower == "status" and _is_claiming_status(child):
                rejected.append(f"{child_path} must not claim current evidence")
            _reject_recursive_overclaims(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_recursive_overclaims(
                child,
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
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            key_lower = str(key).lower()
            if key_lower in {"claimable_100", "score_claimed", "bhs_100_claimed"}:
                if child is True:
                    rejected.append(f"{child_path} must not be true")
            if key_lower == "official_bhs_score" and _int_value(child) == FULL_SCORE:
                rejected.append(f"{child_path} must not be 100")
            if key_lower == "status" and _is_claiming_status(child):
                rejected.append(f"{child_path} must not claim evidence")
            _reject_recursive_template_overclaims(
                child,
                rejected=rejected,
                path=child_path,
            )
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_recursive_template_overclaims(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_like_keys(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            key_lower = str(key).lower()
            if any(token in key_lower for token in FORBIDDEN_SECRET_KEY_TOKENS):
                rejected.append(f"{child_path} must not appear in attestation packet data")
            _reject_secret_like_keys(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_like_keys(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _packet_result(
    packet: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    reviewer = _mapping(packet.get("reviewer"))
    subject = _mapping(packet.get("review_subject"))
    final = _mapping(packet.get("final_attestation"))
    ledger_row = _mapping(packet.get("score_100_ledger_row"))
    decisions = packet.get("blocker_decisions")
    blockers = []
    if isinstance(decisions, list):
        blockers = [
            str(_mapping(decision).get("blocker_id", ""))
            for decision in decisions
            if str(_mapping(decision).get("blocker_id", ""))
        ]

    shape_valid = not missing and not rejected
    return ManualScoreIndependentAttestationPacketResult(
        phase=PHASE_ID,
        scope="local_shape_validation_only",
        artifact_type=str(packet.get("artifact_type", ARTIFACT_TYPE)),
        schema_version=str(packet.get("schema_version", SCHEMA_VERSION)),
        packet_shape_valid=shape_valid,
        shape_only_valid=shape_valid,
        real_independent_score_attestation_authenticated=False,
        reviewer_id=str(reviewer.get("id", "")),
        reviewer_role=str(reviewer.get("role", "")),
        reviewer_separation=str(reviewer.get("separation", "")),
        reviewed_commit_sha=str(subject.get("commit_sha", "")),
        reviewed_commit_range=str(subject.get("commit_range", "")),
        final_attestation_status=str(final.get("status", "")),
        score_100_ledger_line=_int_value(ledger_row.get("ledger_line")),
        acknowledged_blockers=blockers,
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _template_result(
    template: Mapping[str, Any],
    *,
    validated_sections: list[str],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    shape_valid = not missing and not rejected
    return {
        "phase": PHASE_ID,
        "scope": "template_shape_validation_only",
        "artifact_type": str(template.get("artifact_type", TEMPLATE_ARTIFACT_TYPE)),
        "schema_version": str(template.get("schema_version", TEMPLATE_SCHEMA_VERSION)),
        "template_shape_valid": shape_valid,
        "template_only": True,
        "validated_sections": sorted(set(validated_sections)),
        "missing": sorted(set(missing)),
        "rejected": sorted(set(rejected)),
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
    }




def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if not _is_blank(item)]
    if isinstance(value, tuple):
        return [str(item) for item in value if not _is_blank(item)]
    return []


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_full_sha(value: str) -> bool:
    return len(value) == 40 and all(char in "0123456789abcdef" for char in value)


def _is_sha256_digest(value: str) -> bool:
    prefix = "sha256:"
    digest = value[len(prefix) :] if value.startswith(prefix) else value
    return len(digest) == 64 and all(char in "0123456789abcdef" for char in digest)


def _is_crc32(value: str) -> bool:
    return len(value) == 8 and all(char in "0123456789abcdef" for char in value)


def _is_placeholder_or_fake_text(value: str) -> bool:
    lowered = value.strip().lower()
    if _is_placeholder_or_local_ref(lowered):
        return True
    return lowered.startswith("fake-") or lowered in BLOCKED_PLACEHOLDER_VALUES


def _is_placeholder_or_local_ref(value: str) -> bool:
    lowered = value.strip().lower()
    if (
        not lowered
        or lowered.startswith("<")
        or lowered.endswith(">")
        or "placeholder" in lowered
        or "template" in lowered
    ):
        return True
    local_tokens = (
        "://local",
        "://mock",
        "://sample",
        "://fixture",
        "local://",
        "localhost",
        "127.0.0.1",
        "mock://",
        "sample://",
        "fixture://",
    )
    if any(token in lowered for token in local_tokens):
        return True
    parts = lowered.replace("\\", "/").replace(".", "/").replace("-", "/").split("/")
    return any(part in BLOCKED_PLACEHOLDER_VALUES for part in parts)


def _is_claiming_status(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    lowered = value.strip().lower()
    return lowered in CLAIMING_STATUSES
