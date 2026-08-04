"""PHASE-45 manual score review package validation.

This module validates the shape of a manual score review package and its
non-evidence template. It never authenticates a reviewer, runs commands, reads
credentials, or makes official BHS claimable.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION


PHASE_ID = "PHASE-45"
ARTIFACT_TYPE = "phase45_manual_score_review_package"
TEMPLATE_ARTIFACT_TYPE = "phase45_manual_score_review_package_template"
SCHEMA_VERSION = "phase45.manual_score_review_package.v1"
TEMPLATE_SCHEMA_VERSION = "phase45.manual_score_review_package_template.v1"
FULL_SCORE = 100

ACCEPTED_PACKAGE_EVIDENCE_STATUSES = frozenset(
    {"external_review_shape_only", "synthetic_review_shape_only"}
)
ACCEPTED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "fake",
        "fake-reviewer",
        "independent-reviewer",
        "reviewer",
        "self",
        "tbd",
        "todo",
        "unknown",
    }
)
TEMPLATE_STATUSES = frozenset(
    {"template_required", "missing_real_evidence", "placeholder"}
)
CLAIMING_STATUSES = frozenset(
    {"approved", "claimable", "complete", "current", "passed", "satisfied"}
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {"api_key", "authorization", "credential", "credentials", "password", "secret", "token"}
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "evidence_status",
    "review_subject",
    "brutal_honesty_kit",
    "reviewer",
    "score_claim",
    "command_transcripts",
    "evidence_refs",
    "phase_score_table_refs",
    "disproof_attempts",
    "blockers_acknowledged",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = ("commit_sha", "commit_range")
REQUIRED_REVIEWER_FIELDS = (
    "id",
    "independent",
    "separation",
    "reviewed_at",
    "identity_ref",
)
REQUIRED_SCORE_CLAIM_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
    "review_package_can_raise_score",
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
        "strict_bhs_run_expected_fail",
        "phase45_package_tests",
        "phase30_manual_review_contract_tests",
        "bhs_ledger_validator",
        "aggregate_breakdown_validator",
        "phase_score_table_review",
    }
)
REQUIRED_EVIDENCE_REF_FIELDS = (
    "aggregate_breakdown_ref",
    "bhs_ledger_ref",
    "strict_bhs_run_manifest_ref",
    "manual_review_contract_ref",
)
REQUIRED_PHASE_SCORE_TABLE_REF_FIELDS = (
    "scorecard_ref",
    "phase45_row_ref",
    "phase30_row_ref",
)
REQUIRED_DISPROOF_ATTEMPT_FIELDS = (
    "claim_checked",
    "method",
    "evidence_ref",
    "outcome",
)
ACCEPTED_DISPROOF_OUTCOMES = frozenset(
    {"failed_to_disprove", "confirmed_blocker", "blocked"}
)
REQUIRED_BLOCKER_FIELDS = ("acknowledged", "blockers", "source_ref")

REQUIRED_TEMPLATE_SECTIONS = (
    "review_subject",
    "reviewer",
    "command_transcripts",
    "evidence_refs",
    "phase_score_table_refs",
    "disproof_attempts",
    "blockers_acknowledged",
)
REQUIRED_TEMPLATE_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

BHS_100_BLOCKERS = (
    "No authenticated current independent manual/Tier-B score review is supplied.",
    "No current review package can prove reviewer identity from local shape alone.",
    "Production/live and manual review evidence still must be evaluated by strict bhs-run.",
    "Known blockers must remain acknowledged until a real independent review closes them.",
    "Templates and local shape validation must not be used as BHS 100 evidence.",
)


@dataclass(frozen=True)
class ManualScoreReviewPackageResult:
    """Structured result for PHASE-45 manual score review package validation."""

    phase: str
    scope: str
    artifact_type: str
    schema_version: str
    package_shape_valid: bool
    shape_only_valid: bool
    real_review_authenticated: bool
    reviewer_id: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    acknowledged_blockers: list[str]
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase45_manual_score_review_package_contract() -> dict[str, Any]:
    """Return the PHASE-45 manual score review package contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "scope": "manual_score_review_package_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "authenticates_real_reviewer": False,
        "official_bhs_without_real_independent_review": 0,
        "claimable_bhs_100_without_real_independent_review": False,
        "accepted_package_evidence_statuses": sorted(ACCEPTED_PACKAGE_EVIDENCE_STATUSES),
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "review_subject": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
            "reviewer": list(REQUIRED_REVIEWER_FIELDS),
            "score_claim": list(REQUIRED_SCORE_CLAIM_FIELDS),
            "command_transcript": list(REQUIRED_COMMAND_FIELDS),
            "evidence_refs": list(REQUIRED_EVIDENCE_REF_FIELDS),
            "phase_score_table_refs": list(REQUIRED_PHASE_SCORE_TABLE_REF_FIELDS),
            "disproof_attempt": list(REQUIRED_DISPROOF_ATTEMPT_FIELDS),
            "blockers_acknowledged": list(REQUIRED_BLOCKER_FIELDS),
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "rejections": [
            "fake or placeholder reviewer identity",
            "reviewer.id equal to implementer_id",
            "stale commit SHA or reviewed range",
            "official score 100",
            "claimable_100 true",
            "missing acknowledged blockers",
            "template used as evidence",
            "secret-like keys",
        ],
        "remaining_blockers_for_bhs_100": phase45_manual_score_review_package_blockers(),
    }


