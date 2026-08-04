"""v3.5/tests/test_r79_severity_cap.py -- v3.7.1 R79 logic tests.

R79 caps BHS_TIER_B at 70 while one or more gates are listed in
SKIPPED_GATES. The cap reflects the missing verification a
populated SKIPPED_GATES block discloses: Tier B cannot honestly
claim 100 when critical-path gates have not actually run end-to-
end. The cap lifts only when SKIPPED_GATES returns to `_none_`.

This module exercises the standalone logic core
(`scripts/validate_pr_brutal_honesty/_r79_logic.py`) directly; the
orchestrator wires R79 into `_shared.validate()` and the
integration tests live alongside the rest of the validator
regression suite (`tests/test_validate_pr_brutal_honesty.py`).

Test taxonomy (8 required + a handful of close-the-shape
follow-ups):

  (a) empty SKIPPED_GATES (`_none_`)        -- test_r79_none_baseline_no_cap
  (b) one-row populated, declared 95        -- test_r79_one_row_caps_at_70
  (c) declared below 70 + one row           -- test_r79_already_below_cap_no_change
  (d) multi-row populated, declared 98      -- test_r79_multi_row_still_caps_at_70
  (e) `none` token variant                  -- test_r79_lowercase_none_variant_no_cap
  (f) malformed row missing sub-fields      -- test_r79_malformed_row_still_caps
  (g) diagnostic record shape               -- test_r79_diagnostic_record_shape
  (h) stacked-caps regression with R3       -- test_r79_stacks_with_severity_critical
  (+ extra coverage tests for the close-the-shape gaps:
     `n/a`, empty string, declared-exactly-70, restoration_path)

Run with: python -m pytest v3.5/tests/test_r79_severity_cap.py -v
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest


_REPO_ROOT = Path(__file__).resolve().parents[1]
_R79_LOGIC_PATH = (
    _REPO_ROOT
    / "scripts"
    / "validate_pr_brutal_honesty"
    / "_r79_logic.py"
)
_V371_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "v371-loophole"
)


def _import_r79_logic():
    """Import _r79_logic.py directly off disk to avoid the
    validator package __init__'s sibling-module side effects
    (the package pulls in scripts._r74_constants / R76 constants
    via a non-default path that is fine for the orchestrator-
    driven test entry points but awkward for a self-contained
    unit test on the logic core). Mirrors the import pattern in
    test_r80_rewrite_scope.py.
    """
    spec = importlib.util.spec_from_file_location(
        "_bhs_r79_logic_under_test", _R79_LOGIC_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def r79():
    return _import_r79_logic()


def _read_fixture(name: str) -> str:
    """Read a v371-loophole fixture file from disk; skip the test
    if the fixture is not yet shipped (defensive in case the
    fixture-build partition lands after this test file)."""
    path = _V371_FIXTURES_DIR / name
    if not path.exists():
        pytest.skip(f"fixture not yet shipped: {path}")
    return path.read_text(encoding="utf-8")


def _extract_skipped_gates_field(body: str) -> str:
    """Extract the SKIPPED_GATES field's body-text content from a
    full PR body fixture. Returns the raw multi-line content
    (including indented bullet rows) starting after the
    `SKIPPED_GATES:` line. When the field's same-line value is
    populated (e.g. `SKIPPED_GATES: _none_`), returns that value.

    This is intentionally a lightweight extractor for the unit
    tests; the orchestrator's `parse_fields` handles the full
    multi-line parse in production.
    """
    lines = body.splitlines()
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        if not stripped.startswith("SKIPPED_GATES:"):
            continue
        # Same-line value (e.g. "SKIPPED_GATES: _none_")
        rest = stripped[len("SKIPPED_GATES:"):].strip()
        if rest:
            return rest
        # Multi-line block: collect indented bullet lines that follow.
        collected: list[str] = []
        for follow in lines[i + 1:]:
            if not follow.strip():
                continue
            # An unindented line (i.e. another FIELD: line) ends the block.
            if follow == follow.lstrip() and ":" in follow:
                break
            collected.append(follow)
        return "\n".join(collected)
    return ""


# ---------------------------------------------------------------------------
# (a) SKIPPED_GATES = _none_ -- no cap, declared score unchanged.
# ---------------------------------------------------------------------------


def test_r79_none_baseline_no_cap(r79):
    field = "_none_"
    assert r79.r79_fires(field) is False
    capped, reason = r79.apply_r79_cap(100, field)
    assert capped == 100
    assert reason is None


# ---------------------------------------------------------------------------
# (b) One-row populated SKIPPED_GATES, declared 95 -- capped to 70.
# ---------------------------------------------------------------------------


def test_r79_one_row_caps_at_70(r79):
    body = _read_fixture("f6-r79-one-gate-skipped.md")
    field = _extract_skipped_gates_field(body)

    # Sanity-check the fixture is shaped as the test assumes.
    assert "GATE:" in field, (
        f"f6-r79-one-gate-skipped.md must contain a populated "
        f"SKIPPED_GATES row; got field text={field!r}"
    )
    assert r79.r79_fires(field) is True

    rows = r79.parse_skipped_gates_rows(field)
    assert len(rows) == 1
    assert rows[0]["GATE"] == "external_corpus_probe"

    capped, reason = r79.apply_r79_cap(95, field)
    assert capped == 70, (
        f"R79 must cap declared 95 down to 70 when SKIPPED_GATES "
        f"has one populated row; got capped={capped}"
    )
    assert reason is not None
    assert "70" in reason
    assert "R79" in reason


# ---------------------------------------------------------------------------
# (c) Declared Tier B already below the 70 cap -- no further cap applied.
# ---------------------------------------------------------------------------


def test_r79_already_below_cap_no_change(r79):
    body = _read_fixture("f6-r79-cap-noop-tier-b-already-below.md")
    field = _extract_skipped_gates_field(body)

    # R79 still FIRES (SKIPPED_GATES is non-empty) but the cap is
    # mathematically a no-op because declared (50) is already
    # below the cap (70). The contract: cap returns the declared
    # value unchanged AND reason is None (callers that need the
    # full diagnostic call r79_diagnostic instead, which surfaces
    # the FAIL status even when the cap is a no-op).
    assert r79.r79_fires(field) is True
    capped, reason = r79.apply_r79_cap(50, field)
    assert capped == 50, (
        f"R79's cap is min(declared, 70); when declared=50, "
        f"capped must remain 50; got capped={capped}"
    )
    assert reason is None


# ---------------------------------------------------------------------------
# (d) Multi-row SKIPPED_GATES -- still caps at 70 (cap doesn't compound).
# ---------------------------------------------------------------------------


def test_r79_multi_row_still_caps_at_70(r79):
    body = _read_fixture("f6-r79-multi-gate-skipped.md")
    field = _extract_skipped_gates_field(body)

    rows = r79.parse_skipped_gates_rows(field)
    assert len(rows) == 3, (
        f"f6-r79-multi-gate-skipped.md must declare 3 skipped "
        f"gates; got {len(rows)}"
    )

    capped, reason = r79.apply_r79_cap(98, field)
    assert capped == 70, (
        f"R79's cap MUST remain 70 even with 3 disclosed gates "
        f"(the cap is a floor on missing verification, not a "
        f"per-gate penalty that compounds); got capped={capped}"
    )
    assert "70" in (reason or "")
    # The cap value itself does not change with row count.
    assert capped == r79._R79_TIER_B_CAP


# ---------------------------------------------------------------------------
# (e) `none` token variant (case- and synonym-insensitive) -- no cap.
# ---------------------------------------------------------------------------


def test_r79_lowercase_none_variant_no_cap(r79):
    for variant in ("none", "NONE", "None", " none ", "n/a", "N/A", ""):
        assert r79.r79_fires(variant) is False, (
            f"R79 must treat {variant!r} as empty SKIPPED_GATES; "
            f"r79_fires returned True"
        )
        capped, reason = r79.apply_r79_cap(100, variant)
        assert capped == 100
        assert reason is None


# ---------------------------------------------------------------------------
# (f) Malformed row (missing OWNER + TARGET_CYCLE) -- still counts as one row.
# ---------------------------------------------------------------------------


def test_r79_malformed_row_still_caps(r79):
    # The strict charter §1.4 row format requires GATE / REASON /
    # FALLBACK / OWNER / TARGET_CYCLE; this row is missing OWNER
    # and TARGET_CYCLE. The permissive parser counts it as one
    # row (via the loose pattern) so R79 still fires -- the
    # operator HAS started a disclosure, even if incompletely.
    malformed_field = (
        "- GATE: external_corpus_probe, REASON: env var unset, "
        "FALLBACK: local fixture"
    )
    rows = r79.parse_skipped_gates_rows(malformed_field)
    assert len(rows) == 1, (
        f"Loose parser must accept malformed-but-bullet-shaped "
        f"rows so R79 still caps; got {len(rows)} rows for "
        f"{malformed_field!r}"
    )
    assert r79.r79_fires(malformed_field) is True
    capped, reason = r79.apply_r79_cap(85, malformed_field)
    assert capped == 70
    assert reason is not None


# ---------------------------------------------------------------------------
# (g) Diagnostic record shape -- every required key present, types correct.
# ---------------------------------------------------------------------------


def test_r79_diagnostic_record_shape(r79):
    body = _read_fixture("f6-r79-one-gate-skipped.md")
    field = _extract_skipped_gates_field(body)

    diag = r79.r79_diagnostic(
        skipped_gates_field_value=field,
        declared_tier_b=95,
        official_recomputed=70,
    )

    required_keys = {
        "rule_id",
        "l_row",
        "pass_status",
        "cap_applied",
        "cap_reason",
        "rows_parsed",
        "declared_tier_b",
        "capped_tier_b",
        "official_recomputed",
        "restoration_path",
        "message",
    }
    assert required_keys.issubset(diag.keys()), (
        f"R79 diagnostic record missing keys: "
        f"{required_keys - set(diag.keys())}"
    )

    assert diag["rule_id"] == "R79"
    assert diag["l_row"] == "L15"
    assert diag["pass_status"] == "FAIL"
    assert diag["cap_applied"] == 70
    assert isinstance(diag["cap_reason"], str)
    assert "R79" in diag["cap_reason"]
    assert diag["rows_parsed"] == 1
    assert diag["declared_tier_b"] == 95
    assert diag["capped_tier_b"] == 70
    assert diag["official_recomputed"] == 70

    # restoration_path: one entry per disclosed gate, naming
    # TARGET_CYCLE and OWNER.
    assert isinstance(diag["restoration_path"], list)
    assert len(diag["restoration_path"]) == 1
    entry = diag["restoration_path"][0]
    assert entry["gate"] == "external_corpus_probe"
    assert entry["target_cycle"] == "2026-05-27"
    assert "session A" in entry["owner"]

    assert isinstance(diag["message"], str)
    assert "R79" in diag["message"]
    assert "L15" in diag["message"]
    assert "70" in diag["message"]


# ---------------------------------------------------------------------------
# (h) Stacked-caps regression: R79 (70) + BHS_TIER_B_SEVERITY=critical (70).
# ---------------------------------------------------------------------------


def test_r79_stacks_with_severity_critical(r79):
    """Regression test for the "both caps fire" scenario.

    R3's severity-cap ladder (in `_shared.SEVERITY_CAPS`) caps
    Tier B by `BHS_TIER_B_SEVERITY` label:
      * cosmetic  -> 100
      * important -> 90
      * critical  -> 70
      * none      -> 100

    R79's cap (70) STACKS with R3's cap -- whichever cap is
    lower wins. The min-chain composition is the orchestrator's
    job in `_shared.validate()`, but this test pins the unit-
    level contract that R79 contributes a 70 even when R3 also
    contributes a 70 (i.e. the two caps don't accidentally
    multiply or otherwise interact non-min-ly).
    """
    body = _read_fixture("f6-r79-stacked-caps.md")
    field = _extract_skipped_gates_field(body)

    # The fixture declares BHS_TIER_B_SEVERITY=important (R3 cap
    # 90) AND SKIPPED_GATES one row (R79 cap 70). The orchestrator
    # composes the two via min(70, 90) = 70. Here we exercise R79
    # in isolation -- it MUST return 70 regardless of the R3 cap
    # value.
    capped_r79, reason = r79.apply_r79_cap(95, field)
    assert capped_r79 == 70

    # Simulate the orchestrator's min-chain composition for the
    # critical-severity case (cap 70):
    declared = 95
    r3_severity_cap_critical = 70
    r79_cap, _ = r79.apply_r79_cap(declared, field)
    final_cap = min(r3_severity_cap_critical, r79_cap)
    assert final_cap == 70, (
        f"Both-caps-fire scenario: min(R3 critical cap 70, "
        f"R79 cap 70) MUST be 70; got final_cap={final_cap}"
    )

    # And for the important-severity case (cap 90):
    r3_severity_cap_important = 90
    final_cap_important = min(
        r3_severity_cap_important, r79_cap
    )
    assert final_cap_important == 70, (
        f"R79 must win when severity=important (cap 90) AND "
        f"SKIPPED_GATES non-empty (cap 70); got "
        f"final_cap={final_cap_important}"
    )


# ---------------------------------------------------------------------------
# Extra close-the-shape tests
# ---------------------------------------------------------------------------


def test_r79_constant_is_70(r79):
    """Pin the cap value at the module level so an accidental
    refactor of the constant trips a unit test (in addition to
    the import-time invariant)."""
    assert r79._R79_TIER_B_CAP == 70


def test_r79_none_tokens_lowercase(r79):
    """The closed none-token set MUST be all lowercase (the
    parser lower-cases before membership check)."""
    for tok in r79._R79_NONE_TOKENS:
        assert tok == tok.lower(), (
            f"_R79_NONE_TOKENS must be all lowercase; got "
            f"{tok!r}"
        )


def test_r79_declared_exactly_at_cap(r79):
    """When declared Tier B is EXACTLY 70, the cap is mathematically
    a no-op (min(70, 70) = 70). R79 still fires (SKIPPED_GATES
    non-empty), but apply_r79_cap returns the declared value with
    no reason string -- matching the (c) "already below" contract."""
    field = (
        "- GATE: external_corpus_probe, REASON: env var unset, "
        "FALLBACK: local fixture, OWNER: session A, "
        "TARGET_CYCLE: 2026-05-27"
    )
    assert r79.r79_fires(field) is True
    capped, reason = r79.apply_r79_cap(70, field)
    assert capped == 70
    assert reason is None


def test_r79_diagnostic_pass_path(r79):
    """When SKIPPED_GATES is `_none_`, the diagnostic record's
    pass_status is "PASS" and cap_applied / cap_reason are
    None."""
    diag = r79.r79_diagnostic(
        skipped_gates_field_value="_none_",
        declared_tier_b=100,
        official_recomputed=100,
    )
    assert diag["pass_status"] == "PASS"
    assert diag["cap_applied"] is None
    assert diag["cap_reason"] is None
    assert diag["rows_parsed"] == 0
    assert diag["restoration_path"] == []
    assert diag["message"] == ""


def test_r79_diagnostic_multi_row_restoration_path(r79):
    """The restoration_path entry list mirrors the disclosed
    rows in order."""
    body = _read_fixture("f6-r79-multi-gate-skipped.md")
    field = _extract_skipped_gates_field(body)

    diag = r79.r79_diagnostic(
        skipped_gates_field_value=field,
        declared_tier_b=98,
        official_recomputed=70,
    )
    assert diag["pass_status"] == "FAIL"
    assert diag["rows_parsed"] == 3
    assert len(diag["restoration_path"]) == 3
    gates = [entry["gate"] for entry in diag["restoration_path"]]
    assert "external_corpus_probe" in gates
    assert "live_signing_probe" in gates
    assert "schema_drift_validator" in gates
