from __future__ import annotations

from pathlib import Path

from scripts.validate_phase10_harness import validate_repository


def _write_minimal_phase10_repo(root: Path) -> None:
    (root / "scripts").mkdir()
    (root / "tests" / "live").mkdir(parents=True)
    (root / "edc_translation").mkdir()

    (root / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                'name = "edc-translation"',
                "",
                "[project.optional-dependencies]",
                'postgres = ["psycopg[binary]>=3.2"]',
                "",
                "[project.scripts]",
                'edc-translation = "edc_translation.cli:main"',
                'edc-translation-worker = "edc_translation.worker:main"',
                'edc-translation-mcp = "edc_translation.mcp:main"',
                'edc-translation-mcp-http = "edc_translation.mcp_http:main"',
                "",
                "[tool.pytest.ini_options]",
                'testpaths = ["tests"]',
                "",
                "[tool.ruff.lint.per-file-ignores]",
                '"tests/fixtures/example.py" = ["F401"]',
            ]
        ),
        encoding="utf-8",
    )
    for relative_path in (
        "scripts/validate_aggregate_breakdown.py",
        "scripts/validate_bhk_installation.py",
        "scripts/validate_phase_foundation.py",
        "scripts/validate_bhs_ledger.py",
        "scripts/validate_v33_schema_drift.py",
        "scripts/check_research_sources.py",
        "tests/live/test_live_smoke.py",
    ):
        (root / relative_path).write_text("# present\n", encoding="utf-8")

    (root / "edc_translation" / "cli.py").write_text(
        "bhs-run\nlive-smoke\ndiscover-env\n",
        encoding="utf-8",
    )
    (root / "BHS_STATUS.md").write_text(
        "\n".join(
            [
                "Brutal Honesty Kit version v3.7.1",
                "strict `bhs-run` remains non-claimable",
                "claimable_100: false",
                "opt-in live provider smokes are skipped unless configured",
                "Product E2E returns to `100` only when a reviewed non-mock live-smoke artifact is supplied",
                "Production/live remains blocked",
                "Do not claim `EDC_TRANSLATION` is BHS 100/100 from unit tests alone",
            ]
        ),
        encoding="utf-8",
    )


def _messages(root: Path) -> list[str]:
    return [issue.format() for issue in validate_repository(root)]


def test_phase10_current_repository_harness_passes() -> None:
    assert validate_repository(Path(__file__).resolve().parents[1]) == []


def test_phase10_minimal_valid_harness_passes(tmp_path: Path) -> None:
    _write_minimal_phase10_repo(tmp_path)

    assert validate_repository(tmp_path) == []


def test_phase10_rejects_missing_gate_file(tmp_path: Path) -> None:
    _write_minimal_phase10_repo(tmp_path)
    (tmp_path / "scripts" / "validate_bhk_installation.py").unlink()

    assert any(
        "scripts/validate_bhk_installation.py: required harness file is missing"
        in message
        for message in _messages(tmp_path)
    )


def test_phase10_rejects_false_bhs_claim_without_caveats(tmp_path: Path) -> None:
    _write_minimal_phase10_repo(tmp_path)
    (tmp_path / "BHS_STATUS.md").write_text(
        "Everything is BHS 100 from unit tests.\n",
        encoding="utf-8",
    )

    messages = _messages(tmp_path)

    assert any("missing caveat marker 'claimable_100: false'" in message for message in messages)
    assert any("Do not claim `EDC_TRANSLATION` is BHS 100/100" in message for message in messages)
