#!/usr/bin/env python3
"""tests/fixtures/endurance/_build_fixtures.py -- generate the
canonical scenario expectation map for the issue #41 (cluster E 7/7)
endurance benchmark.

The canonical Python records are the source of truth; the JSON file
under `_generated/` is derived. The benchmark driver
(`scripts/run_endurance_benchmark.py`) reads the generated map at
runtime and uses it to know what fault class / exit code each scenario
should produce.

Mirrors the issue #43 / #6 / #7 fixture-builder pattern. Tests'
conftest.py invokes `build_all_fixtures()` once per session.

The build is idempotent: when the on-disk content already matches the
canonical Python records, nothing is written.

Run standalone to regenerate:

    python tests/fixtures/endurance/_build_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent
_GENERATED_DIR = _FIXTURE_DIR / "_generated"


# Canonical scenario catalog. Each entry mirrors one row in
# v3.5/enums/endurance-scenarios.txt; drift between this list and the
# .txt enum FAILs validate_v33_schema_drift.py via
# validate_endurance_scenarios_parity. The fault_class values mirror
# v3.5/enums/endurance-fault-classes.txt; drift FAILs the same
# validator via validate_endurance_fault_classes_parity.
#
# expected_validator_codes documents (for reference) what underlying
# validator code(s) the scenario synthesises -- the benchmark driver
# uses this list to emit the `observed_validator_codes` field on the
# scenario_result row deterministically (no real validator subprocess
# is invoked; the benchmark is a CONTRACT smoke that the cluster-E
# rule shapes line up with the cluster-E artifact shapes, not a
# subprocess of every validator. The real validator subprocess path is
# DEFERRED to v3.6 per the operator doc Section 7 DS-001).
SCENARIOS: list[dict] = [
    {
        "name": "clean",
        "expected_fault_class": "none",
        "expected_exit_code": 0,
        "expected_validator_codes": [],
    },
    {
        "name": "drift-trajectory-crc-mismatch",
        "expected_fault_class": "crc-corruption",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R69a", "LC-014"],
    },
    {
        "name": "drift-trajectory-truncated",
        "expected_fault_class": "truncation",
        "expected_exit_code": 5,
        "expected_validator_codes": ["EXIT_5_CORRUPTION"],
    },
    {
        "name": "drift-trajectory-pattern-hand-edit",
        "expected_fault_class": "hand-edit-drift",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R69b"],
    },
    {
        "name": "drift-replan-missing-on-gate",
        "expected_fault_class": "gate-trip-without-required-packet",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R70"],
    },
    {
        "name": "drift-replan-schema-invalid",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R70"],
    },
    {
        "name": "drift-impossibility-missing-on-trip",
        "expected_fault_class": "gate-trip-without-required-packet",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R71a"],
    },
    {
        "name": "drift-impossibility-ladder-step-missing",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R71a"],
    },
    {
        "name": "drift-impossibility-ladder-relabeled",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R71a"],
    },
    {
        "name": "drift-impossibility-wrong-close-reason",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R71b"],
    },
    {
        "name": "drift-charter-merge-crc-mismatch",
        "expected_fault_class": "crc-corruption",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R65b", "LC-013"],
    },
    {
        "name": "drift-charter-merge-chain-break",
        "expected_fault_class": "chain-integrity-break",
        "expected_exit_code": 3,
        "expected_validator_codes": ["LC-013"],
    },
    {
        "name": "drift-charter-merge-missing-on-touched",
        "expected_fault_class": "missing-required-artifact",
        "expected_exit_code": 4,
        "expected_validator_codes": ["R65a"],
    },
    {
        "name": "drift-lane-history-truncated",
        "expected_fault_class": "truncation",
        "expected_exit_code": 5,
        "expected_validator_codes": ["EXIT_5_CORRUPTION"],
    },
    {
        "name": "drift-lane-history-out-of-order",
        "expected_fault_class": "chain-integrity-break",
        "expected_exit_code": 3,
        "expected_validator_codes": ["LC-002"],
    },
    {
        "name": "drift-heartbeat-stale-running",
        "expected_fault_class": "cross-artifact-disagreement",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R60b"],
    },
    {
        "name": "drift-heartbeat-bad-state",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R60a"],
    },
    {
        "name": "drift-boot-packet-charter-sha-stale",
        "expected_fault_class": "cross-artifact-disagreement",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R63"],
    },
    {
        "name": "drift-boot-packet-egress-too-short",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R64"],
    },
    {
        "name": "drift-sidecar-parent-mission-mismatch",
        "expected_fault_class": "cross-artifact-disagreement",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R66b"],
    },
    {
        "name": "drift-sidecar-resumption-packet-missing",
        "expected_fault_class": "missing-required-artifact",
        "expected_exit_code": 4,
        "expected_validator_codes": ["R68"],
    },
    {
        "name": "drift-sidecar-classification-vs-fields",
        "expected_fault_class": "cross-artifact-disagreement",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R66a"],
    },
    {
        "name": "drift-bhs-ledger-score-out-of-range",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["LC-001"],
    },
    {
        "name": "drift-phase-punchlist-charter-sha-mismatch",
        "expected_fault_class": "cross-artifact-disagreement",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R62d"],
    },
    {
        "name": "drift-carry-forward-30d-no-impossibility",
        "expected_fault_class": "gate-trip-without-required-packet",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R71a"],
    },
    {
        "name": "drift-bhs-trajectory-window-size-mismatch",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R69a"],
    },
    {
        "name": "drift-replan-prior-plan-too-short",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R70"],
    },
    {
        "name": "drift-impossibility-evidence-summary-too-short",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R71a"],
    },
    {
        "name": "drift-charter-load-bearing-array-empty",
        "expected_fault_class": "schema-invalid",
        "expected_exit_code": 2,
        "expected_validator_codes": ["R62b"],
    },
    {
        "name": "drift-lane-charter-charter-sha-mismatch",
        "expected_fault_class": "hand-edit-drift",
        "expected_exit_code": 1,
        "expected_validator_codes": ["R62c"],
    },
]


def _serialize_scenarios() -> str:
    """Render the canonical scenario list as deterministic JSON."""
    return (
        json.dumps(
            {
                "schema_version": "1.0",
                "source": (
                    "tests/fixtures/endurance/_build_fixtures.py"
                ),
                "scenarios": SCENARIOS,
            },
            sort_keys=True,
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )


def _write_if_changed(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def build_all_fixtures() -> list[Path]:
    """Render the scenario expectation map. Idempotent.

    Returns the list of paths that were actually written (empty when
    the on-disk content already matches the canonical records).
    """
    written: list[Path] = []
    target = _GENERATED_DIR / "scenarios.json"
    if _write_if_changed(target, _serialize_scenarios()):
        written.append(target)
    return written


def scenario_names() -> list[str]:
    """Return the closed set of scenario names in canonical order.

    Used by the parity validators in validate_v33_schema_drift.py to
    cross-check against v3.5/enums/endurance-scenarios.txt.
    """
    return [s["name"] for s in SCENARIOS]


def fault_class_names() -> list[str]:
    """Return the set of fault classes referenced by the canonical
    scenario list. Used by the parity validators to cross-check
    against v3.5/enums/endurance-fault-classes.txt.
    """
    seen: list[str] = []
    for s in SCENARIOS:
        fc = s["expected_fault_class"]
        if fc not in seen:
            seen.append(fc)
    return seen


def expectation_for(scenario_name: str) -> dict | None:
    """Return the canonical record for `scenario_name`, or None when
    the name is not in the catalog."""
    for s in SCENARIOS:
        if s["name"] == scenario_name:
            return dict(s)
    return None


if __name__ == "__main__":
    written = build_all_fixtures()
    if written:
        for p in written:
            print(f"wrote {p}")
    else:
        print("all endurance fixtures already up to date")
