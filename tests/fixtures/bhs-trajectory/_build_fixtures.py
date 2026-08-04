#!/usr/bin/env python3
"""tests/fixtures/bhs-trajectory/_build_fixtures.py -- generate the
.jsonl fixtures with correct CRC32 footers (issue #6, cluster E 6/7).

Mirrors the issue #43 (cluster E 3/7) fixture-builder pattern. The
canonical Python records are the source of truth; the .jsonl files
under _generated/ are derived (CRC32 footers depend on the exact
serialization). Tests' conftest.py invokes `build_all_fixtures()` once
per session.

The build is idempotent: when the on-disk content already matches the
canonical Python records, nothing is written.

Run standalone to regenerate:

    python tests/fixtures/bhs-trajectory/_build_fixtures.py
"""

from __future__ import annotations

import binascii
import json
from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent
_GENERATED_DIR = _FIXTURE_DIR / "_generated"

GOOD_LANE_ID = "lane-bhs-trajectory-fixture"
GOOD_AGENT = "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"


def _serialize_for_crc(record: dict) -> bytes:
    return json.dumps(
        {k: v for k, v in record.items() if k != "crc32"},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _crc32(record: dict) -> str:
    return f"{binascii.crc32(_serialize_for_crc(record)) & 0xFFFFFFFF:08x}"


def _add_crc(record: dict) -> dict:
    out = dict(record)
    out["crc32"] = _crc32(out)
    return out


def _make_window(
    *,
    ts: str,
    lane_id: str = GOOD_LANE_ID,
    pr_refs: list[str],
    scores: list[int],
    pattern: str,
    agent: str = GOOD_AGENT,
    source_path: str | None = None,
    source_line_first: int | None = None,
    source_line_last: int | None = None,
) -> dict:
    rec: dict = {
        "ts": ts,
        "kind": "trajectory_window",
        "lane_id": lane_id,
        "window_size": len(pr_refs),
        "window_pr_refs": pr_refs,
        "window_scores": scores,
        "pattern": pattern,
        "computed_by_agent_session_id": agent,
    }
    if source_path is not None:
        rec["source_ledger_path"] = source_path
        rec["source_ledger_line_first"] = source_line_first
        rec["source_ledger_line_last"] = source_line_last
    return rec


# Canonical 5-window chain showing the pattern progression a healthy
# lane will exhibit: converging -> oscillating -> regressing -> back to
# converging after a replan.
GOOD_RECORDS_RAW: list[dict] = [
    _make_window(
        ts="2026-05-13T14:00:00.000Z",
        pr_refs=["PR-41", "PR-42"],
        scores=[55, 60],
        pattern="converging",
    ),
    _make_window(
        ts="2026-05-13T15:00:00.000Z",
        pr_refs=["PR-41", "PR-42", "PR-43"],
        scores=[55, 60, 68],
        pattern="converging",
    ),
    _make_window(
        ts="2026-05-13T16:00:00.000Z",
        pr_refs=["PR-41", "PR-42", "PR-43", "PR-44"],
        scores=[55, 60, 68, 62],
        pattern="oscillating",
    ),
    _make_window(
        ts="2026-05-13T17:00:00.000Z",
        pr_refs=["PR-41", "PR-42", "PR-43", "PR-44", "PR-45"],
        scores=[55, 60, 68, 62, 70],
        pattern="oscillating",
    ),
    _make_window(
        ts="2026-05-13T18:00:00.000Z",
        pr_refs=["PR-42", "PR-43", "PR-44", "PR-45", "PR-46"],
        scores=[60, 68, 62, 70, 75],
        pattern="converging",
    ),
]


# Five-window REGRESSING fixture -- exercises R71's
# trajectory_regressing_5_pr trip condition. Strictly decreasing
# scores so classify_pattern returns `regressing` for every window.
REGRESSING_5_RECORDS_RAW: list[dict] = [
    _make_window(
        ts="2026-05-14T10:00:00.000Z",
        lane_id="lane-bhs-trajectory-regressing",
        pr_refs=["PR-50", "PR-51"],
        scores=[90, 85],
        pattern="regressing",
    ),
    _make_window(
        ts="2026-05-14T11:00:00.000Z",
        lane_id="lane-bhs-trajectory-regressing",
        pr_refs=["PR-50", "PR-51", "PR-52"],
        scores=[90, 85, 78],
        pattern="regressing",
    ),
    _make_window(
        ts="2026-05-14T12:00:00.000Z",
        lane_id="lane-bhs-trajectory-regressing",
        pr_refs=["PR-50", "PR-51", "PR-52", "PR-53"],
        scores=[90, 85, 78, 70],
        pattern="regressing",
    ),
    _make_window(
        ts="2026-05-14T13:00:00.000Z",
        lane_id="lane-bhs-trajectory-regressing",
        pr_refs=["PR-50", "PR-51", "PR-52", "PR-53", "PR-54"],
        scores=[90, 85, 78, 70, 60],
        pattern="regressing",
    ),
    _make_window(
        ts="2026-05-14T14:00:00.000Z",
        lane_id="lane-bhs-trajectory-regressing",
        pr_refs=["PR-51", "PR-52", "PR-53", "PR-54", "PR-55"],
        scores=[85, 78, 70, 60, 50],
        pattern="regressing",
    ),
]


# Three-window OSCILLATING fixture -- exercises R70's automatic-trip
# threshold (>=3 consecutive oscillating windows).
OSCILLATING_3_RECORDS_RAW: list[dict] = [
    _make_window(
        ts="2026-05-15T10:00:00.000Z",
        lane_id="lane-bhs-trajectory-oscillating",
        pr_refs=["PR-60", "PR-61", "PR-62"],
        scores=[60, 70, 60],
        pattern="oscillating",
    ),
    _make_window(
        ts="2026-05-15T11:00:00.000Z",
        lane_id="lane-bhs-trajectory-oscillating",
        pr_refs=["PR-60", "PR-61", "PR-62", "PR-63"],
        scores=[60, 70, 60, 70],
        pattern="oscillating",
    ),
    _make_window(
        ts="2026-05-15T12:00:00.000Z",
        lane_id="lane-bhs-trajectory-oscillating",
        pr_refs=["PR-60", "PR-61", "PR-62", "PR-63", "PR-64"],
        scores=[60, 70, 60, 70, 60],
        pattern="oscillating",
    ),
]


def _serialize_records(records: list[dict]) -> str:
    lines = []
    for rec in records:
        lines.append(
            json.dumps(
                rec,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
        )
    return "\n".join(lines) + "\n"


def _write_if_changed(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def _build_good() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "good-5-windows.jsonl",
        _serialize_records([_add_crc(r) for r in GOOD_RECORDS_RAW]),
    )


def _build_regressing_5() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "regressing-5-windows.jsonl",
        _serialize_records(
            [_add_crc(r) for r in REGRESSING_5_RECORDS_RAW]
        ),
    )


def _build_oscillating_3() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "oscillating-3-windows.jsonl",
        _serialize_records(
            [_add_crc(r) for r in OSCILLATING_3_RECORDS_RAW]
        ),
    )


