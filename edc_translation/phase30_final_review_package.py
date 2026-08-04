"""PHASE-30 final review package evidence helpers.

This module validates a typed final-review package that ties together the
strict BHS run, production/live artifact references, manual review artifact,
aggregate/ledger references, and known blockers. It does not run commands,
authenticate reviewers, inspect production systems, or create claimable
evidence for the current repository.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.manual_review_evidence import (
    REQUIRED_BHK_VERSION,
    phase30_bhs_100_blockers,
    validate_manual_review_score_artifact,
)


PHASE_ID = "PHASE-30"
ARTIFACT_TYPE = "phase30_final_review_package"
SCHEMA_VERSION = "phase30.final_review_package.v1"
FULL_SCORE = 100

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "review_subject",
    "brutal_honesty_kit",
    "strict_bhs_run",
    "production_live",
    "manual_review_artifact",
    "aggregate",
    "ledger",
    "blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = ("commit_sha", "commit_range")
REQUIRED_BHK_FIELDS = ("version",)
REQUIRED_STRICT_BHS_RUN_FIELDS = (
    "manifest_ref",
    "claimable_100",
    "exit_code",
    "official_score",
    "local_score",
    "product_e2e_score",
    "production_live_score",
    "blockers",
)
REQUIRED_PRODUCTION_LIVE_FIELDS = ("artifact_refs", "blocked_artifacts")
REQUIRED_AGGREGATE_FIELDS = (
    "aggregate_breakdown_ref",
    "official_score",
    "local_score",
    "product_e2e_score",
    "production_live_score",
    "claimable_100",
)
REQUIRED_LEDGER_FIELDS = ("ledger_ref", "official_score_ref")

CURRENT_REPO_BLOCKERS = (
    "current repo has no supplied PHASE-30 final review package artifact",
    "current repo has no valid independent manual reviewed score artifact",
    "current repo has no strict bhs-run manifest proving claimable_100=true",
    "current repo has no complete production/live artifact ref set",
)


@dataclass(frozen=True)
class Phase30FinalReviewPackageResult:
    """Structured result for PHASE-30 final review package validation."""

    phase: str
    schema_version: str
    package_valid: bool
    manual_review_valid: bool
    official_bhs_score: int
    claimable_bhs_100: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    strict_bhs_run_manifest_ref: str
    production_live_artifact_refs: list[str]
    aggregate_breakdown_ref: str
    ledger_ref: str
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    manual_review_result: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_final_review_package_contract() -> dict[str, Any]:
    """Return the typed PHASE-30 final review package contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "scope": "strict_production_live_bhs_gate_final_review_package",
        "shells_out": False,
        "creates_manual_review": False,
        "creates_production_or_live_evidence": False,
        "official_bhs_without_fully_satisfied_package": 0,
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "review_subject": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
            "brutal_honesty_kit": list(REQUIRED_BHK_FIELDS),
            "strict_bhs_run": list(REQUIRED_STRICT_BHS_RUN_FIELDS),
            "production_live": list(REQUIRED_PRODUCTION_LIVE_FIELDS),
            "aggregate": list(REQUIRED_AGGREGATE_FIELDS),
            "ledger": list(REQUIRED_LEDGER_FIELDS),
        },
        "strict_bhs_run_gate": {
            "claimable_100": True,
            "exit_code": 0,
            "official_score": FULL_SCORE,
            "local_score": FULL_SCORE,
            "product_e2e_score": FULL_SCORE,
            "production_live_score": FULL_SCORE,
            "blockers": "must be empty",
            "manifest_ref": "non-empty strict bhs-run output reference",
        },
        "package_score_binding": {
            "official_bhs_score": FULL_SCORE,
            "claimable_bhs_100": True,
            "requires_empty_package_blockers": True,
            "requires_valid_manual_review_artifact": True,
            "requires_complete_production_live_artifact_refs": True,
        },
        "remaining_blockers_for_bhs_100": phase30_final_review_package_blockers(),
    }


