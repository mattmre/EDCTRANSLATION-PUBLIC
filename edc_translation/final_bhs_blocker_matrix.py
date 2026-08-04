"""PHASE-49 final BHS blocker matrix helpers.

The helpers in this module inspect checked-in local governance files only.
They do not mutate scorecards, rewrite aggregates, contact external systems, or
claim official BHS 100 / claimable_100.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Mapping


SCHEMA_VERSION = "phase49.final_blocker_matrix.v1"
EXPECTED_PHASE_IDS = tuple(f"PHASE-{number:02d}" for number in range(1, 50))

ArtifactClass = Literal[
    "local",
    "live/product",
    "production",
    "manual review",
    "claimability",
]

ARTIFACT_CLASSES: tuple[ArtifactClass, ...] = (
    "local",
    "live/product",
    "production",
    "manual review",
    "claimability",
)

REQUIRED_SOURCE_FILES = {
    "scorecard": "docs/bhs-phase-scorecard-2026-05-23.md",
    "aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
}

BHS_100_BLOCKERS = (
    "At least one in-scope phase remains below 100 in the scorecard.",
    "Every below-100 phase must carry explicit blocker text before governance can evaluate closure.",
    "Aggregate categories still report non-100 controlling scores, so local parsing cannot make the program claimable.",
    "Production/live artifacts and independent manual review remain required before any official BHS 100 or claimable_100 assertion.",
)

NO_BLOCKER_TEXT = {
    "",
    "-",
    "none",
    "n/a",
    "na",
    "none.",
    "not applicable",
}

CLASSIFICATION_PATTERNS: tuple[tuple[ArtifactClass, tuple[str, ...]], ...] = (
    (
        "local",
        (
            "local",
            "source",
            "criteria",
            "corpus",
            "validator",
            "fixture",
            "unit",
            "tests",
            "hosted ci",
            "github actions",
            "pr body",
            "ledger",
            "sticky caveat",
            "research-source",
        ),
    ),
    (
        "live/product",
        (
            "product e2e",
            "product live",
            "product surface",
            "e2e",
            "live smoke",
            "live-smoke",
            "non-mock",
            "deployed",
            "demo",
            "browser session",
            "client evidence",
            "runtime smoke",
            "live provider",
        ),
    ),
    (
        "production",
        (
            "production",
            "cluster",
            "kubernetes",
            "kubeconfig",
            "helm",
            "argocd",
            "gitops",
            "cnpg",
            "postgres",
            "database",
            "kafka",
            "strimzi",
            "keda",
            "scaledobject",
            "gpu",
            "model provenance",
            "model cache",
            "ct2",
            "secret",
            "oidc",
            "jwks",
            "ldap",
            "rbac",
            "networkpolicy",
            "audit store",
            "token",
            "backup",
            "restore",
            "rollout",
            "rollback",
            "sbom",
            "signature",
            "vulnerability",
            "custody",
            "object storage",
            "kms",
            "tsa",
            "rfc3161",
            "retention",
            "legal hold",
            "residency",
            "baa",
            "zero-retention",
            "sandbox",
            "external provider",
            "worker runtime",
            "durable",
        ),
    ),
    (
        "manual review",
        (
            "manual",
            "review",
            "reviewed",
            "approval",
            "approved",
            "sign-off",
            "certification",
            "human",
            "tier-b",
            "independent",
            "legal/security/operator",
        ),
    ),
    (
        "claimability",
        (
            "claimable",
            "bhs 100",
            "official",
            "score-100",
            "score 100",
            "phase closure",
            "final",
        ),
    ),
)


@dataclass(frozen=True)
class PhaseScorecardRow:
    phase_id: str
    title: str
    score: int
    status: str
    decisive_evidence: str
    blocker_for_100: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BlockerMatrixEntry:
    phase_id: str
    phase_title: str
    score: int
    status: str
    blocker: str
    required_artifact_classes: tuple[ArtifactClass, ...]
    decisive_evidence: str

    def to_dict(self) -> dict[str, Any]:
        row = asdict(self)
        row["required_artifact_classes"] = list(self.required_artifact_classes)
        return row


def expected_phase_ids() -> list[str]:
    """Return the canonical PHASE-01 through PHASE-49 identifiers."""

    return list(EXPECTED_PHASE_IDS)


def parse_phase_scorecard(scorecard_text: str) -> list[PhaseScorecardRow]:
    """Parse the BHS phase scorecard markdown table."""

    rows: list[PhaseScorecardRow] = []
    for line in scorecard_text.splitlines():
        if not re.match(r"^\|\s*PHASE-\d{2}\s*\|", line):
            continue
        cells = _split_markdown_row(line)
        if len(cells) != 6:
            continue
        score = _parse_score(cells[2])
        if score is None:
            continue
        rows.append(
            PhaseScorecardRow(
                phase_id=cells[0],
                title=cells[1],
                score=score,
                status=cells[3],
                decisive_evidence=cells[4],
                blocker_for_100=cells[5],
            )
        )
    return rows


def build_final_blocker_matrix(
    scorecard_rows: list[PhaseScorecardRow],
) -> list[BlockerMatrixEntry]:
    """Build a deterministic blocker matrix for every scorecard phase below 100."""

    matrix: list[BlockerMatrixEntry] = []
    for row in sorted(scorecard_rows, key=lambda item: item.phase_id):
        if row.score >= 100:
            continue
        blocker = _normalize_space(row.blocker_for_100)
        matrix.append(
            BlockerMatrixEntry(
                phase_id=row.phase_id,
                phase_title=row.title,
                score=row.score,
                status=row.status,
                blocker=blocker,
                required_artifact_classes=classify_blocker(blocker),
                decisive_evidence=row.decisive_evidence,
            )
        )
    return matrix


def classify_blocker(blocker: str) -> tuple[ArtifactClass, ...]:
    """Map a blocker sentence to the artifact classes needed to close it."""

    text = blocker.casefold()
    matched: list[ArtifactClass] = []
    for artifact_class, patterns in CLASSIFICATION_PATTERNS:
        if any(pattern in text for pattern in patterns):
            matched.append(artifact_class)

    if not matched:
        matched.append("claimability")
    if "production" in matched and "manual review" not in matched:
        review_terms = ("approved", "accepted", "sign-off", "reviewed")
        if any(term in text for term in review_terms):
            matched.append("manual review")
    return tuple(
        artifact_class
        for artifact_class in ARTIFACT_CLASSES
        if artifact_class in set(matched)
    )


def validate_final_blocker_matrix(
    scorecard_rows: list[PhaseScorecardRow],
    matrix: list[BlockerMatrixEntry],
) -> dict[str, Any]:
    """Validate that every sub-100 phase has explicit blocker coverage."""

    row_by_phase = {row.phase_id: row for row in scorecard_rows}
    expected_sub_100 = [
        row.phase_id
        for row in sorted(scorecard_rows, key=lambda item: item.phase_id)
        if row.score < 100
    ]
    matrix_by_phase = {entry.phase_id: entry for entry in matrix}

    missing_matrix_entries = [
        phase_id for phase_id in expected_sub_100 if phase_id not in matrix_by_phase
    ]
    unexpected_matrix_entries = [
        entry.phase_id for entry in matrix if row_by_phase.get(entry.phase_id, None) is None
    ]
    phases_with_empty_blockers = [
        phase_id
        for phase_id in expected_sub_100
        if _missing_blocker_text(matrix_by_phase.get(phase_id))
    ]
    phases_with_no_artifact_class = [
        entry.phase_id
        for entry in matrix
        if entry.phase_id in expected_sub_100
        and not entry.required_artifact_classes
    ]

    valid = not (
        missing_matrix_entries
        or unexpected_matrix_entries
        or phases_with_empty_blockers
        or phases_with_no_artifact_class
    )
    return {
        "valid": valid,
        "expected_sub_100_phase_ids": expected_sub_100,
        "matrix_phase_ids": [entry.phase_id for entry in matrix],
        "missing_matrix_entries": missing_matrix_entries,
        "unexpected_matrix_entries": unexpected_matrix_entries,
        "phases_with_empty_blockers": phases_with_empty_blockers,
        "phases_with_no_artifact_class": phases_with_no_artifact_class,
    }


def final_bhs_blocker_matrix_contract() -> dict[str, Any]:
    """Return the PHASE-49 local blocker matrix contract."""

    return {
        "phase": "PHASE-49",
        "scope": "final_bhs_blocker_matrix_source_contract",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "manual_review_claimed": False,
        "official_bhs_100_claimed": False,
        "claimable_100": False,
        "shells_out": False,
        "mutates_repo_state": False,
        "expected_phase_ids": expected_phase_ids(),
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "artifact_classes": list(ARTIFACT_CLASSES),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_final_bhs_blocker_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect local scorecard and aggregate sources for PHASE-49 governance."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    scorecard_rows = parse_phase_scorecard(_read_text(paths["scorecard"]))
    matrix = build_final_blocker_matrix(scorecard_rows)
    aggregate = _inspect_aggregate(paths["aggregate_breakdown"])
    coverage = _coverage_result(row.phase_id for row in scorecard_rows)
    matrix_validation = validate_final_blocker_matrix(scorecard_rows, matrix)
    source_blockers = _source_blockers(
        file_existence={name: path.is_file() for name, path in paths.items()},
        scorecard_coverage=coverage,
        matrix_validation=matrix_validation,
        aggregate=aggregate,
    )

    return {
        "phase": "PHASE-49",
        "scope": "local_source_inspection",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "manual_review_claimed": False,
        "official_bhs_100_claimed": False,
        "claimable_100": False,
        "shells_out": False,
        "mutates_repo_state": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": {name: path.is_file() for name, path in paths.items()},
        "scorecard": {
            "phase_ids": _sorted_phase_ids(row.phase_id for row in scorecard_rows),
            "coverage": coverage,
            "sub_100_phase_ids": matrix_validation["expected_sub_100_phase_ids"],
            "sub_100_phase_count": len(matrix),
        },
        "aggregate_breakdown": aggregate,
        "matrix": [entry.to_dict() for entry in matrix],
        "matrix_validation": matrix_validation,
        "artifact_class_counts": _artifact_class_counts(matrix),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": _remaining_blockers(
            source_blockers=source_blockers,
            aggregate=aggregate,
        ),
    }


def phase49_final_blocker_matrix_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-49 contract and local source inspection."""

    inspection = inspect_final_bhs_blocker_sources(root=root)
    return {
        "phase": "PHASE-49",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "manual_review_claimed": False,
        "official_bhs_100_claimed": False,
        "claimable_100": False,
        "contract": final_bhs_blocker_matrix_contract(),
        "source_inspection": inspection,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase49_bhs_100_blockers() -> list[str]:
    """Return PHASE-49 blockers that remain after local matrix inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_aggregate(path: Path) -> dict[str, Any]:
    data = _load_json(path)
    phases = data.get("phases", []) if isinstance(data, Mapping) else []
    rows = [row for row in phases if isinstance(row, Mapping)]
    phase_ids = [
        row["phase_id"]
        for row in rows
        if isinstance(row.get("phase_id"), str)
    ]
    sub_100_phase_ids = [
        row["phase_id"]
        for row in rows
        if isinstance(row.get("phase_id"), str)
        and _int_or_default(row.get("local_score"), 0) < 100
    ]
    categories = data.get("categories", [])
    category_scores = {
        str(row.get("category_id")): row.get("score")
        for row in categories
        if isinstance(row, Mapping)
    } if isinstance(categories, list) else {}
    non_100_categories = {
        category_id: score
        for category_id, score in category_scores.items()
        if _int_or_default(score, 0) < 100
    }
    return {
        "phase_ids": _sorted_phase_ids(phase_ids),
        "coverage": _coverage_result(phase_ids),
        "sub_100_phase_ids": _sorted_phase_ids(sub_100_phase_ids),
        "weakest_local_phase_id": data.get("weakest_local_phase_id"),
        "weakest_production_phase_id": data.get("weakest_production_phase_id"),
        "aggregate_local": data.get("aggregate_local"),
        "aggregate_production": data.get("aggregate_production"),
        "controlling_score_id": data.get("controlling_score_id"),
        "cap_reason": data.get("cap_reason"),
        "lowest_relevant_score": data.get("lowest_relevant_score"),
        "category_scores": category_scores,
        "non_100_categories": non_100_categories,
    }


def _source_blockers(
    *,
    file_existence: Mapping[str, bool],
    scorecard_coverage: Mapping[str, Any],
    matrix_validation: Mapping[str, Any],
    aggregate: Mapping[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    if scorecard_coverage.get("missing_phase_ids"):
        blockers.append(
            "scorecard missing phase coverage: "
            + ", ".join(scorecard_coverage["missing_phase_ids"])
        )
    if scorecard_coverage.get("unexpected_phase_ids"):
        blockers.append(
            "scorecard contains unexpected phase ids: "
            + ", ".join(scorecard_coverage["unexpected_phase_ids"])
        )
    if not matrix_validation.get("valid"):
        for field in (
            "missing_matrix_entries",
            "unexpected_matrix_entries",
            "phases_with_empty_blockers",
            "phases_with_no_artifact_class",
        ):
            values = matrix_validation.get(field, [])
            if values:
                blockers.append(f"matrix {field}: {', '.join(values)}")
    aggregate_coverage = aggregate.get("coverage", {})
    if aggregate_coverage.get("missing_phase_ids"):
        blockers.append(
            "aggregate missing phase coverage: "
            + ", ".join(aggregate_coverage["missing_phase_ids"])
        )
    if aggregate_coverage.get("unexpected_phase_ids"):
        blockers.append(
            "aggregate contains unexpected phase ids: "
            + ", ".join(aggregate_coverage["unexpected_phase_ids"])
        )
    return blockers


def _remaining_blockers(
    *,
    source_blockers: list[str],
    aggregate: Mapping[str, Any],
) -> list[str]:
    blockers = list(BHS_100_BLOCKERS)
    if source_blockers:
        blockers.append("One or more local PHASE-49 source checks still fail.")
    if aggregate.get("non_100_categories"):
        categories = ", ".join(
            f"{name}={score}"
            for name, score in aggregate["non_100_categories"].items()
        )
        blockers.append(f"Aggregate category scores remain below 100: {categories}.")
    return blockers


def _artifact_class_counts(
    matrix: list[BlockerMatrixEntry],
) -> dict[ArtifactClass, int]:
    return {
        artifact_class: sum(
            artifact_class in entry.required_artifact_classes
            for entry in matrix
        )
        for artifact_class in ARTIFACT_CLASSES
    }


def _missing_blocker_text(entry: BlockerMatrixEntry | None) -> bool:
    if entry is None:
        return True
    return entry.blocker.strip().casefold() in NO_BLOCKER_TEXT


def _coverage_result(phase_ids: Any) -> dict[str, Any]:
    present = set(_string_list(phase_ids))
    expected = set(EXPECTED_PHASE_IDS)
    missing = sorted(expected - present)
    extras = sorted(present - expected)
    return {
        "covers_expected_range": not missing and not extras,
        "phase_count": len(present & expected),
        "missing_phase_ids": missing,
        "unexpected_phase_ids": extras,
    }


def _split_markdown_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [_normalize_space(cell) for cell in stripped.split("|")]


def _parse_score(value: str) -> int | None:
    try:
        return int(value.strip())
    except ValueError:
        return None


def _sorted_phase_ids(values: Any) -> list[str]:
    def sort_key(value: str) -> tuple[int, str]:
        match = re.match(r"^PHASE-(\d{2})$", value)
        return (int(match.group(1)), value) if match else (999, value)

    return sorted(set(_string_list(values)), key=sort_key)


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        return []
    if isinstance(value, list | tuple | set):
        return [item for item in value if isinstance(item, str)]
    try:
        return [item for item in value if isinstance(item, str)]
    except TypeError:
        return []


def _normalize_space(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _int_or_default(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
