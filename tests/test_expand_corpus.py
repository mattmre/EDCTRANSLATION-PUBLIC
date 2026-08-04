"""Local tests for scripts/expand_corpus.py (issue #45, R57/R58 consumer).

Two concerns are covered here, both fully local (no network, no external
infra, no live providers):

1. ``phase-corpus.yaml`` -- the PHASE-03 decisive-evidence artifact -- is
   schema-validated DIRECTLY against
   ``docs/conventions/brutal-honesty-kit/v3.5/schemas/phase-corpus.schema.json``.
   Until now the repo artifact was only exercised indirectly (the PHASE-01
   foundation validator and PHASE-47 inspection). A negative case proves the
   schema actually rejects a malformed corpus, so a green run is meaningful.

2. The behaviour of ``expand_corpus.py`` itself: the pure
   ``compute_suggested_window`` function, the ``_extract_selection_block``
   parser, and the ``main`` CLI entrypoint end-to-end.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest
import yaml

from scripts.expand_corpus import (
    _extract_selection_block,
    _load_phase_corpus,
    compute_suggested_window,
)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = (
    ROOT
    / "docs"
    / "conventions"
    / "brutal-honesty-kit"
    / "v3.5"
    / "schemas"
    / "phase-corpus.schema.json"
)
REPO_CORPUS = ROOT / "phase-corpus.yaml"
FIXTURE_CORPUS = ROOT / "tests" / "fixtures" / "issue-45" / "phase-corpus.yaml"
SCRIPT = ROOT / "scripts" / "expand_corpus.py"


def _load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# 1. Direct schema validation of the phase-corpus.yaml artifact(s).
# --------------------------------------------------------------------------


def test_schema_file_is_present_and_parseable() -> None:
    schema = _load_schema()
    assert schema["$id"].endswith("phase-corpus.schema.json")
    assert schema["required"] == ["schema_version", "phases"]


def test_repo_phase_corpus_validates_against_schema() -> None:
    """The repo-root phase-corpus.yaml (PHASE-03 decisive evidence) MUST
    validate against its published schema. This is the direct check the
    debt item flagged as missing."""
    schema = _load_schema()
    data = yaml.safe_load(REPO_CORPUS.read_text(encoding="utf-8"))
    jsonschema.validate(instance=data, schema=schema)


def test_fixture_phase_corpus_validates_against_schema() -> None:
    schema = _load_schema()
    data = yaml.safe_load(FIXTURE_CORPUS.read_text(encoding="utf-8"))
    jsonschema.validate(instance=data, schema=schema)


def test_schema_rejects_wrong_schema_version() -> None:
    """A negative case so a green validate() above is load-bearing: the
    schema pins schema_version to the const "1.0"."""
    schema = _load_schema()
    bad = {
        "schema_version": "2.0",
        "phases": [{"phase_id": "PHASE-2", "prs": [1]}],
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=bad, schema=schema)


def test_schema_rejects_malformed_phase_id() -> None:
    schema = _load_schema()
    bad = {
        "schema_version": "1.0",
        "phases": [{"phase_id": "not-a-phase", "prs": [1]}],
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=bad, schema=schema)


def test_schema_rejects_negative_pr_number() -> None:
    schema = _load_schema()
    bad = {
        "schema_version": "1.0",
        "phases": [{"phase_id": "PHASE-2", "prs": [-1]}],
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=bad, schema=schema)


def test_schema_rejects_unknown_top_level_key() -> None:
    schema = _load_schema()
    bad = {
        "schema_version": "1.0",
        "phases": [{"phase_id": "PHASE-2"}],
        "unexpected": True,
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=bad, schema=schema)


# --------------------------------------------------------------------------
# 2a. compute_suggested_window -- the pure function.
# --------------------------------------------------------------------------


@pytest.fixture()
def fixture_corpus() -> dict:
    return _load_phase_corpus(FIXTURE_CORPUS)


def test_load_phase_corpus_normalises_rows(fixture_corpus: dict) -> None:
    assert fixture_corpus["PHASE-2"]["prs"] == {101, 102, 103, 110}
    assert fixture_corpus["PHASE-3"]["prs"] == {120, 121}
    assert "R-PHASE-2-1" in fixture_corpus["PHASE-2"]["requirement_ids"]


def test_window_spans_union_of_claimed_phases(fixture_corpus: dict) -> None:
    selection = {"phase_ids": ["PHASE-2", "PHASE-3"]}
    assert compute_suggested_window(fixture_corpus, selection, []) == (101, 121)


def test_window_single_phase(fixture_corpus: dict) -> None:
    selection = {"phase_ids": ["PHASE-3"]}
    assert compute_suggested_window(fixture_corpus, selection, []) == (120, 121)


def test_last_n_window_already_covers_returns_none(fixture_corpus: dict) -> None:
    """When mode is last-n and the recent-PR window already contains a PR
    for every claimed phase, no suggestion is needed."""
    selection = {"phase_ids": ["PHASE-2"], "mode": "last-n", "pr_window": 3}
    pr_list = [110, 109, 108]  # 110 belongs to PHASE-2
    assert compute_suggested_window(fixture_corpus, selection, pr_list) is None


def test_last_n_window_misses_phase_returns_window(fixture_corpus: dict) -> None:
    selection = {"phase_ids": ["PHASE-2"], "mode": "last-n", "pr_window": 3}
    pr_list = [200, 199, 198]  # none belong to PHASE-2
    assert compute_suggested_window(fixture_corpus, selection, pr_list) == (101, 110)


def test_unknown_phase_yields_none(fixture_corpus: dict) -> None:
    selection = {"phase_ids": ["PHASE-99"]}
    assert compute_suggested_window(fixture_corpus, selection, []) is None


def test_empty_or_missing_phase_ids_yields_none(fixture_corpus: dict) -> None:
    assert compute_suggested_window(fixture_corpus, {"phase_ids": []}, []) is None
    assert compute_suggested_window(fixture_corpus, {}, []) is None


def test_non_last_n_mode_ignores_pr_list(fixture_corpus: dict) -> None:
    """A covering pr_list must NOT suppress the suggestion unless mode is
    explicitly last-n -- a phase-range claim always reports the union."""
    selection = {"phase_ids": ["PHASE-2"], "mode": "phase-range"}
    assert compute_suggested_window(
        fixture_corpus, selection, [110, 109, 108]
    ) == (101, 110)


# --------------------------------------------------------------------------
# 2b. _extract_selection_block -- the CORPUS_SELECTION parser.
# --------------------------------------------------------------------------


def test_extract_plain_selection_block() -> None:
    text = (
        "intro\n"
        "CORPUS_SELECTION:\n"
        "phase_ids: [PHASE-2, PHASE-3]\n"
        "mode: last-n\n"
        "pr_window: 5\n"
        "CORPUS_SELECTION_END\n"
        "outro\n"
    )
    parsed = _extract_selection_block(text)
    assert parsed == {
        "phase_ids": ["PHASE-2", "PHASE-3"],
        "mode": "last-n",
        "pr_window": 5,
    }


def test_extract_blockquoted_selection_block() -> None:
    """gh PR bodies often quote the block with leading "> "."""
    text = (
        "> CORPUS_SELECTION:\n"
        "> phase_ids: [PHASE-2]\n"
        "> mode: single-pr-claim\n"
        "> CORPUS_SELECTION_END\n"
    )
    parsed = _extract_selection_block(text)
    assert parsed == {"phase_ids": ["PHASE-2"], "mode": "single-pr-claim"}


def test_extract_missing_block_returns_none() -> None:
    assert _extract_selection_block("no markers here") is None


def test_extract_empty_block_returns_empty_dict() -> None:
    text = "CORPUS_SELECTION:\nCORPUS_SELECTION_END\n"
    assert _extract_selection_block(text) == {}


# --------------------------------------------------------------------------
# 2c. main() -- end-to-end CLI, read-only / no side effects.
# --------------------------------------------------------------------------


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )


def test_cli_prints_suggested_window(tmp_path: Path) -> None:
    selection = tmp_path / "pr-body.md"
    selection.write_text(
        "CORPUS_SELECTION:\n"
        "phase_ids: [PHASE-2, PHASE-3]\n"
        "mode: phase-range\n"
        "CORPUS_SELECTION_END\n",
        encoding="utf-8",
    )
    result = _run_cli(
        "--phase-corpus", str(FIXTURE_CORPUS), "--selection", str(selection)
    )
    assert result.returncode == 0, result.stderr
    assert "suggested_pr_window: 101..121" in result.stdout


def test_cli_reports_sufficient_coverage(tmp_path: Path) -> None:
    """An unknown claimed phase yields the no-op suggestion line, exit 0."""
    selection = tmp_path / "pr-body.md"
    selection.write_text(
        "CORPUS_SELECTION:\n"
        "phase_ids: [PHASE-99]\n"
        "CORPUS_SELECTION_END\n",
        encoding="utf-8",
    )
    result = _run_cli(
        "--phase-corpus", str(FIXTURE_CORPUS), "--selection", str(selection)
    )
    assert result.returncode == 0, result.stderr
    assert "suggested_pr_window: none" in result.stdout


def test_cli_missing_selection_block_exits_1(tmp_path: Path) -> None:
    selection = tmp_path / "pr-body.md"
    selection.write_text("no corpus selection markers\n", encoding="utf-8")
    result = _run_cli(
        "--phase-corpus", str(FIXTURE_CORPUS), "--selection", str(selection)
    )
    assert result.returncode == 1
    assert "no CORPUS_SELECTION block found" in result.stderr


def test_cli_missing_phase_corpus_exits_1(tmp_path: Path) -> None:
    selection = tmp_path / "pr-body.md"
    selection.write_text(
        "CORPUS_SELECTION:\nphase_ids: [PHASE-2]\nCORPUS_SELECTION_END\n",
        encoding="utf-8",
    )
    result = _run_cli(
        "--phase-corpus", str(tmp_path / "missing.yaml"),
        "--selection", str(selection),
    )
    assert result.returncode == 1
    assert "does not exist" in result.stderr
