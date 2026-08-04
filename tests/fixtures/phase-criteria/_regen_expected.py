"""Regenerate tests/fixtures/phase-criteria/example-expected.yaml from
example-input.md. Run this script when example-input.md changes:

    cd v3.5
    python tests/fixtures/phase-criteria/_regen_expected.py

This script invokes scripts/compile_phase_criteria.py against the
fixture input and writes the byte-deterministic output next to it.
The byte-equality test in test_issue_38_compile_phase_criteria.py
asserts the fixture matches re-runs.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUT_MD = HERE / "example-input.md"
OUTPUT_YAML = HERE / "example-expected.yaml"
COMPILER = (
    HERE.parent.parent.parent / "scripts" / "compile_phase_criteria.py"
)


def main() -> int:
    if not INPUT_MD.exists():
        print(f"ERROR: {INPUT_MD} missing", file=sys.stderr)
        return 2
    if not COMPILER.exists():
        print(f"ERROR: {COMPILER} missing", file=sys.stderr)
        return 2
    cmd = [
        sys.executable,
        str(COMPILER),
        "--doc",
        str(INPUT_MD),
        "--out",
        str(OUTPUT_YAML),
        "--emit",
        "yaml",
    ]
    print("running:", " ".join(cmd))
    result = subprocess.run(cmd)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
