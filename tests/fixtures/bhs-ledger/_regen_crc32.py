#!/usr/bin/env python3
"""Regenerate crc32 fields on every bhs-ledger fixture in this directory.

Issue #37: fixtures are static JSONL files so tests can run without
pre-build. crc32 must be recomputed any time a fixture body changes;
this script does it idempotently.

Run from the v3.5/ directory:
    python tests/fixtures/bhs-ledger/_regen_crc32.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SCRIPTS = _HERE.parent.parent.parent / "scripts"
sys.path.insert(0, str(_SCRIPTS))
from bhs_ledger_append import compute_crc32  # noqa: E402


def regen_one(path: Path) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    out_lines: list[str] = []
    for line in lines:
        if not line.strip():
            continue
        record = json.loads(line)
        # Skip the missing_crc32 fixture intentionally — it's a NEGATIVE
        # test fixture: validator must reject a record with no crc32.
        if "crc32" in record:
            record["crc32"] = compute_crc32(record)
        out_lines.append(json.dumps(record, ensure_ascii=False))
    path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"regenerated crc32 on {path.name}")


def main() -> int:
    for jsonl in sorted(_HERE.glob("*.jsonl")):
        regen_one(jsonl)
    return 0


if __name__ == "__main__":
    sys.exit(main())
