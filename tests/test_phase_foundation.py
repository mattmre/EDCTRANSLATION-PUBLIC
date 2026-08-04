from __future__ import annotations

import json
from pathlib import Path

import yaml

from scripts.validate_phase_foundation import EXPECTED_PHASE_IDS, validate_repository


def _write_minimal_foundation(root: Path) -> None:
    (root / "docs").mkdir()
    (root / "out").mkdir()

    (root / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                'name = "edc-translation"',
                'version = "0.1.0"',
                'description = "Standalone EDC translation service skeleton."',
                'readme = "README.md"',
                'requires-python = ">=3.11"',
                "",
                "[project.scripts]",
                'edc-translation = "edc_translation.cli:main"',
                "",
                "[tool.pytest.ini_options]",
                'testpaths = ["tests"]',
            ]
        ),
        encoding="utf-8",
    )
    (root / "README.md").write_text("# EDC Translation\n", encoding="utf-8")
    (root / "BHS_STATUS.md").write_text(
        "claimable_100 false\nproduction/live evidence is not complete\n",
        encoding="utf-8",
    )

    criteria_rows = []
    corpus_phases = []
    aggregate_phases = []
    scorecard_rows = []
    ledger_rows = []
    for phase_id in EXPECTED_PHASE_IDS:
        number = phase_id[-2:]
        requirement_id = f"R-PHASE-{number}-1"
        criteria_rows.append(
            {
                "phase_id": phase_id,
                "requirement_id": requirement_id,
                "acceptance_evidence": f"{phase_id} has auditable evidence.",
                "source_doc": "docs/bhs-phase-scorecard-2026-05-23.md",
                "source_line": int(number),
                "status": "in-progress",
                "test_harness_path": "scripts/validate_phase_foundation.py",
            }
        )
        corpus_phases.append(
            {
                "phase_id": phase_id,
                "requirement_ids": [requirement_id],
                "prs": [],
                "commits": [],
            }
        )
        aggregate_phases.append(
            {
                "phase_id": phase_id,
                "phase_name": f"Phase {number}",
                "local_score": 0,
                "production_score": 0,
                "threshold": 100,
                "in_scope": True,
                "pass_status": "partial",
            }
        )
        scorecard_rows.append(
            f"| {phase_id} | Phase {number} | 0 | partial | `artifact` | blocker |"
        )
        ledger_rows.append(
            f"| {phase_id} | Phase {number} | 0 | partial | 0 | 1 |"
        )

    (root / "phase-criteria.yaml").write_text(
        yaml.safe_dump({"rows": criteria_rows}, sort_keys=False),
        encoding="utf-8",
    )
    (root / "phase-corpus.yaml").write_text(
        yaml.safe_dump({"phases": corpus_phases}, sort_keys=False),
        encoding="utf-8",
    )
    (root / "out" / "bhs-aggregate-breakdown.json").write_text(
        json.dumps(
            {
                "phases": aggregate_phases,
                "weakest_local_phase_id": "PHASE-01",
                "weakest_production_phase_id": "PHASE-01",
                "aggregate_local": 0,
                "aggregate_production": 0,
                "controlling_score_id": "weakest_local",
                "cap_reason": "weakest_local_below_threshold",
                "categories": [
                    {
                        "category_id": "program_complete",
                        "score": 0,
                        "threshold": 100,
                        "in_scope": True,
                        "controlling": True,
                    }
                ],
                "lowest_relevant_score": {
                    "category_id": "program_complete",
                    "score": 0,
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "docs" / "bhs-phase-scorecard-2026-05-23.md").write_text(
        "\n".join(
            [
                "# BHS Phase Scorecard - 2026-05-23",
                "",
                "This is not a claimable BHS 100 result.",
                "Machine-bindable artifacts: phase-criteria.yaml and out/bhs-aggregate-breakdown.json.",
                "",
                "| Phase | Title | BHS score | Status | Decisive evidence | Blocker for 100 |",
                "|---|---|---:|---|---|---|",
                *scorecard_rows,
            ]
        ),
        encoding="utf-8",
    )
    (root / "docs" / "phase-sprint-ledger.md").write_text(
        "\n".join(
            [
                "# Phase-Completion Sprint — Master Ledger",
                "",
                "| Phase | Title | Score | Status | Agent-fixable | Ext. blockers |",
                "|---|---|---:|---|---:|---:|",
                *ledger_rows,
            ]
        ),
        encoding="utf-8",
    )


def _messages(root: Path) -> list[str]:
    return [issue.format() for issue in validate_repository(root)]


def test_valid_minimal_foundation_passes(tmp_path: Path):
    _write_minimal_foundation(tmp_path)

    assert validate_repository(tmp_path) == []


def test_missing_required_artifact_fails(tmp_path: Path):
    _write_minimal_foundation(tmp_path)
    (tmp_path / "BHS_STATUS.md").unlink()

    assert any(
        "BHS_STATUS.md: required foundation artifact is missing" in message
        for message in _messages(tmp_path)
    )


def test_criteria_must_declare_exact_phase_range(tmp_path: Path):
    _write_minimal_foundation(tmp_path)
    data = yaml.safe_load((tmp_path / "phase-criteria.yaml").read_text(encoding="utf-8"))
    data["rows"] = data["rows"][1:]
    data["rows"].append(
        {
            **data["rows"][-1],
            "phase_id": "PHASE-50",
            "requirement_id": "R-PHASE-50-1",
        }
    )
    (tmp_path / "phase-criteria.yaml").write_text(
        yaml.safe_dump(data, sort_keys=False),
        encoding="utf-8",
    )

    messages = _messages(tmp_path)

    assert any("criteria rows declares unexpected phases: PHASE-50" in message for message in messages)
    assert any("criteria rows is missing phases: PHASE-01" in message for message in messages)


def test_aggregate_must_declare_exact_phase_range(tmp_path: Path):
    _write_minimal_foundation(tmp_path)
    path = tmp_path / "out" / "bhs-aggregate-breakdown.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["phases"].append({**data["phases"][-1], "phase_id": "PHASE-49"})
    path.write_text(json.dumps(data), encoding="utf-8")

    messages = _messages(tmp_path)

    assert any("aggregate phases declares duplicate phases: PHASE-49" in message for message in messages)
    assert any("aggregate phases must declare exactly PHASE-01..PHASE-49 in order" in message for message in messages)


def test_criteria_status_must_match_aggregate_status(tmp_path: Path):
    _write_minimal_foundation(tmp_path)
    path = tmp_path / "phase-criteria.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["rows"][38]["status"] = "blocked"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    assert any(
        "PHASE-39 pass_status 'partial' contradicts phase-criteria status 'blocked'"
        in message
        for message in _messages(tmp_path)
    )


def test_criteria_rejects_unknown_status(tmp_path: Path):
    _write_minimal_foundation(tmp_path)
    path = tmp_path / "phase-criteria.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["rows"][0]["status"] = "almost-done"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    assert any(
        "PHASE-01 has unsupported status 'almost-done'" in message
        for message in _messages(tmp_path)
    )


def test_passed_phase_requires_score_at_threshold(tmp_path: Path):
    _write_minimal_foundation(tmp_path)
    criteria_path = tmp_path / "phase-criteria.yaml"
    criteria = yaml.safe_load(criteria_path.read_text(encoding="utf-8"))
    criteria["rows"][0]["status"] = "satisfied"
    criteria_path.write_text(yaml.safe_dump(criteria, sort_keys=False), encoding="utf-8")

    aggregate_path = tmp_path / "out" / "bhs-aggregate-breakdown.json"
    aggregate = json.loads(aggregate_path.read_text(encoding="utf-8"))
    aggregate["phases"][0]["pass_status"] = "passed"
    aggregate_path.write_text(json.dumps(aggregate), encoding="utf-8")

    for relative_path in (
        "docs/bhs-phase-scorecard-2026-05-23.md",
        "docs/phase-sprint-ledger.md",
    ):
        path = tmp_path / relative_path
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "| PHASE-01 | Phase 01 | 0 | partial |",
                "| PHASE-01 | Phase 01 | 0 | satisfied |",
            ),
            encoding="utf-8",
        )

    assert any(
        "PHASE-01 cannot be passed with local_score 0 below threshold 100"
        in message
        for message in _messages(tmp_path)
    )