def phase30_final_review_package_summary(
    package: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase30",
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Return a current PHASE-30 package summary that fails closed by default."""

    result = validate_phase30_final_review_package(
        package,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )
    return {
        "phase": PHASE_ID,
        "status": "satisfied" if result["package_valid"] else "blocked",
        "production_or_live_evidence_claimed": result["claimable_bhs_100"],
        "manual_review_claimed": result["manual_review_valid"],
        "package_validation": result,
        "official_bhs_score": result["official_bhs_score"],
        "claimable_bhs_100": result["claimable_bhs_100"],
        "remaining_blockers_for_bhs_100": result["remaining_blockers_for_bhs_100"],
    }


def validate_phase30_final_review_package(
    package: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-30 final review package.

    ``official_bhs_score`` and ``claimable_bhs_100`` only become 100/true when
    every package, manual-review, strict-run, production/live, aggregate, and
    ledger requirement is satisfied by the supplied payload.
    """

    if not isinstance(package, Mapping):
        return _result(
            package_valid=False,
            missing=[],
            rejected=["final review package must be a JSON object"],
            package={},
            manual_review_result={},
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in package:
            missing.append(field)

    if package.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if package.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if package.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    review_subject = _mapping(package.get("review_subject"))
    kit = _mapping(package.get("brutal_honesty_kit"))
    strict_bhs_run = _mapping(package.get("strict_bhs_run"))
    production_live = _mapping(package.get("production_live"))
    aggregate = _mapping(package.get("aggregate"))
    ledger = _mapping(package.get("ledger"))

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
    _validate_strict_bhs_run(strict_bhs_run, missing=missing, rejected=rejected)
    _validate_production_live(production_live, missing=missing, rejected=rejected)
    _validate_aggregate(aggregate, missing=missing, rejected=rejected)
    _validate_ledger(ledger, missing=missing)
    _validate_package_blockers(package.get("blockers"), rejected=rejected)

    manual_payload = package.get("manual_review_artifact")
    if isinstance(manual_payload, Mapping):
        manual_review_result = validate_manual_review_score_artifact(
            dict(manual_payload),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
            expected_bhk_version=expected_bhk_version,
        )
        rejected.extend(
            f"manual_review_artifact: {blocker}"
            for blocker in manual_review_result["blockers"]
        )
        _validate_manual_review_mirrors(
            review_subject,
            aggregate,
            production_live,
            manual_review_result,
            rejected=rejected,
        )
    else:
        manual_review_result = {}
        rejected.append("manual_review_artifact must be a JSON object")

    package_valid = not missing and not rejected
    return _result(
        package_valid=package_valid,
        missing=missing,
        rejected=rejected,
        package=package,
        manual_review_result=manual_review_result,
    )


def phase30_final_review_package_blockers() -> list[str]:
    """Return blockers that keep PHASE-30 below claimable BHS 100."""

    return [
        "PHASE-30 final review package must validate for the current HEAD SHA",
        "PHASE-30 final review package must validate for the reviewed commit range",
        "strict bhs-run manifest ref must be present and claimable_100 must be true",
        "strict bhs-run must record exit_code 0 and no blockers",
        "strict bhs-run official, local, product_e2e, and production_live scores must all be 100",
        "production/live artifact refs must be non-empty and blocked_artifacts must be empty",
        "manual review artifact must validate for current HEAD/range and BHK 3.7.1",
        "aggregate breakdown and BHS ledger refs must be present",
        "package blockers must be empty",
        *phase30_bhs_100_blockers(),
    ]


def _result(
    *,
    package_valid: bool,
    missing: list[str],
    rejected: list[str],
    package: Mapping[str, Any],
    manual_review_result: Mapping[str, Any],
) -> dict[str, Any]:
    review_subject = _mapping(package.get("review_subject"))
    strict_bhs_run = _mapping(package.get("strict_bhs_run"))
    production_live = _mapping(package.get("production_live"))
    aggregate = _mapping(package.get("aggregate"))
    ledger = _mapping(package.get("ledger"))
    blockers = [*missing, *rejected]
    if not package and rejected == ["final review package must be a JSON object"]:
        blockers = [*rejected, *CURRENT_REPO_BLOCKERS]
    return Phase30FinalReviewPackageResult(
        phase=PHASE_ID,
        schema_version=SCHEMA_VERSION,
        package_valid=package_valid,
        manual_review_valid=manual_review_result.get("valid") is True,
        official_bhs_score=FULL_SCORE if package_valid else 0,
        claimable_bhs_100=package_valid,
        reviewed_commit_sha=str(review_subject.get("commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("commit_range", "")),
        strict_bhs_run_manifest_ref=str(strict_bhs_run.get("manifest_ref", "")),
        production_live_artifact_refs=_string_list(production_live.get("artifact_refs")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        ledger_ref=str(ledger.get("ledger_ref", "")),
        missing=missing,
        rejected=rejected,
        blockers=blockers,
        manual_review_result=dict(manual_review_result),
        remaining_blockers_for_bhs_100=[] if package_valid else phase30_final_review_package_blockers(),
    ).to_dict()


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


def _validate_strict_bhs_run(
    strict_bhs_run: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_STRICT_BHS_RUN_FIELDS:
        if field == "blockers":
            if field not in strict_bhs_run:
                missing.append(f"strict_bhs_run.{field}")
        elif _is_blank(strict_bhs_run.get(field)):
            missing.append(f"strict_bhs_run.{field}")
    if strict_bhs_run.get("claimable_100") is not True:
        rejected.append("strict_bhs_run.claimable_100 must be true")
    if _int_value(strict_bhs_run.get("exit_code")) != 0:
        rejected.append("strict_bhs_run.exit_code must be 0")
    for field in (
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if _int_value(strict_bhs_run.get(field)) != FULL_SCORE:
            rejected.append(f"strict_bhs_run.{field} must be 100")
    if _string_list(strict_bhs_run.get("blockers")):
        rejected.append("strict_bhs_run.blockers must be empty")


def _validate_production_live(
    production_live: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_PRODUCTION_LIVE_FIELDS:
        if field not in production_live:
            missing.append(f"production_live.{field}")
    if not _string_list(production_live.get("artifact_refs")):
        rejected.append("production_live.artifact_refs must be non-empty")
    if _string_list(production_live.get("blocked_artifacts")):
        rejected.append("production_live.blocked_artifacts must be empty")


def _validate_aggregate(
    aggregate: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_AGGREGATE_FIELDS:
        if _is_blank(aggregate.get(field)):
            missing.append(f"aggregate.{field}")
    for field in (
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if _int_value(aggregate.get(field)) != FULL_SCORE:
            rejected.append(f"aggregate.{field} must be 100")
    if aggregate.get("claimable_100") is not True:
        rejected.append("aggregate.claimable_100 must be true")


def _validate_ledger(
    ledger: Mapping[str, Any],
    *,
    missing: list[str],
) -> None:
    for field in REQUIRED_LEDGER_FIELDS:
        if _is_blank(ledger.get(field)):
            missing.append(f"ledger.{field}")


def _validate_package_blockers(blockers: Any, *, rejected: list[str]) -> None:
    if not isinstance(blockers, list):
        rejected.append("blockers must be a list")
        return
    if _string_list(blockers):
        rejected.append("blockers must be empty for PHASE-30 final BHS 100 closure")


def _validate_manual_review_mirrors(
    review_subject: Mapping[str, Any],
    aggregate: Mapping[str, Any],
    production_live: Mapping[str, Any],
    manual_review_result: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if manual_review_result.get("reviewed_commit_sha") != review_subject.get("commit_sha"):
        rejected.append("manual_review_artifact commit SHA must mirror review_subject")
    if manual_review_result.get("reviewed_commit_range") != review_subject.get("commit_range"):
        rejected.append("manual_review_artifact commit range must mirror review_subject")
    if manual_review_result.get("aggregate_score") != aggregate.get("official_score"):
        rejected.append("manual_review_artifact aggregate score must mirror aggregate")
    manual_refs = set(manual_review_result.get("production_live_artifact_refs", []))
    package_refs = set(_string_list(production_live.get("artifact_refs")))
    if manual_refs != package_refs:
        rejected.append("manual_review_artifact production refs must mirror production_live")




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, dict, set)):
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
