#!/usr/bin/env python3
"""tests/fixtures/consistency/_build_fixtures.py — generate the
22 lane-consistency fixture directories with correct CRC32 footers
(issue #7, cluster E 5/7).

Each fixture directory contains a complete long-haul lane snapshot:
    lane-history.jsonl
    carried-debt.jsonl
    charter-merge-log.jsonl
    lane-charter.md
    phase-punchlist.json
    orchestrator.heartbeat.json
    return-digest.md
    phase-alignment/phase-alignment-phase1.md
    phase-alignment/phase-alignment-phase2.md
    exhaustion-packets/PR-2-exhaustion.md
    parent-resumption-packet.md
    _DRIFT.md (drift fixtures only -- documents the planted disagreement)

The 22 directories are:
  * good-clean-lane              -- exit 0; every assertion holds.
  * drift-LC-001 .. drift-LC-020 -- one per LC-NNN code; exits with the
    code's class (1 for cross-artifact drift, 3 for chain integrity).
  * drift-F11-crc-fail           -- exit 5; CRC32 mismatch on a
    lane-history record.
  * drift-MISSING-history        -- exit 4; lane-history.jsonl absent.

The CRC32 algorithm mirrors scripts/validate_charter_merge_log.py
(binascii.crc32 over json.dumps(record_minus_crc32, sort_keys=True,
separators=(",",":"), ensure_ascii=False)) so the validator agrees
exactly with this builder's output.

The build is idempotent: when the on-disk files already match the
canonical content, no writes happen.

Run standalone to regenerate after editing the canonical records:

    python tests/fixtures/consistency/_build_fixtures.py
"""

from __future__ import annotations

import binascii
import copy
import json
import sys
from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent


# ---------------------------------------------------------------------------
# CRC32 helper -- mirrors scripts/validate_charter_merge_log.py exactly.
# ---------------------------------------------------------------------------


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
    return "\n".join(lines) + ("\n" if lines else "")