def load_manual_score_review_package(path: str | Path, **kwargs: Any) -> dict[str, Any]:
    """Load and validate a PHASE-45 manual score review package JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_score_review_package(payload, **kwargs)


def load_manual_score_review_package_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a PHASE-45 manual score review package template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manual_score_review_package_template(payload)


def validate_phase45_manual_score_review_package(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Compatibility wrapper for PHASE-45 package validation."""

    return validate_manual_score_review_package(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )


def validate_manual_score_review_package(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate a current manual score review package as shape-only evidence."""

    if not isinstance(payload, Mapping):
        return _package_result(
            package_shape_valid=False,
            payload={},
            missing=[],
            rejected=["manual score review package must be a JSON object"],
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
        rejected.append("template files must not be used as review package evidence")
    if payload.get("evidence_status") not in ACCEPTED_PACKAGE_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be external_review_shape_only or synthetic_review_shape_only"
        )
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in review package evidence")

    review_subject = _mapping(payload.get("review_subject"))
    kit = _mapping(payload.get("brutal_honesty_kit"))
    reviewer = _mapping(payload.get("reviewer"))
    score_claim = _mapping(payload.get("score_claim"))
    evidence_refs = _mapping(payload.get("evidence_refs"))
    phase_refs = _mapping(payload.get("phase_score_table_refs"))
    blockers_acknowledged = _mapping(payload.get("blockers_acknowledged"))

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
    _validate_score_claim(score_claim, missing=missing, rejected=rejected)
    _validate_command_transcripts(
        payload.get("command_transcripts"),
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
    _validate_named_refs(
        phase_refs,
        REQUIRED_PHASE_SCORE_TABLE_REF_FIELDS,
        "phase_score_table_refs",
        missing=missing,
        rejected=rejected,
    )
    _validate_disproof_attempts(
        payload.get("disproof_attempts"), missing=missing, rejected=rejected
    )
    _validate_blockers_acknowledged(
        blockers_acknowledged, missing=missing, rejected=rejected
    )
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return _package_result(
        package_shape_valid=not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
    )


def validate_phase45_manual_score_review_package_template(
    payload: Any,
    *,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Compatibility wrapper for PHASE-45 template validation."""

    return validate_manual_score_review_package_template(
        payload,
        expected_bhk_version=expected_bhk_version,
    )


def validate_manual_score_review_package_template(
    payload: Any,
    *,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate the non-evidence PHASE-45 review package template."""

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    if not isinstance(payload, Mapping):
        return _template_result(
            template_shape_valid=False,
            missing=[],
            rejected=["manual score review package template must be a JSON object"],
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
            section_name, section, missing=missing, rejected=rejected
        )

    _validate_template_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(payload.get("required_before_real_review")):
        rejected.append("required_before_real_review must be a non-empty list")

    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return _template_result(
        template_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase45_manual_score_review_package_blockers() -> list[str]:
    """Return blockers that keep this package from claiming BHS 100."""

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
    reviewer_key = reviewer_id.casefold()
    separation = str(reviewer.get("separation", "")).strip()
    if reviewer_id and reviewer_key == implementer_id.casefold():
        rejected.append("reviewer.id must differ from implementer_id")
    if _is_placeholder_or_fake_reviewer_id(reviewer_id):
        rejected.append("reviewer.id must be a real independent reviewer identity")
    if reviewer.get("independent") is not True:
        rejected.append("reviewer.independent must be true")
    if separation not in ACCEPTED_REVIEWER_SEPARATIONS:
        rejected.append(
            "reviewer.separation must be different-model, different-platform, or human-independent-reviewer"
        )
    _validate_ref("reviewer.identity_ref", reviewer.get("identity_ref"), rejected=rejected)


def _validate_score_claim(
    score_claim: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_SCORE_CLAIM_FIELDS:
        if field not in score_claim:
            missing.append(f"score_claim.{field}")

    official_score = _int_value(score_claim.get("official_bhs_score"))
    if official_score is None:
        rejected.append("score_claim.official_bhs_score must be an integer")
    elif official_score >= FULL_SCORE:
        rejected.append("score_claim.official_bhs_score must be below 100")
    if score_claim.get("claimable_100") is not False:
        rejected.append("score_claim.claimable_100 must be false")
    if score_claim.get("score_claimed") is not False:
        rejected.append("score_claim.score_claimed must be false")
    if score_claim.get("review_package_can_raise_score") is not False:
        rejected.append("score_claim.review_package_can_raise_score must be false")


def _validate_command_transcripts(
    command_transcripts: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(command_transcripts, list) or not command_transcripts:
        rejected.append("command_transcripts must be a non-empty list")
        return

    seen: set[str] = set()
    for index, item in enumerate(command_transcripts):
        if not isinstance(item, Mapping):
            rejected.append(f"command_transcripts[{index}] must be a JSON object")
            continue
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"command_transcripts[{index}].{field}")
        name = str(item.get("name", "")).strip()
        if name:
            seen.add(name)
        expected = _int_value(item.get("expected_exit_code"))
        actual = _int_value(item.get("actual_exit_code"))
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
                f"command_transcripts[{index}].actual_exit_code must equal expected_exit_code"
            )
        if item.get("redacted") is not True:
            rejected.append(f"command_transcripts[{index}].redacted must be true")
        _validate_ref(
            f"command_transcripts[{index}].transcript_ref",
            item.get("transcript_ref"),
            rejected=rejected,
        )

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"command_transcripts.{required_name}")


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
        _validate_ref(f"{prefix}.{field}", ref, rejected=rejected)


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
                f"disproof_attempts[{index}].outcome must be one of {sorted(ACCEPTED_DISPROOF_OUTCOMES)}"
            )
        _validate_ref(
            f"disproof_attempts[{index}].evidence_ref",
            attempt.get("evidence_ref"),
            rejected=rejected,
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
        rejected=rejected,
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
            f"sections.{section_name}.status must be one of {sorted(TEMPLATE_STATUSES)}"
        )
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"sections.{section_name}.status must not claim evidence")

    artifact_ref = str(section.get("artifact_ref", "")).strip()
    if artifact_ref and not _is_placeholder(artifact_ref):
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
    if guardrails.get("score_claimed") is not False:
        rejected.append("claimability_guardrails.score_claimed must be false")
    if guardrails.get("reject_template_as_evidence") is not True:
        rejected.append("claimability_guardrails.reject_template_as_evidence must be true")
    if guardrails.get("reject_score_100") is not True:
        rejected.append("claimability_guardrails.reject_score_100 must be true")
    if guardrails.get("requires_real_independent_review") is not True:
        rejected.append(
            "claimability_guardrails.requires_real_independent_review must be true"
        )


def _validate_ref(path: str, value: Any, *, rejected: list[str]) -> None:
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
    value: Any, *, rejected: list[str], path: str = ""
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in {"claimable_100", "claimable_bhs_100", "bhs_100_claimed"}:
                if nested is True:
                    rejected.append(f"{nested_path} must not be true")
            if lowered in {"official_bhs_score", "official_score", "bhs_score", "score"}:
                if _int_value(nested) == FULL_SCORE:
                    rejected.append(f"{nested_path} must not be 100")
            if lowered == "status" and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not claim current evidence")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_secret_like_keys(
    value: Any, *, rejected: list[str], path: str = ""
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in FORBIDDEN_SECRET_KEY_TOKENS or any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
                rejected.append(f"{nested_path} must not appear in review package data")
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, path=f"{path}[{index}]")


def _package_result(
    *,
    package_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    reviewer = _mapping(payload.get("reviewer"))
    blockers_acknowledged = _mapping(payload.get("blockers_acknowledged"))
    return ManualScoreReviewPackageResult(
        phase=PHASE_ID,
        scope="manual_score_review_package_shape_validation",
        artifact_type=ARTIFACT_TYPE,
        schema_version=SCHEMA_VERSION,
        package_shape_valid=package_shape_valid,
        shape_only_valid=package_shape_valid,
        real_review_authenticated=False,
        reviewer_id=str(reviewer.get("id", "")),
        reviewed_commit_sha=str(review_subject.get("commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("commit_range", "")),
        acknowledged_blockers=_string_list(blockers_acknowledged.get("blockers")),
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=phase45_manual_score_review_package_blockers(),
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
        "scope": "manual_score_review_package_template_validation",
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
        "remaining_blockers_for_bhs_100": phase45_manual_score_review_package_blockers(),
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


def _is_placeholder_or_fake_reviewer_id(value: str) -> bool:
    lowered = value.strip().casefold()
    if not lowered:
        return True
    if _is_placeholder(value):
        return True
    if lowered in BLOCKED_REVIEWER_IDS:
        return True
    return lowered.startswith("fake-") or "placeholder" in lowered or "example" in lowered
