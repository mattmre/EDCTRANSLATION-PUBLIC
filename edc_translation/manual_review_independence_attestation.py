"""PHASE-45 manual review independence attestation validation.

This module validates the shape of an independence attestation for manual
reviewed score evidence. It never authenticates a reviewer, runs commands,
uses credentials, or raises official BHS. A complete supplied shape can pass as
shape-only evidence while remaining nonclaimable.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION


PHASE_ID = "PHASE-45"
ARTIFACT_TYPE = "phase45_manual_review_independence_attestation"
TEMPLATE_ARTIFACT_TYPE = "phase45_manual_review_independence_attestation_template"
SCHEMA_VERSION = "phase45.manual_review_independence_attestation.v1"
TEMPLATE_SCHEMA_VERSION = "phase45.manual_review_independence_attestation_template.v1"
FULL_SCORE = 100

ACCEPTED_ATTESTATION_EVIDENCE_STATUSES = frozenset(
    {
        "external_independence_attestation_shape_only",
        "synthetic_independence_shape_only",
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
BLOCKED_PLACEHOLDER_VALUES = frozenset(
    {"fake", "independent-reviewer", "reviewer", "self", "tbd", "todo", "unknown"}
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
    "evidence_refs",
    "command_transcript_refs",
    "disproof_attempts",
    "conflict_of_interest",
    "blockers_acknowledged",
    "ledger_delta_linkage",
    "score_claim_boundaries",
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
REQUIRED_EVIDENCE_REF_FIELDS = (
    "manual_review_contract_ref",
    "manual_score_artifact_ref",
    "manual_score_review_package_ref",
    "aggregate_breakdown_ref",
    "bhs_ledger_ref",
    "strict_bhs_run_manifest_ref",
    "phase_scorecard_ref",
)
REQUIRED_COMMAND_FIELDS = (
    "name",
    "command",
    "transcript_ref",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "aggregate_breakdown_validator",
        "bhs_ledger_validator",
        "phase30_manual_review_contract_tests",
        "phase45_independence_attestation_tests",
        "phase45_manual_score_artifact_tests",
        "phase45_manual_score_review_package_tests",
        "strict_bhs_run_expected_fail",
    }
)
REQUIRED_DISPROOF_ATTEMPT_FIELDS = (
    "claim_checked",
    "method",
    "evidence_ref",
    "outcome",
)
ACCEPTED_DISPROOF_OUTCOMES = frozenset(
    {"blocked", "confirmed_blocker", "failed_to_disprove"}
)
REQUIRED_CONFLICT_FIELDS = ("statement", "reviewer_has_conflict", "source_ref")
REQUIRED_BLOCKER_FIELDS = ("acknowledged", "blockers", "source_ref")
REQUIRED_LEDGER_DELTA_FIELDS = (
    "path",
    "line",
    "criterion",
    "delta_from",
    "delta_to",
    "evidence_ref",
    "pr_ref",
    "reviewer_agent",
    "crc32",
)
REQUIRED_SCORE_BOUNDARY_FIELDS = (
    "current_scorecard_phase45_score",
    "suggested_local_score_ceiling",
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
    "bhs_100_claimed",
    "review_approved",
    "attestation_can_raise_score",
)

REQUIRED_TEMPLATE_SECTIONS = (
    "review_subject",
    "reviewer",
    "evidence_refs",
    "command_transcript_refs",
    "disproof_attempts",
    "conflict_of_interest",
    "blockers_acknowledged",
    "ledger_delta_linkage",
    "score_claim_boundaries",
)
REQUIRED_TEMPLATE_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

BHS_100_BLOCKERS = (
    "No real current independent human/Tier-B review is authenticated locally.",
    "Reviewer identity, role, source, and separation still require real evidence.",
    "Current HEAD and reviewed range must be checked by a real independent reviewer.",
    "Command transcript refs must come from real redacted executions.",
    "Disproof attempts and conflict-of-interest statements must be reviewed.",
    "Known PHASE-30 and PHASE-45 blockers must remain acknowledged.",
    "Ledger delta linkage must be reviewed and must not claim score 100.",
    "Templates and local shape validation must not be used as BHS 100 evidence.",
)


@dataclass(frozen=True)
class ManualReviewIndependenceAttestationResult:
    """Structured result for PHASE-45 independence attestation validation."""

    phase: str
    scope: str
    artifact_type: str
    schema_version: str
    attestation_shape_valid: bool
    shape_only_valid: bool
    real_independent_review_authenticated: bool
    reviewer_id: str
    reviewer_role: str
    reviewer_source: str
    reviewer_separation: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    acknowledged_blockers: list[str]
    suggested_local_score_ceiling: int | None
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase45_manual_review_independence_attestation_contract() -> dict[str, Any]:
    """Return the PHASE-45 independence attestation contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "scope": "manual_review_independence_attestation_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "authenticates_real_reviewer": False,
        "official_bhs_without_real_independent_review": 0,
        "claimable_bhs_100_without_real_independent_review": False,
        "accepted_attestation_evidence_statuses": sorted(
            ACCEPTED_ATTESTATION_EVIDENCE_STATUSES
        ),
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "review_subject": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
            "reviewer": list(REQUIRED_REVIEWER_FIELDS),
            "evidence_refs": list(REQUIRED_EVIDENCE_REF_FIELDS),
            "command_transcript": list(REQUIRED_COMMAND_FIELDS),
            "disproof_attempt": list(REQUIRED_DISPROOF_ATTEMPT_FIELDS),
            "conflict_of_interest": list(REQUIRED_CONFLICT_FIELDS),
            "blockers_acknowledged": list(REQUIRED_BLOCKER_FIELDS),
            "ledger_delta_linkage": list(REQUIRED_LEDGER_DELTA_FIELDS),
            "score_claim_boundaries": list(REQUIRED_SCORE_BOUNDARY_FIELDS),
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "accepted_reviewer_separations": sorted(ACCEPTED_REVIEWER_SEPARATIONS),
        "accepted_reviewer_roles": sorted(ACCEPTED_REVIEWER_ROLES),
        "accepted_reviewer_sources": sorted(ACCEPTED_REVIEWER_SOURCES),
        "rejections": [
            "self-review or fake reviewer identity",
            "missing reviewer separation, role, or source",
            "stale commit SHA or reviewed range",
            "approved, score100, or claimable states",
            "template used as evidence",
            "missing blockers or disproof attempts",
            "conflict of interest present",
            "secret-like keys",
        ],
        "remaining_blockers_for_bhs_100": (
            phase45_manual_review_independence_attestation_blockers()
        ),
    }


