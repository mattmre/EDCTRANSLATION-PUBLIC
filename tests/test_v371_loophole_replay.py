"""Integration test: v3.7.1 gate-skip loophole replay via the CLI.

Mirrors the EDCStampClipper turn documented in
`comparison/issue-gate-skip-loophole.md` §Symptom: a session declared
work `100/100` with no PR, no real Tier B, and an unset
`REFERENCE_CORPUS_URL` whose gate was silently substituted by a local
fallback. The synthetic F5 fixture under
`tests/fixtures/v371-loophole/f5-edcstampclipper-replay.md` reconstructs
that turn as a PR body.

The unit-level coverage of R76 / R77 / R78 lives in
`tests/test_validate_pr_brutal_honesty.py::TestR76R77R78GateSkipLoophole`,
which calls `validate()` directly. THIS test is the integration sibling:
it exercises the same fixture through the actual CLI entrypoint
`python -m scripts.validate_pr_brutal_honesty --body <path>` and asserts
the exit code + stdout shape that downstream operators see.

Mirrors the subprocess invocation pattern used by `_compile_phase_criteria`
in test_validate_pr_brutal_honesty.py.

Run with: python -m pytest tests/test_v371_loophole_replay.py -v
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest


_REPO_V35_DIR = Path(__file__).resolve().parent.parent
_V371_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "v371-loophole"
)


class TestV371LoopholeReplayIntegration:
    """End-to-end replay of the EDCStampClipper turn against the
    `python -m scripts.validate_pr_brutal_honesty` CLI.

    Per CHARTER-v3.7.1.md §1.6 F5 and Agent E §4.4, the CLI must:
      1. Exit 1 (FAIL) when handed the F5 fixture body.
      2. Emit all three rule IDs (R76, R77, R78) to stdout.
    """

    def test_edcstampclipper_replay_fires_all_three_via_cli(self) -> None:
        fixture = _V371_FIXTURES_DIR / "f5-edcstampclipper-replay.md"
        if not fixture.exists():
            pytest.skip(f"fixture not yet shipped: {fixture}")

        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.validate_pr_brutal_honesty",
                "--body",
                str(fixture),
            ],
            cwd=str(_REPO_V35_DIR),
            capture_output=True,
            text=True,
        )

        # Combine stdout + stderr for the rule-ID assertions because some
        # rules historically emit their FAIL line on one stream or the
        # other. The exit-code assertion is the load-bearing contract.
        combined = (result.stdout or "") + (result.stderr or "")

        assert result.returncode == 1, (
            f"CLI must exit 1 (FAIL) on the EDCStampClipper replay "
            f"fixture; got exit={result.returncode}\n"
            f"stdout=\n{result.stdout}\n"
            f"stderr=\n{result.stderr}"
        )

        for rule_id in ("R76", "R77", "R78"):
            assert rule_id in result.stdout or rule_id in combined, (
                f"CLI stdout must surface {rule_id} on the EDCStampClipper "
                f"replay fixture; got\n"
                f"stdout=\n{result.stdout}\n"
                f"stderr=\n{result.stderr}"
            )
