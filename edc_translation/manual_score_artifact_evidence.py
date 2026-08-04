"""PHASE-45 local manual reviewed score artifact evidence helpers.

These helpers inspect checked-in evidence surfaces and validate the shape of a
manual reviewed score artifact. They do not perform a human or Tier-B review,
authenticate reviewer identity, execute BHS commands, or raise official BHS.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.manual_review_evidence import (
    REQUIRED_BHK_VERSION,
    phase30_bhs_100_blockers,
    phase30_manual_review_evidence_contract,
    validate_manual_review_score_artifact,
)


PHASE_ID = "PHASE-45"
ARTIFACT_TYPE = "phase45_manual_score_artifact_evidence"
SCHEMA_VERSION = "phase45.manual_score_artifact.v1"
FULL_SCORE = 100

REQUIRED_SOURCE_FILES = {
    "manual_review_evidence": "edc_translation/manual_review_evidence.py",
    "bhs_rubric_tests": "tests/test_bhs_rubric.py",
    "manual_review_tests": "tests/test_phase30_manual_review_evidence.py",
    "ledger_validator": "scripts/validate_bhs_ledger.py",
    "aggregate_validator": "scripts/validate_aggregate_breakdown.py",
    "pr_validator": "scripts/validate_pr_brutal_honesty/_shared.py",
    "phase_criteria": "phase-criteria.yaml",
    "aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
    "bhs_ledger": "out/bhs-ledger.jsonl",
}

MANUAL_REVIEW_EVIDENCE_TOKENS = {
    "exposes_contract": "def phase30_manual_review_evidence_contract(",
    "exposes_validator": "def validate_manual_review_score_artifact(",
    "requires_current_head": (
        "manual reviewed score artifact must validate for the current HEAD SHA"
    ),
    "requires_reviewed_range": (
        "manual reviewed score artifact must validate for the reviewed commit range"
    ),
    "requires_bhk_371": "manual reviewed score artifact must declare Brutal Honesty Kit 3.7.1",
    "requires_aggregate_100": (
        "aggregate official, local, product_e2e, and production_live scores must all be 100"
    ),
    "requires_independent_reviewer": (
        "reviewer.id must differ from implementer_id"
    ),
    "requires_ledger_refs": (
        "aggregate breakdown, BHS ledger, and bhs-run manifest refs must be present"
    ),
}

BHS_RUBRIC_TEST_TOKENS = {
    "version_test_covers_371": "test_brutal_honesty_kit_version_is_371",
    "ready_production_still_requires_manual_review": (
        "test_bhs_rubric_ready_production_still_requires_manual_review"
    ),
    "manual_review_artifact_parameter": "manual_review_artifact",
    "claimable_100_assertions": "claimable_100",
    "manual_review_blocker_text": "manual reviewed score artifact",
}

MANUAL_REVIEW_TEST_TOKENS = {
    "contract_test": "test_phase30_contract_is_structured_and_fail_closed_without_artifact",
    "missing_artifact_test": "test_missing_manual_review_artifact_keeps_official_bhs_zero",
    "complete_artifact_shape_test": (
        "test_accepts_complete_independent_manual_review_artifact"
    ),
    "stale_commit_rejection_test": (
        "test_rejects_stale_commit_binding_and_wrong_bhk_version"
    ),
    "self_review_rejection_test": (
        "test_rejects_self_review_and_insufficient_reviewer_separation"
    ),
}

LEDGER_VALIDATOR_TOKENS = {
    "validates_default_ledger": "out/bhs-ledger.jsonl",
    "checks_crc32": "compute_crc32",
    "enforces_delta_cap": "MAX_DELTA_IN_SINGLE_RECORD",
    "checks_criterion_enum": "CRITERIA",
}

AGGREGATE_VALIDATOR_TOKENS = {
    "recomputes_weakest_phase": "weakest_local_phase_id",
    "checks_aggregate_local": "aggregate_local",
    "checks_lowest_relevant_score": "lowest_relevant_score",
    "blocks_laundered_aggregate": "aggregate cannot exceed the weakest",
}

PR_VALIDATOR_TOKENS = {
    "requires_bhs_delta_field": "BHS_DELTA",
    "requires_aggregate_breakdown_field": "BHS_AGGREGATE_BREAKDOWN",
    "requires_ledger_line_format": "bhs-ledger.jsonl:<int>",
    "requires_weakest_cap_format": (
        "bhs-aggregate-breakdown.json:weakest=<phase_id>:cap=<int>"
    ),
    "opens_aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
}

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "review_subject",
    "brutal_honesty_kit",
    "score",
    "manual_review_artifact",
    "commands",
    "evidence_refs",
    "blockers",
    "ledger_row",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = ("commit_sha", "commit_range")
REQUIRED_SCORE_FIELDS = (
    "official_score",
    "local_score",
    "product_e2e_score",
    "production_live_score",
    "claimable_100",
)
REQUIRED_COMMAND_FIELDS = (
    "name",
    "command",
    "expected_exit_code",
    "actual_exit_code",
    "evidence_ref",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "bhs_rubric_tests",
        "manual_review_contract_tests",
        "bhs_ledger_validator",
        "aggregate_breakdown_validator",
        "pr_body_validator",
        "strict_bhs_run",
    }
)
REQUIRED_EVIDENCE_REF_FIELDS = (
    "manual_review_contract",
    "bhs_rubric_tests",
    "manual_review_contract_tests",
    "aggregate_breakdown",
    "bhs_ledger",
    "pr_body_validator",
    "bhs_run_manifest",
    "phase_criteria",
)
REQUIRED_LEDGER_ROW_FIELDS = (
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

BHS_100_BLOCKERS = (
    "No current human or independent Tier-B reviewed score artifact is supplied.",
    "No reviewed score artifact is authenticated as independent from the implementer.",
    "No reviewed score artifact is tied to the current HEAD SHA.",
    "No reviewed score artifact is tied to the reviewed commit range.",
    "No reviewed score artifact records the commands and expected/actual exits.",
    "No reviewed score artifact records aggregate, ledger, PR-validator, and bhs-run evidence refs.",
    "No reviewed score artifact carries an empty blocker list for BHS 100 closure.",
    "No reviewed score artifact is tied to a valid bhs_official ledger row at score 100.",
    "Local shape validation cannot authenticate human/Tier-B review or raise official BHS.",
)


def phase45_manual_score_artifact_contract() -> dict[str, Any]:
    """Return the local PHASE-45 manual score artifact contract."""

    return {
        "phase": PHASE_ID,
        "scope": "local_manual_score_artifact_contract",
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "production_or_live_evidence_claimed": False,
        "human_or_tier_b_review_performed": False,
        "official_bhs_without_authenticated_review": 0,
        "shells_out": False,
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "review_subject": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
            "score": list(REQUIRED_SCORE_FIELDS),
            "command": list(REQUIRED_COMMAND_FIELDS),
            "evidence_refs": list(REQUIRED_EVIDENCE_REF_FIELDS),
            "ledger_row": list(REQUIRED_LEDGER_ROW_FIELDS),
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "phase30_manual_review_contract": phase30_manual_review_evidence_contract(),
        "score_binding": {
            "score.official_score": FULL_SCORE,
            "score.local_score": FULL_SCORE,
            "score.product_e2e_score": FULL_SCORE,
            "score.production_live_score": FULL_SCORE,
            "score.claimable_100": True,
        },
        "ledger_binding": {
            "ledger_row.path": "out/bhs-ledger.jsonl",
            "ledger_row.criterion": "bhs_official",
            "ledger_row.delta_to": FULL_SCORE,
            "ledger_row.line": "must match the reviewed PR body's BHS_DELTA line",
        },
        "remaining_blockers_for_bhs_100": phase45_bhs_100_blockers(),
    }


def inspect_phase45_manual_score_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in PHASE-45 source surfaces without running commands."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    inspections = {
        "manual_review_evidence": _token_results(
            texts["manual_review_evidence"],
            MANUAL_REVIEW_EVIDENCE_TOKENS,
        ),
        "bhs_rubric_tests": _token_results(
            texts["bhs_rubric_tests"],
            BHS_RUBRIC_TEST_TOKENS,
        ),
        "manual_review_tests": _token_results(
            texts["manual_review_tests"],
            MANUAL_REVIEW_TEST_TOKENS,
        ),
        "ledger_validator": _token_results(
            texts["ledger_validator"],
            LEDGER_VALIDATOR_TOKENS,
        ),
        "aggregate_validator": _token_results(
            texts["aggregate_validator"],
            AGGREGATE_VALIDATOR_TOKENS,
        ),
        "pr_validator": _token_results(
            texts["pr_validator"],
            PR_VALIDATOR_TOKENS,
        ),
        "aggregate_breakdown_shape": _inspect_aggregate_breakdown(
            paths["aggregate_breakdown"]
        ),
        "ledger_shape": _inspect_ledger(paths["bhs_ledger"]),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": PHASE_ID,
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "human_or_tier_b_review_performed": False,
        "shells_out": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": phase45_bhs_100_blockers(),
        "claimable_bhs_100": False,
    }


def validate_phase45_manual_score_artifact(
    artifact: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_ledger_line: int | None = None,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate PHASE-45 artifact shape without authenticating the review.

    A fully shaped artifact can set ``shape_valid`` to true. This helper still
    returns ``official_bhs_score=0`` and ``claimable_bhs_100=false`` because
    local code cannot prove a real human/Tier-B review occurred.
    """

    if not isinstance(artifact, Mapping):
        return _artifact_result(
            shape_valid=False,
            missing=[],
            rejected=["manual score artifact must be a JSON object"],
            manual_review_result={},
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in artifact:
            missing.append(field)

    if artifact.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if artifact.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if artifact.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    review_subject = _mapping(artifact.get("review_subject"))
    kit = _mapping(artifact.get("brutal_honesty_kit"))
    score = _mapping(artifact.get("score"))
    evidence_refs = _mapping(artifact.get("evidence_refs"))
    ledger_row = _mapping(artifact.get("ledger_row"))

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
    _validate_score(score, missing=missing, rejected=rejected)
    _validate_commands(artifact.get("commands"), missing=missing, rejected=rejected)
    _validate_evidence_refs(evidence_refs, missing=missing)
    _validate_blockers(artifact.get("blockers"), rejected=rejected)
    _validate_ledger_row(
        ledger_row,
        expected_ledger_line=expected_ledger_line,
        missing=missing,
        rejected=rejected,
    )

    manual_payload = artifact.get("manual_review_artifact")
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
            score,
            review_subject,
            manual_review_result,
            rejected=rejected,
        )
    else:
        manual_review_result = {}
        rejected.append("manual_review_artifact must be a JSON object")

    shape_valid = not missing and not rejected
    return _artifact_result(
        shape_valid=shape_valid,
        missing=missing,
        rejected=rejected,
        manual_review_result=manual_review_result,
    )


