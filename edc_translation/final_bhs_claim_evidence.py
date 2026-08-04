"""PHASE-49 final BHS claimability evidence helper.

This module performs local, typed claimability checks only. It never creates
live smoke, production, product, or manual review evidence.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
    live_smoke_artifact_status,
    production_evidence_status,
)
from edc_translation.manual_review_evidence import (
    phase30_bhs_100_blockers,
    validate_manual_review_score_artifact,
)


PHASE_ID = "PHASE-49"
SCHEMA_VERSION = "phase49.final_bhs_claim_evidence.v1"
FULL_SCORE = 100

DEFAULT_SCORECARD_PATH = "docs/bhs-phase-scorecard-2026-05-23.md"
DEFAULT_AGGREGATE_PATH = "out/bhs-aggregate-breakdown.json"
EXPECTED_PHASE_IDS = tuple(f"PHASE-{number:02d}" for number in range(1, 50))

REQUIRED_EVIDENCE_CLASSES = (
    "scorecard",
    "aggregate_breakdown",
    "bhs_run_manifest",
    "manual_review",
    "live_smoke",
    "production_evidence",
)


@dataclass(frozen=True)
class EvidenceClassStatus:
    evidence_class: str
    valid: bool
    blockers: list[str]
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase49_final_claim_contract() -> dict[str, Any]:
    """Return the PHASE-49 final claimability contract."""

    return {
        "phase": PHASE_ID,
        "schema_version": SCHEMA_VERSION,
        "scope": "local_final_bhs_claimability_evidence",
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "shells_out": False,
        "mutates_repo_state": False,
        "creates_live_or_production_evidence": False,
        "required_evidence_classes": list(REQUIRED_EVIDENCE_CLASSES),
        "scorecard_requirements": {
            "phase_49_score": FULL_SCORE,
            "phase_49_status": ["satisfied", "passed"],
            "must_not_declare_nonclaimable": True,
        },
        "aggregate_requirements": {
            "all_in_scope_phase_scores": FULL_SCORE,
            "aggregate_local": FULL_SCORE,
            "aggregate_production": FULL_SCORE,
            "all_categories": FULL_SCORE,
            "lowest_relevant_score": FULL_SCORE,
        },
        "bhs_run_requirements": {
            "claimable_100": True,
            "accepted_manifest_shapes": [
                "bhs_evidence_manifest",
                "cli_bhs_rubric",
                "flat_claimability_manifest",
            ],
        },
        "manual_review_contract": "PHASE-30 manual reviewed score artifact",
        "production_requirements": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "fail_closed": True,
    }


def final_bhs_claimability_summary(
    *,
    root: str | Path = ".",
    scorecard_path: str | Path = DEFAULT_SCORECARD_PATH,
    aggregate_path: str | Path = DEFAULT_AGGREGATE_PATH,
    bhs_run_manifest: str | Path | None = None,
    manual_review_artifact: str | Path | None = None,
    live_smoke_artifact: str | Path | None = None,
    production_env: Mapping[str, str] | None = None,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase49",
) -> dict[str, Any]:
    """Return final BHS claimability from explicit local evidence only."""

    root_path = Path(root)
    statuses = [
        _scorecard_status(_resolve(root_path, scorecard_path)),
        _aggregate_status(_resolve(root_path, aggregate_path)),
        _bhs_run_manifest_status(_optional_resolve(root_path, bhs_run_manifest)),
        _manual_review_status(
            _optional_resolve(root_path, manual_review_artifact),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
        ),
        _live_smoke_status(_optional_resolve(root_path, live_smoke_artifact)),
        _production_status(production_env),
    ]
    blockers = [
        f"{status.evidence_class}: {blocker}"
        for status in statuses
        for blocker in status.blockers
    ]
    claimable = not blockers and all(status.valid for status in statuses)
    return {
        "phase": PHASE_ID,
        "schema_version": SCHEMA_VERSION,
        "brutal_honesty_kit_version": BRUTAL_HONESTY_KIT_VERSION,
        "claimable_bhs_100": claimable,
        "official_bhs_score": FULL_SCORE if claimable else 0,
        "evidence_classes": {
            status.evidence_class: status.to_dict() for status in statuses
        },
        "blockers": blockers,
        "remaining_blockers_for_bhs_100": [] if claimable else _remaining_blockers(),
    }


def _scorecard_status(path: Path) -> EvidenceClassStatus:
    text = _read_text(path)
    blockers: list[str] = []
    row = _scorecard_phase_row(text, PHASE_ID)
    if not path.is_file():
        blockers.append("scorecard file is missing")
    if not row:
        blockers.append("PHASE-49 row is missing from scorecard")
    else:
        score = _int_or_none(row.get("score"))
        status = row.get("status", "").casefold()
        if score != FULL_SCORE:
            blockers.append("PHASE-49 scorecard score must be 100")
        if status not in {"satisfied", "passed"}:
            blockers.append("PHASE-49 scorecard status must be satisfied or passed")
    lowered = text.casefold()
    if "not a claimable bhs 100" in lowered or "claimable_100 false" in lowered:
        blockers.append("scorecard explicitly declares current result nonclaimable")
    return EvidenceClassStatus(
        evidence_class="scorecard",
        valid=not blockers,
        blockers=blockers,
        details={"path": str(path), "phase49_row": row},
    )


def _aggregate_status(path: Path) -> EvidenceClassStatus:
    data = _read_json_object(path)
    blockers: list[str] = []
    phases = [row for row in data.get("phases", []) if isinstance(row, Mapping)]
    by_phase = {str(row.get("phase_id")): row for row in phases}
    missing = [phase_id for phase_id in EXPECTED_PHASE_IDS if phase_id not in by_phase]
    if not path.is_file():
        blockers.append("aggregate breakdown file is missing")
    if missing:
        blockers.append("aggregate breakdown missing phases: " + ", ".join(missing))
    for phase_id in EXPECTED_PHASE_IDS:
        row = by_phase.get(phase_id)
        if not row or row.get("in_scope") is not True:
            continue
        if _int_or_none(row.get("local_score")) != FULL_SCORE:
            blockers.append(f"{phase_id} local_score must be 100")
        if _int_or_none(row.get("production_score")) != FULL_SCORE:
            blockers.append(f"{phase_id} production_score must be 100")
        if str(row.get("pass_status", "")).casefold() not in {"passed", "satisfied"}:
            blockers.append(f"{phase_id} pass_status must be passed or satisfied")
    if _int_or_none(data.get("aggregate_local")) != FULL_SCORE:
        blockers.append("aggregate_local must be 100")
    if _int_or_none(data.get("aggregate_production")) != FULL_SCORE:
        blockers.append("aggregate_production must be 100")
    lowest = data.get("lowest_relevant_score")
    if not isinstance(lowest, Mapping) or _int_or_none(lowest.get("score")) != FULL_SCORE:
        blockers.append("lowest_relevant_score.score must be 100")
    categories = [row for row in data.get("categories", []) if isinstance(row, Mapping)]
    if not categories:
        blockers.append("aggregate categories are missing")
    for category in categories:
        if category.get("in_scope") is True and _int_or_none(category.get("score")) != FULL_SCORE:
            blockers.append(f"category {category.get('category_id')} score must be 100")
    return EvidenceClassStatus(
        evidence_class="aggregate_breakdown",
        valid=not blockers,
        blockers=blockers,
        details={
            "path": str(path),
            "phase_count": len(phases),
            "aggregate_local": data.get("aggregate_local"),
            "aggregate_production": data.get("aggregate_production"),
        },
    )


def _bhs_run_manifest_status(path: Path | None) -> EvidenceClassStatus:
    if path is None:
        return EvidenceClassStatus(
            "bhs_run_manifest",
            False,
            ["bhs-run manifest path is missing"],
            {"path": ""},
        )
    data = _read_json_object(path)
    blockers: list[str] = []
    claimable = _extract_claimable_100(data)
    if not path.is_file():
        blockers.append("bhs-run manifest file is missing")
    if claimable is not True:
        blockers.append("bhs-run manifest claimable_100 must be true")
    if data.get("error"):
        blockers.append("bhs-run manifest must not contain an error")
    return EvidenceClassStatus(
        "bhs_run_manifest",
        not blockers,
        blockers,
        {"path": str(path), "claimable_100": claimable},
    )


def _manual_review_status(
    path: Path | None,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
) -> EvidenceClassStatus:
    if path is None:
        return EvidenceClassStatus(
            "manual_review",
            False,
            ["manual review artifact path is missing"],
            {"path": ""},
        )
    payload = _read_json_object(path)
    if not path.is_file():
        return EvidenceClassStatus(
            "manual_review",
            False,
            ["manual review artifact file is missing"],
            {"path": str(path)},
        )
    result = validate_manual_review_score_artifact(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return EvidenceClassStatus(
        "manual_review",
        result["valid"] is True,
        list(result["blockers"]),
        {"path": str(path), "result": result},
    )


def _live_smoke_status(path: Path | None) -> EvidenceClassStatus:
    if path is None:
        return EvidenceClassStatus(
            "live_smoke",
            False,
            ["live smoke artifact path is missing"],
            {"path": ""},
        )
    status = live_smoke_artifact_status(str(path))
    blockers = [] if status["valid"] else [status["reason"]]
    return EvidenceClassStatus(
        "live_smoke",
        bool(status["valid"]),
        blockers,
        status,
    )


def _production_status(production_env: Mapping[str, str] | None) -> EvidenceClassStatus:
    env = dict(production_env or {})
    results = production_evidence_status(env)
    blockers = [
        f"{item['requirement']} ({item['env']}): {item['reason']}"
        for item in results
        if item["valid"] is not True
    ]
    return EvidenceClassStatus(
        "production_evidence",
        not blockers,
        blockers,
        {
            "valid_count": len(results) - len(blockers),
            "required_count": len(results),
            "requirements": results,
        },
    )


def _scorecard_phase_row(text: str, phase_id: str) -> dict[str, Any]:
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 5 or cells[0] != phase_id:
            continue
        return {
            "phase_id": cells[0],
            "title": cells[1],
            "score": cells[2],
            "status": cells[3],
            "decisive_evidence": cells[4],
            "blocker": cells[5] if len(cells) > 5 else "",
        }
    return {}


def _extract_claimable_100(data: Mapping[str, Any]) -> bool | None:
    if "claimable_100" in data:
        return data.get("claimable_100") if isinstance(data.get("claimable_100"), bool) else None
    rubric = data.get("bhs_rubric")
    if isinstance(rubric, Mapping) and isinstance(rubric.get("claimable_100"), bool):
        return rubric["claimable_100"]
    return None


def _remaining_blockers() -> list[str]:
    return [
        "scorecard must no longer declare the current result nonclaimable",
        "aggregate breakdown must show every in-scope phase/category at 100",
        "strict bhs-run manifest must report claimable_100=true",
        "current independent manual reviewed score artifact must validate",
        "reviewed non-mock live smoke artifact must validate",
        "all typed production evidence classes must validate",
        *phase30_bhs_100_blockers(),
    ]


def _resolve(root: Path, path: str | Path) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else root / candidate


def _optional_resolve(root: Path, path: str | Path | None) -> Path | None:
    if path is None or str(path).strip() == "":
        return None
    return _resolve(root, path)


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
    return dict(payload) if isinstance(payload, Mapping) else {}


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.match(r"^\d+$", value.strip()):
        return int(value.strip())
    return None
