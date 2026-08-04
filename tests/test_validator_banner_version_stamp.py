"""Banner-version-stamp regression tests for the current validators.

v3.6 issue #108 (carry-debt from cluster B reviewer report HIGH #1 +
cluster D reviewer report CRITICAL #2): the rulebook header, the
validate_pr_brutal_honesty.py runtime banner, and the check_block_flag.py
runtime banner were all manually bumped v3.3 -> v3.5 on 2026-05-15. No
test asserts on the version stamp today, so a future regression that
drops the banner back to v3.3 (or any other prior version) would slip
past CI silently.

This module asserts two surfaces per script:

  1. `--help` output (docstring path): catches regressions in the module
     docstring, which is what argparse renders to operators on misuse.

  2. Source text (runtime path): the load-bearing banner string literal
     that appears in the report `render_report()` emits to operators on
     a real validation run. The script files are too large to import and
     re-render in a unit test, so a text-level grep over the source is
     the cheap regression backstop. This is the same pattern
     `test_smoke_sh_portability.py`, `test_smoke_ps1_present.py`, and
     `test_pr_template_merge_snippet.py` already use for their analogous
     banner strings.

The expected version is sourced from `EXPECTED_VERSION` below, kept in
sync with the rulebook header. When the release version moves, the
version stamp here moves in the same PR that bumps the rulebook and the
banner strings.

Run with: python -m pytest tests/test_validator_banner_version_stamp.py -v
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
VALIDATE_PR = SCRIPTS / "validate_pr_brutal_honesty.py"
CHECK_BLOCK_FLAG = SCRIPTS / "check_block_flag.py"

# Single source-of-truth for the live version stamp. Bump this in the
# same PR that bumps the rulebook `**Version**: vX.Y` header and the
# validator banner strings, so the three move atomically.
EXPECTED_VERSION = "v3.7.1"

# Canonical banner prefix shared by every kit-internal artifact. Used to
# narrow the runtime-banner search so an unrelated "v3.5" mention in a
# comment or docstring elsewhere cannot mask a real regression in the
# banner line itself.
BANNER_PREFIX = "Brutal Honesty Rulebook"


def _run_help(script: Path) -> subprocess.CompletedProcess:
    """Invoke `python <script> --help` and return the completed process.

    `--help` exits 0 via argparse and does not require the script's
    `--body`/`--file` argument, which makes it the cheapest surface that
    still exercises the docstring path.
    """
    return subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
    )


# ---------------------------------------------------------------------------
# --help surface (docstring banner regression)
# ---------------------------------------------------------------------------


class TestHelpSurfaceCarriesVersionStamp:
    def test_validate_pr_brutal_honesty_help_contains_version(self) -> None:
        result = _run_help(VALIDATE_PR)
        assert result.returncode == 0, (
            f"--help should exit 0; got {result.returncode}; "
            f"stderr={result.stderr!r}"
        )
        combined = result.stdout + result.stderr
        assert EXPECTED_VERSION in combined, (
            f"validate_pr_brutal_honesty.py --help output is missing the "
            f"version stamp {EXPECTED_VERSION!r}. A regression has dropped "
            f"the rulebook version from the script docstring. "
            f"Output:\n{combined}"
        )

    def test_check_block_flag_help_contains_version(self) -> None:
        result = _run_help(CHECK_BLOCK_FLAG)
        assert result.returncode == 0, (
            f"--help should exit 0; got {result.returncode}; "
            f"stderr={result.stderr!r}"
        )
        combined = result.stdout + result.stderr
        assert EXPECTED_VERSION in combined, (
            f"check_block_flag.py --help output is missing the version "
            f"stamp {EXPECTED_VERSION!r}. A regression has dropped the "
            f"rulebook version from the script docstring. "
            f"Output:\n{combined}"
        )


# ---------------------------------------------------------------------------
# Source-text surface (runtime banner regression — the load-bearing one)
# ---------------------------------------------------------------------------


class TestRuntimeBannerLiteralCarriesVersionStamp:
    def test_validate_pr_brutal_honesty_runtime_banner_matches_current_release(self) -> None:
        # The runtime banner sits in render_report(): a string literal of
        # the form `Brutal Honesty Rulebook vX.Y -- ...`. A regression
        # that flips it back to v3.3 (the bug already fixed once on
        # 2026-05-15) must fail this test.
        text = VALIDATE_PR.read_text(encoding="utf-8")
        expected_banner = f"{BANNER_PREFIX} {EXPECTED_VERSION}"
        assert expected_banner in text, (
            f"validate_pr_brutal_honesty.py source is missing the runtime "
            f"banner literal {expected_banner!r}. Search the file for "
            f"{BANNER_PREFIX!r} and confirm the version stamp matches "
            f"{EXPECTED_VERSION!r}."
        )

    def test_check_block_flag_runtime_banner_matches_current_release(self) -> None:
        text = CHECK_BLOCK_FLAG.read_text(encoding="utf-8")
        expected_banner = f"{BANNER_PREFIX} {EXPECTED_VERSION}"
        assert expected_banner in text, (
            f"check_block_flag.py source is missing the runtime banner "
            f"literal {expected_banner!r}. Search the file for "
            f"{BANNER_PREFIX!r} and confirm the version stamp matches "
            f"{EXPECTED_VERSION!r}."
        )

    # Reminder: when bumping EXPECTED_VERSION, extend this list with the previous
    # version string so any new banner regressions are pinned at the test level.
    @pytest.mark.parametrize(
        "script,stale_version",
        [
            (VALIDATE_PR, "v3.3"),
            (VALIDATE_PR, "v3.4"),
            (VALIDATE_PR, "v3.5"),
            (VALIDATE_PR, "v3.6"),
            (CHECK_BLOCK_FLAG, "v3.3"),
            (CHECK_BLOCK_FLAG, "v3.4"),
            (CHECK_BLOCK_FLAG, "v3.5"),
            (CHECK_BLOCK_FLAG, "v3.6"),
        ],
    )
    def test_no_stale_banner_remains(
        self, script: Path, stale_version: str
    ) -> None:
        # Cluster D CRITICAL #2 was specifically a v3.3 banner that
        # survived the v3.5 rulebook bump. Guard against that exact
        # regression class by asserting the stale prefix string is
        # nowhere in the script source. Note that other prose mentions of
        # v3.3 (e.g. back-compat shim comments) are allowed, but the
        # banner-prefixed form is not.
        text = script.read_text(encoding="utf-8")
        stale_banner = f"{BANNER_PREFIX} {stale_version}"
        assert stale_banner not in text, (
            f"{script.name} still carries the stale banner literal "
            f"{stale_banner!r}. The lane is on {EXPECTED_VERSION}; the "
            f"banner must move in lockstep with the rulebook header."
        )