def phase45_manual_score_evidence_summary(
    *,
    root: str | Path = ".",
    artifact: Any = None,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase45",
    expected_ledger_line: int | None = None,
) -> dict[str, Any]:
    """Return a local PHASE-45 summary that stays nonclaimable by design."""

    source_inspection = inspect_phase45_manual_score_sources(root=root)
    artifact_result = validate_phase45_manual_score_artifact(
        artifact,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_ledger_line=expected_ledger_line,
    )
    status = "partial" if not source_inspection["source_blockers"] else "blocked"

    return {
        "phase": PHASE_ID,
        "status": status,
        "production_or_live_evidence_claimed": False,
        "human_or_tier_b_review_performed": False,
        "source_inspection": source_inspection,
        "artifact_validation": artifact_result,
        "strict_blockers": phase45_bhs_100_blockers(),
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
    }


def phase45_bhs_100_blockers() -> list[str]:
    """Return exact blockers that keep PHASE-45 below BHS 100."""

    return list(BHS_100_BLOCKERS)


def _artifact_result(
    *,
    shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    manual_review_result: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "typed_manual_score_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_human_or_tier_b_review": False,
        "shape_valid": shape_valid,
        "manual_review_shape_valid": manual_review_result.get("valid") is True,
        "missing": missing,
        "rejected": rejected,
        "manual_review_result": dict(manual_review_result),
        "phase30_blockers_reused": phase30_bhs_100_blockers(),
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase45_bhs_100_blockers(),
    }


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
    if commit_range != current_commit_range:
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