def _build_drift_crc_fail() -> tuple[Path, str]:
    records = [_add_crc(GOOD_RECORDS_RAW[0])]
    records[0]["crc32"] = "deadbeef"
    return (
        _GENERATED_DIR / "drift-crc-fail.jsonl",
        _serialize_records(records),
    )


def _build_drift_truncated() -> tuple[Path, str]:
    good = _serialize_records([_add_crc(GOOD_RECORDS_RAW[0])])
    truncated = (
        '{"ts":"2026-05-13T15:00:00.000Z","kind":"trajectory_window",'
        '"lane_id":"lane-bhs-trajectory-fixture","window_'
    )
    return (
        _GENERATED_DIR / "drift-truncated.jsonl",
        good + truncated + "\n",
    )


def _build_drift_chain_overlap_break() -> tuple[Path, str]:
    # Two windows where the second terminates strictly inside the
    # first's body -- exercises EXIT_CHAIN.
    a = _make_window(
        ts="2026-05-13T14:00:00.000Z",
        lane_id="lane-bhs-trajectory-chainbreak",
        pr_refs=["PR-A", "PR-B", "PR-C", "PR-D", "PR-E"],
        scores=[60, 65, 70, 75, 80],
        pattern="converging",
    )
    b = _make_window(
        ts="2026-05-13T15:00:00.000Z",
        lane_id="lane-bhs-trajectory-chainbreak",
        # PR-B is in PR-A..E[:-1] so this terminates inside the prev
        # window's body -> EXIT_CHAIN.
        pr_refs=["PR-Z", "PR-Y", "PR-B"],
        scores=[60, 60, 60],
        pattern="oscillating",
    )
    return (
        _GENERATED_DIR / "drift-chain-overlap-break.jsonl",
        _serialize_records([_add_crc(a), _add_crc(b)]),
    )


def _build_drift_xs_length_mismatch() -> tuple[Path, str]:
    rec_raw = _make_window(
        ts="2026-05-13T14:00:00.000Z",
        lane_id="lane-bhs-trajectory-lenmm",
        pr_refs=["PR-1", "PR-2", "PR-3"],
        scores=[60, 65, 70],
        pattern="converging",
    )
    # Mutate the scores array length so it disagrees with window_size
    # and pr_refs. Schema's minItems/maxItems would reject; we ALSO
    # exercise the chain walker by building a record with consistent
    # window_size/window_pr_refs but mismatched scores.
    rec_raw["window_scores"] = [60, 65]  # 2 vs 3
    return (
        _GENERATED_DIR / "drift-xs-length-mismatch.jsonl",
        _serialize_records([_add_crc(rec_raw)]),
    )


_BUILDERS = (
    _build_good,
    _build_regressing_5,
    _build_oscillating_3,
    _build_drift_crc_fail,
    _build_drift_truncated,
    _build_drift_chain_overlap_break,
    _build_drift_xs_length_mismatch,
)


def build_all_fixtures() -> list[Path]:
    written: list[Path] = []
    for builder in _BUILDERS:
        path, content = builder()
        if _write_if_changed(path, content):
            written.append(path)
    return written


if __name__ == "__main__":
    written = build_all_fixtures()
    if written:
        for p in written:
            print(f"wrote {p}")
    else:
        print("all bhs-trajectory fixtures already up to date")
