#!/usr/bin/env python3
"""Regenerate crc32 fields on the companion _bhs-ledger.jsonl in this dir.

Issue #23 / R48f: the review-freshness fixtures reference a static
ledger via BHS_DELTA: bhs-ledger.jsonl:N. The companion ledger file
ships pre-computed crc32s; this script re-derives them after any body
change so R12 (which is what R48f reuses) keeps accepting the file.

Run from the v3.5/ directory:
    python tests/fixtures/review-freshness/_regen_crc32.py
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
