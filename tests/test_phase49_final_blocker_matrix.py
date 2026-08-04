from __future__ import annotations

import json
from pathlib import Path

from edc_translation.final_bhs_blocker_matrix import (
    ARTIFACT_CLASSES,
    BHS_100_BLOCKERS,
    SCHEMA_VERSION,
    build_final_blocker_matrix,
    classify_blocker,
    describe_phase49_bhs_100_blockers,
    expected_phase_ids,
    final_bhs_blocker_matrix_contract,
    inspect_final_bhs_blocker_sources,
    parse_phase_scorecard,
    phase49_final_blocker_matrix_summary,
    validate_final_blocker_matrix,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase49_contract_is_offline_and_nonclaiming() -> None:
    contract = final_bhs_blocker_matrix_contract()

    assert contract["phase"] == "PHASE-49"
    assert contract["scope"] == "final_bhs_blocker_matrix_source_contract"
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["manual_review_claimed"] is False
    assert contract["official_bhs_100_claimed"] is False
    assert contract["claimable_100"] is False
    assert contract["shells_out"] is False
    assert contract["mutates_repo_state"] is False
    assert contract["expected_phase_ids"] == expected_phase_ids()
    assert contract["artifact_classes"] == list(ARTIFACT_CLASSES)
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase49_parses_scorecard_and_generates_current_matrix() -> None:
    scorecard = (ROOT / "docs/bhs-phase-scorecard-2026-05-23.md").read_text(
        encoding="utf-8"
    )

    rows = parse_phase_scorecard(scorecard)
    matrix = build_final_blocker_matrix(rows)
    validation = validate_final_blocker_matrix(rows, matrix)

    assert [row.phase_id for row in rows] == expected_phase_ids()
    assert rows[0].score == 95
    assert rows[-1].phase_id == "PHASE-49"
    assert rows[-1].score < 100
    assert rows[-1].status == "blocked"
    assert validation["valid"] is True
    assert validation["phases_with_empty_blockers"] == []
    assert len(matrix) == sum(1 for row in rows if row.score < 100)
    assert matrix[0].phase_id == "PHASE-01"
    assert matrix[-1].phase_id == "PHASE-49"
    assert "claimability" in matrix[-1].required_artifact_classes
    assert "live/product" in matrix[-1].required_artifact_classes
    assert "production" in matrix[-1].required_artifact_classes
    assert "manual review" in matrix[-1].required_artifact_classes


def test_phase49_source_inspection_uses_scorecard_and_aggregate() -> None:
    inspection = inspect_final_bhs_blocker_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["manual_review_claimed"] is False
    assert inspection["official_bhs_100_claimed"] is False
    assert inspection["claimable_100"] is False
    assert inspection["shells_out"] is False
    assert inspection["mutates_repo_state"] is False
    assert all(inspection["file_existence"].values())
    assert inspection["scorecard"]["coverage"]["covers_expected_range"] is True
    assert inspection["aggregate_breakdown"]["coverage"]["covers_expected_range"] is True
    assert inspection["matrix_validation"]["valid"] is True
    assert inspection["source_blockers"] == []
    aggregate = json.loads((ROOT / "out/bhs-aggregate-breakdown.json").read_text())
    expected_weakest = min(
        (phase for phase in aggregate["phases"] if phase["in_scope"]),
        key=lambda phase: (phase["local_score"], phase["phase_id"]),
    )["phase_id"]
    assert inspection["aggregate_breakdown"]["weakest_local_phase_id"] == expected_weakest
    assert inspection["aggregate_breakdown"]["aggregate_local"] == 0
    assert inspection["aggregate_breakdown"]["non_100_categories"]
    assert inspection["artifact_class_counts"]["production"] > 0
    assert inspection["artifact_class_counts"]["manual review"] > 0
    assert inspection["artifact_class_counts"]["claimability"] > 0


def test_phase49_missing_blocker_detection_fail_closes() -> None:
    rows = parse_phase_scorecard(_scorecard_with_missing_blocker())
    matrix = build_final_blocker_matrix(rows)
    validation = validate_final_blocker_matrix(rows, matrix)

    assert validation["valid"] is False
    assert validation["expected_sub_100_phase_ids"] == ["PHASE-01", "PHASE-03"]
    assert validation["phases_with_empty_blockers"] == ["PHASE-03"]
    assert validation["missing_matrix_entries"] == []


def test_phase49_classification_maps_blocker_text_to_artifact_classes() -> None:
    assert classify_blocker(
        "Reviewed non-mock live-smoke artifact and deployed product E2E are missing."
    ) == ("live/product", "manual review")
    assert classify_blocker(
        "Production CNPG/Postgres backup and restore drill evidence is missing."
    ) == ("production",)
    assert classify_blocker(
        "Current independent human/Tier-B reviewed score artifact tied to HEAD is missing."
    ) == ("manual review",)
    assert classify_blocker(
        "Official BHS 100 and claimable_100 remain blocked by phase closure."
    ) == ("claimability",)
    assert classify_blocker(
        "Local source inspection and PR body validation are pending."
    ) == ("local",)


def test_phase49_source_inspection_fail_closes_for_missing_root(
    tmp_path: Path,
) -> None:
    inspection = inspect_final_bhs_blocker_sources(root=tmp_path)

    assert inspection["claimable_100"] is False
    assert not any(inspection["file_existence"].values())
    assert inspection["scorecard"]["coverage"]["missing_phase_ids"] == (
        expected_phase_ids()
    )
    assert inspection["matrix_validation"]["valid"] is True
    assert inspection["matrix"] == []
    assert any(
        blocker.startswith("missing required source file:")
        for blocker in inspection["source_blockers"]
    )
    assert any(
        "scorecard missing phase coverage" in blocker
        for blocker in inspection["source_blockers"]
    )


def test_phase49_source_inspection_detects_missing_scorecard_blocker(
    tmp_path: Path,
) -> None:
    docs = tmp_path / "docs"
    out = tmp_path / "out"
    docs.mkdir()
    out.mkdir()
    (docs / "bhs-phase-scorecard-2026-05-23.md").write_text(
        _scorecard_with_missing_blocker(),
        encoding="utf-8",
    )
    (out / "bhs-aggregate-breakdown.json").write_text(
        json.dumps(
            {
                "phases": [
                    {
                        "phase_id": phase_id,
                        "phase_name": phase_id,
                        "local_score": 100,
                        "production_score": 0,
                        "threshold": 100,
                        "in_scope": True,
                        "pass_status": "passed",
                    }
                    for phase_id in expected_phase_ids()
                ],
                "categories": [],
            }
        ),
        encoding="utf-8",
    )

    inspection = inspect_final_bhs_blocker_sources(root=tmp_path)

    assert inspection["matrix_validation"]["valid"] is False
    assert inspection["matrix_validation"]["phases_with_empty_blockers"] == [
        "PHASE-03"
    ]
    assert any(
        "matrix phases_with_empty_blockers: PHASE-03" == blocker
        for blocker in inspection["source_blockers"]
    )


def test_phase49_summary_remains_nonclaimable() -> None:
    summary = phase49_final_blocker_matrix_summary(root=ROOT)

    assert summary["phase"] == "PHASE-49"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["manual_review_claimed"] is False
    assert summary["official_bhs_100_claimed"] is False
    assert summary["claimable_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert describe_phase49_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def _scorecard_with_missing_blocker() -> str:
    return """
| Phase | Title | BHS score | Status | Decisive evidence | Blocker for 100 |
|---|---|---:|---|---|---|
| PHASE-01 | One | 99 | partial | local tests | Production proof is missing. |
| PHASE-02 | Two | 100 | satisfied | contract tests | None for current scope. |
| PHASE-03 | Three | 88 | partial | source inspection | None |
"""