def test_ledger_rejects_duplicate_phase_rows(tmp_path: Path):
    _write_minimal_foundation(tmp_path)
    path = tmp_path / "docs" / "phase-sprint-ledger.md"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "\n| PHASE-49 | Phase 49 | 0 | partial | 0 | 1 |\n",
        encoding="utf-8",
    )

    messages = _messages(tmp_path)
    assert any(
        "ledger state rows declares duplicate phases: PHASE-49" in message
        for message in messages
    )
    assert any(
        "ledger state rows must declare exactly PHASE-01..PHASE-49 in order"
        in message
        for message in messages
    )


def test_scorecard_and_ledger_must_match_aggregate_score_and_status(tmp_path: Path):
    _write_minimal_foundation(tmp_path)
    aggregate_path = tmp_path / "out" / "bhs-aggregate-breakdown.json"
    aggregate = json.loads(aggregate_path.read_text(encoding="utf-8"))
    aggregate["phases"][45]["local_score"] = 98
    aggregate_path.write_text(json.dumps(aggregate), encoding="utf-8")

    for relative_path in (
        "docs/bhs-phase-scorecard-2026-05-23.md",
        "docs/phase-sprint-ledger.md",
    ):
        path = tmp_path / relative_path
        text = path.read_text(encoding="utf-8").replace(
            "| PHASE-46 | Phase 46 | 0 | partial |",
            "| PHASE-46 | Phase 46 | 100 | satisfied |",
        )
        path.write_text(text, encoding="utf-8")

    messages = _messages(tmp_path)
    assert any(
        "docs/bhs-phase-scorecard-2026-05-23.md: PHASE-46 status 'satisfied' "
        "contradicts aggregate pass_status 'partial'" in message
        for message in messages
    )
    assert any(
        "docs/phase-sprint-ledger.md: PHASE-46 score 100 contradicts aggregate "
        "local_score 98" in message
        for message in messages
    )
