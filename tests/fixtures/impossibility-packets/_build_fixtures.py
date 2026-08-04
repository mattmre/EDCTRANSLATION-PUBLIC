#!/usr/bin/env python3
"""tests/fixtures/impossibility-packets/_build_fixtures.py -- generate
out/impossibility-packet.md fixtures used by R71 tests (issue #6,
cluster E 6/7).

The packet is markdown with a YAML front-matter block; this builder
emits the packet as a single string and writes it under _generated/.
The session conftest invokes build_all_fixtures().

Run standalone to regenerate:

    python tests/fixtures/impossibility-packets/_build_fixtures.py
"""

from __future__ import annotations

from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent
_GENERATED_DIR = _FIXTURE_DIR / "_generated"

GOOD_LANE_ID = "lane-impossibility-fixture"
GOOD_AGENT = "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"


# 7 step labels, prefixItems-pinned by index.
_LADDER_LABELS = (
    "research_alternative_approach",
    "narrow_scope_via_replan",
    "request_external_dependency_unblock",
    "fork_sidecar_for_focused_investigation",
    "request_operator_authority_waiver",
    "reclassify_blocker_critical_path",
    "accept_impossibility_close_lane",
)


def _full_ladder(
    *,
    attempted_default: bool = True,
    summary_default: str = "Step exercised; outcome documented.",
    overrides: dict[int, dict] | None = None,
) -> str:
    """Build the YAML for a 7-entry ladder. `overrides` maps 1-based
    step_index -> {attempted, outcome_summary} to customize entries."""
    overrides = overrides or {}
    out_lines = ["escalation_ladder:"]
    for i, label in enumerate(_LADDER_LABELS, start=1):
        cfg = overrides.get(i, {})
        attempted = cfg.get("attempted", attempted_default)
        summary = cfg.get("outcome_summary", summary_default)
        out_lines.append(f"  - step_index: {i}")
        out_lines.append(f'    step_label: "{label}"')
        out_lines.append(
            f"    attempted: {'true' if attempted else 'false'}"
        )
        out_lines.append(f'    outcome_summary: "{summary}"')
    return "\n".join(out_lines) + "\n"


def _packet(
    *,
    lane_id: str = GOOD_LANE_ID,
    written_at: str = "2026-05-15T08:00:00.000Z",
    agent: str = GOOD_AGENT,
    trip_reason: str = "trajectory_regressing_5_pr",
    evidence_kind: str = "bhs_trajectory_jsonl_lines",
    evidence_pointer: str = "out/bhs-trajectory.jsonl#L7-L11",
    evidence_summary: str = (
        "Five consecutive trajectory_window records (lines 7-11) "
        "all classified `regressing`; replan was attempted at line 7 "
        "and the revised plan failed to converge across the next 5 "
        "windows. R71 trips here."
    ),
    blocker_id: str = "CD-042",
    operator_decision: str = "accept_impossibility_close_lane",
    proposed_close_reason: str = "impossibility_packet_critical_path",
    ladder_yaml: str | None = None,
    body: str = "Impossibility packet body.\n",
) -> str:
    if ladder_yaml is None:
        ladder_yaml = _full_ladder()
    fm = (
        "---\n"
        f'schema_version: "1.0"\n'
        f'lane_id: "{lane_id}"\n'
        f'written_at_iso8601: "{written_at}"\n'
        f'written_by_agent_session_id: "{agent}"\n'
        f'trip_reason: "{trip_reason}"\n'
        "trip_evidence:\n"
        f'  evidence_kind: "{evidence_kind}"\n'
        f'  evidence_pointer: "{evidence_pointer}"\n'
        f'  evidence_summary: "{evidence_summary}"\n'
        f'blocker_id: "{blocker_id}"\n'
        f"{ladder_yaml}"
        f'operator_decision_required: "{operator_decision}"\n'
        f'proposed_charter_close_reason: "{proposed_close_reason}"\n'
        "---\n\n"
    )
    return fm + body


def _write_if_changed(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def _build_good_trajectory() -> tuple[Path, str]:
    return (_GENERATED_DIR / "good-trajectory.md", _packet())


def _build_good_false_stop() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "good-false-stop.md",
        _packet(
            trip_reason="false_stop_condition_tripped",
            evidence_kind="false_stop_condition_string",
            evidence_pointer="charter.false_stop_conditions[2]",
            evidence_summary=(
                "Charter false-stop condition `vendor SDK rate limit "
                "exceeded` evaluated to true at runtime; gate fired."
            ),
        ),
    )


def _build_good_carried_debt() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "good-carried-debt.md",
        _packet(
            trip_reason="carried_debt_30d",
            evidence_kind="carry_forward_cd_id",
            evidence_pointer="CD-019",
            evidence_summary=(
                "CD-019 has been open for 31 cycles with blocker_class "
                "critical_path; cycle ledger row 31 captures the gate "
                "trip."
            ),
        ),
    )


def _build_drift_short_ladder() -> tuple[Path, str]:
    # Truncate to 6 steps -- prefixItems requires all 7.
    short_yaml = "escalation_ladder:\n"
    for i, label in enumerate(_LADDER_LABELS[:6], start=1):
        short_yaml += f"  - step_index: {i}\n"
        short_yaml += f'    step_label: "{label}"\n'
        short_yaml += f"    attempted: true\n"
        short_yaml += f'    outcome_summary: "Step exercised."\n'
    return (
        _GENERATED_DIR / "drift-short-ladder.md",
        _packet(ladder_yaml=short_yaml),
    )


def _build_drift_wrong_label_at_index() -> tuple[Path, str]:
    bad_yaml = "escalation_ladder:\n"
    swapped = list(_LADDER_LABELS)
    # Swap step 1 and step 2 labels -- each has a `const` so this FAILs.
    swapped[0], swapped[1] = swapped[1], swapped[0]
    for i, label in enumerate(swapped, start=1):
        bad_yaml += f"  - step_index: {i}\n"
        bad_yaml += f'    step_label: "{label}"\n'
        bad_yaml += f"    attempted: true\n"
        bad_yaml += f'    outcome_summary: "Step exercised."\n'
    return (
        _GENERATED_DIR / "drift-wrong-label-at-index.md",
        _packet(ladder_yaml=bad_yaml),
    )


def _build_drift_wrong_close_reason() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "drift-wrong-close-reason.md",
        _packet(proposed_close_reason="all_phases_complete"),  # not allowed
    )


def _build_drift_unknown_trip_reason() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "drift-unknown-trip-reason.md",
        _packet(trip_reason="we_gave_up"),  # not in enum
    )


def _build_drift_short_evidence_summary() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "drift-short-evidence-summary.md",
        _packet(evidence_summary="too short"),  # < 30 chars
    )


def _build_drift_blocker_id_format() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "drift-blocker-id-format.md",
        _packet(blocker_id="bad-id"),  # fails ^CD-[0-9]{3,4}$
    )


def _build_reject_continue() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "reject-continue.md",
        _packet(operator_decision="reject_packet_continue_iteration"),
    )


def _build_reject_replan() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "reject-replan.md",
        _packet(operator_decision="reject_packet_request_replan"),
    )


_BUILDERS = (
    _build_good_trajectory,
    _build_good_false_stop,
    _build_good_carried_debt,
    _build_drift_short_ladder,
    _build_drift_wrong_label_at_index,
    _build_drift_wrong_close_reason,
    _build_drift_unknown_trip_reason,
    _build_drift_short_evidence_summary,
    _build_drift_blocker_id_format,
    _build_reject_continue,
    _build_reject_replan,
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
        print("all impossibility-packet fixtures already up to date")
