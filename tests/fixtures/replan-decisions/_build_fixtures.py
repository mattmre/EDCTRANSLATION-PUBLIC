#!/usr/bin/env python3
"""tests/fixtures/replan-decisions/_build_fixtures.py -- generate the
out/replan-decision.md packets used by R70 tests (issue #6, cluster E
6/7).

The packet is markdown with a YAML front-matter block; this builder
emits the packet as a single string and writes it under _generated/.
The session conftest invokes build_all_fixtures().

Run standalone to regenerate:

    python tests/fixtures/replan-decisions/_build_fixtures.py
"""

from __future__ import annotations

from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent
_GENERATED_DIR = _FIXTURE_DIR / "_generated"

GOOD_LANE_ID = "lane-replan-decision-fixture"
GOOD_AGENT = "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"


def _packet(
    *,
    lane_id: str = GOOD_LANE_ID,
    written_at: str = "2026-05-14T20:00:00.000Z",
    agent: str = GOOD_AGENT,
    trigger: str = "trajectory_gate_tripped",
    pattern: str = "oscillating",
    consecutive: int = 3,
    prior: str = (
        "Land 5 PRs implementing R52 through R56 (test coverage map "
        "+ insecure flag scanner). Iteration 7 with no convergence."
    ),
    revised: str = (
        "Drop R55 and R56 to a follow-up issue. Finish R52 through "
        "R54 with corpus-only fixtures. Cap iteration budget at 3."
    ),
    criteria: list[str] | None = None,
    iterations: int = 3,
    extra_yaml: str = "",
    body: str = "Replan decision packet body.\n",
) -> str:
    if criteria is None:
        criteria = [
            "R52 ships with 3 fixtures and one drift-validator gate green.",
            "R53 ships with negative-fixture coverage at >= 2 cases.",
            "R54 ships with at least one in-process execution_level entry.",
        ]
    crit_yaml = "\n".join(f'  - "{c}"' for c in criteria)
    fm = (
        "---\n"
        f'schema_version: "1.0"\n'
        f'lane_id: "{lane_id}"\n'
        f'written_at_iso8601: "{written_at}"\n'
        f'written_by_agent_session_id: "{agent}"\n'
        f'replan_trigger: "{trigger}"\n'
        f'trajectory_pattern_observed: "{pattern}"\n'
        f"consecutive_window_count: {consecutive}\n"
        f'prior_plan_summary: "{prior}"\n'
        f'revised_plan_summary: "{revised}"\n'
        "revised_plan_acceptance_criteria:\n"
        f"{crit_yaml}\n"
        f"estimated_iterations_to_recover: {iterations}\n"
    )
    if extra_yaml:
        fm += extra_yaml
    fm += "---\n\n"
    return fm + body


def _write_if_changed(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def _build_good() -> tuple[Path, str]:
    return (_GENERATED_DIR / "good.md", _packet())


def _build_voluntary() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "voluntary.md",
        _packet(
            trigger="voluntary_pre_gate",
            pattern="converging",
            consecutive=0,
        ),
    )


def _build_drift_short_prior_plan() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "drift-short-prior-plan.md",
        _packet(prior="too short"),  # < 30 chars; schema FAIL
    )


def _build_drift_iterations_too_high() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "drift-iterations-too-high.md",
        _packet(iterations=51),  # > 50; schema FAIL
    )


def _build_drift_unknown_trigger() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "drift-unknown-trigger.md",
        _packet(trigger="ad_hoc"),  # not in enum; schema FAIL
    )


def _build_drift_empty_criteria() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "drift-empty-criteria.md",
        _packet(criteria=[]),  # minItems 1; schema FAIL
    )


def _build_with_supersedes() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "with-supersedes.md",
        _packet(
            extra_yaml='supersedes_replan_decision: "out/replan-decision-1.md"\n',
        ),
    )


def _build_with_operator_authority() -> tuple[Path, str]:
    return (
        _GENERATED_DIR / "with-operator-authority.md",
        _packet(
            extra_yaml='operator_authority: "OPERATOR_OVERRIDE:PR-58"\n',
        ),
    )


_BUILDERS = (
    _build_good,
    _build_voluntary,
    _build_drift_short_prior_plan,
    _build_drift_iterations_too_high,
    _build_drift_unknown_trigger,
    _build_drift_empty_criteria,
    _build_with_supersedes,
    _build_with_operator_authority,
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
        print("all replan-decision fixtures already up to date")
