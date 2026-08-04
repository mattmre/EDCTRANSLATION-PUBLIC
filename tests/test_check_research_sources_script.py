from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_check_research_sources_direct_script_uses_repo_root_policy() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "scripts/check_research_sources.py",
            "--help",
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    # argparse wraps long paths, so assert the repo root and filename pieces
    # instead of requiring one uninterrupted path string.
    compact_help = "".join(result.stdout.split())
    assert "".join(str(REPO_ROOT).split()) in compact_help
    assert "source-tier-" in result.stdout
    assert "backing-rule.yaml" in result.stdout


def test_check_research_sources_direct_script_scan_only() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "scripts/check_research_sources.py",
            "--nonclaiming-baseline",
            "--report-out",
            "-",
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_check_research_sources_requires_exactly_one_execution_mode(
    tmp_path: Path,
) -> None:
    missing_mode = _run_checker("--report-out", "-")
    both_modes = _run_checker(
        "--body",
        str(tmp_path / "pr-body.md"),
        "--nonclaiming-baseline",
        "--report-out",
        "-",
    )

    assert missing_mode.returncode == 2
    assert "one of the arguments --body --nonclaiming-baseline is required" in (
        missing_mode.stderr
    )
    assert both_modes.returncode == 2
    assert "not allowed with argument" in both_modes.stderr


def test_check_research_sources_claiming_mode_requires_readable_body(
    tmp_path: Path,
) -> None:
    result = _run_checker(
        "--body",
        str(tmp_path / "missing-pr-body.md"),
        "--report-out",
        "-",
    )

    assert result.returncode == 5
    assert "read failed for --body" in result.stderr


def test_check_research_sources_claiming_mode_requires_fenced_block(
    tmp_path: Path,
) -> None:
    body = tmp_path / "pr-body.md"
    body.write_text("# PR body without research declarations\n", encoding="utf-8")

    result = _run_checker("--body", str(body), "--report-out", "-")

    assert result.returncode == 5
    assert "missing a ```research-sources fenced YAML block" in result.stderr


def test_check_research_sources_rejects_invalid_final_fenced_block(
    tmp_path: Path,
) -> None:
    body = tmp_path / "pr-body.md"
    body.write_text(
        "```research-sources\n"
        "sources:\n"
        "  - source_id: src-one\n"
        "    source_tier: vendor-doc\n"
        "    source_url: https://example.invalid/source\n"
        "    accessed_iso8601: 2026-07-11T00:00:00Z\n"
        "    citation_summary: A sufficiently detailed source summary.\n"
        "claims:\n"
        "  - claim_id: claim-one\n"
        "    evidence_tier: local-dev-smoke\n"
        "    claim_summary: This claim has a declared source.\n"
        "    backed_by: [src-one]\n"
        "```\n\n"
        "```research-sources\n"
        "- this final correction is not a mapping\n"
        "```\n",
        encoding="utf-8",
    )

    result = _run_checker("--body", str(body), "--report-out", "-")

    assert result.returncode == 5
    assert "final research-sources block must parse as a mapping" in result.stderr


def test_check_research_sources_claiming_mode_rejects_empty_lists(
    tmp_path: Path,
) -> None:
    empty_sources = tmp_path / "empty-sources.md"
    empty_sources.write_text(
        "```research-sources\nsources: []\nclaims:\n"
        "  - claim_id: claim-one\n"
        "    evidence_tier: local-dev-smoke\n"
        "    claim_summary: This claim has no declared source.\n"
        "    backed_by: [src-one]\n```\n",
        encoding="utf-8",
    )
    empty_claims = tmp_path / "empty-claims.md"
    empty_claims.write_text(
        "```research-sources\nsources:\n"
        "  - source_id: src-one\n"
        "    source_tier: vendor-doc\n"
        "    source_url: https://example.invalid/source\n"
        "    accessed_iso8601: 2026-07-11T00:00:00Z\n"
        "    citation_summary: A sufficiently detailed source summary.\n"
        "claims: []\n```\n",
        encoding="utf-8",
    )

    sources_result = _run_checker(
        "--body", str(empty_sources), "--report-out", "-"
    )
    claims_result = _run_checker(
        "--body", str(empty_claims), "--report-out", "-"
    )

    assert sources_result.returncode == 2
    assert "requires at least one declared source" in sources_result.stderr
    assert claims_result.returncode == 2
    assert "requires at least one declared claim" in claims_result.stderr


def test_check_research_sources_claiming_mode_accepts_backed_claim(
    tmp_path: Path,
) -> None:
    body = tmp_path / "pr-body.md"
    report = tmp_path / "research-source-ledger.jsonl"
    body.write_text(
        "```research-sources\nsources:\n"
        "  - source_id: src-one\n"
        "    source_tier: vendor-doc\n"
        "    source_url: https://example.invalid/source\n"
        "    accessed_iso8601: 2026-07-11T00:00:00Z\n"
        "    citation_summary: A sufficiently detailed source summary.\n"
        "claims:\n"
        "  - claim_id: claim-one\n"
        "    evidence_tier: local-dev-smoke\n"
        "    claim_summary: This local claim is backed by a vendor source.\n"
        "    backed_by: [src-one]\n```\n",
        encoding="utf-8",
    )

    result = _run_checker("--body", str(body), "--report-out", str(report))

    assert result.returncode == 0, result.stderr
    rows = [json.loads(line) for line in report.read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["kind"] == "run_summary"
    assert rows[-1]["sources_total"] == 1
    assert rows[-1]["claims_total"] == 1


def test_nonclaiming_baseline_keeps_zero_item_schema_contract() -> None:
    schema = json.loads(
        (
            REPO_ROOT
            / "docs/conventions/brutal-honesty-kit/v3.5/schemas/research-sources-block.schema.json"
        ).read_text(encoding="utf-8")
    )

    assert schema["properties"]["sources"]["minItems"] == 0
    assert schema["properties"]["claims"]["minItems"] == 0


def _run_checker(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "scripts/check_research_sources.py", *args],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