def load_manual_review_independence_attestation(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-45 independence attestation JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_review_independence_attestation(payload, **kwargs)


def load_manual_review_independence_attestation_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-45 independence attestation template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_review_independence_attestation_template(payload)


def validate_phase45_manual_review_independence_attestation(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Compatibility wrapper for PHASE-45 attestation validation."""

    return validate_manual_review_independence_attestation(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )


def validate_manual_review_independence_attestation(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate a manual review independence attestation as shape-only evidence."""

    if not isinstance(payload, Mapping):
        return _attestation_result(
            attestation_shape_valid=False,
            payload={},
            missing=[],
            rejected=[
                "manual review independence attestation must be a JSON object"
            ],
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
        rejected.append("template files must not be used as attestation evidence")
    if payload.get("evidence_status") not in ACCEPTED_ATTESTATION_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be external_independence_attestation_shape_only "
            "or synthetic_independence_shape_only"
        )
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in attestation evidence")

    review_subject = _mapping(payload.get("review_subject"))
    kit = _mapping(payload.get("brutal_honesty_kit"))
    reviewer = _mapping(payload.get("reviewer"))
    evidence_refs = _mapping(payload.get("evidence_refs"))
    conflict = _mapping(payload.get("conflict_of_interest"))
    blockers = _mapping(payload.get("blockers_acknowledged"))
    ledger = _mapping(payload.get("ledger_delta_linkage"))
    score_boundaries = _mapping(payload.get("score_claim_boundaries"))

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
    _validate_named_refs(
        evidence_refs,
        REQUIRED_EVIDENCE_REF_FIELDS,
        "evidence_refs",
        missing=missing,
        rejected=rejected,
    )
    _validate_command_transcripts(
        payload.get("command_transcript_refs"),
        missing=missing,
        rejected=rejected,
    )
    _validate_disproof_attempts(
        payload.get("disproof_attempts"),
        missing=missing,
        rejected=rejected,
    )
    _validate_conflict_of_interest(
        conflict,
        missing=missing,
        rejected=rejected,
    )
    _validate_blockers_acknowledged(
        blockers,
        missing=missing,
        rejected=rejected,
    )
    _validate_ledger_delta_linkage(
        ledger,
        reviewer_id=str(reviewer.get("id", "")).strip(),
        missing=missing,
        rejected=rejected,
    )
    _validate_score_claim_boundaries(
        score_boundaries,
        missing=missing,
        rejected=rejected,
    )
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return _attestation_result(
        attestation_shape_valid=not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
    )


def validate_phase45_manual_review_independence_attestation_template(
    payload: Any,
    *,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Compatibility wrapper for PHASE-45 attestation template validation."""

    return validate_manual_review_independence_attestation_template(
        payload,
        expected_bhk_version=expected_bhk_version,
    )


def validate_manual_review_independence_attestation_template(
    payload: Any,
    *,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate the non-evidence PHASE-45 independence attestation template."""

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    if not isinstance(payload, Mapping):
        return _template_result(
            template_shape_valid=False,
            missing=[],
            rejected=[
                "manual review independence attestation template must be a JSON object"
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


def phase45_manual_review_independence_attestation_summary(
    attestation: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase45",
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Return a local PHASE-45 attestation summary that always fails closed."""

    result = validate_manual_review_independence_attestation(
        attestation,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )
    return {
        "phase": PHASE_ID,
        "status": "shape_only_valid" if result["shape_only_valid"] else "blocked",
        "attestation_validation": result,
        "helper_claims_manual_review": False,
        "helper_claims_production_or_live_evidence": False,
        "real_independent_review_authenticated": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase45_manual_review_independence_attestation_blockers()
        ),
    }


def phase45_manual_review_independence_attestation_blockers() -> list[str]:
    """Return blockers that keep this attestation from claiming BHS 100."""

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
    if reviewer.get("independent") is not True:
        rejected.append("reviewer.independent must be true")
    if separation not in ACCEPTED_REVIEWER_SEPARATIONS:
        rejected.append(
            "reviewer.separation must be different-model, different-platform, "
            "or human-independent-reviewer"
        )
    _validate_ref("reviewer.identity_ref", reviewer.get("identity_ref"), rejected)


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


def _validate_command_transcripts(
    command_transcripts: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(command_transcripts, list) or not command_transcripts:
        rejected.append("command_transcript_refs must be a non-empty list")
        return

    seen: set[str] = set()
    for index, item in enumerate(command_transcripts):
        if not isinstance(item, Mapping):
            rejected.append(f"command_transcript_refs[{index}] must be a JSON object")
            continue
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"command_transcript_refs[{index}].{field}")
        name = str(item.get("name", "")).strip()
        if name:
            seen.add(name)
        expected = _int_value(item.get("expected_exit_code"))
        actual = _int_value(item.get("actual_exit_code"))
        if expected is None:
            rejected.append(
                "command_transcript_refs"
                f"[{index}].expected_exit_code must be an integer"
            )
        if actual is None:
            rejected.append(
                "command_transcript_refs"
                f"[{index}].actual_exit_code must be an integer"
            )
        if expected is not None and actual is not None and expected != actual:
            rejected.append(
                "command_transcript_refs"
                f"[{index}].actual_exit_code must equal expected_exit_code"
            )
        if item.get("redacted") is not True:
            rejected.append(f"command_transcript_refs[{index}].redacted must be true")
        _validate_ref(
            f"command_transcript_refs[{index}].transcript_ref",
            item.get("transcript_ref"),
            rejected,
        )

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"command_transcript_refs.{required_name}")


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


def _validate_blockers_acknowledged(
    blockers_acknowledged: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_BLOCKER_FIELDS:
        if field == "blockers":
            if field not in blockers_acknowledged:
                missing.append(f"blockers_acknowledged.{field}")
        elif _is_blank(blockers_acknowledged.get(field)):
            missing.append(f"blockers_acknowledged.{field}")
    if blockers_acknowledged.get("acknowledged") is not True:
        rejected.append("blockers_acknowledged.acknowledged must be true")
    if not _string_list(blockers_acknowledged.get("blockers")):
        rejected.append("blockers_acknowledged.blockers must be non-empty")
    _validate_ref(
        "blockers_acknowledged.source_ref",
        blockers_acknowledged.get("source_ref"),
        rejected,
    )


def _validate_ledger_delta_linkage(
    ledger: Mapping[str, Any],
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_LEDGER_DELTA_FIELDS:
        if _is_blank(ledger.get(field)):
            missing.append(f"ledger_delta_linkage.{field}")

    line = _int_value(ledger.get("line"))
    delta_from = _int_value(ledger.get("delta_from"))
    delta_to = _int_value(ledger.get("delta_to"))
    reviewer_agent = str(ledger.get("reviewer_agent", "")).strip()

    if str(ledger.get("path", "")).strip() != "out/bhs-ledger.jsonl":
        rejected.append("ledger_delta_linkage.path must be out/bhs-ledger.jsonl")
    if line is None or line < 1:
        rejected.append("ledger_delta_linkage.line must be a positive integer")
    if ledger.get("criterion") != "bhs_official":
        rejected.append("ledger_delta_linkage.criterion must be bhs_official")
    if delta_from is None:
        rejected.append("ledger_delta_linkage.delta_from must be an integer")
    if delta_to is None:
        rejected.append("ledger_delta_linkage.delta_to must be an integer")
    elif delta_to >= FULL_SCORE:
        rejected.append("ledger_delta_linkage.delta_to must be below 100")
    if delta_from is not None and delta_to is not None:
        if delta_to < delta_from:
            rejected.append("ledger_delta_linkage.delta_to must not decrease")
        if abs(delta_to - delta_from) > 10:
            rejected.append("ledger_delta_linkage delta must not exceed 10")
    if reviewer_id and reviewer_agent and reviewer_agent != reviewer_id:
        rejected.append("ledger_delta_linkage.reviewer_agent must match reviewer.id")
    _validate_ref(
        "ledger_delta_linkage.evidence_ref",
        ledger.get("evidence_ref"),
        rejected,
    )
    _validate_ref("ledger_delta_linkage.pr_ref", ledger.get("pr_ref"), rejected)


def _validate_score_claim_boundaries(
    boundaries: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_SCORE_BOUNDARY_FIELDS:
        if field not in boundaries:
            missing.append(f"score_claim_boundaries.{field}")

    current_score = _int_value(boundaries.get("current_scorecard_phase45_score"))
    suggested_score = _int_value(boundaries.get("suggested_local_score_ceiling"))
    official_score = _int_value(boundaries.get("official_bhs_score"))

    if current_score is None:
        rejected.append(
            "score_claim_boundaries.current_scorecard_phase45_score must be an integer"
        )
    elif current_score >= FULL_SCORE:
        rejected.append(
            "score_claim_boundaries.current_scorecard_phase45_score must be below 100"
        )
    if suggested_score is None:
        rejected.append(
            "score_claim_boundaries.suggested_local_score_ceiling must be an integer"
        )
    elif suggested_score >= FULL_SCORE:
        rejected.append(
            "score_claim_boundaries.suggested_local_score_ceiling must be below 100"
        )
    if (
        current_score is not None
        and suggested_score is not None
        and suggested_score < current_score
    ):
        rejected.append(
            "score_claim_boundaries.suggested_local_score_ceiling must not "
            "decrease the scorecard score"
        )
    if official_score not in (None, 0):
        rejected.append("score_claim_boundaries.official_bhs_score must be null or 0")

    for field in (
        "claimable_100",
        "score_claimed",
        "bhs_100_claimed",
        "review_approved",
        "attestation_can_raise_score",
    ):
        if boundaries.get(field) is not False:
            rejected.append(f"score_claim_boundaries.{field} must be false")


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
    if artifact_ref and not _is_placeholder(artifact_ref):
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
        "attestation_can_raise_score",
        "reject_template_as_evidence",
        "reject_score_100",
        "requires_real_independent_review",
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
        "attestation_can_raise_score",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in (
        "reject_template_as_evidence",
        "reject_score_100",
        "requires_real_independent_review",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    lowered = text.casefold()
    if not text:
        return
    if _is_placeholder(text):
        rejected.append(f"{path} must be a real reference, not a placeholder")
    if "docs/evidence-templates" in lowered or ".template.json" in lowered:
        rejected.append(f"{path} must not reference a template as evidence")
    if lowered.startswith("template://") or lowered == "template_non_evidence":
        rejected.append(f"{path} must not reference template evidence")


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
                rejected.append(f"{nested_path} must not be true")
            if lowered in _score_claim_keys() and _int_value(nested) == FULL_SCORE:
                rejected.append(f"{nested_path} must not be 100")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(f"{nested_path} must not claim current evidence")
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=nested_path,
            )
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
                rejected.append(f"{nested_path} must not be true in the template")
            if lowered in _score_claim_keys() and _int_value(nested) == FULL_SCORE:
                rejected.append(f"{nested_path} must not be 100 in the template")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim current evidence in the template"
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
                rejected.append(
                    f"{nested_path} must not appear in independence attestation data"
                )
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _attestation_result(
    *,
    attestation_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    reviewer = _mapping(payload.get("reviewer"))
    blockers = _mapping(payload.get("blockers_acknowledged"))
    score_boundaries = _mapping(payload.get("score_claim_boundaries"))
    return ManualReviewIndependenceAttestationResult(
        phase=PHASE_ID,
        scope="manual_review_independence_attestation_shape_validation",
        artifact_type=ARTIFACT_TYPE,
        schema_version=SCHEMA_VERSION,
        attestation_shape_valid=attestation_shape_valid,
        shape_only_valid=attestation_shape_valid,
        real_independent_review_authenticated=False,
        reviewer_id=str(reviewer.get("id", "")),
        reviewer_role=str(reviewer.get("role", "")),
        reviewer_source=str(reviewer.get("source", "")),
        reviewer_separation=str(reviewer.get("separation", "")),
        reviewed_commit_sha=str(review_subject.get("commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("commit_range", "")),
        acknowledged_blockers=_string_list(blockers.get("blockers")),
        suggested_local_score_ceiling=_int_value(
            score_boundaries.get("suggested_local_score_ceiling")
        ),
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=(
            phase45_manual_review_independence_attestation_blockers()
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
        "scope": "manual_review_independence_attestation_template_validation",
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
            phase45_manual_review_independence_attestation_blockers()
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


def _is_placeholder(value: str) -> bool:
    text = value.strip()
    return text.startswith("<") and text.endswith(">")


def _is_placeholder_or_fake_text(value: str) -> bool:
    lowered = value.strip().casefold()
    if not lowered:
        return True
    if _is_placeholder(value):
        return True
    if lowered in BLOCKED_PLACEHOLDER_VALUES:
        return True
    return lowered.startswith("fake-") or "placeholder" in lowered


def _boolean_claim_keys() -> set[str]:
    return {
        "attestation_can_raise_score",
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "review_approved",
        "score_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "current_scorecard_phase45_score",
        "official_bhs_score",
        "official_score",
        "score",
        "suggested_local_score_ceiling",
    }


def _status_claim_keys() -> set[str]:
    return {"approval_status", "evidence_status", "review_status", "status"}


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES
