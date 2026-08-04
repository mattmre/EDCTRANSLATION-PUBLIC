#!/usr/bin/env python3
"""tests/fixtures/charter-merge-log/_build_fixtures.py — generate the
.jsonl fixtures with correct CRC32 footers (issue #43, cluster E 3/7).

The .jsonl fixture files are committed to the repo so that the §6
sanity command

    python scripts/validate_charter_merge_log.py \\
        --path tests/fixtures/charter-merge-log/good-9-kinds.jsonl \\
        --skip-append-only-check

works on a fresh checkout. This module is the source of truth; the
.jsonl files are derived. Tests' conftest.py invokes
`build_all_fixtures()` once per session to refresh the .jsonl files
from the canonical record dicts below. The build is idempotent: if
the on-disk file already matches the canonical content, no write
happens.

Run standalone to regenerate after editing the canonical records:

    python tests/fixtures/charter-merge-log/_build_fixtures.py
"""

from __future__ import annotations

import binascii
import json
import sys
from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent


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


# 64-hex-digit charter shas. The values themselves are arbitrary; the
# only constraint is that successive (prior, new) pairs form a chain.
_SHA = {
    "open": "a" * 64,
    "expand": "b" * 64,
    "reduce": "c" * 64,
    "waiver": "d" * 64,
    "reclass": "e" * 64,
    "score": "f" * 64,
    "boundary": "0" * 64,
    "compact": "1" * 64,
    "close": "2" * 64,
}


GOOD_LANE_ID = "lane-charter-merge-log-fixture"
GOOD_AGENT = "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"


# Canonical 9-kind chain. ts is monotonically increasing by 1 hour.
GOOD_RECORDS_RAW: list[dict] = [
    {
        "ts": "2026-05-13T14:00:00.000Z",
        "kind": "charter_open",
        "lane_id": GOOD_LANE_ID,
        "charter_sha": _SHA["open"],
        "authored_by_agent_session_id": GOOD_AGENT,
        "authoring_pr": None,
    },
    {
        "ts": "2026-05-13T15:00:00.000Z",
        "kind": "scope_expansion",
        "lane_id": GOOD_LANE_ID,
        "prior_charter_sha": _SHA["open"],
        "new_charter_sha": _SHA["expand"],
        "authored_by_agent_session_id": GOOD_AGENT,
        "authoring_pr": 47,
        "source_evidence": "out/return-digest.md#L42",
        "downstream_score_impact": {
            "bhs_official_delta_estimate": 0,
            "phase_count_delta": 1,
            "blocker_count_delta": 0,
        },
        "narrative": "Phase 5 added per operator request.",
    },
    {
        "ts": "2026-05-13T16:00:00.000Z",
        "kind": "scope_reduction",
        "lane_id": GOOD_LANE_ID,
        "prior_charter_sha": _SHA["expand"],
        "new_charter_sha": _SHA["reduce"],
        "authored_by_agent_session_id": GOOD_AGENT,
        "authoring_pr": 48,
        "source_evidence": "out/return-digest.md#L52",
        "downstream_score_impact": {
            "bhs_official_delta_estimate": 0,
            "phase_count_delta": -1,
            "blocker_count_delta": 0,
        },
        "narrative": "Phase 5 cut after deeper estimate.",
    },
    {
        "ts": "2026-05-13T17:00:00.000Z",
        "kind": "waiver",
        "lane_id": GOOD_LANE_ID,
        "prior_charter_sha": _SHA["reduce"],
        "new_charter_sha": _SHA["waiver"],
        "authored_by_agent_session_id": "operator:alex",
        "authoring_pr": 53,
        "source_evidence": "OPERATOR_OVERRIDE:PR-53",
        "downstream_score_impact": {
            "bhs_official_delta_estimate": -2,
            "phase_count_delta": 0,
            "blocker_count_delta": -1,
        },
        "narrative": "Production-cluster proof waived; local-mock accepted.",
        "unblock_authority": "OPERATOR_OVERRIDE:PR-53",
        "cd_id_opened": "CD-021",
    },
    {
        "ts": "2026-05-13T18:00:00.000Z",
        "kind": "blocker_reclassification",
        "lane_id": GOOD_LANE_ID,
        "prior_charter_sha": _SHA["waiver"],
        "new_charter_sha": _SHA["reclass"],
        "authored_by_agent_session_id": GOOD_AGENT,
        "authoring_pr": 54,
        "source_evidence": "out/impossibility-packets/cd-021.md",
        "downstream_score_impact": {
            "bhs_official_delta_estimate": -3,
            "phase_count_delta": 0,
            "blocker_count_delta": 0,
        },
        "narrative": "CD-021 reclassified -- vendor SDK lacks hook.",
        "prior_blocker_class": "waivable",
        "new_blocker_class": "external_blocker",
    },
    {
        "ts": "2026-05-13T19:00:00.000Z",
        "kind": "score_semantic_shift",
        "lane_id": GOOD_LANE_ID,
        "prior_charter_sha": _SHA["reclass"],
        "new_charter_sha": _SHA["score"],
        "authored_by_agent_session_id": GOOD_AGENT,
        "authoring_pr": 58,
        "source_evidence": "docs/conventions/brutal-honesty-kit/v3.5/enums/bhs-pass-status.txt",
        "downstream_score_impact": {
            "bhs_official_delta_estimate": 0,
            "phase_count_delta": 0,
            "blocker_count_delta": 0,
        },
        "narrative": "BHS_PASS_STATUS labels finalized.",
        "prior_score_semantic": "prose: 'good enough'",
        "new_score_semantic": "enum: local_pr_ready",
    },
    {
        "ts": "2026-05-13T20:00:00.000Z",
        "kind": "pr_boundary_edit",
        "lane_id": GOOD_LANE_ID,
        "prior_charter_sha": _SHA["score"],
        "new_charter_sha": _SHA["boundary"],
        "authored_by_agent_session_id": GOOD_AGENT,
        "authoring_pr": 62,
        "source_evidence": "lane-plan.yaml#phase-3",
        "downstream_score_impact": {
            "bhs_official_delta_estimate": 0,
            "phase_count_delta": 0,
            "blocker_count_delta": 0,
        },
        "narrative": "phase-3 PR boundary moved.",
        "prior_boundary": "phase-3:pr-6",
        "new_boundary": "phase-3:pr-7",
    },
    {
        "ts": "2026-05-13T21:00:00.000Z",
        "kind": "compaction_restoration",
        "lane_id": GOOD_LANE_ID,
        "prior_charter_sha": _SHA["boundary"],
        "new_charter_sha": _SHA["compact"],
        "authored_by_agent_session_id": GOOD_AGENT,
        "authoring_pr": None,
        "source_evidence": "out/boot-packet-3.md",
        "downstream_score_impact": {
            "bhs_official_delta_estimate": 0,
            "phase_count_delta": 0,
            "blocker_count_delta": 0,
        },
        "narrative": "Charter restored from boot-packet-3.",
        "boot_packet_seq": 3,
    },
    {
        "ts": "2026-05-13T22:00:00.000Z",
        "kind": "charter_close",
        "lane_id": GOOD_LANE_ID,
        "final_charter_sha": _SHA["compact"],
        "authored_by_agent_session_id": GOOD_AGENT,
        "close_reason": "all_phases_complete",
    },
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
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def _build_good_9_kinds() -> tuple[Path, str]:
    records = [_add_crc(r) for r in GOOD_RECORDS_RAW]
    return (
        _FIXTURE_DIR / "good-9-kinds.jsonl",
        _serialize_records(records),
    )


def _build_drift_chain_break() -> tuple[Path, str]:
    # Take the good chain but mutate the scope_expansion's
    # prior_charter_sha so it doesn't match the charter_open's
    # charter_sha. Recompute CRCs (otherwise the CRC check would FAIL
    # before the chain check).
    records = [dict(r) for r in GOOD_RECORDS_RAW[:3]]
    records[1]["prior_charter_sha"] = "9" * 64  # break the chain
    # Update the next row to keep schema valid (its prior must equal
    # records[1]["new_charter_sha"], which is unchanged).
    return (
        _FIXTURE_DIR / "drift-chain-break.jsonl",
        _serialize_records([_add_crc(r) for r in records]),
    )


def _build_drift_crc_fail() -> tuple[Path, str]:
    # Take the good chain and corrupt the CRC of one row.
    records = [_add_crc(r) for r in GOOD_RECORDS_RAW[:2]]
    records[1]["crc32"] = "deadbeef"  # wrong CRC
    return (
        _FIXTURE_DIR / "drift-crc-fail.jsonl",
        _serialize_records(records),
    )


def _build_drift_truncated() -> tuple[Path, str]:
    # Good record on line 1, then a truncated mid-row on line 2 (no
    # closing brace). The schema check parses lines individually and
    # the truncated line's invalid JSON triggers exit 1 (F11 coverage).
    good = _serialize_records([_add_crc(GOOD_RECORDS_RAW[0])])
    truncated_line = (
        '{"ts":"2026-05-13T15:00:00.000Z","kind":"scope_expansion",'
        '"lane_id":"lane-charter-merge-log-fixture","prior_'
    )
    return (
        _FIXTURE_DIR / "drift-truncated.jsonl",
        good + truncated_line + "\n",
    )


def _build_drift_waiver_missing_unblock_authority() -> tuple[Path, str]:
    # Good charter_open, then a waiver row missing unblock_authority.
    open_rec = _add_crc(GOOD_RECORDS_RAW[0])
    waiver_raw = dict(GOOD_RECORDS_RAW[3])
    waiver_raw.pop("unblock_authority", None)
    # Make its prior_charter_sha point at the open's charter_sha so the
    # chain check would pass (test isolates the schema FAIL).
    waiver_raw["prior_charter_sha"] = _SHA["open"]
    waiver = _add_crc(waiver_raw)
    return (
        _FIXTURE_DIR / "drift-waiver-missing-unblock-authority.jsonl",
        _serialize_records([open_rec, waiver]),
    )


def _build_drift_blocker_reclass_unknown_class() -> tuple[Path, str]:
    open_rec = _add_crc(GOOD_RECORDS_RAW[0])
    reclass_raw = dict(GOOD_RECORDS_RAW[4])
    reclass_raw["new_blocker_class"] = "shrug"  # not in enum
    reclass_raw["prior_charter_sha"] = _SHA["open"]
    reclass = _add_crc(reclass_raw)
    return (
        _FIXTURE_DIR / "drift-blocker-reclass-unknown-class.jsonl",
        _serialize_records([open_rec, reclass]),
    )


def _build_drift_second_charter_open() -> tuple[Path, str]:
    open_rec = _add_crc(GOOD_RECORDS_RAW[0])
    second_raw = dict(GOOD_RECORDS_RAW[0])
    second_raw["ts"] = "2026-05-13T15:00:00.000Z"
    second_raw["charter_sha"] = _SHA["expand"]
    second = _add_crc(second_raw)
    return (
        _FIXTURE_DIR / "drift-second-charter-open.jsonl",
        _serialize_records([open_rec, second]),
    )


# ---------------------------------------------------------------------------
# Issue #49 (cluster E 4/7) -- lane_open_sidecar fixtures.
# ---------------------------------------------------------------------------

SIDECAR_LANE_ID = "lane-translation-swarm-validation"
SIDECAR_PARENT_LANE_ID = "lane-orchestrator-v34"

LANE_OPEN_SIDECAR_GOOD_RAW: dict = {
    "ts": "2026-05-13T16:00:00.000Z",
    "kind": "lane_open_sidecar",
    "lane_id": SIDECAR_LANE_ID,
    "parent_lane_id": SIDECAR_PARENT_LANE_ID,
    "sidecar_lane_id": SIDECAR_LANE_ID,
    "sidecar_classification": "sidecar_validation",
    "sidecar_purpose": (
        "Validate translation-swarm pipeline against OCR_LOCAL "
        "corpus, capturing every BHS-rulebook gap as a GitHub issue."
    ),
    "parent_mission_status_at_fork": "paused_pending_sidecar",
    "charter_sha": _SHA["open"],
    "authored_by_agent_session_id": GOOD_AGENT,
    "authoring_pr": None,
}


def _build_good_lane_open_sidecar() -> tuple[Path, str]:
    return (
        _FIXTURE_DIR / "good-lane-open-sidecar.jsonl",
        _serialize_records([_add_crc(LANE_OPEN_SIDECAR_GOOD_RAW)]),
    )


def _build_drift_lane_open_sidecar_self_reference() -> tuple[Path, str]:
    # parent_lane_id == sidecar_lane_id -- a sidecar declaring itself
    # its own parent is L4 (the schema only enforces the lane_id
    # pattern; the equality refusal is a #7 consistency-walker check;
    # we exercise the schema layer here to confirm the pattern still
    # admits the malformed pair so the consistency walker has real
    # surface to reject).
    raw = dict(LANE_OPEN_SIDECAR_GOOD_RAW)
    raw["parent_lane_id"] = SIDECAR_LANE_ID  # same as sidecar_lane_id
    return (
        _FIXTURE_DIR / "drift-lane-open-sidecar-self-reference.jsonl",
        _serialize_records([_add_crc(raw)]),
    )


_BUILDERS = (
    _build_good_9_kinds,
    _build_drift_chain_break,
    _build_drift_crc_fail,
    _build_drift_truncated,
    _build_drift_waiver_missing_unblock_authority,
    _build_drift_blocker_reclass_unknown_class,
    _build_drift_second_charter_open,
    _build_good_lane_open_sidecar,
    _build_drift_lane_open_sidecar_self_reference,
)


def build_all_fixtures() -> list[Path]:
    """Idempotently regenerate every fixture file. Returns the list of
    paths whose content actually changed (empty when everything is up
    to date)."""
    changed: list[Path] = []
    for builder in _BUILDERS:
        path, content = builder()
        if _write_if_changed(path, content):
            changed.append(path)
    return changed


if __name__ == "__main__":
    changed = build_all_fixtures()
    if changed:
        print("regenerated:")
        for path in changed:
            print(f"  {path}")
    else:
        print("all fixtures up to date")
    sys.exit(0)
