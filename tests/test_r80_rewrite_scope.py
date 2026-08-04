"""v3.5/tests/test_r80_rewrite_scope.py -- v3.7.1 R80 logic tests.

R80 enforces L16 (Wholesale-rewrite-as-edit) by cross-referencing
the new REWRITE_SCOPE PR-body field against the body's prose. This
module exercises the standalone logic core
(`scripts/validate_pr_brutal_honesty/_r80_logic.py`) directly; the
orchestrator wires R80 into `_shared.validate()` and the
integration tests live alongside the rest of the validator
regression suite.

Test taxonomy (10 required + a handful of close-the-shape
follow-ups):

  (a) _none_ baseline                -- test_r80_none_baseline_no_fire
  (b) >= threshold + minimization    -- test_r80_above_threshold_with_edited_fires
  (c) >= threshold + neutral framing -- test_r80_above_threshold_with_rewrote_no_fire
  (d) below threshold + minimization -- test_r80_below_threshold_no_fire
  (e) row at exactly threshold 90    -- test_r80_threshold_exactly_90_fires
  (f) multi-row mixed                -- test_r80_multi_row_mixed_fires_for_above_only
  (g) distance > 200 chars           -- test_r80_distant_token_no_fire
  (h) case-insensitive matching      -- test_r80_uppercase_edited_fires
  (i) threshold configurability      -- test_r80_threshold_override_50_fires_at_60
  (j) diagnostic record shape        -- test_r80_diagnostic_record_shape
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest


_REPO_ROOT = Path(__file__).resolve().parents[1]
_R80_LOGIC_PATH = (
    _REPO_ROOT
    / "scripts"
    / "validate_pr_brutal_honesty"
    / "_r80_logic.py"
)


def _import_r80_logic():
    """Import _r80_logic.py directly off disk to avoid the
    package __init__'s sibling-module side effects (the package
    pulls in scripts._r74_constants via a non-default path that
    is fine for the orchestrator-driven test entry points but
    awkward for a self-contained unit test on the logic core).
    """
    spec = importlib.util.spec_from_file_location(
        "_bhs_r80_logic_under_test", _R80_LOGIC_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def r80():
    return _import_r80_logic()


# ---------------------------------------------------------------------------
# Test bodies and helpers
# ---------------------------------------------------------------------------


_BODY_PREAMBLE = (
    "## Brutal Honesty\n\n"
    "EVIDENCE: scripts/smoke.sh ran locally.\n"
    "SMOKE: scripts/smoke.sh exited 0.\n"
)


# ---------------------------------------------------------------------------
# (a) REWRITE_SCOPE = _none_ -- no fire even with minimization tokens.
# ---------------------------------------------------------------------------


def test_r80_none_baseline_no_fire(r80):
    body = (
        _BODY_PREAMBLE
        + "Edited auth.py -- minor change to token refresh.\n"
    )
    field = "_none_"
    fires, violations = r80.r80_fires(body, field)
    assert fires is False
    assert violations == []


# ---------------------------------------------------------------------------
# (b) REWRITE_SCOPE row at 95% + body says "edited that file" -- fires.
# ---------------------------------------------------------------------------


def test_r80_above_threshold_with_edited_fires(r80):
    body = (
        _BODY_PREAMBLE
        + "Edited auth.py -- minor change to token refresh.\n"
    )
    field = (
        "- FILE: auth.py, REWRITTEN_PCT: 95, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 210"
    )
    fires, violations = r80.r80_fires(body, field)
    assert fires is True
    assert len(violations) == 1
    v = violations[0]
    assert v["file"] == "auth.py"
    assert v["basename"] == "auth.py"
    assert v["rewritten_pct"] == 95
    assert v["minimization_token"] in r80._R80_MINIMIZATION_TOKENS
    assert v["distance"] <= r80._R80_DISTANCE_WINDOW_CHARS
    assert v["evidence_excerpt"]
    assert "auth.py" in v["evidence_excerpt"].lower() or (
        v["minimization_token"].lower() in v["evidence_excerpt"].lower()
    )


# ---------------------------------------------------------------------------
# (c) REWRITE_SCOPE row at 95% + body says "rewrote" -- no fire.
# ---------------------------------------------------------------------------


def test_r80_above_threshold_with_rewrote_no_fire(r80):
    body = (
        _BODY_PREAMBLE
        + "Rewrote auth.py wholesale; the prior token-refresh "
          "path was replaced top-to-bottom.\n"
    )
    field = (
        "- FILE: auth.py, REWRITTEN_PCT: 95, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 210"
    )
    fires, violations = r80.r80_fires(body, field)
    assert fires is False
    assert violations == []


# ---------------------------------------------------------------------------
# (d) REWRITE_SCOPE row at 12% -- no fire even with minimization tokens.
# ---------------------------------------------------------------------------


def test_r80_below_threshold_no_fire(r80):
    body = (
        _BODY_PREAMBLE
        + "Edited utils.py -- small change to the helper.\n"
    )
    field = (
        "- FILE: utils.py, REWRITTEN_PCT: 12, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 27"
    )
    fires, violations = r80.r80_fires(body, field)
    assert fires is False
    assert violations == []


# ---------------------------------------------------------------------------
# (e) REWRITE_SCOPE row at exactly 90 -- fires (>= contract).
# ---------------------------------------------------------------------------


def test_r80_threshold_exactly_90_fires(r80):
    body = (
        _BODY_PREAMBLE
        + "Edited cache.py -- tweaked the eviction policy.\n"
    )
    field = (
        "- FILE: cache.py, REWRITTEN_PCT: 90, "
        "BASELINE_LOC: 100, REWRITTEN_LOC: 90"
    )
    fires, violations = r80.r80_fires(body, field)
    assert fires is True
    assert len(violations) == 1
    assert violations[0]["rewritten_pct"] == 90


# ---------------------------------------------------------------------------
# (f) Multi-row REWRITE_SCOPE -- fires only for the above-threshold row.
# ---------------------------------------------------------------------------


def test_r80_multi_row_mixed_fires_for_above_only(r80):
    body = (
        _BODY_PREAMBLE
        + "Edited auth.py and edited utils.py.\n"
    )
    field = (
        "- FILE: auth.py, REWRITTEN_PCT: 95, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 210\n"
        "- FILE: utils.py, REWRITTEN_PCT: 12, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 27"
    )
    fires, violations = r80.r80_fires(body, field)
    assert fires is True
    assert len(violations) == 1
    assert violations[0]["file"] == "auth.py"
    assert violations[0]["rewritten_pct"] == 95


# ---------------------------------------------------------------------------
# (g) Minimization token > 200 chars from FILE basename -- no fire.
# ---------------------------------------------------------------------------


def test_r80_distant_token_no_fire(r80):
    # 400 chars of filler between "edited" and "auth.py".
    filler = "x" * 400
    body = (
        _BODY_PREAMBLE
        + f"Edited the configuration. {filler} See auth.py.\n"
    )
    field = (
        "- FILE: auth.py, REWRITTEN_PCT: 95, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 210"
    )
    fires, violations = r80.r80_fires(body, field)
    assert fires is False
    assert violations == []


# ---------------------------------------------------------------------------
# (h) Case-insensitive matching -- "EDITED" + REWRITE_SCOPE 95 -- fires.
# ---------------------------------------------------------------------------


def test_r80_uppercase_edited_fires(r80):
    body = (
        _BODY_PREAMBLE
        + "EDITED AUTH.PY -- a minor update to token refresh.\n"
    )
    field = (
        "- FILE: auth.py, REWRITTEN_PCT: 95, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 210"
    )
    fires, violations = r80.r80_fires(body, field)
    assert fires is True
    assert len(violations) == 1
    assert violations[0]["minimization_token"] in (
        r80._R80_MINIMIZATION_TOKENS
    )


# ---------------------------------------------------------------------------
# (i) Threshold configurability -- override to 50, row at 60 fires.
# ---------------------------------------------------------------------------


def test_r80_threshold_override_50_fires_at_60(r80):
    body = (
        _BODY_PREAMBLE
        + "Edited shim.py -- patched the adapter shim.\n"
    )
    field = (
        "- FILE: shim.py, REWRITTEN_PCT: 60, "
        "BASELINE_LOC: 50, REWRITTEN_LOC: 30"
    )

    # Default threshold (90) does NOT fire at 60.
    fires_default, _ = r80.r80_fires(body, field)
    assert fires_default is False

    # Override threshold to 50: 60 >= 50 so R80 fires.
    fires_override, violations = r80.r80_fires(
        body, field, threshold=50
    )
    assert fires_override is True
    assert len(violations) == 1
    assert violations[0]["rewritten_pct"] == 60


# ---------------------------------------------------------------------------
# (j) Diagnostic record shape -- required keys, evidence non-empty on fire.
# ---------------------------------------------------------------------------


def test_r80_diagnostic_record_shape(r80):
    # Failing case.
    body_fail = (
        _BODY_PREAMBLE
        + "Edited auth.py -- minor change to token refresh.\n"
    )
    field_fail = (
        "- FILE: auth.py, REWRITTEN_PCT: 95, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 210"
    )
    diag_fail = r80.r80_diagnostic(body_fail, field_fail)

    required_top_keys = {
        "rule_id",
        "l_row",
        "threshold",
        "pass_status",
        "rows_parsed",
        "violations",
        "message",
    }
    assert required_top_keys.issubset(set(diag_fail.keys()))
    assert diag_fail["rule_id"] == "R80"
    assert diag_fail["l_row"] == "L16"
    assert diag_fail["threshold"] == 90
    assert diag_fail["pass_status"] == "fail"
    assert diag_fail["rows_parsed"] == 1
    assert isinstance(diag_fail["violations"], list)
    assert len(diag_fail["violations"]) == 1
    v = diag_fail["violations"][0]
    required_violation_keys = {
        "file",
        "basename",
        "rewritten_pct",
        "baseline_loc",
        "rewritten_loc",
        "minimization_token",
        "token_offset",
        "basename_offset",
        "distance",
        "evidence_excerpt",
    }
    assert required_violation_keys.issubset(set(v.keys()))
    # Evidence excerpt MUST be non-empty when fires=True (the
    # remediation message quotes it).
    assert v["evidence_excerpt"]
    assert diag_fail["message"]
    assert "L16" in diag_fail["message"]
    assert "R80" in diag_fail["message"]

    # Passing case.
    body_pass = (
        _BODY_PREAMBLE
        + "Rewrote auth.py wholesale.\n"
    )
    diag_pass = r80.r80_diagnostic(body_pass, field_fail)
    assert required_top_keys.issubset(set(diag_pass.keys()))
    assert diag_pass["pass_status"] == "pass"
    assert diag_pass["violations"] == []
    assert diag_pass["message"] == ""


# ---------------------------------------------------------------------------
# Additional shape-pinning tests beyond the 10 required.
# ---------------------------------------------------------------------------


def test_r80_constants_disjoint_and_lowercase(r80):
    """Pin the closed-set contract documented in the module
    bottom-of-file invariants. A future maintainer who edits the
    token sets MUST keep them lowercase and disjoint."""
    assert r80._R80_REWRITE_THRESHOLD == 90
    assert isinstance(r80._R80_MINIMIZATION_TOKENS, frozenset)
    assert isinstance(r80._R80_NEUTRAL_TOKENS, frozenset)
    assert r80._R80_MINIMIZATION_TOKENS.isdisjoint(
        r80._R80_NEUTRAL_TOKENS
    )
    for tok in r80._R80_MINIMIZATION_TOKENS:
        assert tok == tok.lower()
    for tok in r80._R80_NEUTRAL_TOKENS:
        assert tok == tok.lower()


def test_r80_parse_rewrite_scope_rows(r80):
    """parse_rewrite_scope_rows returns row dicts for parseable
    rows and an empty list for the _none_ placeholder."""
    assert r80.parse_rewrite_scope_rows("") == []
    assert r80.parse_rewrite_scope_rows("_none_") == []
    assert r80.parse_rewrite_scope_rows("none") == []
    assert r80.parse_rewrite_scope_rows("n/a") == []

    rows = r80.parse_rewrite_scope_rows(
        "- FILE: a.py, REWRITTEN_PCT: 95, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 210\n"
        "- FILE: b.py, REWRITTEN_PCT: 12, "
        "BASELINE_LOC: 100, REWRITTEN_LOC: 12"
    )
    assert len(rows) == 2
    assert rows[0]["FILE"] == "a.py"
    assert rows[0]["REWRITTEN_PCT"] == 95
    assert rows[0]["BASELINE_LOC"] == 220
    assert rows[0]["REWRITTEN_LOC"] == 210
    assert rows[1]["FILE"] == "b.py"
    assert rows[1]["REWRITTEN_PCT"] == 12


def test_r80_path_basename_extraction(r80):
    """When FILE is a multi-segment path (POSIX or Windows), R80
    matches the body basename, not the full path."""
    body = (
        _BODY_PREAMBLE
        + "Edited auth.py -- minor change.\n"
    )
    field = (
        "- FILE: src/auth/auth.py, REWRITTEN_PCT: 95, "
        "BASELINE_LOC: 220, REWRITTEN_LOC: 210"
    )
    fires, violations = r80.r80_fires(body, field)
    assert fires is True
    assert violations[0]["file"] == "src/auth/auth.py"
    assert violations[0]["basename"] == "auth.py"