def _write_if_changed(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


# ---------------------------------------------------------------------------
# Base lane -- 4 PRs across 2 phases. The clean snapshot below is the
# starting point for the good fixture and for every drift-LC-NNN
# fixture (which then mutates exactly one field to plant the drift).
# ---------------------------------------------------------------------------

LANE_ID = "lane-consistency-fixture"
SIDECAR_LANE_ID = "lane-consistency-sidecar"
AGENT = "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"

CHARTER_SHA = "a" * 64
CHARTER_SHA_AFTER_EXPAND = "b" * 64
CHARTER_SHA_AFTER_REDUCE = "c" * 64
SIDECAR_OPEN_SHA = "f5" * 32
SIDECAR_CLOSE_SHA = "f6" * 32
PLAN_SHA = "f1" * 32

MERGE_SHA_PR_1 = "abc1230"
MERGE_SHA_PR_3 = "abc1231"
MERGE_SHA_PR_4 = "abc1232"

CYCLE_ID = "01900000-0000-7000-8000-000000000001"
CYCLE_ID_PRIOR = None  # first cycle in lane history


# Lane-history events (forward-walked). The numbering below is 1-based
# line index because cd_open.lane_history_ref uses "lane-history.jsonl:N"
# (where N is the 1-based index after _load_jsonl skips blanks).
#
#   1 lane_open
#   2 pr_open pr=1 phase=phase-1 evidence_tier=runtime-staging-trace
#   3 tier_a_iter pr=1
#   4 tier_b_run pr=1 bhs_official=88 bhs_tier_b=88
#   5 merge pr=1 bhs_official=88 evidence_tier=runtime-staging-trace
#   6 pr_open pr=2 phase=phase-1 evidence_tier=runtime-staging-trace
#   7 tier_a_iter pr=2
#   8 tier_b_run pr=2 bhs_official=0 bhs_tier_b=0  (NB! exhaustion fixture)
#   9 lane_pause cause=merge_authority:post_merge_invariant_violated
#  10 lane_resume
#  11 pivot pr=2 (recovery_plan)
#  12 phase_boundary phase_completed=phase-1 phase_alignment_path=...phase1.md
#  13 pr_open pr=3 phase=phase-2 evidence_tier=runtime-production-trace
#  14 tier_a_iter pr=3
#  15 tier_b_run pr=3 bhs_official=92 bhs_tier_b=92
#  16 merge pr=3 bhs_official=92 evidence_tier=runtime-production-trace
#  17 pr_open pr=4 phase=phase-2 evidence_tier=local-dev-smoke
#  18 tier_a_iter pr=4
#  19 tier_b_run pr=4 bhs_official=85 bhs_tier_b=85
#  20 merge pr=4 bhs_official=85 evidence_tier=local-dev-smoke
#  21 phase_boundary phase_completed=phase-2 phase_alignment_path=...phase2.md
#  22 cycle_boundary
#  23 digest_emit carried_debt_ids_written=["CD-00001"]
#
# carried-debt: CD-00001 cd_open referencing line 9 (post_merge_invariant_violated).


def _build_clean_lane_history() -> list[dict]:
    return [
        {  # 1
            "ts": "2026-05-13T10:00:00.000Z",
            "kind": "lane_open",
            "lane_id": LANE_ID,
            "plan_sha": PLAN_SHA,
            "plan_pr_count": 4,
        },
        {  # 2
            "ts": "2026-05-13T10:30:00.000Z",
            "kind": "pr_open",
            "lane_id": LANE_ID,
            "pr": 1,
            "phase": "phase-1",
            "intent": "P1.1: foundation -- create the artifact directory layout",
            "branch": "feat/p1-1-layout",
            "evidence_tier": "runtime-staging-trace",
        },
        {  # 3
            "ts": "2026-05-13T10:45:00.000Z",
            "kind": "tier_a_iter",
            "lane_id": LANE_ID,
            "pr": 1,
            "iter": 1,
            "bhs_self_draft": 80,
            "bhs_self_draft_severity": "important",
            "evidence_tier": "runtime-staging-trace",
        },
        {  # 4
            "ts": "2026-05-13T11:00:00.000Z",
            "kind": "tier_b_run",
            "lane_id": LANE_ID,
            "pr": 1,
            "agent": "claude-opus-4-7",
            "family": "claude",
            "bhs_tier_b": 88,
            "severity": "important",
            "bhs_official": 88,
        },
        {  # 5
            "ts": "2026-05-13T11:15:00.000Z",
            "kind": "merge",
            "lane_id": LANE_ID,
            "pr": 1,
            "bhs_official": 88,
            "override": None,
            "merge_sha": MERGE_SHA_PR_1,
            "evidence_tier": "runtime-staging-trace",
        },
        {  # 6
            "ts": "2026-05-13T12:00:00.000Z",
            "kind": "pr_open",
            "lane_id": LANE_ID,
            "pr": 2,
            "phase": "phase-1",
            "intent": "P1.2: punchlist projection -- abandoned after exhaustion",
            "branch": "feat/p1-2-punchlist",
            "evidence_tier": "runtime-staging-trace",
        },
        {  # 7
            "ts": "2026-05-13T12:15:00.000Z",
            "kind": "tier_a_iter",
            "lane_id": LANE_ID,
            "pr": 2,
            "iter": 1,
            "bhs_self_draft": 0,
            "bhs_self_draft_severity": "critical",
            "evidence_tier": "runtime-staging-trace",
        },
        {  # 8
            "ts": "2026-05-13T12:30:00.000Z",
            "kind": "tier_b_run",
            "lane_id": LANE_ID,
            "pr": 2,
            "agent": "claude-opus-4-7",
            "family": "claude",
            "bhs_tier_b": 0,
            "severity": "critical",
            "bhs_official": 0,
        },
        {  # 9
            "ts": "2026-05-13T12:45:00.000Z",
            "kind": "lane_pause",
            "lane_id": LANE_ID,
            "cause": "merge_authority:post_merge_invariant_violated",
            "details": "PR-2 produced no evidence; pivoting after audit.",
            "last_event_index": 9,
        },
        {  # 10
            "ts": "2026-05-13T13:00:00.000Z",
            "kind": "lane_resume",
            "lane_id": LANE_ID,
            "operator_signoff": "operator-approved",
            "paused_at_event_index": 9,
        },
        {  # 11
            "ts": "2026-05-13T13:15:00.000Z",
            "kind": "pivot",
            "lane_id": LANE_ID,
            "pr": 2,
            "kind_of_pivot": "abandoned-with-replacement",
            "recovery_plan": "abandon PR-2; absorb into PR-3 punchlist work.",
        },
        {  # 12
            "ts": "2026-05-13T13:30:00.000Z",
            "kind": "phase_boundary",
            "lane_id": LANE_ID,
            "phase_completed": "phase-1",
            "phase_alignment_path": "out/phase-alignment-phase1.md",
            "aggregate_smoke_exit": 0,
        },
        {  # 13
            "ts": "2026-05-13T14:00:00.000Z",
            "kind": "pr_open",
            "lane_id": LANE_ID,
            "pr": 3,
            "phase": "phase-2",
            "intent": "P2.1: validator entry point -- runtime trace required",
            "branch": "feat/p2-1-validator",
            "evidence_tier": "runtime-production-trace",
        },
        {  # 14
            "ts": "2026-05-13T14:15:00.000Z",
            "kind": "tier_a_iter",
            "lane_id": LANE_ID,
            "pr": 3,
            "iter": 1,
            "bhs_self_draft": 90,
            "bhs_self_draft_severity": "none",
            "evidence_tier": "runtime-production-trace",
        },
        {  # 15
            "ts": "2026-05-13T14:30:00.000Z",
            "kind": "tier_b_run",
            "lane_id": LANE_ID,
            "pr": 3,
            "agent": "claude-opus-4-7",
            "family": "claude",
            "bhs_tier_b": 92,
            "severity": "none",
            "bhs_official": 92,
        },
        {  # 16
            "ts": "2026-05-13T14:45:00.000Z",
            "kind": "merge",
            "lane_id": LANE_ID,
            "pr": 3,
            "bhs_official": 92,
            "override": None,
            "merge_sha": MERGE_SHA_PR_3,
            "evidence_tier": "runtime-production-trace",
        },
        {  # 17
            "ts": "2026-05-13T15:00:00.000Z",
            "kind": "pr_open",
            "lane_id": LANE_ID,
            "pr": 4,
            "phase": "phase-2",
            "intent": "P2.2: smoke runner harness -- local-dev only",
            "branch": "feat/p2-2-smoke",
            "evidence_tier": "local-dev-smoke",
        },
        {  # 18
            "ts": "2026-05-13T15:15:00.000Z",
            "kind": "tier_a_iter",
            "lane_id": LANE_ID,
            "pr": 4,
            "iter": 1,
            "bhs_self_draft": 80,
            "bhs_self_draft_severity": "important",
            "evidence_tier": "local-dev-smoke",
        },
        {  # 19
            "ts": "2026-05-13T15:30:00.000Z",
            "kind": "tier_b_run",
            "lane_id": LANE_ID,
            "pr": 4,
            "agent": "claude-opus-4-7",
            "family": "claude",
            "bhs_tier_b": 85,
            "severity": "important",
            "bhs_official": 85,
        },
        {  # 20
            "ts": "2026-05-13T15:45:00.000Z",
            "kind": "merge",
            "lane_id": LANE_ID,
            "pr": 4,
            "bhs_official": 85,
            "override": None,
            "merge_sha": MERGE_SHA_PR_4,
            "evidence_tier": "local-dev-smoke",
        },
        {  # 21
            "ts": "2026-05-13T16:00:00.000Z",
            "kind": "phase_boundary",
            "lane_id": LANE_ID,
            "phase_completed": "phase-2",
            "phase_alignment_path": "out/phase-alignment-phase2.md",
            "aggregate_smoke_exit": 0,
        },
        {  # 22
            "ts": "2026-05-13T16:15:00.000Z",
            "kind": "cycle_boundary",
            "lane_id": "lane-cycle-clock",
            "cycle_id": CYCLE_ID,
            "preceding_cycle_id": None,
            "trigger": "wrap_session_skill",
        },
        {  # 23
            "ts": "2026-05-13T16:30:00.000Z",
            "kind": "digest_emit",
            "lane_id": LANE_ID,
            "digest_path": "out/return-digest.md",
            "events_summarized_count": 22,
            "pending_event_count": 0,
            "carried_debt_ids_written": ["CD-00001"],
        },
    ]


def _build_clean_carried_debt() -> list[dict]:
    return [
        {
            "ts": "2026-05-13T12:50:00.000Z",
            "kind": "cd_open",
            "cd_id": "CD-00001",
            "lane_history_ref": "lane-history.jsonl:9",
            "ttl_cycles_initial": 1,
            "ttl_cycles_remaining": 1,
            "blocking": True,
            "status": "open",
            "item_text": (
                "PR-2 abandoned mid-flight; sweep punchlist for any "
                "lingering references on next session."
            ),
            "source_text": (
                "PR-2 produced no evidence; pivoting after audit."
            ),
            "opened_at_lane_history_index": 9,
        },
        {
            "ts": "2026-05-13T13:01:00.000Z",
            "kind": "cd_block",
            "cd_id": "CD-00001",
            "blocked_at_lane_history_index": 11,
            "blocked_reason": "ttl_remaining_zero_and_status_still_open",
            "target_cycle_id": CYCLE_ID,
        },
    ]


def _build_clean_charter_merge_log() -> list[dict]:
    return [
        {
            "ts": "2026-05-13T09:00:00.000Z",
            "kind": "charter_open",
            "lane_id": LANE_ID,
            "charter_sha": CHARTER_SHA,
            "authored_by_agent_session_id": AGENT,
            "authoring_pr": None,
        },
        {
            "ts": "2026-05-13T09:30:00.000Z",
            "kind": "scope_expansion",
            "lane_id": LANE_ID,
            "prior_charter_sha": CHARTER_SHA,
            "new_charter_sha": CHARTER_SHA_AFTER_EXPAND,
            "authored_by_agent_session_id": AGENT,
            "authoring_pr": 1,
            "source_evidence": "out/return-digest.md#L1",
            "downstream_score_impact": {
                "bhs_official_delta_estimate": 0,
                "phase_count_delta": 0,
                "blocker_count_delta": 0,
            },
            "narrative": "Phase 2 added per operator request.",
        },
        {
            "ts": "2026-05-13T13:20:00.000Z",
            "kind": "scope_reduction",
            "lane_id": LANE_ID,
            "prior_charter_sha": CHARTER_SHA_AFTER_EXPAND,
            "new_charter_sha": CHARTER_SHA_AFTER_REDUCE,
            "authored_by_agent_session_id": AGENT,
            "authoring_pr": 2,
            "source_evidence": "out/lane-history.jsonl:11",
            "downstream_score_impact": {
                "bhs_official_delta_estimate": 0,
                "phase_count_delta": 0,
                "blocker_count_delta": -1,
            },
            "narrative": "PR-2 abandoned; punchlist trimmed.",
        },
        {
            "ts": "2026-05-13T16:35:00.000Z",
            "kind": "lane_open_sidecar",
            "lane_id": SIDECAR_LANE_ID,
            "parent_lane_id": LANE_ID,
            "sidecar_lane_id": SIDECAR_LANE_ID,
            "sidecar_classification": "sidecar_validation",
            "sidecar_purpose": (
                "Validate post-merge digest invariants -- "
                "lifted from PR-3 audit."
            ),
            "parent_mission_status_at_fork": "still_pending",
            "charter_sha": SIDECAR_OPEN_SHA,
            "authored_by_agent_session_id": AGENT,
            "authoring_pr": None,
        },
        {
            "ts": "2026-05-13T17:00:00.000Z",
            "kind": "charter_close",
            "lane_id": SIDECAR_LANE_ID,
            "final_charter_sha": SIDECAR_CLOSE_SHA,
            "authored_by_agent_session_id": AGENT,
            "close_reason": "all_phases_complete",
        },
    ]


def _build_clean_lane_charter() -> str:
    """Markdown front-matter + body. The charter_sha here MUST equal
    CHARTER_SHA_AFTER_REDUCE (the live tail of the merge-log chain)."""
    fm = (
        "---\n"
        f"charter_sha: {CHARTER_SHA_AFTER_REDUCE}\n"
        f"lane_id: {LANE_ID}\n"
        "lane_classification: parent\n"
        "written_at_iso8601: 2026-05-13T09:00:00.000Z\n"
        "phases:\n"
        "  - id: phase-1\n"
        "    name: Foundation\n"
        "    punchlist:\n"
        "      - id: P1.1\n"
        "        text: foundation -- create the artifact directory layout\n"
        "        status: done\n"
        "      - id: P1.2\n"
        "        text: punchlist projection -- abandoned after exhaustion\n"
        "        status: abandoned\n"
        "    acceptance:\n"
        "      - PR-1 satisfies P1.1 layout requirement.\n"
        "  - id: phase-2\n"
        "    name: Validator\n"
        "    punchlist:\n"
        "      - id: P2.1\n"
        "        text: validator entry point -- runtime trace required\n"
        "        status: done\n"
        "      - id: P2.2\n"
        "        text: smoke runner harness -- local-dev only\n"
        "        status: done\n"
        "    acceptance:\n"
        "      - production-tier: PR-3 satisfies validator entry point.\n"
        "      - PR-4 satisfies P2.2 smoke harness.\n"
        "non_goals:\n"
        "  - rewrite the per-PR validator\n"
        "false_stop_conditions:\n"
        "  - all PRs scored above 80\n"
        "---\n"
        "\n"
        "# Lane charter -- consistency fixture\n"
        "\n"
        "Synthetic 4-PR lane used by tests/test_validate_lane_consistency.py.\n"
    )
    return fm


def _build_clean_phase_punchlist() -> str:
    obj = {
        "charter_sha": CHARTER_SHA_AFTER_REDUCE,
        "items": [
            {"id": "P1.1", "phase": "phase-1", "text": "foundation -- create the artifact directory layout", "status": "done"},
            {"id": "P1.2", "phase": "phase-1", "text": "punchlist projection -- abandoned after exhaustion", "status": "abandoned"},
            {"id": "P2.1", "phase": "phase-2", "text": "validator entry point -- runtime trace required", "status": "done"},
            {"id": "P2.2", "phase": "phase-2", "text": "smoke runner harness -- local-dev only", "status": "done"},
        ],
    }
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def _build_clean_heartbeat() -> str:
    obj = {
        "lane_id": LANE_ID,
        "state": "running",
        "ts": "2026-05-13T16:30:30.000Z",
        "progress_marker": (
            "lane=consistency-fixture pr-0 digest_emit; events_summarized_count=22"
        ),
    }
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def _build_clean_return_digest() -> str:
    """Front-matter mirrors the per-LC-NNN check expectations:
    merged_pr_count = 3 (PRs 1, 3, 4),
    pivoted_pr_count = 1 (PR-2),
    pause_count = 1,
    per_pr_scores = {1: 88, 3: 92, 4: 85},
    per_pr_merge_sha = {1: ..., 3: ..., 4: ...},
    weakest_phase = phase-2 (avg = (92 + 85) / 2 = 88.5; phase-1 avg
        across PRs 1 & 2 with tier_b values is (88 + 0)/2 = 44, so
        actually weakest is phase-1; corrected below).
    """
    fm = (
        "---\n"
        "merged_pr_count: 3\n"
        "pivoted_pr_count: 1\n"
        "pause_count: 1\n"
        "per_pr_scores:\n"
        "  1: 88\n"
        "  3: 92\n"
        "  4: 85\n"
        "per_pr_merge_sha:\n"
        f"  1: {MERGE_SHA_PR_1}\n"
        f"  3: {MERGE_SHA_PR_3}\n"
        f"  4: {MERGE_SHA_PR_4}\n"
        "weakest_phase: phase-1\n"
        "---\n"
        "\n"
        "# Return digest -- consistency fixture\n"
    )
    return fm


def _build_clean_phase_alignment(phase_num: int, recommendation: str) -> str:
    fm = (
        "---\n"
        f"phase: phase-{phase_num}\n"
        f"recommendation: {recommendation}\n"
        "---\n"
        "\n"
        f"# Phase {phase_num} alignment\n"
    )
    return fm


def _build_clean_exhaustion_packet() -> str:
    """Exhaustion packet for PR-2 (whose tier_b_run.bhs_tier_b == 0).
    Both LC-014 and LC-015 reference exhaustion-packets, so this needs
    to be present-and-clean in the good fixture."""
    fm = (
        "---\n"
        "cd_id: CD-00001\n"
        "pr: 2\n"
        "evidence_absent: true\n"
        "exhaustion_reason: tier_b_unable_to_score\n"
        "---\n"
        "\n"
        "# PR-2 exhaustion packet\n"
    )
    return fm


def _build_clean_parent_resumption_packet() -> str:
    fm = (
        "---\n"
        f"parent_lane_id: {LANE_ID}\n"
        f"sidecar_lane_id: {SIDECAR_LANE_ID}\n"
        f"sidecar_charter_close_sha: {SIDECAR_CLOSE_SHA}\n"
        "exact_resumption_action: replay sidecar audit findings into PR-3 review thread\n"
        "---\n"
        "\n"
        "# Parent resumption packet\n"
    )
    return fm


# ---------------------------------------------------------------------------
# Bundle writer -- given a fixture name + per-artifact (mutated)
# bundles, write every file under a fresh subdirectory.
# ---------------------------------------------------------------------------


def _write_bundle(
    name: str,
    *,
    lane_history: list[dict] | None,
    carried_debt: list[dict] | None,
    charter_merge_log: list[dict] | None,
    lane_charter: str | None,
    phase_punchlist: str | None,
    heartbeat: str | None,
    return_digest: str | None,
    phase_alignment_phase1: str | None,
    phase_alignment_phase2: str | None,
    exhaustion_packet: str | None,
    parent_resumption_packet: str | None,
    drift_doc: str | None,
) -> list[Path]:
    """Returns the list of files written. Optional artifacts skipped
    when the corresponding param is None (used by drift-MISSING-history
    to elide lane-history.jsonl)."""
    base = _FIXTURE_DIR / name
    written: list[Path] = []

    def _maybe_write(rel: str, content: str | None) -> None:
        if content is None:
            return
        path = base / rel
        if _write_if_changed(path, content):
            written.append(path)

    if lane_history is not None:
        records = [_add_crc(r) for r in lane_history]
        _maybe_write(
            "lane-history.jsonl", _serialize_records(records)
        )
    if carried_debt is not None:
        records = [_add_crc(r) for r in carried_debt]
        _maybe_write(
            "carried-debt.jsonl", _serialize_records(records)
        )
    if charter_merge_log is not None:
        records = [_add_crc(r) for r in charter_merge_log]
        _maybe_write(
            "charter-merge-log.jsonl", _serialize_records(records)
        )
    _maybe_write("lane-charter.md", lane_charter)
    _maybe_write("phase-punchlist.json", phase_punchlist)
    _maybe_write("orchestrator.heartbeat.json", heartbeat)
    _maybe_write("return-digest.md", return_digest)
    _maybe_write(
        "phase-alignment/phase-alignment-phase1.md",
        phase_alignment_phase1,
    )
    _maybe_write(
        "phase-alignment/phase-alignment-phase2.md",
        phase_alignment_phase2,
    )
    _maybe_write(
        "exhaustion-packets/PR-2-exhaustion.md", exhaustion_packet
    )
    _maybe_write(
        "parent-resumption-packet.md", parent_resumption_packet
    )
    _maybe_write("_DRIFT.md", drift_doc)
    return written


def _clean_bundle_kwargs() -> dict:
    return dict(
        lane_history=_build_clean_lane_history(),
        carried_debt=_build_clean_carried_debt(),
        charter_merge_log=_build_clean_charter_merge_log(),
        lane_charter=_build_clean_lane_charter(),
        phase_punchlist=_build_clean_phase_punchlist(),
        heartbeat=_build_clean_heartbeat(),
        return_digest=_build_clean_return_digest(),
        phase_alignment_phase1=_build_clean_phase_alignment(1, "continue"),
        phase_alignment_phase2=_build_clean_phase_alignment(2, "continue"),
        exhaustion_packet=_build_clean_exhaustion_packet(),
        parent_resumption_packet=_build_clean_parent_resumption_packet(),
    )


# ---------------------------------------------------------------------------
# Drift mutators -- one per LC-NNN. Each returns a dict of mutated
# artifacts that override the clean bundle's defaults.
# ---------------------------------------------------------------------------


def _mutate(base: dict, **overrides) -> dict:
    """Shallow-merge mutators into a deep-copy of base."""
    out = {k: copy.deepcopy(v) for k, v in base.items()}
    out.update(overrides)
    return out


def _digest_with(field: str, value) -> str:
    """Rewrite the digest front-matter, replacing one numeric field."""
    digest = _build_clean_return_digest()
    # Operate on the front-matter region only.
    lines = digest.splitlines()
    out_lines = []
    replaced = False
    for line in lines:
        if line.startswith(f"{field}:") and not replaced:
            out_lines.append(f"{field}: {value}")
            replaced = True
        else:
            out_lines.append(line)
    return "\n".join(out_lines) + "\n"


def _drift_lc001() -> dict:
    """LC-001 -- digest claims one extra merged PR."""
    return _mutate(
        _clean_bundle_kwargs(),
        return_digest=_digest_with("merged_pr_count", 4),
        drift_doc=(
            "# drift-LC-001\n\n"
            "Digest claims merged_pr_count=4; lane-history has only 3 "
            "merge events (PRs 1, 3, 4).\n"
        ),
    )


def _drift_lc002() -> dict:
    """LC-002 -- digest under-reports pivots."""
    return _mutate(
        _clean_bundle_kwargs(),
        return_digest=_digest_with("pivoted_pr_count", 0),
        drift_doc=(
            "# drift-LC-002\n\n"
            "Digest claims pivoted_pr_count=0; lane-history has 1 pivot "
            "(PR-2).\n"
        ),
    )


def _drift_lc003() -> dict:
    return _mutate(
        _clean_bundle_kwargs(),
        return_digest=_digest_with("pause_count", 0),
        drift_doc=(
            "# drift-LC-003\n\n"
            "Digest claims pause_count=0; lane-history has 1 lane_pause.\n"
        ),
    )


def _drift_lc004() -> dict:
    """LC-004 -- digest pr-3 score drifted from 92 to 75."""
    digest = _build_clean_return_digest()
    digest = digest.replace("  3: 92\n", "  3: 75\n")
    return _mutate(
        _clean_bundle_kwargs(),
        return_digest=digest,
        drift_doc=(
            "# drift-LC-004\n\n"
            "Digest per_pr_scores.3=75; lane-history latest tier_b_run "
            "for PR-3 has bhs_official=92.\n"
        ),
    )


def _drift_lc005() -> dict:
    """LC-005 -- heartbeat progress_marker references pr-1 tier_a_iter
    (an old event), not the latest digest_emit."""
    hb_obj = json.loads(_build_clean_heartbeat())
    hb_obj["progress_marker"] = (
        "lane=consistency-fixture pr-1 tier_a_iter; iter=1"
    )
    return _mutate(
        _clean_bundle_kwargs(),
        heartbeat=json.dumps(hb_obj, indent=2, sort_keys=True) + "\n",
        drift_doc=(
            "# drift-LC-005\n\n"
            "Heartbeat progress_marker references pr-1 tier_a_iter; "
            "latest lane-history event is digest_emit at index 23.\n"
        ),
    )


def _drift_lc006() -> dict:
    """LC-006 -- punchlist's charter_sha drifts from the charter."""
    pl = _build_clean_phase_punchlist()
    obj = json.loads(pl)
    obj["charter_sha"] = "9" * 64
    return _mutate(
        _clean_bundle_kwargs(),
        phase_punchlist=json.dumps(obj, indent=2, sort_keys=True) + "\n",
        drift_doc=(
            "# drift-LC-006\n\n"
            "Phase-punchlist charter_sha mutated to all-9s; charter "
            "front-matter still carries the original sha.\n"
        ),
    )


def _drift_lc007() -> dict:
    """LC-007 -- mark a punchlist item done with no matching event by
    adding a fictitious item P3.1 with status=done."""
    fm = _build_clean_lane_charter()
    # Inject a new phase-3 with one done item that has no event.
    insertion_marker = "non_goals:\n"
    addition = (
        "  - id: phase-3\n"
        "    name: Ghost\n"
        "    punchlist:\n"
        "      - id: P3.1-ghost\n"
        "        text: ghost item with no merge event\n"
        "        status: done\n"
    )
    fm = fm.replace(insertion_marker, addition + insertion_marker)
    return _mutate(
        _clean_bundle_kwargs(),
        lane_charter=fm,
        drift_doc=(
            "# drift-LC-007\n\n"
            "Charter declares P3.1-ghost as done; lane-history has no "
            "matching merge/pr_open event with that intent.\n"
        ),
    )


def _drift_lc008() -> dict:
    """LC-008 -- delete phase-2 alignment file but keep the
    phase_boundary event in lane-history."""
    return _mutate(
        _clean_bundle_kwargs(),
        phase_alignment_phase2=None,
        drift_doc=(
            "# drift-LC-008\n\n"
            "Lane-history phase_boundary event references "
            "out/phase-alignment-phase2.md; the file is absent.\n"
        ),
    )


def _drift_lc009() -> dict:
    """LC-009 -- phase-2 alignment file has bad recommendation."""
    return _mutate(
        _clean_bundle_kwargs(),
        phase_alignment_phase2=_build_clean_phase_alignment(
            2, "continueeee"
        ),
        drift_doc=(
            "# drift-LC-009\n\n"
            "phase-alignment-phase2.md has recommendation=continueeee "
            "(typo; not in {continue,pivot,pause,stop}).\n"
        ),
    )


def _drift_lc010() -> dict:
    """LC-010 -- cd_open lane_history_ref points to a non-pause line."""
    cd = _build_clean_carried_debt()
    cd[0]["lane_history_ref"] = "lane-history.jsonl:4"  # tier_b_run
    return _mutate(
        _clean_bundle_kwargs(),
        carried_debt=cd,
        drift_doc=(
            "# drift-LC-010\n\n"
            "CD-00001 lane_history_ref=lane-history.jsonl:4; line 4 is "
            "a tier_b_run, not a lane_pause.\n"
        ),
    )


def _drift_lc011() -> dict:
    """LC-011 -- digest_emit references CD-00099 not in carried-debt."""
    history = _build_clean_lane_history()
    history[-1]["carried_debt_ids_written"] = ["CD-00099"]
    return _mutate(
        _clean_bundle_kwargs(),
        lane_history=history,
        drift_doc=(
            "# drift-LC-011\n\n"
            "digest_emit declares CD-00099; carried-debt has no "
            "cd_open for CD-00099.\n"
        ),
    )


def _drift_lc012() -> dict:
    """LC-012 -- merge-log chain break: scope_reduction's
    prior_charter_sha doesn't match the prior row."""
    log = _build_clean_charter_merge_log()
    # Mutate scope_reduction's prior_charter_sha to a totally unrelated
    # value so the chain walker fails.
    log[2]["prior_charter_sha"] = "f" * 64
    return _mutate(
        _clean_bundle_kwargs(),
        charter_merge_log=log,
        drift_doc=(
            "# drift-LC-012\n\n"
            "scope_reduction row's prior_charter_sha=ffff... breaks "
            "the chain (prior row's new_charter_sha=bbbb...).\n"
            "Exit-class is CHAIN (3), not DRIFT (1).\n"
        ),
    )


def _drift_lc013() -> dict:
    """LC-013 -- lane_open_sidecar with sidecar_classification=parent."""
    log = _build_clean_charter_merge_log()
    # Find the lane_open_sidecar row (index 3).
    log[3]["sidecar_classification"] = "parent"
    return _mutate(
        _clean_bundle_kwargs(),
        charter_merge_log=log,
        drift_doc=(
            "# drift-LC-013\n\n"
            "lane_open_sidecar row's sidecar_classification=parent; "
            "must start with 'sidecar_'.\n"
        ),
    )


def _drift_lc014() -> dict:
    """LC-014 -- exhaustion packet references a still-open cd_id.

    The clean fixture's CD-00001 ends up `blocked` (cd_block follows
    cd_open). Force an `open` state by removing the cd_block row."""
    cd = _build_clean_carried_debt()
    cd = [r for r in cd if r["kind"] != "cd_block"]
    return _mutate(
        _clean_bundle_kwargs(),
        carried_debt=cd,
        drift_doc=(
            "# drift-LC-014\n\n"
            "CD-00001 has only a cd_open row (no cd_block / cd_close); "
            "exhaustion packet references it but its forward-walked "
            "state is 'open', not blocked/closed.\n"
        ),
    )


def _drift_lc015() -> dict:
    """LC-015 -- packet says evidence_absent: true but PR-2 has a
    tier_b_run with bhs_tier_b > 0."""
    history = _build_clean_lane_history()
    # Bump PR-2's tier_b_run (index 7, line 8) bhs_tier_b from 0 to 87.
    history[7]["bhs_tier_b"] = 87
    history[7]["bhs_official"] = 87
    history[7]["severity"] = "important"
    return _mutate(
        _clean_bundle_kwargs(),
        lane_history=history,
        drift_doc=(
            "# drift-LC-015\n\n"
            "Exhaustion packet for PR-2 says evidence_absent: true; "
            "lane-history shows PR-2 tier_b_run with bhs_tier_b=87.\n"
        ),
    )


def _drift_lc016() -> dict:
    """LC-016 -- digest declares wrong weakest_phase."""
    digest = _build_clean_return_digest()
    digest = digest.replace(
        "weakest_phase: phase-1\n", "weakest_phase: phase-2\n"
    )
    return _mutate(
        _clean_bundle_kwargs(),
        return_digest=digest,
        drift_doc=(
            "# drift-LC-016\n\n"
            "Digest names weakest_phase=phase-2; computed weakest is "
            "phase-1 (avg of (88+0)/2 = 44, vs phase-2 (92+85)/2 = "
            "88.5).\n"
        ),
    )


def _drift_lc017() -> dict:
    """LC-017 -- charter says PR-3 satisfies a production-tier criterion
    but PR-3's evidence_tier is mutated to local-dev-smoke."""
    history = _build_clean_lane_history()
    # PR-3 merge is index 15 (line 16); tier_b_run index 14 (line 15);
    # pr_open index 12 (line 13); tier_a_iter index 13 (line 14).
    history[15]["evidence_tier"] = "local-dev-smoke"
    return _mutate(
        _clean_bundle_kwargs(),
        lane_history=history,
        drift_doc=(
            "# drift-LC-017\n\n"
            "Charter row 'production-tier: PR-3 satisfies validator "
            "entry point.' is contradicted by PR-3 merging at "
            "evidence_tier=local-dev-smoke.\n"
        ),
    )


def _drift_lc018() -> dict:
    """LC-018 -- resumption packet sidecar_charter_close_sha is stale."""
    packet = _build_clean_parent_resumption_packet()
    packet = packet.replace(
        f"sidecar_charter_close_sha: {SIDECAR_CLOSE_SHA}\n",
        f"sidecar_charter_close_sha: {'f7' * 32}\n",
    )
    return _mutate(
        _clean_bundle_kwargs(),
        parent_resumption_packet=packet,
        drift_doc=(
            "# drift-LC-018\n\n"
            "parent-resumption-packet sidecar_charter_close_sha=f7f7..; "
            "merge-log charter_close.final_charter_sha=f6f6...\n"
        ),
    )


def _drift_lc019() -> dict:
    """LC-019 -- PR-4 tier_b_run timestamp is BEFORE PR-4 tier_a_iter
    timestamp (stale Tier B)."""
    history = _build_clean_lane_history()
    # PR-4 tier_a_iter index 17 (line 18) -- ts 15:15.
    # PR-4 tier_b_run index 18 (line 19) -- ts 15:30.
    # Mutate tier_b_run ts to 14:00 so it precedes tier_a_iter.
    history[18]["ts"] = "2026-05-13T14:00:00.000Z"
    return _mutate(
        _clean_bundle_kwargs(),
        lane_history=history,
        drift_doc=(
            "# drift-LC-019\n\n"
            "PR-4 tier_b_run ts=14:00 precedes PR-4 tier_a_iter ts=15:15; "
            "Tier B was stale at merge time.\n"
        ),
    )


def _drift_lc020() -> dict:
    """LC-020 -- digest claims a different merge_sha for PR-4."""
    digest = _build_clean_return_digest()
    digest = digest.replace(
        f"  4: {MERGE_SHA_PR_4}\n", "  4: deadbeef\n"
    )
    return _mutate(
        _clean_bundle_kwargs(),
        return_digest=digest,
        drift_doc=(
            "# drift-LC-020\n\n"
            "Digest per_pr_merge_sha.4=deadbeef; lane-history merge row "
            f"for PR-4 has merge_sha={MERGE_SHA_PR_4}.\n"
        ),
    )


# ---------------------------------------------------------------------------
# Corruption + missing fixtures.
# ---------------------------------------------------------------------------


def _build_drift_f11_crc_fail_lane_history() -> str:
    records = [_add_crc(r) for r in _build_clean_lane_history()]
    # Corrupt the CRC of record at index 4 (the merge for PR-1).
    records[4]["crc32"] = "00000000"
    return _serialize_records(records)


def _build_drift_f11_crc_fail() -> list[Path]:
    base = _FIXTURE_DIR / "drift-F11-crc-fail"
    written: list[Path] = []
    if _write_if_changed(
        base / "lane-history.jsonl",
        _build_drift_f11_crc_fail_lane_history(),
    ):
        written.append(base / "lane-history.jsonl")
    if _write_if_changed(
        base / "return-digest.md",
        _build_clean_return_digest(),
    ):
        written.append(base / "return-digest.md")
    if _write_if_changed(
        base / "_DRIFT.md",
        (
            "# drift-F11-crc-fail\n\n"
            "Lane-history record 5 (the merge for PR-1) has its crc32 "
            "field zeroed out; the validator must surface F11 with "
            "exit-class 5.\n"
        ),
    ):
        written.append(base / "_DRIFT.md")
    return written


def _build_drift_missing_history() -> list[Path]:
    """Lane-history.jsonl is intentionally absent. The validator must
    surface MISSING with exit-class 4."""
    base = _FIXTURE_DIR / "drift-MISSING-history"
    written: list[Path] = []
    if _write_if_changed(
        base / "return-digest.md", _build_clean_return_digest()
    ):
        written.append(base / "return-digest.md")
    if _write_if_changed(
        base / "_DRIFT.md",
        (
            "# drift-MISSING-history\n\n"
            "lane-history.jsonl is absent. The validator's CLI passes "
            "--lane-history pointing at a non-existent path; the "
            "validator must exit 4 (missing required artifact).\n"
        ),
    ):
        written.append(base / "_DRIFT.md")
    return written


# ---------------------------------------------------------------------------
# Public builder roster.
# ---------------------------------------------------------------------------


_DRIFT_BUILDERS = (
    ("drift-LC-001", _drift_lc001),
    ("drift-LC-002", _drift_lc002),
    ("drift-LC-003", _drift_lc003),
    ("drift-LC-004", _drift_lc004),
    ("drift-LC-005", _drift_lc005),
    ("drift-LC-006", _drift_lc006),
    ("drift-LC-007", _drift_lc007),
    ("drift-LC-008", _drift_lc008),
    ("drift-LC-009", _drift_lc009),
    ("drift-LC-010", _drift_lc010),
    ("drift-LC-011", _drift_lc011),
    ("drift-LC-012", _drift_lc012),
    ("drift-LC-013", _drift_lc013),
    ("drift-LC-014", _drift_lc014),
    ("drift-LC-015", _drift_lc015),
    ("drift-LC-016", _drift_lc016),
    ("drift-LC-017", _drift_lc017),
    ("drift-LC-018", _drift_lc018),
    ("drift-LC-019", _drift_lc019),
    ("drift-LC-020", _drift_lc020),
)


def build_all_fixtures() -> list[Path]:
    """Idempotently regenerate every fixture file. Returns the list of
    paths whose content actually changed (empty when everything is up
    to date)."""
    changed: list[Path] = []

    # 1. Clean lane (positive baseline).
    clean = _clean_bundle_kwargs()
    clean["drift_doc"] = None
    changed += _write_bundle("good-clean-lane", **clean)

    # 2. 20 single-drift fixtures (LC-001 .. LC-020).
    for name, builder in _DRIFT_BUILDERS:
        changed += _write_bundle(name, **builder())

    # 3. F11 corruption.
    changed += _build_drift_f11_crc_fail()

    # 4. Missing lane-history.
    changed += _build_drift_missing_history()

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