def _validate_score(
    score: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_SCORE_FIELDS:
        if field not in score:
            missing.append(f"score.{field}")
    for field in (
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if field in score and _int_value(score.get(field)) != FULL_SCORE:
            rejected.append(f"score.{field} must be 100")
    if "claimable_100" in score and score.get("claimable_100") is not True:
        rejected.append("score.claimable_100 must be true")


def _validate_commands(
    commands: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(commands, list) or not commands:
        rejected.append("commands must be a non-empty list")
        return

    seen: set[str] = set()
    for index, command_result in enumerate(commands):
        if not isinstance(command_result, Mapping):
            rejected.append(f"commands[{index}] must be a JSON object")
            continue
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(command_result.get(field)):
                missing.append(f"commands[{index}].{field}")
        name = str(command_result.get("name", "")).strip()
        if name:
            seen.add(name)
        expected = _int_value(command_result.get("expected_exit_code"))
        actual = _int_value(command_result.get("actual_exit_code"))
        if expected is None:
            rejected.append(f"commands[{index}].expected_exit_code must be an integer")
        if actual is None:
            rejected.append(f"commands[{index}].actual_exit_code must be an integer")
        if expected is not None and actual is not None and expected != actual:
            rejected.append(
                f"commands[{index}].actual_exit_code must equal expected_exit_code"
            )

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"commands.{required_name}")


def _validate_evidence_refs(
    evidence_refs: Mapping[str, Any],
    *,
    missing: list[str],
) -> None:
    for field in REQUIRED_EVIDENCE_REF_FIELDS:
        if _is_blank(evidence_refs.get(field)):
            missing.append(f"evidence_refs.{field}")


def _validate_blockers(blockers: Any, *, rejected: list[str]) -> None:
    if not isinstance(blockers, list):
        rejected.append("blockers must be a list")
        return
    if _string_list(blockers):
        rejected.append("blockers must be empty for PHASE-45 BHS 100 closure")


def _validate_ledger_row(
    ledger_row: Mapping[str, Any],
    *,
    expected_ledger_line: int | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_LEDGER_ROW_FIELDS:
        if _is_blank(ledger_row.get(field)):
            missing.append(f"ledger_row.{field}")

    line = _int_value(ledger_row.get("line"))
    delta_from = _int_value(ledger_row.get("delta_from"))
    delta_to = _int_value(ledger_row.get("delta_to"))
    if str(ledger_row.get("path", "")).strip() != "out/bhs-ledger.jsonl":
        rejected.append("ledger_row.path must be out/bhs-ledger.jsonl")
    if line is None or line < 1:
        rejected.append("ledger_row.line must be a positive integer")
    if (
        expected_ledger_line is not None
        and line is not None
        and line != expected_ledger_line
    ):
        rejected.append("ledger_row.line does not match expected ledger row")
    if ledger_row.get("criterion") != "bhs_official":
        rejected.append("ledger_row.criterion must be bhs_official")
    if delta_from is None:
        rejected.append("ledger_row.delta_from must be an integer")
    if delta_to != FULL_SCORE:
        rejected.append("ledger_row.delta_to must be 100")
    if delta_from is not None and delta_to is not None and abs(delta_to - delta_from) > 10:
        rejected.append("ledger_row delta must not exceed BHS ledger max delta 10")


def _validate_manual_review_mirrors(
    score: Mapping[str, Any],
    review_subject: Mapping[str, Any],
    manual_review_result: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if manual_review_result.get("reviewed_commit_sha") != review_subject.get(
        "commit_sha"
    ):
        rejected.append("manual_review_artifact commit SHA must mirror review_subject")
    if manual_review_result.get("reviewed_commit_range") != review_subject.get(
        "commit_range"
    ):
        rejected.append(
            "manual_review_artifact commit range must mirror review_subject"
        )
    if manual_review_result.get("aggregate_score") != score.get("official_score"):
        rejected.append("manual_review_artifact aggregate score must mirror score")
    if manual_review_result.get("production_live_score") != score.get(
        "production_live_score"
    ):
        rejected.append(
            "manual_review_artifact production score must mirror score"
        )


def _inspect_aggregate_breakdown(path: Path) -> dict[str, Any]:
    data = _read_json_object(path)
    raw_phases = data.get("phases")
    phases = raw_phases if isinstance(raw_phases, list) else []
    phase45 = next(
        (
            item
            for item in phases
            if isinstance(item, Mapping) and item.get("phase_id") == PHASE_ID
        ),
        {},
    )
    return {
        "exists": path.is_file(),
        "json_object": bool(data),
        "phase45_present": bool(phase45),
        "phase45_local_score": _int_value(phase45.get("local_score")),
        "phase45_production_score": _int_value(phase45.get("production_score")),
        "phase45_pass_status": str(phase45.get("pass_status", "")),
        "weakest_local_phase_id": str(data.get("weakest_local_phase_id", "")),
        "aggregate_local": _int_value(data.get("aggregate_local")),
    }


def _inspect_ledger(path: Path) -> dict[str, Any]:
    rows = _read_jsonl_objects(path)
    official_rows = [
        row for row in rows if row.get("criterion") == "bhs_official"
    ]
    last_official = official_rows[-1] if official_rows else {}
    required_last_fields = (
        "ts",
        "record_kind",
        "pr_ref",
        "criterion",
        "delta_from",
        "delta_to",
        "evidence_kind",
        "evidence_ref",
        "why_other_unchanged",
        "reviewer_agent",
        "crc32",
    )
    return {
        "exists": path.is_file(),
        "row_count": len(rows),
        "official_row_count": len(official_rows),
        "last_official_delta_to": _int_value(last_official.get("delta_to")),
        "last_official_pr_ref": str(last_official.get("pr_ref", "")),
        "last_official_has_crc32": bool(str(last_official.get("crc32", "")).strip()),
        "last_official_has_required_fields": all(
            field in last_official for field in required_last_fields
        ),
    }


def _source_blockers(
    file_existence: Mapping[str, bool],
    inspections: Mapping[str, Any],
) -> list[str]:
    blockers: list[str] = [
        f"missing required source file: {name}"
        for name, exists in file_existence.items()
        if not exists
    ]
    for surface in (
        "manual_review_evidence",
        "bhs_rubric_tests",
        "manual_review_tests",
        "ledger_validator",
        "aggregate_validator",
        "pr_validator",
    ):
        results = inspections.get(surface, {})
        if not isinstance(results, Mapping):
            blockers.append(f"{surface} inspection did not return token results")
            continue
        blockers.extend(
            f"{surface}.{name} did not pass source inspection"
            for name, passed in results.items()
            if passed is not True
        )

    aggregate = _mapping(inspections.get("aggregate_breakdown_shape"))
    if aggregate.get("phase45_present") is not True:
        blockers.append("aggregate_breakdown_shape.phase45_present is false")
    if aggregate.get("phase45_local_score") is None:
        blockers.append("aggregate_breakdown_shape.phase45_local_score is missing")

    ledger = _mapping(inspections.get("ledger_shape"))
    if _int_value(ledger.get("official_row_count")) is None:
        blockers.append("ledger_shape.official_row_count is missing")
    elif int(ledger["official_row_count"]) < 1:
        blockers.append("ledger_shape.official_row_count must be positive")
    if ledger.get("last_official_has_required_fields") is not True:
        blockers.append("ledger_shape.last_official_has_required_fields is false")
    return blockers


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _read_jsonl_objects(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return rows
    for line in lines:
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            rows.append(payload)
    return rows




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
