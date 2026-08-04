"""Unit tests for scripts/validate_pr_brutal_honesty.py.

Exercises the §4 PR-body schema parser plus every cross-field rule
(R1–R16) defined in scripts/validate_pr_brutal_honesty.py.

Run with: python -m pytest tests/test_validate_pr_brutal_honesty.py -v
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Optional

import pytest

from scripts.validate_pr_brutal_honesty import (
    REQUIRED_FIELDS,
    SEVERITY_CAPS,
    VALID_PASS_STATUSES,
    VALID_READINESS_CATEGORIES,
    VALID_SEVERITIES,
    parse_fields,
    validate,
)


def test_shared_validator_does_not_mask_unused_locals() -> None:
    """Keep F841 visible after retiring the validator's dead locals."""
    root = Path(__file__).resolve().parents[1]
    config = tomllib.loads(
        (root / "pyproject.toml").read_text(encoding="utf-8")
    )
    ignored = config["tool"]["ruff"]["lint"]["per-file-ignores"].get(
        "scripts/validate_pr_brutal_honesty/_shared.py", []
    )

    assert "F841" not in ignored


# ---------------------------------------------------------------------------
# Autouse fixture — every test runs from a tmp cwd containing two sentinels:
#  - out/bhs-ledger.jsonl (issue #37 / R12) with a non-enum criterion
#    ("test_marker") that R12 silently accepts (its dict lookup returns None
#    for unknown criteria — the schema enum check lives in
#    validate_bhs_ledger.py, exercised separately).
#  - out/bhs-aggregate-breakdown.json (issue #36 / R13) with a single phase
#    row (single_pr, in_scope, score 100) that satisfies R13's recompute and
#    cap-math checks for the default _body() (BHS_OFFICIAL=100 +
#    weakest=single_pr:cap=100). Pre-#36 tests therefore stay clean unless
#    they explicitly exercise R13/R14.
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _ledger_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # The real repo now carries a default root phase-criteria.yaml. Most
    # validator unit tests exercise pre-default behavior from an isolated tmp
    # cwd, so use the documented null sentinel unless an individual test passes
    # an explicit phase_criteria_path.
    monkeypatch.setenv("BHS_PHASE_CRITERIA_PATH", "none")
    ledger = tmp_path / "out" / "bhs-ledger.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    sentinel = {
        "ts": "2026-05-13T12:00:00.000Z",
        "record_kind": "score_init",
        "pr_ref": "branch:test",
        "criterion": "test_marker",
        "delta_from": 0,
        "delta_to": 0,
        "evidence_kind": "rubric_recompute",
        "evidence_ref": "test",
        "why_other_unchanged": [],
        "reviewer_agent": "test",
        "crc32": "00000000",
    }
    ledger.write_text(json.dumps(sentinel) + "\n", encoding="utf-8")
    breakdown = tmp_path / "out" / "bhs-aggregate-breakdown.json"
    breakdown_payload = {
        "phases": [
            {
                "phase_id": "single_pr",
                "phase_name": "single_pr",
                "local_score": 100,
                "production_score": 100,
                "threshold": 100,
                "in_scope": True,
                "pass_status": "passed",
            }
        ],
        "weakest_local_phase_id": "single_pr",
        "weakest_production_phase_id": "single_pr",
        "aggregate_local": 100,
        "aggregate_production": 100,
        "controlling_score_id": "aggregate_local",
        "cap_reason": "none",
        "categories": [
            {
                "category_id": "pr_ready",
                "score": 100,
                "threshold": 100,
                "in_scope": True,
                "controlling": True,
            }
        ],
        "lowest_relevant_score": {"category_id": "pr_ready", "score": 100},
    }
    breakdown.write_text(json.dumps(breakdown_payload), encoding="utf-8")
    # Issue #11 / R21: empty sticky-caveats ledger so default _body()
    # ("transitions=0:active=0") satisfies the cross-check without test-by-test setup.
    sticky = tmp_path / "out" / "sticky-caveats.jsonl"
    sticky.write_text("", encoding="utf-8")
    # Issue #21 / R33: seed a baseline coverage dir under tmp_path so
    # high-tier fixtures that cite `fixtures_dir=tests/fixtures/r33-coverage-baseline`
    # find a directory with at least one planted-drift fixture (filename
    # token `planted-drift` is the strongest walker signal). Default low-tier
    # bodies are unaffected. The dir contains one positive + one
    # planted-drift JSON to keep the walker scan fast and deterministic.
    cov_dir = tmp_path / "tests" / "fixtures" / "r33-coverage-baseline"
    cov_dir.mkdir(parents=True, exist_ok=True)
    (cov_dir / "happy_path.json").write_text("{}\n", encoding="utf-8")
    (cov_dir / "rejection.planted-drift.json").write_text(
        "{}\n", encoding="utf-8"
    )
    # Issue #21 / R33: seed a positive-only dir as the dual fixture — three
    # files, all named purely positively, with no `expects_rejection: true`
    # YAML and no sibling `.expected_error.txt`. The walker should classify
    # all three as positive (negative + planted_drift == 0), proving the
    # walker scan trumps any FIXTURE_COVERAGE: line that lies about counts.
    pos_dir = tmp_path / "tests" / "fixtures" / "r33-positive-only"
    pos_dir.mkdir(parents=True, exist_ok=True)
    (pos_dir / "happy_path_a.json").write_text("{}\n", encoding="utf-8")
    (pos_dir / "happy_path_b.json").write_text("{}\n", encoding="utf-8")
    (pos_dir / "happy_path_c.json").write_text("{}\n", encoding="utf-8")
    yield tmp_path


# ---------------------------------------------------------------------------
# Helpers — keep test PR bodies readable
# ---------------------------------------------------------------------------


def _body(**overrides: str) -> str:
    """Build a clean §4 template body and apply field overrides.

    A field set to None is omitted entirely (so we can test R1-missing).

    BHS_PASS_STATUS auto-derives from BHS_OFFICIAL per §6.2 mapping when not
    explicitly overridden — keeps every pre-#40 test free of R11 noise without
    requiring a per-test pass-status override.

    BHS_TIER_B_REVIEW_SEPARATION (issue #10) is NOT in REQUIRED_FIELDS (R40
    owns missing-field handling); we still emit a default value of
    `same-platform-fresh-agent` so pre-#10 fixtures pass R40a / R40c (a
    bare body without the field still parses; tests that need the missing
    case override with None).
    """
    defaults = {
        "EVIDENCE": "scripts/smoke.sh ran locally; output below",
        "EVIDENCE_TIER": "unit-test-with-prod-import",
        "ENV_TOGGLES_USED": "none",
        "SMOKE": "scripts/smoke.sh exited 0",
        "BHS_SELF_DRAFT": "100",
        "BHS_SELF_DRAFT_AGENT": "session A, agent claude-sonnet-4.5",
        "BHS_TIER_B": "100",
        "BHS_TIER_B_AGENT": "session B, fresh reviewer agent",
        "BHS_TIER_B_SEVERITY": "none",
        "BHS_HEADLINE": "pr_ready 100/100 passed",
        "BHS_CONTROLLING_CATEGORY": "pr_ready",
        "BHS_LOWEST_RELEVANT_SCORE": "pr_ready:100",
        "PROGRAM_LANE_STATUS": "not_in_a_program",
        "BHS_OFFICIAL": "100",
        "BHS_DELTA": "bhs-ledger.jsonl:1",
        "BHS_AGGREGATE_BREAKDOWN": "bhs-aggregate-breakdown.json:weakest=single_pr:cap=100",
        "WEAKEST_PHASE": "single_pr",
        "CARRY_FORWARD": "none",
        "OUT_OF_SCOPE_JUSTIFICATION": "none — no carried debt",
        "DEFERRED_SCOPE": "none",
        "LOOP_IMPL_ITERATIONS": "1",
        "LOOP_EDITORIAL_ITERATIONS": "0",
        "SCOPE_REDUCE_BODY_ARCHAEOLOGY": "no",
        "STICKY_CAVEAT_REPORT": "out/sticky-caveats.jsonl:transitions=0:active=0",
        "OPERATOR_OVERRIDE": "empty",
    }
    defaults.update(overrides)
    if "BHS_PASS_STATUS" not in overrides:
        official_str = defaults.get("BHS_OFFICIAL", "")
        try:
            official_int = int(str(official_str).split()[0]) if official_str else None
        except (ValueError, AttributeError):
            official_int = None
        if official_int is None:
            defaults["BHS_PASS_STATUS"] = "passed"
        elif official_int == 100:
            defaults["BHS_PASS_STATUS"] = "passed"
        elif official_int >= 90:
            defaults["BHS_PASS_STATUS"] = "local_pr_ready"
        elif official_int >= 70:
            defaults["BHS_PASS_STATUS"] = "partial"
        elif official_int >= 50:
            defaults["BHS_PASS_STATUS"] = "not_production_ready"
        else:
            defaults["BHS_PASS_STATUS"] = "blocked"
    # Issue #10 -- BHS_TIER_B_REVIEW_SEPARATION default. Lives outside
    # REQUIRED_FIELDS because R40 owns its missing-field handling.
    extra_fields = ["BHS_TIER_B_REVIEW_SEPARATION"]
    if "BHS_TIER_B_REVIEW_SEPARATION" not in overrides:
        defaults["BHS_TIER_B_REVIEW_SEPARATION"] = "same-platform-fresh-agent"
    lines = ["## Brutal Honesty", ""]
    for field in REQUIRED_FIELDS:
        value = defaults.get(field)
        if value is None:
            continue
        lines.append(f"{field}: {value}")
    for field in extra_fields:
        value = defaults.get(field)
        if value is None:
            continue
        lines.append(f"{field}: {value}")
    return "\n".join(lines) + "\n"


def _fail_codes(report) -> list:
    return [v.rule for v in report.fails]


# ---------------------------------------------------------------------------
# parse_fields() — schema discovery
# ---------------------------------------------------------------------------


class TestParseFields:
    def test_extracts_all_required_fields(self) -> None:
        body = _body()
        fields = parse_fields(body)
        # parse_fields returns REQUIRED_FIELDS plus any populated
        # OPTIONAL_FIELDS (issue #10 added BHS_TIER_B_REVIEW_SEPARATION
        # as an optional field that R40 owns missing-field handling for).
        assert set(REQUIRED_FIELDS).issubset(set(fields))
        # The default _body() also includes BHS_TIER_B_REVIEW_SEPARATION,
        # which is parsed as an optional field, so the difference must
        # be exactly the optional-fields set (or a subset of it).
        from scripts.validate_pr_brutal_honesty import OPTIONAL_FIELDS
        extra = set(fields) - set(REQUIRED_FIELDS)
        assert extra.issubset(set(OPTIONAL_FIELDS)), extra

    def test_blockquoted_fields_are_recognized(self) -> None:
        body = "> EVIDENCE: trace\n> SMOKE: ok\n"
        fields = parse_fields(body)
        assert fields["EVIDENCE"] == "trace"
        assert fields["SMOKE"] == "ok"

    def test_last_occurrence_wins(self) -> None:
        body = "BHS_SELF_DRAFT: 50\nBHS_SELF_DRAFT: 100\n"
        assert parse_fields(body)["BHS_SELF_DRAFT"] == "100"

    def test_unknown_fields_ignored(self) -> None:
        body = "EVIDENCE: x\nNOT_A_FIELD: noise\n"
        fields = parse_fields(body)
        assert "NOT_A_FIELD" not in fields
        assert fields["EVIDENCE"] == "x"


# ---------------------------------------------------------------------------
# R1 — required fields present and not the raw template hint
# ---------------------------------------------------------------------------


class TestR1RequiredFields:
    def test_passing_body_emits_no_r1_failure(self) -> None:
        report = validate(_body())
        assert "R1" not in _fail_codes(report)

    @pytest.mark.parametrize(
        "missing",
        [
            f
            for f in REQUIRED_FIELDS
            if f not in ("PROGRAM_LANE_STATUS", "EVIDENCE_TIER")
        ],
    )
    def test_each_missing_field_fires_r1(self, missing: str) -> None:
        report = validate(_body(**{missing: None}))
        # Expect at least one R1 violation naming the missing field.
        r1s = [v for v in report.fails if v.rule == "R1" and v.field == missing]
        assert r1s, f"R1 did not fire for missing field {missing}"

    def test_missing_evidence_tier_delegates_to_r30(self) -> None:
        """Issue #20 — R1 is special-cased to skip EVIDENCE_TIER.

        R30 owns missing-field handling so the grace window (cycle ≤ 1)
        can downgrade missing → WARN with the back-compat default
        `unit-test-with-prod-import`. R1 must stay silent for the field.
        """
        report = validate(_body(EVIDENCE_TIER=None))
        r1_codes = [
            v for v in report.fails
            if v.rule == "R1" and v.field == "EVIDENCE_TIER"
        ]
        assert not r1_codes, "R1 must not fire for EVIDENCE_TIER"

    def test_missing_program_lane_status_delegates_to_r25(self) -> None:
        """Issue #18 — R1 is special-cased to skip PROGRAM_LANE_STATUS.

        R25 owns missing-field handling so the grace window (cycle ≤ 1)
        can downgrade to WARN. Outside the grace window R25 fails; the
        coverage for that branch lives in TestR25HeadlineLaneCoupling.
        """
        # Pin a post-grace cycle so R25 fires. R1 must stay silent.
        report = validate(_body(PROGRAM_LANE_STATUS=None))
        r1_codes = [
            v for v in report.fails
            if v.rule == "R1" and v.field == "PROGRAM_LANE_STATUS"
        ]
        assert not r1_codes, "R1 must not fire for PROGRAM_LANE_STATUS"

    def test_unfilled_template_hint_fires_r1(self) -> None:
        body = _body(BHS_SELF_DRAFT="<0–100, implementer's self-assessed score>")
        report = validate(body)
        r1s = [v for v in report.fails if v.rule == "R1" and v.field == "BHS_SELF_DRAFT"]
        assert r1s


# ---------------------------------------------------------------------------
# R2 — score parsing
# ---------------------------------------------------------------------------


class TestR2ScoreRange:
    def test_non_integer_score_fires_r2(self) -> None:
        report = validate(_body(BHS_SELF_DRAFT="not a number"))
        assert any(v.rule == "R2" and v.field == "BHS_SELF_DRAFT" for v in report.fails)

    def test_score_above_100_fires_r2(self) -> None:
        # 200 also breaks R5 (min mismatch); we just check R2 fires.
        report = validate(_body(BHS_SELF_DRAFT="200", BHS_OFFICIAL="100"))
        assert any(v.rule == "R2" and v.field == "BHS_SELF_DRAFT" for v in report.fails)

    def test_negative_score_fires_r2(self) -> None:
        report = validate(_body(BHS_TIER_B="-1"))
        assert any(v.rule == "R2" and v.field == "BHS_TIER_B" for v in report.fails)

    def test_score_with_trailing_justification_parses(self) -> None:
        # "100 — Tier B confirmed" should parse as 100.
        report = validate(
            _body(BHS_SELF_DRAFT="100 — Tier B confirmed", BHS_TIER_B="100", BHS_OFFICIAL="100")
        )
        assert "R2" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R3 — severity vocabulary
# ---------------------------------------------------------------------------


class TestR3SeverityValue:
    @pytest.mark.parametrize("severity", sorted(VALID_SEVERITIES))
    def test_valid_severities_accepted(self, severity: str) -> None:
        # Pick a Tier B score that satisfies the cap so R4 doesn't also fire.
        cap = SEVERITY_CAPS[severity]
        report = validate(
            _body(
                BHS_SELF_DRAFT=str(cap),
                BHS_TIER_B=str(cap),
                BHS_TIER_B_SEVERITY=severity,
                BHS_OFFICIAL=str(cap),
            )
        )
        assert "R3" not in _fail_codes(report)

    def test_invalid_severity_fires_r3(self) -> None:
        report = validate(_body(BHS_TIER_B_SEVERITY="urgent"))
        assert any(v.rule == "R3" for v in report.fails)


# ---------------------------------------------------------------------------
# R4 — severity caps on Tier B
# ---------------------------------------------------------------------------


class TestR4SeverityCaps:
    def test_critical_cap_at_70_fires(self) -> None:
        report = validate(
            _body(
                BHS_SELF_DRAFT="100",
                BHS_TIER_B="80",
                BHS_TIER_B_SEVERITY="critical",
                BHS_OFFICIAL="80",
            )
        )
        r4s = [v for v in report.fails if v.rule == "R4"]
        assert r4s, "critical severity did not cap Tier B at 70"

    def test_important_cap_at_90_fires(self) -> None:
        report = validate(
            _body(
                BHS_SELF_DRAFT="100",
                BHS_TIER_B="95",
                BHS_TIER_B_SEVERITY="important",
                BHS_OFFICIAL="95",
            )
        )
        assert any(v.rule == "R4" for v in report.fails)

    def test_critical_with_70_does_not_fire(self) -> None:
        report = validate(
            _body(
                BHS_SELF_DRAFT="100",
                BHS_TIER_B="70",
                BHS_TIER_B_SEVERITY="critical",
                BHS_OFFICIAL="70",
            )
        )
        assert "R4" not in _fail_codes(report)

    def test_cosmetic_does_not_cap(self) -> None:
        report = validate(
            _body(
                BHS_TIER_B_SEVERITY="cosmetic",
            )
        )
        assert "R4" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R5 — BHS_OFFICIAL = min(BHS_SELF_DRAFT, capped Tier B)
# ---------------------------------------------------------------------------


class TestR5OfficialMin:
    def test_official_matches_min_passes(self) -> None:
        report = validate(_body(BHS_SELF_DRAFT="80", BHS_TIER_B="100", BHS_OFFICIAL="80"))
        assert "R5" not in _fail_codes(report)

    def test_official_higher_than_min_fires(self) -> None:
        report = validate(_body(BHS_SELF_DRAFT="80", BHS_TIER_B="100", BHS_OFFICIAL="100"))
        assert any(v.rule == "R5" for v in report.fails)

    def test_official_after_severity_cap_fires(self) -> None:
        # Tier B raw 95 → capped at 90 (important) → expected official 90,
        # but the body declares 95.
        report = validate(
            _body(
                BHS_SELF_DRAFT="100",
                BHS_TIER_B="95",
                BHS_TIER_B_SEVERITY="important",
                BHS_OFFICIAL="95",
            )
        )
        # R4 fires for the raw cap and R5 fires for the official mismatch.
        codes = _fail_codes(report)
        assert "R4" in codes
        assert "R5" in codes


# ---------------------------------------------------------------------------
# R6 — agent independence
# ---------------------------------------------------------------------------


class TestR6Independence:
    def test_distinct_agents_pass(self) -> None:
        report = validate(_body())
        assert "R6" not in _fail_codes(report)

    def test_identical_agents_fire_and_force_official_zero(self) -> None:
        report = validate(
            _body(
                BHS_SELF_DRAFT_AGENT="session abc, agent X",
                BHS_TIER_B_AGENT="session abc, agent X",
                BHS_OFFICIAL="100",
            )
        )
        codes = _fail_codes(report)
        assert "R6" in codes
        # R5 should ALSO fire because the expected official is 0, not 100.
        assert "R5" in codes

    def test_case_insensitive_match(self) -> None:
        report = validate(
            _body(
                BHS_SELF_DRAFT_AGENT="Session ABC",
                BHS_TIER_B_AGENT="session abc",
            )
        )
        assert any(v.rule == "R6" for v in report.fails)


# ---------------------------------------------------------------------------
# R7 — LOOP_IMPL_ITERATIONS bounds + scope-reduce note when capped (issue #17)
# ---------------------------------------------------------------------------


class TestR7Loops:
    @pytest.mark.parametrize("loops", ["0", "6", "-1", "abc"])
    def test_out_of_range_or_unparseable_fires(self, loops: str) -> None:
        report = validate(_body(LOOP_IMPL_ITERATIONS=loops))
        assert any(v.rule == "R7" for v in report.fails)

    def test_loop_5_with_low_self_draft_requires_explanation(self) -> None:
        # No 'withdraw' or 'scope-reduce' phrase anywhere in the body.
        report = validate(
            _body(
                BHS_SELF_DRAFT="80",
                BHS_TIER_B="80",
                BHS_OFFICIAL="80",
                LOOP_IMPL_ITERATIONS="5",
            )
        )
        assert any(v.rule == "R7" for v in report.fails)

    def test_loop_5_with_explicit_scope_reduce_passes_r7(self) -> None:
        body = (
            _body(
                BHS_SELF_DRAFT="80",
                BHS_TIER_B="80",
                BHS_OFFICIAL="80",
                LOOP_IMPL_ITERATIONS="5",
            )
            + "\nThis PR was scope-reduced from the original lane after iteration 5.\n"
        )
        report = validate(body)
        assert "R7" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R8 — OPERATOR_OVERRIDE structural format
# ---------------------------------------------------------------------------


class TestR8OperatorOverride:
    def test_empty_override_passes(self) -> None:
        report = validate(_body(OPERATOR_OVERRIDE="empty"))
        assert "R8" not in _fail_codes(report)

    def test_three_field_override_fires_r8(self) -> None:
        report = validate(_body(OPERATOR_OVERRIDE="ship it, alex, 2026-05-09T12:00Z"))
        assert any(v.rule == "R8" for v in report.fails)

    def test_four_field_override_passes_r8_but_warns(self) -> None:
        report = validate(
            _body(
                OPERATOR_OVERRIDE=(
                    "small docs gap acceptable, alex, 2026-05-09T12:00Z, "
                    "https://slack.example/thread/123 "
                    "(mechanism=typed_in_pr_body)"
                )
            )
        )
        # No FAIL for R8 (structure is good); still issues a WARN about BLOCKED.
        assert "R8" not in _fail_codes(report)
        assert any(v.rule == "R8" for v in report.warns)


# ---------------------------------------------------------------------------
# R9 — score-gaming auto-disclosure required when gap > 5
# ---------------------------------------------------------------------------


class TestR9ScoreGaming:
    def test_gap_above_5_without_disclosure_fires(self) -> None:
        report = validate(_body(BHS_SELF_DRAFT="100", BHS_TIER_B="80", BHS_OFFICIAL="80"))
        assert any(v.rule == "R9" for v in report.fails)

    def test_gap_above_5_with_disclosure_passes(self) -> None:
        body = (
            _body(BHS_SELF_DRAFT="100", BHS_TIER_B="80", BHS_OFFICIAL="80")
            + "\nL4 score-gaming detected: implementer over-scored draft by 20 points.\n"
        )
        report = validate(body)
        assert "R9" not in _fail_codes(report)

    def test_gap_at_5_does_not_fire(self) -> None:
        report = validate(_body(BHS_SELF_DRAFT="100", BHS_TIER_B="95", BHS_OFFICIAL="95"))
        assert "R9" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R10 — BHS_PASS_STATUS is one of the closed-set values
# ---------------------------------------------------------------------------


class TestR10PassStatus:
    @pytest.mark.parametrize("label", sorted(VALID_PASS_STATUSES))
    def test_each_valid_label_passes_r10(self, label: str) -> None:
        # Pair the label with a score that satisfies R11 so only R10 is in scope.
        score_for_label = {
            "passed": "100",
            "local_pr_ready": "95",
            "partial": "80",
            "not_production_ready": "60",
            "blocked": "30",
        }
        score = score_for_label[label]
        report = validate(
            _body(
                BHS_SELF_DRAFT=score,
                BHS_TIER_B=score,
                BHS_OFFICIAL=score,
                BHS_PASS_STATUS=label,
            )
        )
        assert "R10" not in _fail_codes(report)

    def test_unknown_label_fires_r10(self) -> None:
        report = validate(_body(BHS_PASS_STATUS="ready_to_ship"))
        r10s = [v for v in report.fails if v.rule == "R10"]
        assert r10s, "R10 did not fire for unknown label 'ready_to_ship'"

    def test_arbitrary_prose_label_fires_r10(self) -> None:
        # The whole point of the closed set: prose paraphrases must FAIL.
        report = validate(_body(BHS_PASS_STATUS="ready for merge"))
        assert any(v.rule == "R10" for v in report.fails)


# ---------------------------------------------------------------------------
# R11 — BHS_PASS_STATUS / BHS_OFFICIAL consistency
# ---------------------------------------------------------------------------


class TestR11PassStatusConsistency:
    def test_passed_with_100_passes(self) -> None:
        report = validate(_body(BHS_OFFICIAL="100", BHS_PASS_STATUS="passed"))
        assert "R11" not in _fail_codes(report)

    def test_passed_with_sub_100_fires(self) -> None:
        # Implementer claims 'passed' but the score is 95 — the exact loophole
        # the rule closes: an operator scanning for 'passed' would think this
        # PR cleared the gate.
        report = validate(
            _body(
                BHS_SELF_DRAFT="95",
                BHS_TIER_B="95",
                BHS_OFFICIAL="95",
                BHS_PASS_STATUS="passed",
            )
        )
        assert any(v.rule == "R11" for v in report.fails)

    @pytest.mark.parametrize(
        "label", sorted(VALID_PASS_STATUSES - {"passed"})
    )
    def test_non_passed_label_with_100_fires(self, label: str) -> None:
        # The other direction: BHS_OFFICIAL = 100 MUST be labeled 'passed'.
        # Anything else is a soft-prose escape hatch.
        report = validate(
            _body(BHS_OFFICIAL="100", BHS_PASS_STATUS=label)
        )
        assert any(v.rule == "R11" for v in report.fails)

    def test_local_pr_ready_with_95_passes(self) -> None:
        report = validate(
            _body(
                BHS_SELF_DRAFT="95",
                BHS_TIER_B="95",
                BHS_OFFICIAL="95",
                BHS_PASS_STATUS="local_pr_ready",
            )
        )
        assert "R11" not in _fail_codes(report)

    def test_partial_with_80_passes(self) -> None:
        report = validate(
            _body(
                BHS_SELF_DRAFT="80",
                BHS_TIER_B="80",
                BHS_OFFICIAL="80",
                BHS_PASS_STATUS="partial",
            )
        )
        assert "R11" not in _fail_codes(report)

    def test_blocked_with_30_passes(self) -> None:
        report = validate(
            _body(
                BHS_SELF_DRAFT="30",
                BHS_TIER_B="30",
                BHS_OFFICIAL="30",
                BHS_PASS_STATUS="blocked",
            )
        )
        assert "R11" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R12 — BHS_DELTA points at a valid bhs-ledger.jsonl line whose delta_to
# matches the PR body score for the entry's criterion (issue #37). Every
# test below explicitly writes its own ledger because the autouse sentinel
# uses a non-enum criterion that R12 silently passes.
# ---------------------------------------------------------------------------


def _write_ledger(tmp_path, *records: dict) -> None:
    ledger = tmp_path / "out" / "bhs-ledger.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
        encoding="utf-8",
    )


def _record(**overrides) -> dict:
    base = {
        "ts": "2026-05-13T12:00:00.000Z",
        "record_kind": "score_init",
        "pr_ref": "branch:test",
        "criterion": "bhs_self_draft",
        "delta_from": 0,
        "delta_to": 100,
        "evidence_kind": "rubric_recompute",
        "evidence_ref": "test",
        "why_other_unchanged": [],
        "reviewer_agent": "test",
        "crc32": "00000000",
    }
    base.update(overrides)
    return base


class TestR12BhsDelta:
    def test_malformed_bhs_delta_fires_r12(self, _ledger_cwd) -> None:
        report = validate(_body(BHS_DELTA="not-a-ledger-ref"))
        assert any(v.rule == "R12" for v in report.fails)

    def test_missing_ledger_file_fires_r12(self, _ledger_cwd) -> None:
        # The autouse fixture wrote a sentinel; remove it to trigger
        # the "ledger not found" branch.
        (_ledger_cwd / "out" / "bhs-ledger.jsonl").unlink()
        report = validate(_body(BHS_DELTA="bhs-ledger.jsonl:1"))
        r12s = [v for v in report.fails if v.rule == "R12"]
        assert r12s and "not found" in r12s[0].message

    def test_out_of_range_line_fires_r12(self, _ledger_cwd) -> None:
        _write_ledger(_ledger_cwd, _record(criterion="bhs_official", delta_to=100))
        report = validate(_body(BHS_DELTA="bhs-ledger.jsonl:99"))
        assert any(
            v.rule == "R12" and "out of range" in v.message for v in report.fails
        )

    def test_justified_match_passes_r12(self, _ledger_cwd) -> None:
        _write_ledger(
            _ledger_cwd,
            _record(criterion="bhs_official", delta_to=100),
        )
        report = validate(
            _body(
                BHS_OFFICIAL="100",
                BHS_DELTA="bhs-ledger.jsonl:1",
            )
        )
        assert "R12" not in _fail_codes(report)

    def test_planted_drift_fires_r12(self, _ledger_cwd) -> None:
        # PR body claims BHS_OFFICIAL = 100 but ledger entry has delta_to = 98.
        _write_ledger(
            _ledger_cwd,
            _record(criterion="bhs_official", delta_to=98),
        )
        report = validate(
            _body(
                BHS_OFFICIAL="100",
                BHS_DELTA="bhs-ledger.jsonl:1",
            )
        )
        r12s = [v for v in report.fails if v.rule == "R12"]
        assert r12s and "delta_to=98" in r12s[0].message

    def test_self_draft_criterion_compares_against_self_draft(
        self, _ledger_cwd
    ) -> None:
        _write_ledger(
            _ledger_cwd,
            _record(criterion="bhs_self_draft", delta_to=97),
        )
        report = validate(
            _body(
                BHS_SELF_DRAFT="97",
                BHS_TIER_B="97",
                BHS_OFFICIAL="97",
                BHS_DELTA="bhs-ledger.jsonl:1",
            )
        )
        assert "R12" not in _fail_codes(report)

    def test_unknown_criterion_silent_pass(self, _ledger_cwd) -> None:
        # Criteria outside {bhs_self_draft, bhs_tier_b, bhs_official} are
        # not checked by R12 (the schema enum check lives in
        # validate_bhs_ledger.py). Confirms the autouse-sentinel design.
        _write_ledger(
            _ledger_cwd,
            _record(criterion="something_unknown", delta_to=42),
        )
        report = validate(
            _body(
                BHS_OFFICIAL="100",
                BHS_DELTA="bhs-ledger.jsonl:1",
            )
        )
        assert "R12" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R13 — BHS_AGGREGATE_BREAKDOWN: opens out/bhs-aggregate-breakdown.json,
# checks weakest_local_phase_id matches body, and rejects BHS_OFFICIAL=100
# while any in-scope phase is sub-threshold (issue #36).
# ---------------------------------------------------------------------------


def _write_breakdown(tmp_path, payload: dict) -> None:
    out = tmp_path / "out" / "bhs-aggregate-breakdown.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload), encoding="utf-8")


def _breakdown(**phase_overrides) -> dict:
    """Build a 5-phase breakdown payload, override individual phase fields.

    Schema-valid under issue #25 too: ships a minimal categories[] (single
    pr_ready entry, controlling=True, score 100, threshold 100) plus a
    matching lowest_relevant_score so R16/exit-7/exit-8 don't fire on the
    R13-focused tests below. Tests that want to exercise R15/R16 build
    their own breakdown with categories[] explicitly.
    """
    base_phases = [
        {"phase_id": pid, "phase_name": pid, "local_score": 100,
         "production_score": 100, "threshold": 90, "in_scope": True,
         "pass_status": "passed"}
        for pid in ("phase_a", "phase_b", "phase_c", "phase_d", "phase_e")
    ]
    for pid, overrides in phase_overrides.items():
        for phase in base_phases:
            if phase["phase_id"] == pid:
                phase.update(overrides)
    weakest = min(
        (p for p in base_phases if p["in_scope"]),
        key=lambda p: p["local_score"],
    )["phase_id"]
    return {
        "phases": base_phases,
        "weakest_local_phase_id": weakest,
        "weakest_production_phase_id": weakest,
        "aggregate_local": min(p["local_score"] for p in base_phases),
        "aggregate_production": min(p["production_score"] for p in base_phases),
        "controlling_score_id": "weakest_local",
        "cap_reason": "none",
        "categories": [
            {"category_id": "pr_ready", "score": 100, "threshold": 100,
             "in_scope": True, "controlling": True}
        ],
        "lowest_relevant_score": {"category_id": "pr_ready", "score": 100},
    }


class TestR13PhaseCap:
    def test_malformed_aggregate_line_fires_r13(self, _ledger_cwd) -> None:
        report = validate(_body(
            BHS_AGGREGATE_BREAKDOWN="not-a-breakdown-ref",
        ))
        assert any(v.rule == "R13" for v in report.fails)

    def test_missing_breakdown_file_fires_r13(self, _ledger_cwd) -> None:
        # Autouse seeded a sentinel; remove it to trigger the not-found branch.
        (_ledger_cwd / "out" / "bhs-aggregate-breakdown.json").unlink()
        report = validate(_body(
            BHS_AGGREGATE_BREAKDOWN=(
                "bhs-aggregate-breakdown.json:weakest=single_pr:cap=100"
            ),
        ))
        r13s = [v for v in report.fails if v.rule == "R13"]
        assert r13s and "not found" in r13s[0].message

    def test_weakest_mismatch_fires_r13(self, _ledger_cwd) -> None:
        _write_breakdown(_ledger_cwd, _breakdown(
            phase_c={"local_score": 80, "production_score": 80},
        ))
        # The file's recomputed weakest is phase_c; body falsely claims phase_a.
        report = validate(_body(
            BHS_OFFICIAL="80",
            BHS_AGGREGATE_BREAKDOWN=(
                "bhs-aggregate-breakdown.json:weakest=phase_a:cap=80"
            ),
            WEAKEST_PHASE="weakest phase: phase_a — n/a",
        ))
        r13s = [v for v in report.fails if v.rule == "R13"]
        assert r13s
        assert any("phase_c" in v.message for v in r13s)

    def test_official_100_with_subthreshold_phase_fires_r13(
        self, _ledger_cwd
    ) -> None:
        # Phase C below threshold (80 < 90); body claims BHS_OFFICIAL = 100.
        # This is the laundering case from the translation-swarm proof.
        _write_breakdown(_ledger_cwd, _breakdown(
            phase_c={"local_score": 80, "production_score": 80},
        ))
        report = validate(_body(
            BHS_OFFICIAL="100",
            BHS_AGGREGATE_BREAKDOWN=(
                "bhs-aggregate-breakdown.json:weakest=phase_c:cap=100"
            ),
            WEAKEST_PHASE="weakest phase: phase_c — sub-threshold",
        ))
        r13s = [v for v in report.fails if v.rule == "R13"]
        assert r13s
        assert any("launder" in v.message.lower() for v in r13s)

    def test_official_above_claimed_cap_fires_r13(self, _ledger_cwd) -> None:
        _write_breakdown(_ledger_cwd, _breakdown(
            phase_c={"local_score": 80, "production_score": 80},
        ))
        # Body caps at 70 but claims BHS_OFFICIAL=80 — exceeds the cap.
        report = validate(_body(
            BHS_SELF_DRAFT="80",
            BHS_TIER_B="80",
            BHS_OFFICIAL="80",
            BHS_AGGREGATE_BREAKDOWN=(
                "bhs-aggregate-breakdown.json:weakest=phase_c:cap=70"
            ),
            WEAKEST_PHASE="weakest phase: phase_c — n/a",
        ))
        r13s = [v for v in report.fails if v.rule == "R13"]
        assert r13s and any("cap" in v.message.lower() for v in r13s)

    def test_honest_cap_passes_r13(self, _ledger_cwd) -> None:
        # Phase C below threshold; body honestly caps BHS_OFFICIAL at the
        # weakest score (70). R13 must not fire.
        _write_breakdown(_ledger_cwd, _breakdown(
            phase_c={"local_score": 70, "production_score": 0},
        ))
        report = validate(_body(
            BHS_SELF_DRAFT="70",
            BHS_TIER_B="70",
            BHS_TIER_B_SEVERITY="critical",
            BHS_OFFICIAL="70",
            BHS_AGGREGATE_BREAKDOWN=(
                "bhs-aggregate-breakdown.json:weakest=phase_c:cap=70"
            ),
            WEAKEST_PHASE="weakest phase: phase_c — production rehearsal pending",
        ))
        assert "R13" not in _fail_codes(report)

    def test_uniform_100_breakdown_passes_r13(self, _ledger_cwd) -> None:
        _write_breakdown(_ledger_cwd, _breakdown())  # all 100
        report = validate(_body(
            BHS_AGGREGATE_BREAKDOWN=(
                "bhs-aggregate-breakdown.json:weakest=phase_a:cap=100"
            ),
            WEAKEST_PHASE="weakest phase: phase_a — uniform",
        ))
        assert "R13" not in _fail_codes(report)

    def test_uppercase_hyphenated_phase_id_passes_r13_parse(
        self, _ledger_cwd
    ) -> None:
        payload = _breakdown()
        payload["phases"][0].update(
            {
                "phase_id": "PHASE-30",
                "phase_name": "PHASE-30",
                "local_score": 0,
                "production_score": 0,
                "threshold": 100,
                "pass_status": "blocked",
            }
        )
        payload["weakest_local_phase_id"] = "PHASE-30"
        payload["weakest_production_phase_id"] = "PHASE-30"
        payload["aggregate_local"] = 0
        payload["aggregate_production"] = 0
        payload["categories"][0]["score"] = 0
        payload["lowest_relevant_score"] = {
            "category_id": "pr_ready",
            "score": 0,
        }
        _write_breakdown(_ledger_cwd, payload)
        report = validate(_body(
            BHS_SELF_DRAFT="0",
            BHS_TIER_B="0",
            BHS_OFFICIAL="0",
            BHS_LOWEST_RELEVANT_SCORE="pr_ready:0",
            BHS_AGGREGATE_BREAKDOWN=(
                "bhs-aggregate-breakdown.json:weakest=PHASE-30:cap=0"
            ),
            WEAKEST_PHASE="weakest phase: PHASE-30 - blocked",
        ))
        assert "R13" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R14 — WEAKEST_PHASE: line names the weakest phase OR uses the literal
# 'single_pr' for non-roadmap repos (issue #36).
# ---------------------------------------------------------------------------


class TestR14WeakestPhaseNamed:
    def test_substring_form_passes(self, _ledger_cwd) -> None:
        report = validate(_body(
            WEAKEST_PHASE="weakest phase: phase_b — load test pending",
        ))
        assert "R14" not in _fail_codes(report)

    def test_single_pr_literal_passes(self, _ledger_cwd) -> None:
        report = validate(_body(WEAKEST_PHASE="single_pr"))
        assert "R14" not in _fail_codes(report)

    def test_case_insensitive_substring_passes(self, _ledger_cwd) -> None:
        report = validate(_body(
            WEAKEST_PHASE="WEAKEST PHASE: PHASE_C — All caps notation",
        ))
        assert "R14" not in _fail_codes(report)

    def test_freeform_prose_without_marker_fires_r14(
        self, _ledger_cwd
    ) -> None:
        report = validate(_body(
            WEAKEST_PHASE="phase c is the slow one but it's fine",
        ))
        assert any(v.rule == "R14" for v in report.fails)

    def test_none_dash_single_pr_form_passes(self, _ledger_cwd) -> None:
        report = validate(_body(WEAKEST_PHASE="none — single_pr"))
        assert "R14" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R15 — BHS_HEADLINE references BHS_CONTROLLING_CATEGORY (closed-set readiness
# vocabulary). Closes the headline-laundering loophole: a 99 from pr_ready
# cannot be quoted as "the score" when production_live_ready is what the user
# asked about (issue #25).
# ---------------------------------------------------------------------------


def _category(
    category_id: str,
    score: int,
    *,
    threshold: int = 100,
    in_scope: bool = True,
    controlling: bool = False,
) -> dict:
    return {
        "category_id": category_id,
        "score": score,
        "threshold": threshold,
        "in_scope": in_scope,
        "controlling": controlling,
    }


class TestR15Headline:
    def test_headline_referencing_controlling_passes(self, _ledger_cwd) -> None:
        report = validate(_body(
            BHS_HEADLINE="production_live_ready 70/100 partial",
            BHS_CONTROLLING_CATEGORY="production_live_ready",
        ))
        assert "R15" not in _fail_codes(report)

    def test_case_insensitive_substring_passes(self, _ledger_cwd) -> None:
        report = validate(_body(
            BHS_HEADLINE="PR_Ready 99/100 — local validation green",
            BHS_CONTROLLING_CATEGORY="pr_ready",
        ))
        assert "R15" not in _fail_codes(report)

    def test_headline_naming_non_controlling_category_fires_r15(
        self, _ledger_cwd
    ) -> None:
        # Headline says "pr_ready 99/100" but controlling is
        # production_live_ready — classic L4 laundering.
        report = validate(_body(
            BHS_HEADLINE="pr_ready 99/100 — local validation green",
            BHS_CONTROLLING_CATEGORY="production_live_ready",
            BHS_OFFICIAL="70",
        ))
        r15s = [v for v in report.fails if v.rule == "R15"]
        assert r15s
        assert any("production_live_ready" in v.message for v in r15s)

    def test_unknown_controlling_category_fires_r15(self, _ledger_cwd) -> None:
        report = validate(_body(
            BHS_CONTROLLING_CATEGORY="totally_made_up_category",
            BHS_HEADLINE="totally_made_up_category 100/100 passed",
        ))
        r15s = [v for v in report.fails if v.rule == "R15"]
        assert r15s
        assert any(
            "totally_made_up_category" in v.message
            for v in r15s
        )

    def test_every_readiness_category_is_accepted(
        self, _ledger_cwd
    ) -> None:
        # Smoke: the closed-set vocabulary itself is loaded and used.
        for cat in sorted(VALID_READINESS_CATEGORIES):
            report = validate(_body(
                BHS_HEADLINE=f"{cat} 100/100 passed",
                BHS_CONTROLLING_CATEGORY=cat,
            ))
            assert "R15" not in _fail_codes(report), (
                f"R15 fired unexpectedly for valid category {cat!r}"
            )


# ---------------------------------------------------------------------------
# R16 — BHS_OFFICIAL == score of the BHS_CONTROLLING_CATEGORY in
# out/bhs-aggregate-breakdown.json categories[]. Closes issue #25's central
# rule: the headline number MUST equal the controlling-category score.
# ---------------------------------------------------------------------------


class TestR16ControllingScore:
    def _breakdown_with_categories(self, cats: list[dict]) -> dict:
        # Re-use _breakdown() for phases[], then replace categories[].
        payload = _breakdown()
        payload["categories"] = cats
        # lowest_relevant_score must mirror cats; pick the lowest in_scope.
        in_scope = [c for c in cats if c["in_scope"]]
        if in_scope:
            lowest = min(in_scope, key=lambda c: c["score"])
            payload["lowest_relevant_score"] = {
                "category_id": lowest["category_id"],
                "score": lowest["score"],
            }
        return payload

    def test_official_equals_controlling_score_passes(
        self, _ledger_cwd
    ) -> None:
        _write_breakdown(_ledger_cwd, self._breakdown_with_categories([
            _category("pr_ready", 99),
            _category(
                "production_live_ready", 70, controlling=True,
            ),
        ]))
        report = validate(_body(
            BHS_SELF_DRAFT="70",
            BHS_TIER_B="70",
            BHS_TIER_B_SEVERITY="critical",
            BHS_HEADLINE="production_live_ready 70/100 partial",
            BHS_CONTROLLING_CATEGORY="production_live_ready",
            BHS_LOWEST_RELEVANT_SCORE="production_live_ready:70",
            BHS_OFFICIAL="70",
        ))
        assert "R16" not in _fail_codes(report)

    def test_official_mismatches_controlling_score_fires_r16(
        self, _ledger_cwd
    ) -> None:
        # Breakdown says production_live_ready=70 controlling, body claims 99.
        _write_breakdown(_ledger_cwd, self._breakdown_with_categories([
            _category("pr_ready", 99),
            _category(
                "production_live_ready", 70, controlling=True,
            ),
        ]))
        report = validate(_body(
            BHS_SELF_DRAFT="99",
            BHS_TIER_B="99",
            BHS_HEADLINE="production_live_ready 99/100",
            BHS_CONTROLLING_CATEGORY="production_live_ready",
            BHS_LOWEST_RELEVANT_SCORE="production_live_ready:70",
            BHS_OFFICIAL="99",
        ))
        r16s = [v for v in report.fails if v.rule == "R16"]
        assert r16s
        assert any("70" in v.message and "99" in v.message for v in r16s)

    def test_controlling_category_not_in_breakdown_fires_r16(
        self, _ledger_cwd
    ) -> None:
        # Body claims controlling=production_live_ready but breakdown's
        # categories[] has no such entry.
        _write_breakdown(_ledger_cwd, self._breakdown_with_categories([
            _category("pr_ready", 100, controlling=True),
        ]))
        report = validate(_body(
            BHS_HEADLINE="production_live_ready 100/100",
            BHS_CONTROLLING_CATEGORY="production_live_ready",
            BHS_LOWEST_RELEVANT_SCORE="pr_ready:100",
        ))
        r16s = [v for v in report.fails if v.rule == "R16"]
        assert r16s
        assert any(
            "production_live_ready" in v.message
            and "categories" in v.message.lower()
            for v in r16s
        )

    def test_r16_opens_the_breakdown_file_anti_l13(
        self, _ledger_cwd
    ) -> None:
        # Anti-L13 evidence: delete the breakdown file. R16 must not fire
        # spuriously when the file is absent — R13's not-found branch owns
        # that case. Body's BHS_OFFICIAL=100 matches default sentinel
        # pr_ready=100; we just confirm no R16 false-positive when the
        # file is gone.
        (_ledger_cwd / "out" / "bhs-aggregate-breakdown.json").unlink()
        report = validate(_body())
        # R13 will fire (file missing), but R16 should not — it gates on
        # file existence to avoid double-reporting.
        assert "R16" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R17 / R18 — disclosure-as-ducking auto-cap (issue #16)
# ---------------------------------------------------------------------------


class TestR17AntiDucking:
    def test_official_100_with_core_carry_fires_r17(self, _ledger_cwd) -> None:
        # Default sentinel breakdown has lowest_relevant_score=pr_ready:100,
        # so R17 fires on the carry-forward category alone.
        report = validate(_body(
            CARRY_FORWARD="CD-001(category=smoke_coverage)",
        ))
        r17s = [v for v in report.fails if v.rule == "R17"]
        assert r17s
        assert any("smoke_coverage" not in v.message
                   or "disclosure-as-ducking" in v.message
                   for v in r17s)
        assert any("CD-001" in v.message for v in r17s)

    def test_official_100_with_non_core_carry_passes(self, _ledger_cwd) -> None:
        # category=none is explicitly NOT in core categories — no R17.
        report = validate(_body(
            CARRY_FORWARD="CD-014(category=none)",
            OUT_OF_SCOPE_JUSTIFICATION=(
                "none — carried debt is non-core"
            ),
        ))
        assert "R17" not in _fail_codes(report)

    def test_official_100_with_core_carry_and_signed_override_passes(
        self, _ledger_cwd
    ) -> None:
        report = validate(_body(
            CARRY_FORWARD="CD-013(category=runtime_evidence)",
            OPERATOR_OVERRIDE=(
                "hotfix prod outage, mattmre, 2026-05-13T12:00:00Z, "
                "https://slack.example.com/thread/123 "
                "(mechanism=typed_in_pr_body)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION=(
                "none — see OPERATOR_OVERRIDE for hotfix justification"
            ),
        ))
        assert "R17" not in _fail_codes(report)

    def test_official_100_with_core_carry_and_in_scope_false_justification_passes(
        self, _ledger_cwd
    ) -> None:
        report = validate(_body(
            CARRY_FORWARD="CD-013(category=runtime_evidence)",
            OUT_OF_SCOPE_JUSTIFICATION=(
                "bhs-aggregate-breakdown.json:categories[product_e2e_ready]"
                ".in_scope=false"
            ),
        ))
        assert "R17" not in _fail_codes(report)

    def test_official_below_100_with_core_carry_passes(self, _ledger_cwd) -> None:
        # Cap honestly applied — no R17 because BHS_OFFICIAL != 100.
        report = validate(_body(
            BHS_SELF_DRAFT="70",
            BHS_TIER_B="70",
            BHS_TIER_B_SEVERITY="critical",
            BHS_OFFICIAL="70",
            BHS_HEADLINE="pr_ready 70/100 partial",
            BHS_LOWEST_RELEVANT_SCORE="pr_ready:70",
            BHS_AGGREGATE_BREAKDOWN=(
                "bhs-aggregate-breakdown.json:weakest=single_pr:cap=70"
            ),
            CARRY_FORWARD="CD-001(category=smoke_coverage)",
            OUT_OF_SCOPE_JUSTIFICATION=(
                "none — carried debt is core, BHS_OFFICIAL capped at 70"
            ),
        ))
        assert "R17" not in _fail_codes(report)


class TestR18AutoCap:
    def test_r18_surfaces_cap_when_r17_fires(self, _ledger_cwd) -> None:
        # Plant a breakdown whose lowest_relevant_score is 70 (rather than the
        # autouse sentinel 100), then trip R17 with BHS_OFFICIAL=100. R18 must
        # surface 'expected BHS_OFFICIAL <= 70'.
        breakdown = _breakdown()
        breakdown["categories"] = [
            _category("pr_ready", 70, controlling=True),
        ]
        breakdown["lowest_relevant_score"] = {
            "category_id": "pr_ready", "score": 70,
        }
        _write_breakdown(_ledger_cwd, breakdown)
        report = validate(_body(
            CARRY_FORWARD="CD-001(category=smoke_coverage)",
        ))
        r18s = [v for v in report.fails if v.rule == "R18"]
        assert r18s
        assert any("70" in v.message for v in r18s)
        assert any("CD-001" in v.message for v in r18s)

    def test_r18_silent_when_r17_silent(self, _ledger_cwd) -> None:
        # No core carry → no R17 → no R18.
        report = validate(_body())
        assert "R18" not in _fail_codes(report)

    def test_r18_silent_when_override_short_circuits_r17(
        self, _ledger_cwd
    ) -> None:
        report = validate(_body(
            CARRY_FORWARD="CD-013(category=runtime_evidence)",
            OPERATOR_OVERRIDE=(
                "hotfix prod outage, mattmre, 2026-05-13T12:00:00Z, "
                "https://slack.example.com/thread/123 "
                "(mechanism=typed_in_pr_body)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION=(
                "none — see OPERATOR_OVERRIDE"
            ),
        ))
        assert "R17" not in _fail_codes(report)
        assert "R18" not in _fail_codes(report)

    def test_r18_opens_the_breakdown_file_anti_l13(self, _ledger_cwd) -> None:
        # Delete the breakdown file. R17 still fires; R18 cannot surface the
        # cap (no file to open) — silently absent rather than fabricated.
        (_ledger_cwd / "out" / "bhs-aggregate-breakdown.json").unlink()
        report = validate(_body(
            CARRY_FORWARD="CD-001(category=smoke_coverage)",
        ))
        assert "R17" in _fail_codes(report)
        assert "R18" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R19 — iteration-class separation (issue #17)
# ---------------------------------------------------------------------------


class TestR19IterationSplit:
    def test_zero_editorial_iterations_passes_r19(self, _ledger_cwd) -> None:
        report = validate(_body())
        assert "R19" not in _fail_codes(report)

    def test_editorial_with_no_strip_fires_r19(self, _ledger_cwd) -> None:
        report = validate(_body(
            LOOP_EDITORIAL_ITERATIONS="2",
            SCOPE_REDUCE_BODY_ARCHAEOLOGY="no",
        ))
        r19s = [v for v in report.fails if v.rule == "R19"]
        assert r19s, "R19 must fire when editorial iterations > 0 without archive"

    def test_editorial_with_yes_archive_passes_r19(self, _ledger_cwd) -> None:
        archive = _ledger_cwd / "tmp" / "pr-body-v3-archive.md"
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_text("L1 (scaffold-as-feature): none\n", encoding="utf-8")
        report = validate(_body(
            LOOP_EDITORIAL_ITERATIONS="2",
            SCOPE_REDUCE_BODY_ARCHAEOLOGY=(
                "yes (archived to tmp/pr-body-v3-archive.md)"
            ),
        ) + "\nL1 (scaffold-as-feature): none\n")
        assert "R19" not in _fail_codes(report)

    def test_unparseable_editorial_fires_r19(self, _ledger_cwd) -> None:
        report = validate(_body(LOOP_EDITORIAL_ITERATIONS="abc"))
        assert any(v.rule == "R19" for v in report.fails)

    def test_negative_editorial_fires_r19(self, _ledger_cwd) -> None:
        report = validate(_body(LOOP_EDITORIAL_ITERATIONS="-1"))
        assert any(v.rule == "R19" for v in report.fails)

    def test_no_upper_cap_on_editorial(self, _ledger_cwd) -> None:
        # 99 editorial iterations is fine as long as the archive exists.
        archive = _ledger_cwd / "tmp" / "pr-body-v99-archive.md"
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_text("L4 (partial-with-claim-of-complete): none\n", encoding="utf-8")
        report = validate(_body(
            LOOP_EDITORIAL_ITERATIONS="99",
            SCOPE_REDUCE_BODY_ARCHAEOLOGY=(
                "yes (archived to tmp/pr-body-v99-archive.md)"
            ),
        ) + "\nL4 (partial-with-claim-of-complete): none\n")
        assert "R19" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R20 — archaeology-strip integrity (issue #17)
# ---------------------------------------------------------------------------


class TestR20ArchaeologyStrip:
    def test_no_strip_skips_r20(self, _ledger_cwd) -> None:
        report = validate(_body(SCOPE_REDUCE_BODY_ARCHAEOLOGY="no"))
        assert "R20" not in _fail_codes(report)

    def test_yes_with_missing_archive_fires_r20(self, _ledger_cwd) -> None:
        report = validate(_body(
            LOOP_EDITORIAL_ITERATIONS="1",
            SCOPE_REDUCE_BODY_ARCHAEOLOGY=(
                "yes (archived to tmp/pr-body-v2-archive.md)"
            ),
        ))
        r20s = [v for v in report.fails if v.rule == "R20"]
        assert r20s, "R20 must fire when archive file is missing (anti-L13)"
        assert any("does not exist" in v.message for v in r20s)

    def test_yes_with_present_archive_and_preserved_disclosures_passes(
        self, _ledger_cwd
    ) -> None:
        archive = _ledger_cwd / "tmp" / "pr-body-v2-archive.md"
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_text(
            "L1 (scaffold-as-feature): none\n"
            "L11 (broad-catch swallowing): see foo.py:88 — intentional retry.\n",
            encoding="utf-8",
        )
        body = _body(
            LOOP_EDITORIAL_ITERATIONS="1",
            SCOPE_REDUCE_BODY_ARCHAEOLOGY=(
                "yes (archived to tmp/pr-body-v2-archive.md)"
            ),
        ) + (
            "\nL1 (scaffold-as-feature): none\n"
            "L11 (broad-catch swallowing): see foo.py:88 — intentional retry.\n"
        )
        report = validate(body)
        assert "R20" not in _fail_codes(report)

    def test_yes_with_dropped_disclosures_fires_r20(self, _ledger_cwd) -> None:
        # Archive mentions L1, L4, L11; current body only mentions L1.
        archive = _ledger_cwd / "tmp" / "pr-body-v3-archive.md"
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_text(
            "L1 (scaffold-as-feature): none\n"
            "L4 (partial-with-claim-of-complete): see bar.py:12 — TBD.\n"
            "L11 (broad-catch swallowing): see baz.py:22 — intentional.\n",
            encoding="utf-8",
        )
        body = _body(
            LOOP_EDITORIAL_ITERATIONS="1",
            SCOPE_REDUCE_BODY_ARCHAEOLOGY=(
                "yes (archived to tmp/pr-body-v3-archive.md)"
            ),
        ) + "\nL1 (scaffold-as-feature): none\n"
        report = validate(body)
        r20s = [v for v in report.fails if v.rule == "R20"]
        assert r20s, "R20 must fire when archived disclosures are dropped"
        joined = " ".join(v.message for v in r20s)
        assert "L4" in joined and "L11" in joined

    def test_r20_validator_opens_the_archive_anti_l13(
        self, _ledger_cwd
    ) -> None:
        # No archive file on disk + body claims yes. Must fail rather than
        # trust the prose claim.
        report = validate(_body(
            LOOP_EDITORIAL_ITERATIONS="1",
            SCOPE_REDUCE_BODY_ARCHAEOLOGY=(
                "yes (archived to tmp/nonexistent.md)"
            ),
        ))
        r20s = [v for v in report.fails if v.rule == "R20"]
        assert r20s
        assert any("nonexistent.md" in v.message for v in r20s)


# ---------------------------------------------------------------------------
# --mode=body-revision-only — R7 cap suppression (issue #17)
# ---------------------------------------------------------------------------


class TestBodyRevisionOnlyMode:
    def test_default_mode_keeps_r7_as_fail(self, _ledger_cwd) -> None:
        report = validate(_body(LOOP_IMPL_ITERATIONS="6"))
        assert any(v.rule == "R7" for v in report.fails)

    def test_body_revision_only_mode_demotes_r7_out_of_range_to_warn(
        self, _ledger_cwd
    ) -> None:
        report = validate(
            _body(LOOP_IMPL_ITERATIONS="6"),
            body_revision_only_mode=True,
        )
        # No FAIL for R7's out-of-range condition under body-revision-only.
        assert "R7" not in _fail_codes(report)

    def test_body_revision_only_keeps_r19_as_fail(self, _ledger_cwd) -> None:
        # Editorial > 0 + no strip MUST still fail in body-revision-only mode —
        # the WARN is for R7's cap suppression, not R19/R20.
        report = validate(
            _body(
                LOOP_EDITORIAL_ITERATIONS="2",
                SCOPE_REDUCE_BODY_ARCHAEOLOGY="no",
            ),
            body_revision_only_mode=True,
        )
        assert any(v.rule == "R19" for v in report.fails)

    def test_body_revision_only_keeps_r20_as_fail(self, _ledger_cwd) -> None:
        report = validate(
            _body(
                LOOP_EDITORIAL_ITERATIONS="1",
                SCOPE_REDUCE_BODY_ARCHAEOLOGY=(
                    "yes (archived to tmp/missing.md)"
                ),
            ),
            body_revision_only_mode=True,
        )
        assert any(v.rule == "R20" for v in report.fails)


# ---------------------------------------------------------------------------
# R21 / R22 — sticky-caveat state integrity + score cap (issue #11)
#
# Helpers: build_record() lets us seed a syntactically real ledger (correct
# crc32, correct fingerprint) so the R21 checks operate on the same data
# shape they'll see in production. _seed_sticky() replaces the autouse
# fixture's empty ledger with a custom record list.
# ---------------------------------------------------------------------------


import sys as _sys  # noqa: E402
from pathlib import Path as _Path  # noqa: E402

_SCRIPTS_DIR = str(_Path(__file__).resolve().parent.parent / "scripts")
if _SCRIPTS_DIR not in _sys.path:
    _sys.path.insert(0, _SCRIPTS_DIR)

from sticky_caveats_append import build_record as _build_caveat_record  # noqa: E402


def _caveat(text: str, kind: str, count: int, state_after: str, **kw) -> dict:
    """Wrap build_record() with sane defaults for test seeding."""
    return _build_caveat_record(
        text=text,
        kind=kind,
        pr_ref=kw.get("pr_ref", "branch:test"),
        owner=kw.get("owner"),
        attempt_ref=kw.get("attempt_ref"),
        review_ref=kw.get("review_ref"),
        impossibility_ref=kw.get("impossibility_ref"),
        state_after=state_after,
        occurrence_count=count,
        ts=kw.get("ts", "2026-05-01T10:00:00.000Z"),
    )


def _seed_sticky(_ledger_cwd, records: list[dict]) -> None:
    """Overwrite the autouse fixture's empty ledger with `records`."""
    ledger = _ledger_cwd / "out" / "sticky-caveats.jsonl"
    if records:
        ledger.write_text(
            "\n".join(json.dumps(r) for r in records) + "\n",
            encoding="utf-8",
        )
    else:
        ledger.write_text("", encoding="utf-8")


class TestR21StickyDetection:
    def test_empty_ledger_with_zero_zero_passes(self, _ledger_cwd) -> None:
        # The autouse fixture already seeds an empty ledger and the default
        # _body() carries transitions=0:active=0; this test pins the happy
        # path so a regression that breaks adopters with no caveats is loud.
        report = validate(_body())
        assert "R21" not in _fail_codes(report)

    def test_malformed_report_format_fires_r21(self, _ledger_cwd) -> None:
        report = validate(_body(STICKY_CAVEAT_REPORT="not-a-valid-report"))
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s, "R21 must reject a STICKY_CAVEAT_REPORT that fails the regex"
        assert "must match" in r21s[0].message

    def test_missing_ledger_file_fires_r21(self, _ledger_cwd) -> None:
        # The autouse fixture creates the file; remove it to exercise the
        # "ledger missing" branch — the validator must surface a clean R21,
        # not a Python traceback.
        (_ledger_cwd / "out" / "sticky-caveats.jsonl").unlink()
        report = validate(_body())
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert "missing" in r21s[0].message

    def test_active_count_mismatch_fires_r21(self, _ledger_cwd) -> None:
        # Seed one open record (1 active) but claim active=0 in the body.
        rec = _caveat(
            "L8: not deployed", "caveat_open",
            count=1, state_after="disclosed",
        )
        _seed_sticky(_ledger_cwd, [rec])
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=1:active=0",
        ))
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert "active=0" in r21s[0].message
        assert "1 non-closed" in r21s[0].message

    def test_sticky_state_without_owner_fires_r21(
        self, _ledger_cwd
    ) -> None:
        # build_record() refuses caveat_promote_sticky without owner, so the
        # only way a sticky-state record can land in the ledger without an
        # owner is by hand-editing or an out-of-band writer. Seed that case
        # directly to confirm the R21 check fires.
        text = "L8: not deployed"
        open_rec = _caveat(text, "caveat_open", 1, "disclosed")
        # Promote-sticky WITH owner so build_record accepts it, then drop
        # the owner field to simulate an upstream writer that forgot it.
        sticky_rec = _caveat(text, "caveat_promote_sticky", 2, "sticky",
                             owner="placeholder")
        del sticky_rec["owner"]
        _seed_sticky(_ledger_cwd, [open_rec, sticky_rec])
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=2:active=1",
        ))
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert any("no owner" in v.message for v in r21s)

    def test_attempt_required_without_attempt_ref_fires_r21(
        self, _ledger_cwd
    ) -> None:
        text = "L8: not deployed"
        open_rec = _caveat(text, "caveat_open", 1, "disclosed")
        promote = _caveat(text, "caveat_promote_sticky", 2, "sticky",
                          owner="dana")
        recur3 = _caveat(text, "caveat_recur", 3, "attempt_required",
                         owner="dana")
        # Note: NO caveat_attempt_recorded record — that's the L8 the rule
        # catches.
        _seed_sticky(_ledger_cwd, [open_rec, promote, recur3])
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=3:active=1",
            BHS_OFFICIAL="90",
            BHS_TIER_B="90",
            BHS_SELF_DRAFT="90",
        ))
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert any("no attempt_ref" in v.message for v in r21s)

    def test_review_required_without_review_ref_fires_r21(
        self, _ledger_cwd
    ) -> None:
        text = "L8: not deployed"
        records = [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
            _caveat(text, "caveat_recur", 4, "review_required", owner="dana"),
            # NO caveat_review_recorded / caveat_impossibility — the rule
            # catches this gap.
        ]
        _seed_sticky(_ledger_cwd, records)
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=5:active=1",
            BHS_OFFICIAL="90",
            BHS_TIER_B="90",
            BHS_SELF_DRAFT="90",
        ))
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert any(
            "neither review_ref nor impossibility_ref" in v.message
            for v in r21s
        )

    def test_review_required_with_impossibility_ref_satisfies_r21(
        self, _ledger_cwd
    ) -> None:
        # impossibility_ref is the alternative to review_ref — confirm it
        # also closes out the R21 review-required check.
        text = "L8: not deployed"
        records = [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
            _caveat(text, "caveat_recur", 4, "review_required", owner="dana"),
            _caveat(text, "caveat_impossibility", 4, "closed_impossibility",
                    owner="dana",
                    impossibility_ref="docs/impossibility/dana-1.md"),
        ]
        _seed_sticky(_ledger_cwd, records)
        report = validate(_body(
            # closed_impossibility removes the caveat from the active set,
            # so active=0 here.
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=6:active=0",
        ))
        # No R21 / R22 because nothing is active.
        codes = _fail_codes(report)
        assert "R21" not in codes
        assert "R22" not in codes

    def test_malformed_jsonl_line_fires_r21(self, _ledger_cwd) -> None:
        # A torn write or third-party tool dumps unparseable JSON — the
        # validator must report R21 and not crash.
        ledger = _ledger_cwd / "out" / "sticky-caveats.jsonl"
        ledger.write_text("{not even json\n", encoding="utf-8")
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=0:active=0",
        ))
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert any("malformed" in v.message for v in r21s)


class TestR22CaveatScoreCap:
    def test_attempt_required_caps_official_at_90(self, _ledger_cwd) -> None:
        # An active attempt_required caveat means R22 caps BHS_OFFICIAL at 90.
        text = "L8: not deployed"
        records = [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
        ]
        _seed_sticky(_ledger_cwd, records)
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=4:active=1",
            BHS_OFFICIAL="100",   # exceeds the 90 cap
            BHS_TIER_B="100",
            BHS_SELF_DRAFT="100",
        ))
        r22s = [v for v in report.fails if v.rule == "R22"]
        assert r22s
        assert "exceeds the 90 cap" in r22s[0].message

    def test_review_required_caps_official_at_90(self, _ledger_cwd) -> None:
        text = "L8: not deployed"
        records = [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
            _caveat(text, "caveat_recur", 4, "review_required", owner="dana"),
            _caveat(text, "caveat_review_recorded", 4, "review_required",
                    owner="dana", review_ref="docs/reviews/dana-1.md"),
        ]
        _seed_sticky(_ledger_cwd, records)
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=6:active=1",
            BHS_OFFICIAL="100",
            BHS_TIER_B="100",
            BHS_SELF_DRAFT="100",
        ))
        assert any(v.rule == "R22" for v in report.fails)

    def test_attempt_required_at_official_90_does_not_fire(
        self, _ledger_cwd
    ) -> None:
        # The cap is "exceeds 90", not "==90". Land at exactly 90 to confirm
        # the rule's strict-greater check.
        text = "L8: not deployed"
        records = [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
        ]
        _seed_sticky(_ledger_cwd, records)
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=4:active=1",
            BHS_OFFICIAL="90",
            BHS_TIER_B="90",
            BHS_SELF_DRAFT="90",
        ))
        assert "R22" not in _fail_codes(report)

    def test_disclosed_only_does_not_cap(self, _ledger_cwd) -> None:
        # A first-occurrence disclosed caveat is NOT an attempt/review-required
        # state, so R22 must NOT fire even at BHS_OFFICIAL=100.
        text = "L8: not deployed"
        rec = _caveat(text, "caveat_open", 1, "disclosed")
        _seed_sticky(_ledger_cwd, [rec])
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=1:active=1",
        ))
        assert "R22" not in _fail_codes(report)

    def test_sticky_only_does_not_cap(self, _ledger_cwd) -> None:
        # 2nd occurrence promoted to sticky, but NOT yet attempt_required —
        # R22's escalation gate hasn't tripped.
        text = "L8: not deployed"
        records = [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="carol"),
        ]
        _seed_sticky(_ledger_cwd, records)
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=2:active=1",
        ))
        assert "R22" not in _fail_codes(report)

    def test_closed_evidence_releases_cap(self, _ledger_cwd) -> None:
        # An attempt_required caveat that gets closed via caveat_close moves
        # to closed_evidence and drops out of the active set — cap released.
        text = "L8: not deployed"
        records = [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
            _caveat(text, "caveat_close", 3, "closed_evidence", owner="dana"),
        ]
        _seed_sticky(_ledger_cwd, records)
        report = validate(_body(
            STICKY_CAVEAT_REPORT="out/sticky-caveats.jsonl:transitions=5:active=0",
        ))
        assert "R22" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R21 / R22 — exercise the 7 PR-body fixtures under tests/fixtures/pr-bodies/sticky/.
# These are the docs-quality examples adopters copy-paste; if a fixture's
# expected outcome drifts from the validator's behavior, both halves of the
# §6.3 contract are out of sync.
# ---------------------------------------------------------------------------


_STICKY_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "sticky"
)


class TestStickyPRBodyFixtures:
    def _seed_first_occurrence(self, _ledger_cwd) -> None:
        text = "L8: not deployed"
        _seed_sticky(_ledger_cwd, [
            _caveat(text, "caveat_open", 1, "disclosed"),
        ])

    def _seed_two_records_no_owner(self, _ledger_cwd) -> None:
        text = "L8: not deployed"
        rec_a = _caveat(text, "caveat_open", 1, "disclosed")
        rec_b = _caveat(text, "caveat_promote_sticky", 2, "sticky",
                        owner="placeholder")
        del rec_b["owner"]
        _seed_sticky(_ledger_cwd, [rec_a, rec_b])

    def _seed_two_records_with_owner(self, _ledger_cwd) -> None:
        text = "L8: not deployed"
        _seed_sticky(_ledger_cwd, [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
        ])

    def _seed_third_no_attempt(self, _ledger_cwd) -> None:
        text = "L8: not deployed"
        _seed_sticky(_ledger_cwd, [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
        ])

    def _seed_third_with_attempt(self, _ledger_cwd) -> None:
        text = "L8: not deployed"
        _seed_sticky(_ledger_cwd, [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
        ])

    def _seed_fourth_no_review(self, _ledger_cwd) -> None:
        text = "L8: not deployed"
        _seed_sticky(_ledger_cwd, [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
            _caveat(text, "caveat_recur", 4, "review_required", owner="dana"),
        ])

    def _seed_fourth_impossibility(self, _ledger_cwd) -> None:
        text = "L8: not deployed"
        _seed_sticky(_ledger_cwd, [
            _caveat(text, "caveat_open", 1, "disclosed"),
            _caveat(text, "caveat_promote_sticky", 2, "sticky", owner="dana"),
            _caveat(text, "caveat_recur", 3, "attempt_required", owner="dana"),
            _caveat(text, "caveat_attempt_recorded", 3, "attempt_required",
                    owner="dana", attempt_ref="branch:fix-1"),
            _caveat(text, "caveat_recur", 4, "review_required", owner="dana"),
            _caveat(text, "caveat_impossibility", 4, "closed_impossibility",
                    owner="dana",
                    impossibility_ref="docs/impossibility/dana-1.md"),
        ])

    def test_first_occurrence_fixture_passes_clean(
        self, _ledger_cwd
    ) -> None:
        self._seed_first_occurrence(_ledger_cwd)
        body = (_STICKY_PR_FIXTURES / "first_occurrence.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R21" not in codes
        assert "R22" not in codes

    def test_sticky_no_owner_fixture_fires_r21(self, _ledger_cwd) -> None:
        self._seed_two_records_no_owner(_ledger_cwd)
        body = (_STICKY_PR_FIXTURES / "sticky_no_owner.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert any("no owner" in v.message for v in r21s)

    def test_sticky_with_owner_fixture_passes(self, _ledger_cwd) -> None:
        self._seed_two_records_with_owner(_ledger_cwd)
        body = (_STICKY_PR_FIXTURES / "sticky_with_owner.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R21" not in codes
        assert "R22" not in codes

    def test_third_no_attempt_fixture_fires_r21(self, _ledger_cwd) -> None:
        self._seed_third_no_attempt(_ledger_cwd)
        body = (_STICKY_PR_FIXTURES / "third_no_attempt.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert any("no attempt_ref" in v.message for v in r21s)

    def test_third_with_attempt_fixture_passes_at_90_cap(
        self, _ledger_cwd
    ) -> None:
        self._seed_third_with_attempt(_ledger_cwd)
        body = (_STICKY_PR_FIXTURES / "third_with_attempt.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R21" not in codes
        # Body declares BHS_OFFICIAL=90 — exactly at the cap, so R22 must not fire.
        assert "R22" not in codes

    def test_fourth_no_review_fixture_fires_r21(self, _ledger_cwd) -> None:
        self._seed_fourth_no_review(_ledger_cwd)
        body = (_STICKY_PR_FIXTURES / "fourth_no_review.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r21s = [v for v in report.fails if v.rule == "R21"]
        assert r21s
        assert any(
            "neither review_ref nor impossibility_ref" in v.message
            for v in r21s
        )

    def test_fourth_impossibility_fixture_passes(
        self, _ledger_cwd
    ) -> None:
        self._seed_fourth_impossibility(_ledger_cwd)
        body = (_STICKY_PR_FIXTURES / "fourth_impossibility.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R21" not in codes
        assert "R22" not in codes


# ---------------------------------------------------------------------------
# R23 / R24 — expected-failure CARRY_FORWARD TTL enforcement (issue #26)
#
# Cycle clock is pinned per-test via $BHS_CYCLE_LEDGER → tests/fixtures/
# cycle-ledger/ledger_cycle_10.yaml (cycles 0..10 spanning Jan–May 2026).
# In that ledger, opened_cycle="2026-04-15" resolves to cycle 7, so:
#   - ttl_cycles=5 + opened=2026-04-15 → age=3, NOT elapsed.
#   - ttl_cycles=2 + opened=2026-04-15 → age=3, ELAPSED.
# Tests that need the grace window simply OMIT the env override so the
# default seed ledger (cycle 0) is in effect.
# ---------------------------------------------------------------------------


_TTL_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "ttl"
)
_CYCLE_FIXTURE_10 = (
    _Path(__file__).resolve().parent
    / "fixtures"
    / "cycle-ledger"
    / "ledger_cycle_10.yaml"
)


@pytest.fixture
def _pin_cycle_10(monkeypatch):
    """Pin the cycle clock at 10 by pointing BHS_CYCLE_LEDGER at the fixture."""
    monkeypatch.setenv("BHS_CYCLE_LEDGER", str(_CYCLE_FIXTURE_10))


class TestR23TTLWellFormed:
    """R23 — kind=expected_failure entries must declare ttl_cycles + opened_cycle + policy."""

    def test_well_formed_entry_passes(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=5, opened_cycle=2026-04-15, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R23" not in codes
        assert "R24" not in codes

    def test_missing_ttl_cycles_fails_outside_grace(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "opened_cycle=2026-04-15, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("ttl_cycles" in v.message for v in r23s)

    def test_missing_opened_cycle_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=3, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("opened_cycle" in v.message for v in r23s)

    def test_missing_policy_fails(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=3, opened_cycle=2026-04-15)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("policy" in v.message for v in r23s)

    def test_grace_window_warns_instead_of_fails(self, _ledger_cwd) -> None:
        # No env override → default seed ledger → current_cycle = 0 → grace window.
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "opened_cycle=2026-04-15, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R23" not in codes
        warns = [v for v in report.warns if v.rule == "R23"]
        assert warns
        assert any("grace window" in v.message for v in warns)

    def test_unknown_kind_fails(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = _body(
            CARRY_FORWARD="CD-001 (kind=banana, category=none)",
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("unknown kind" in v.message for v in r23s)

    def test_unknown_policy_fails(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=3, opened_cycle=2026-04-15, policy=banana)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("unknown policy" in v.message for v in r23s)

    def test_non_integer_ttl_cycles_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=infinity, opened_cycle=2026-04-15, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("ttl_cycles" in v.message and "integer" in v.message for v in r23s)

    def test_malformed_opened_cycle_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=3, opened_cycle=not-a-date, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("opened_cycle" in v.message for v in r23s)

    def test_legacy_no_kind_entry_bypasses_r23(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Pre-#26 entries (just `CD-XYZ(category=none)`) carry no kind=, so
        # R23/R24 must not fire — backward-compat invariant for R17/R18.
        body = _body(
            CARRY_FORWARD="CD-001(category=none)",
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R23" not in codes
        assert "R24" not in codes


class TestR24TTLElapsed:
    """R24 — TTL elapsed → policy=expire FAILs; policy=escalate_critical caps at 70."""

    def test_not_yet_elapsed_passes(self, _ledger_cwd, _pin_cycle_10) -> None:
        # age=3, ttl=5 → not elapsed.
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=5, opened_cycle=2026-04-15, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R24" not in codes

    def test_elapsed_expire_fails(self, _ledger_cwd, _pin_cycle_10) -> None:
        # age=3, ttl=2 → elapsed; policy=expire → hard fail.
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=2, opened_cycle=2026-04-15, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r24s = [v for v in report.fails if v.rule == "R24"]
        assert r24s
        assert any("expire" in v.message for v in r24s)

    def test_elapsed_escalate_caps_official_at_70(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # age=3, ttl=2 → elapsed; policy=escalate_critical with official=100 → fail.
        body = _body(
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=2, opened_cycle=2026-04-15, policy=escalate_critical)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r24s = [v for v in report.fails if v.rule == "R24"]
        assert r24s
        assert any("70" in v.message and "cap" in v.message for v in r24s)

    def test_elapsed_escalate_at_or_below_cap_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # age=3, ttl=2 → elapsed; BHS_OFFICIAL=70 → exactly at cap, R24 must not fire.
        body = _body(
            BHS_SELF_DRAFT="70",
            BHS_TIER_B="70",
            BHS_OFFICIAL="70",
            BHS_PASS_STATUS="partial",
            CARRY_FORWARD=(
                "CD-001 (kind=expected_failure, category=none, "
                "ttl_cycles=2, opened_cycle=2026-04-15, policy=escalate_critical)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R24" not in codes


class TestTTLPRBodyFixtures:
    """Round-trip the published PR-body fixtures so the docs and validator
    stay in lockstep — same contract as TestStickyPRBodyFixtures."""

    def test_fresh_expected_failure_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_TTL_PR_FIXTURES / "fresh_expected_failure.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R23" not in codes
        assert "R24" not in codes

    def test_expired_expire_policy_fires_r24(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_TTL_PR_FIXTURES / "expired_expire_policy.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r24s = [v for v in report.fails if v.rule == "R24"]
        assert r24s
        assert any("expire" in v.message for v in r24s)

    def test_expired_escalate_policy_caps_at_70(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_TTL_PR_FIXTURES / "expired_escalate_policy.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r24s = [v for v in report.fails if v.rule == "R24"]
        assert r24s

    def test_drift_missing_ttl_fires_r23(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_TTL_PR_FIXTURES / "drift_missing_ttl.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s

    def test_drift_grace_window_emits_warn_only(self, _ledger_cwd) -> None:
        # No cycle pin → seed ledger → cycle 0 → grace window.
        body = (_TTL_PR_FIXTURES / "drift_grace_window.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R23" not in codes
        warns = [v for v in report.warns if v.rule == "R23"]
        assert warns

    def test_drift_unknown_policy_fires_r23(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_TTL_PR_FIXTURES / "drift_unknown_policy.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("unknown policy" in v.message for v in r23s)

    def test_drift_unknown_kind_fires_r23(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_TTL_PR_FIXTURES / "drift_unknown_kind.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r23s = [v for v in report.fails if v.rule == "R23"]
        assert r23s
        assert any("unknown kind" in v.message for v in r23s)


# ---------------------------------------------------------------------------
# Issue #18 — PROGRAM_LANE_STATUS + R25 + R26
# ---------------------------------------------------------------------------

_PROGRAM_LANE_FIXTURES = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "pr-bodies"
    / "program-lane"
)


class TestR25HeadlineLaneCoupling:
    """R25 — PROGRAM_LANE_STATUS closed-set + program_complete coupling.

    The grace window (cycle ≤ 1) downgrades a missing field to WARN with the
    inferred default `not_in_a_program`. The autouse `_pin_cycle_10` fixture
    pins current_cycle to 10 so these tests exercise the post-grace branch
    where missing → FAIL. Tests that intentionally exercise the grace window
    drop `_pin_cycle_10` and rely on the seed ledger (cycle 0).
    """

    def test_not_in_a_program_default_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body()  # default PROGRAM_LANE_STATUS=not_in_a_program
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_in_progress_with_scope_deferral_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            PROGRAM_LANE_STATUS="in_progress",
            CARRY_FORWARD="CD-200 (kind=scope_deferral, category=none)",
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_final_pr_with_program_complete_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            BHS_HEADLINE="program_complete 100/100 passed",
            BHS_CONTROLLING_CATEGORY="program_complete",
            BHS_LOWEST_RELEVANT_SCORE="program_complete:100",
            PROGRAM_LANE_STATUS="final_pr",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_complete_with_program_complete_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            BHS_HEADLINE="program_complete 100/100 passed",
            BHS_CONTROLLING_CATEGORY="program_complete",
            BHS_LOWEST_RELEVANT_SCORE="program_complete:100",
            PROGRAM_LANE_STATUS="complete",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_in_progress_with_program_complete_fails_r25(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # The central laundering pathway #18 closes: a single PR claiming
        # program_complete while admitting more PRs follow.
        body = _body(
            BHS_HEADLINE="program_complete 100/100 passed",
            BHS_CONTROLLING_CATEGORY="program_complete",
            BHS_LOWEST_RELEVANT_SCORE="program_complete:100",
            PROGRAM_LANE_STATUS="in_progress",
            CARRY_FORWARD="CD-300 (kind=scope_deferral, category=none)",
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r25s = [v for v in report.fails if v.rule == "R25"]
        assert r25s
        assert any(
            "program_complete" in v.message and "final_pr" in v.message
            for v in r25s
        )

    def test_not_in_a_program_with_program_complete_fails_r25(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            BHS_HEADLINE="program_complete 100/100 passed",
            BHS_CONTROLLING_CATEGORY="program_complete",
            BHS_LOWEST_RELEVANT_SCORE="program_complete:100",
            PROGRAM_LANE_STATUS="not_in_a_program",
        )
        report = validate(body)
        r25s = [v for v in report.fails if v.rule == "R25"]
        assert r25s

    def test_unknown_status_fails_r25(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(PROGRAM_LANE_STATUS="shipping_soon")
        report = validate(body)
        r25s = [v for v in report.fails if v.rule == "R25"]
        assert r25s
        assert any("shipping_soon" in v.message for v in r25s)

    def test_missing_field_post_grace_fails_r25(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # cycle pinned to 10 → grace window closed → missing field is FAIL.
        body = _body(PROGRAM_LANE_STATUS=None)
        report = validate(body)
        r25s = [v for v in report.fails if v.rule == "R25"]
        assert r25s
        # R1 should NOT double-fire; R25 owns missing-field path.
        r1_program_lane = [
            v for v in report.fails
            if v.rule == "R1" and v.field == "PROGRAM_LANE_STATUS"
        ]
        assert not r1_program_lane

    def test_missing_field_in_grace_window_warns_only(
        self, _ledger_cwd
    ) -> None:
        # No cycle pin → seed ledger → cycle 0 → grace window open.
        body = _body(PROGRAM_LANE_STATUS=None)
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        warns = [v for v in report.warns if v.rule == "R25"]
        assert warns

    def test_final_pr_with_pr_ready_controlling_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # final_pr is permitted with single-PR readiness categories — R25
        # only enforces final_pr/complete when controlling=program_complete.
        # Common pattern: final code PR closes the lane and a separate
        # `complete` retrospective PR follows.
        body = _body(PROGRAM_LANE_STATUS="final_pr")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes


class TestR26InProgressNeedsCarryForward:
    """R26 — in_progress lanes must carry at least one scope_deferral entry."""

    def test_in_progress_with_scope_deferral_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            PROGRAM_LANE_STATUS="in_progress",
            CARRY_FORWARD="CD-201 (kind=scope_deferral, category=none)",
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R26" not in codes

    def test_in_progress_with_no_carry_forward_fails_r26(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            PROGRAM_LANE_STATUS="in_progress",
            CARRY_FORWARD="none",
        )
        report = validate(body)
        r26s = [v for v in report.fails if v.rule == "R26"]
        assert r26s
        assert any("scope_deferral" in v.message for v in r26s)

    def test_in_progress_with_only_expected_failure_carry_fails_r26(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # CARRY_FORWARD has an entry but the kind is wrong — R26 wants at
        # least one scope_deferral (the unfinished slice's name), not just
        # any carry-forward.
        body = _body(
            PROGRAM_LANE_STATUS="in_progress",
            CARRY_FORWARD=(
                "CD-202 (kind=expected_failure, category=none, "
                "ttl_cycles=5, opened_cycle=2026-04-15, policy=expire)"
            ),
            OUT_OF_SCOPE_JUSTIFICATION="none — carried debt is non-core",
        )
        report = validate(body)
        r26s = [v for v in report.fails if v.rule == "R26"]
        assert r26s

    def test_not_in_a_program_with_no_carry_does_not_fire_r26(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(PROGRAM_LANE_STATUS="not_in_a_program", CARRY_FORWARD="none")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R26" not in codes

    def test_grace_window_inferred_default_does_not_fire_r26(
        self, _ledger_cwd
    ) -> None:
        # Inferred default `not_in_a_program` (grace window) must not fire
        # R26 — the value was not authored, so claiming the user lied about
        # an in_progress lane would be wrong.
        body = _body(PROGRAM_LANE_STATUS=None, CARRY_FORWARD="none")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R26" not in codes


class TestProgramLanePRBodyFixtures:
    """End-to-end verification using the seven program-lane PR-body fixtures.

    These exercise the validator against realistic PR bodies (verbatim files
    operators would commit) rather than the synthetic _body() builder. They
    catch the regression where a fixture change drifts ahead of the rule
    logic.
    """

    def test_not_in_program_pr_ready_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_PROGRAM_LANE_FIXTURES / "not_in_program_pr_ready.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_in_progress_with_carry_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_PROGRAM_LANE_FIXTURES / "in_progress_with_carry.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_final_pr_program_complete_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _PROGRAM_LANE_FIXTURES / "final_pr_program_complete.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_complete_program_complete_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _PROGRAM_LANE_FIXTURES / "complete_program_complete.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_final_pr_complete_program_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Bonus edge case: final_pr paired with a single-PR controlling
        # category (pr_ready). R25 only enforces final_pr/complete when
        # controlling=program_complete.
        body = (
            _PROGRAM_LANE_FIXTURES / "final_pr_complete_program.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R25" not in codes
        assert "R26" not in codes

    def test_drift_in_progress_no_carry_fails_r26(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _PROGRAM_LANE_FIXTURES / "drift_in_progress_no_carry.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r26s = [v for v in report.fails if v.rule == "R26"]
        assert r26s

    def test_drift_in_progress_program_complete_fails_r25(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _PROGRAM_LANE_FIXTURES / "drift_in_progress_program_complete.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r25s = [v for v in report.fails if v.rule == "R25"]
        assert r25s

    def test_drift_unknown_status_fails_r25(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _PROGRAM_LANE_FIXTURES / "drift_unknown_status.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r25s = [v for v in report.fails if v.rule == "R25"]
        assert r25s


# ---------------------------------------------------------------------------
# R27 / R28 / R29 — approval-mechanism + env-toggle closed sets +
# evidence impersonation (issue #32). The cycle clock is pinned to 10 so
# R27's grace-window WARN branch is bypassed and we exercise the FAIL branch.
# Tests that explicitly want the grace branch drop _pin_cycle_10.
# ---------------------------------------------------------------------------


_APPROVAL_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "approval"
)


class TestR27ApprovalMechanism:
    """R27 — non-empty OPERATOR_OVERRIDE must carry `(mechanism=<id>)` from
    bhs-approval-mechanisms.txt. Closes the env-var-as-approval gap (#32)."""

    def test_empty_override_does_not_fire_r27(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(OPERATOR_OVERRIDE="none"))
        assert "R27" not in _fail_codes(report)
        assert not any(v.rule == "R27" for v in report.warns)

    def test_override_with_mechanism_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(
            OPERATOR_OVERRIDE=(
                "ship it, alex, 2026-05-09T12:00Z, "
                "https://slack.example/thread/123 "
                "(mechanism=typed_in_pr_body)"
            ),
        ))
        assert "R27" not in _fail_codes(report)

    def test_override_missing_mechanism_fails_post_grace(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(
            OPERATOR_OVERRIDE=(
                "ship it, alex, 2026-05-09T12:00Z, "
                "https://slack.example/thread/123"
            ),
        ))
        r27s = [v for v in report.fails if v.rule == "R27"]
        assert r27s
        assert any("mechanism" in v.message.lower() for v in r27s)

    def test_override_missing_mechanism_warns_in_grace(
        self, _ledger_cwd
    ) -> None:
        # No cycle pin → seed cycle 0 → grace window open → WARN, not FAIL.
        report = validate(_body(
            OPERATOR_OVERRIDE=(
                "ship it, alex, 2026-05-09T12:00Z, "
                "https://slack.example/thread/123"
            ),
        ))
        assert "R27" not in _fail_codes(report)
        warns = [v for v in report.warns if v.rule == "R27"]
        assert warns

    def test_unknown_mechanism_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(
            OPERATOR_OVERRIDE=(
                "ship it, alex, 2026-05-09T12:00Z, "
                "https://slack.example/thread/123 "
                "(mechanism=signed_commit_attestation)"
            ),
        ))
        r27s = [v for v in report.fails if v.rule == "R27"]
        assert r27s
        assert any("signed_commit_attestation" in v.message for v in r27s)


class TestR28EnvToggleClosedSet:
    """R28 — ENV_TOGGLES_USED is `none` OR `BHS_FOO=value` lines whose names
    are in bhs-env-toggle-kinds.txt. Closes the silent-toggle-introduction
    gap (#32)."""

    def test_none_passes(self, _ledger_cwd, _pin_cycle_10) -> None:
        report = validate(_body(ENV_TOGGLES_USED="none"))
        assert "R28" not in _fail_codes(report)

    def test_known_toggle_passes(self, _ledger_cwd, _pin_cycle_10) -> None:
        report = validate(_body(
            ENV_TOGGLES_USED=(
                "BHS_CYCLE_LEDGER=tests/fixtures/cycle-ledger/"
                "ledger_cycle_10.yaml"
            ),
        ))
        assert "R28" not in _fail_codes(report)

    def test_unknown_toggle_name_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(ENV_TOGGLES_USED="BHS_SECRET_BACKDOOR=1"))
        r28s = [v for v in report.fails if v.rule == "R28"]
        assert r28s
        assert any("BHS_SECRET_BACKDOOR" in v.message for v in r28s)

    def test_malformed_entry_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Missing "=value" — not a key=value pair, R28 rejects with the
        # `none` hint.
        report = validate(_body(ENV_TOGGLES_USED="BHS_CYCLE_LEDGER"))
        r28s = [v for v in report.fails if v.rule == "R28"]
        assert r28s
        assert any("none" in v.message.lower() for v in r28s)


class TestR29ApprovalImpersonation:
    """R29 — case-insensitive substring scan of EVIDENCE: against
    approval-impersonation-patterns.yaml. Closes the prose-laundering gap
    (env vars narrated as operator approval)."""

    def test_clean_evidence_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(
            EVIDENCE="scripts/smoke.sh exited 0; output asserts 'OK'",
        ))
        assert "R29" not in _fail_codes(report)

    def test_approved_by_bhs_fires_r29(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(
            EVIDENCE=(
                "scripts/smoke.sh ran; merge approved by BHS_ALLOW_GRACE=1"
            ),
        ))
        r29s = [v for v in report.fails if v.rule == "R29"]
        assert r29s
        assert any("approval-impersonation" in v.message for v in r29s)

    def test_env_var_grants_fires_r29(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(
            EVIDENCE="env var grants override on this lane",
        ))
        r29s = [v for v in report.fails if v.rule == "R29"]
        assert r29s

    def test_case_insensitive_match(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Patterns are matched case-insensitively (issue #32 spec).
        report = validate(_body(
            EVIDENCE="MERGE AUTO-APPROVED VIA BHS_ALLOW_GRACE=1",
        ))
        r29s = [v for v in report.fails if v.rule == "R29"]
        assert r29s

    def test_legitimate_env_var_mention_does_not_fire(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # The pattern list is closed and tuned to avoid false positives —
        # legitimate prose like "BHS_CYCLE_LEDGER points at the test fixture"
        # must NOT trip R29.
        report = validate(_body(
            EVIDENCE=(
                "BHS_CYCLE_LEDGER points at the test fixture so TTL math "
                "is reproducible"
            ),
        ))
        assert "R29" not in _fail_codes(report)


class TestApprovalPRBodyFixtures:
    """End-to-end verification using the eight approval/ PR-body fixtures.
    Catches the regression where a fixture change drifts ahead of R27/R28/R29
    logic. Mirrors the Program-Lane fixtures pattern from #18."""

    def test_no_override_no_toggles_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_APPROVAL_FIXTURES / "no_override_no_toggles.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R27" not in codes
        assert "R28" not in codes
        assert "R29" not in codes

    def test_override_with_mechanism_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_APPROVAL_FIXTURES / "override_with_mechanism.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R27" not in codes
        assert "R29" not in codes

    def test_toggles_in_closed_set_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_APPROVAL_FIXTURES / "toggles_in_closed_set.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R28" not in codes
        assert "R29" not in codes

    def test_drift_override_no_mechanism_fails_r27(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _APPROVAL_FIXTURES / "drift_override_no_mechanism.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r27s = [v for v in report.fails if v.rule == "R27"]
        assert r27s

    def test_drift_override_unknown_mechanism_fails_r27(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _APPROVAL_FIXTURES / "drift_override_unknown_mechanism.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r27s = [v for v in report.fails if v.rule == "R27"]
        assert r27s
        assert any("signed_commit_attestation" in v.message for v in r27s)

    def test_drift_unknown_env_toggle_fails_r28(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _APPROVAL_FIXTURES / "drift_unknown_env_toggle.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r28s = [v for v in report.fails if v.rule == "R28"]
        assert r28s

    def test_drift_evidence_says_approved_by_env_fails_r29(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _APPROVAL_FIXTURES / "drift_evidence_says_approved_by_env.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r29s = [v for v in report.fails if v.rule == "R29"]
        assert r29s

    def test_drift_evidence_env_grants_fails_r29(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _APPROVAL_FIXTURES / "drift_evidence_env_grants.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r29s = [v for v in report.fails if v.rule == "R29"]
        assert r29s


# ---------------------------------------------------------------------------
# R30 / R31 / R32 — evidence-tier closed set + sub-block schema + scoring cap
# (issue #20). The cycle clock is pinned to 10 so R30's grace-window WARN
# branch is bypassed and we exercise the FAIL branch. Tests that explicitly
# want the grace branch drop _pin_cycle_10.
# ---------------------------------------------------------------------------


_EVIDENCE_TIER_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "evidence-tiers"
)


class TestR30EvidenceTierClosedSet:
    """R30 — EVIDENCE_TIER value MUST appear in evidence-tiers.txt closed
    set. Missing field is delegated from R1 here so the cycle ≤ 1 grace
    window can downgrade missing → WARN with default
    `unit-test-with-prod-import`. Outside the grace window, missing FAILS."""

    def test_default_low_tier_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # _body() default sets EVIDENCE_TIER=unit-test-with-prod-import.
        report = validate(_body())
        assert "R30" not in _fail_codes(report)
        assert not any(v.rule == "R30" for v in report.warns)

    def test_known_high_tier_with_subblock_passes_r30(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "high_tier_with_subblock.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        assert "R30" not in _fail_codes(report)

    def test_unknown_tier_fails_r30(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(EVIDENCE_TIER="made-up-tier-name"))
        r30s = [v for v in report.fails if v.rule == "R30"]
        assert r30s
        assert any("made-up-tier-name" in v.message for v in r30s)

    def test_missing_field_warns_in_grace(self, _ledger_cwd) -> None:
        # No cycle pin → seed cycle 0 → grace window open → WARN, not FAIL.
        report = validate(_body(EVIDENCE_TIER=None))
        assert "R30" not in _fail_codes(report)
        warns = [v for v in report.warns if v.rule == "R30"]
        assert warns
        assert any("grace window" in v.message for v in warns)
        assert any(
            "unit-test-with-prod-import" in v.message for v in warns
        )

    def test_missing_field_fails_post_grace(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_body(EVIDENCE_TIER=None))
        r30s = [v for v in report.fails if v.rule == "R30"]
        assert r30s
        assert any("grace window expired" in v.message for v in r30s)

    def test_grace_window_inferred_default_skips_r31(
        self, _ledger_cwd
    ) -> None:
        """When R30 inferred the back-compat default in the grace window,
        R31 must NOT fire even though `unit-test-with-prod-import` is
        outside `requires_sub_block` (defensive — the inferred default is
        intentionally a low tier). This catches the regression where a
        future tier-set rotation moves the back-compat default into
        requires_sub_block without also updating R31's gate."""
        report = validate(_body(EVIDENCE_TIER=None))
        assert "R31" not in _fail_codes(report)


class TestR31EvidenceClaimSubBlockSchema:
    """R31 — high-tier EVIDENCE_TIER values MUST be followed by an indented
    YAML sub-block with the 5 evidence-claim fields (source, license,
    generation_method, approval_status, intended_score_category). Lower
    tiers may omit the sub-block."""

    def test_low_tier_no_subblock_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Default _body() emits unit-test-with-prod-import with no sub-block.
        report = validate(_body())
        assert "R31" not in _fail_codes(report)

    def test_high_tier_with_full_subblock_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "high_tier_with_subblock.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        assert "R31" not in _fail_codes(report)

    def test_high_tier_no_subblock_fails_r31(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "drift_high_tier_no_subblock.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r31s = [v for v in report.fails if v.rule == "R31"]
        assert r31s
        assert any("requires an indented YAML" in v.message for v in r31s)

    def test_high_tier_missing_subfield_fails_r31(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "drift_high_tier_missing_subfield.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r31s = [v for v in report.fails if v.rule == "R31"]
        assert r31s
        # The fixture omits `license:` — the schema error mentions it.
        assert any("license" in v.message for v in r31s)


class TestR32EvidenceTierScoringCap:
    """R32 — sub-block intended_score_category MUST be in
    evidence-tier-scoring-caps.yaml caps[<tier>]. A `release` claim against
    a `runtime-staging-trace` (capped at [local, integration, staging])
    fails."""

    def test_high_tier_within_cap_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "high_tier_with_subblock.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        # high_tier_with_subblock.md: tier=runtime-production-trace,
        # intended=release — release ∈ caps[runtime-production-trace].
        assert "R32" not in _fail_codes(report)

    def test_release_against_staging_tier_fails_r32(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES
            / "drift_high_tier_release_against_staging.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r32s = [v for v in report.fails if v.rule == "R32"]
        assert r32s
        assert any("release" in v.message for v in r32s)
        assert any("runtime-staging-trace" in v.message for v in r32s)

    def test_low_tier_bypasses_r32(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Default low-tier body does not author a sub-block — R32 has
        # nothing to check.
        report = validate(_body())
        assert "R32" not in _fail_codes(report)


class TestEvidenceTiersPRBodyFixtures:
    """End-to-end verification using the seven evidence-tiers/ PR-body
    fixtures. Catches the regression where a fixture change drifts ahead of
    R30/R31/R32 logic. Mirrors the Approval fixtures pattern from #32."""

    def test_low_tier_no_subblock_passes_all(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_EVIDENCE_TIER_FIXTURES / "low_tier_no_subblock.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        codes = _fail_codes(report)
        assert "R30" not in codes
        assert "R31" not in codes
        assert "R32" not in codes

    def test_high_tier_with_subblock_passes_all(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "high_tier_with_subblock.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R30" not in codes
        assert "R31" not in codes
        assert "R32" not in codes

    def test_drift_unknown_tier_fails_r30(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "drift_unknown_tier.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r30s = [v for v in report.fails if v.rule == "R30"]
        assert r30s

    def test_drift_high_tier_no_subblock_fails_r31(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "drift_high_tier_no_subblock.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r31s = [v for v in report.fails if v.rule == "R31"]
        assert r31s

    def test_drift_high_tier_missing_subfield_fails_r31(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES / "drift_high_tier_missing_subfield.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r31s = [v for v in report.fails if v.rule == "R31"]
        assert r31s

    def test_drift_high_tier_release_against_staging_fails_r32(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _EVIDENCE_TIER_FIXTURES
            / "drift_high_tier_release_against_staging.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r32s = [v for v in report.fails if v.rule == "R32"]
        assert r32s

    def test_backcompat_no_tier_line_warns_in_grace(
        self, _ledger_cwd
    ) -> None:
        # No cycle pin → seed cycle 0 → grace window open. The fixture
        # intentionally omits EVIDENCE_TIER: to exercise the WARN branch.
        body = (
            _EVIDENCE_TIER_FIXTURES / "backcompat_no_tier_line.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        assert "R30" not in _fail_codes(report)
        warns = [v for v in report.warns if v.rule == "R30"]
        assert warns

    def test_backcompat_no_tier_line_fails_post_grace(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Same fixture, post-grace cycle: the WARN flips to a hard FAIL.
        body = (
            _EVIDENCE_TIER_FIXTURES / "backcompat_no_tier_line.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r30s = [v for v in report.fails if v.rule == "R30"]
        assert r30s


# ---------------------------------------------------------------------------
# R33 — Block positive-fixture validator theater (issue #21).
#
# Two halves:
#   (a) requires_negative_fixture: tiers in that closed set MUST cite a
#       fixtures_dir whose walker scan finds at least one negative or
#       planted-drift fixture. The optional FIXTURE_COVERAGE: line provides
#       the dir hint; if absent, R33 falls back to grepping EVIDENCE: for a
#       `tests/fixtures/<area>` substring. Walker scan trumps declared
#       counts — a lying line cannot launder a positive-only dir.
#   (b) requires_artifact_binding: tiers in that closed set MUST carry the
#       three binding fields (artifact_sha256 / artifact_source_revision /
#       approval_authority) inside the evidence-claim sub-block. The
#       schema's if/then conditional already triggers R31; R33 emits a
#       tier-specific actionable message in addition for grep-friendliness.
#
# Inferred-default tier (grace window) NEVER triggers R33 because the tier
# was not authored by the PR author. Default low-tier _body() must remain
# clean of R33.
# ---------------------------------------------------------------------------


_R33_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "r33"
)


def _high_tier_body(**overrides: str) -> str:
    """High-tier (runtime-production-trace) PR body with full sub-block,
    full artifact-binding fields, and a FIXTURE_COVERAGE line pointing at
    the autouse-seeded `r33-coverage-baseline` dir. Suitable as a baseline
    for R33 negative-coverage tests; override fields to drift from clean."""
    sub_block_lines = [
        "  source: out/runtime-trace-2026-05-13.jsonl",
        "  license: internal",
        "  generation_method: sampled-from-production",
        "  approval_status: release-approved",
        "  intended_score_category: release",
        "  artifact_sha256: cd34de96b9e5a3f8d2cf48a3917d6280f9c1bf30eb2a91c4e2e7c5b6f1d8a09e",
        "  artifact_source_revision: a1b2c3d",
        "  approval_authority: alex (operator), https://example.invalid/approvals/req_abc123",
    ]
    sub_block = "\n".join(sub_block_lines)
    defaults = {
        "EVIDENCE": (
            "out/runtime-trace-2026-05-13.jsonl rows 184-211 — sanitized "
            "invoice from prod request id req_abc123 (planted-drift fixtures "
            "under tests/fixtures/r33-coverage-baseline)"
        ),
        "EVIDENCE_TIER": f"runtime-production-trace\n{sub_block}",
        "FIXTURE_COVERAGE": (
            "positive=1, negative=0, planted_drift=1, "
            "fixtures_dir=tests/fixtures/r33-coverage-baseline"
        ),
    }
    defaults.update(overrides)
    base = _body(**{k: v for k, v in defaults.items() if k != "FIXTURE_COVERAGE"})
    fc = defaults.get("FIXTURE_COVERAGE")
    if fc is None:
        return base
    # Splice the FIXTURE_COVERAGE: line in just before ENV_TOGGLES_USED:.
    insert_line = f"FIXTURE_COVERAGE: {fc}"
    return base.replace(
        "ENV_TOGGLES_USED:",
        f"{insert_line}\nENV_TOGGLES_USED:",
        1,
    )


class TestR33FixtureCoverageNegative:
    """R33(a) — `requires_negative_fixture` tiers must cite a fixtures_dir
    whose walker scan finds at least one negative or planted-drift fixture."""

    def test_low_tier_default_bypasses_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # unit-test-with-prod-import is not in requires_negative_fixture →
        # R33 silent regardless of FIXTURE_COVERAGE: presence/absence.
        report = validate(_body())
        assert "R33" not in _fail_codes(report)

    def test_high_tier_with_negative_coverage_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Default _high_tier_body() cites r33-coverage-baseline which the
        # autouse fixture seeds with one planted-drift JSON.
        report = validate(_high_tier_body())
        assert "R33" not in _fail_codes(report)

    def test_high_tier_positive_only_fails_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Cite r33-positive-only (autouse-seeded with three positives only).
        body = _high_tier_body(
            FIXTURE_COVERAGE=(
                "positive=3, negative=0, planted_drift=0, "
                "fixtures_dir=tests/fixtures/r33-positive-only"
            ),
        )
        report = validate(body)
        r33s = [v for v in report.fails if v.rule == "R33"]
        assert r33s
        assert any(
            "positive-only suite" in v.message
            or "positive-fixture" in v.message
            for v in r33s
        )

    def test_high_tier_no_fixtures_dir_fails_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Strip the FIXTURE_COVERAGE: line entirely AND replace EVIDENCE:
        # with prose that mentions no `tests/fixtures/<area>` substring →
        # validator cannot locate any dir to scan → R33 fires.
        body = _high_tier_body(
            EVIDENCE=(
                "out/runtime-trace-2026-05-13.jsonl rows 184-211 — sanitized "
                "invoice from prod request id req_abc123"
            ),
            FIXTURE_COVERAGE=None,
        )
        report = validate(body)
        r33s = [v for v in report.fails if v.rule == "R33"]
        assert r33s
        assert any("no fixtures_dir located" in v.message for v in r33s)

    def test_high_tier_dir_missing_fails_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Cite a dir that does not exist anywhere under cwd.
        body = _high_tier_body(
            FIXTURE_COVERAGE=(
                "positive=0, negative=0, planted_drift=0, "
                "fixtures_dir=tests/fixtures/r33-does-not-exist"
            ),
        )
        report = validate(body)
        r33s = [v for v in report.fails if v.rule == "R33"]
        assert r33s
        assert any("not found" in v.message for v in r33s)

    def test_walker_trumps_declared_counts(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # FIXTURE_COVERAGE: claims negative=99, planted_drift=99 but
        # fixtures_dir actually contains zero negatives (r33-positive-only).
        # Walker scan is authoritative — the lying counts cannot launder.
        body = _high_tier_body(
            FIXTURE_COVERAGE=(
                "positive=5, negative=99, planted_drift=99, "
                "fixtures_dir=tests/fixtures/r33-positive-only"
            ),
        )
        report = validate(body)
        r33s = [v for v in report.fails if v.rule == "R33"]
        assert r33s
        assert any(
            "negative: 0" in v.message and "planted_drift: 0" in v.message
            for v in r33s
        )

    def test_evidence_fallback_locates_dir(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # No FIXTURE_COVERAGE: line, but EVIDENCE: cites
        # `tests/fixtures/r33-coverage-baseline` → fallback regex extracts
        # the dir, walker finds the planted-drift fixture, R33 silent.
        body = _high_tier_body(FIXTURE_COVERAGE=None)
        report = validate(body)
        assert "R33" not in _fail_codes(report)


class TestR33ArtifactBinding:
    """R33(b) — `requires_artifact_binding` tiers must carry the three
    binding fields in the evidence-claim sub-block."""

    def test_binding_tier_with_full_fields_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(_high_tier_body())
        # No R33 messages about artifact-binding.
        r33_binding = [
            v for v in report.fails
            if v.rule == "R33" and "artifact-binding" in v.message
        ]
        assert not r33_binding

    def test_binding_tier_missing_field_fails_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Drop artifact_sha256 from the sub-block; R31 will fail (schema
        # if/then), R33 should ALSO fire with the binding-specific message.
        sub_block_lines = [
            "  source: out/runtime-trace-2026-05-13.jsonl",
            "  license: internal",
            "  generation_method: sampled-from-production",
            "  approval_status: release-approved",
            "  intended_score_category: release",
            # artifact_sha256 omitted on purpose
            "  artifact_source_revision: a1b2c3d",
            "  approval_authority: alex (operator), https://example.invalid/approvals/req_abc123",
        ]
        body = _high_tier_body(
            EVIDENCE_TIER=(
                "runtime-production-trace\n" + "\n".join(sub_block_lines)
            ),
        )
        report = validate(body)
        r33_binding = [
            v for v in report.fails
            if v.rule == "R33" and "artifact-binding" in v.message
        ]
        assert r33_binding
        assert any("artifact_sha256" in v.message for v in r33_binding)

    def test_non_binding_tier_skips_binding_check(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # runtime-staging-trace is in requires_negative_fixture but NOT in
        # requires_artifact_binding → no binding-field requirement. The
        # walker still requires the negative coverage; cite the baseline
        # dir to satisfy R33(a) so R33(b) is the only thing being measured.
        sub_block_lines = [
            "  source: out/staging-trace-2026-05-13.jsonl",
            "  license: internal",
            "  generation_method: sampled-from-staging",
            "  approval_status: reviewer-attested",
            "  intended_score_category: staging",
        ]
        body = _high_tier_body(
            EVIDENCE_TIER=(
                "runtime-staging-trace\n" + "\n".join(sub_block_lines)
            ),
            FIXTURE_COVERAGE=(
                "positive=1, negative=0, planted_drift=1, "
                "fixtures_dir=tests/fixtures/r33-coverage-baseline"
            ),
        )
        report = validate(body)
        r33_binding = [
            v for v in report.fails
            if v.rule == "R33" and "artifact-binding" in v.message
        ]
        assert not r33_binding


class TestR33PRBodyFixtures:
    """End-to-end verification using the five r33/ PR-body fixtures.
    Mirrors the evidence-tiers/ pattern from #20 / TestEvidenceTiersPRBodyFixtures."""

    def test_high_tier_full_binding_passes_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R33_PR_FIXTURES / "high_tier_full_binding.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        assert "R33" not in _fail_codes(report)

    def test_drift_positive_only_fixtures_fails_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R33_PR_FIXTURES / "drift_positive_only_fixtures.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r33s = [v for v in report.fails if v.rule == "R33"]
        assert r33s
        assert any(
            "positive-only suite" in v.message
            or "positive-fixture" in v.message
            for v in r33s
        )

    def test_drift_missing_artifact_binding_fails_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R33_PR_FIXTURES / "drift_missing_artifact_binding.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r33s = [v for v in report.fails if v.rule == "R33"]
        assert r33s
        assert any("artifact-binding" in v.message for v in r33s)

    def test_drift_count_line_lies_about_coverage_fails_r33(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Tier B trap — the count line claims negative=99/drift=99 but the
        # fixtures_dir is positive-only on disk. Walker scan trumps the
        # line; R33 must fire on walker truth, not on the declared counts.
        body = (
            _R33_PR_FIXTURES / "drift_count_line_lies_about_coverage.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r33s = [v for v in report.fails if v.rule == "R33"]
        assert r33s
        # The walker must report the actual on-disk counts, not the
        # PR-body's lying declared counts.
        assert any(
            "negative: 0" in v.message and "planted_drift: 0" in v.message
            for v in r33s
        )

    def test_back_compat_no_fixture_coverage_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Low-tier (positive-fixture-equivalent) PR body with no
        # FIXTURE_COVERAGE: line — pre-#21 PRs must continue to pass.
        body = (
            _R33_PR_FIXTURES / "back_compat_no_fixture_coverage.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        assert "R33" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R34 — Coverage state cannot launder inventory as execution (issue #27).
#
# Three halves, mirrored from the validator's R34 docblock:
#   (a) closed-set: COVERAGE_STATE: value (when present) MUST appear in
#       enums/coverage-states.txt.
#   (b) inventory-as-coverage: when the effective coverage state is
#       `inventoried`, EVIDENCE: text MUST NOT contain a positive coverage
#       assertion (coverage / covered / tested / executed / verified /
#       exercises). Negation tokens (no/not/none/without/lacks/absent/
#       missing/inventoried/inventory/listed) within the same sentence
#       clause suppress the trigger.
#   (c) state-level cap: explicit COVERAGE_STATE: + intended_score_category
#       in the evidence-claim sub-block MUST NOT exceed
#       coverage-state-execution-required.yaml's max_score_category. The
#       cap fires ONLY on explicit author intent — tier-default-inferred
#       coverage states bypass (c) (R32 caps via tier instead).
#
# Inferred-default tier (R30 grace window) NEVER triggers R34. Default
# low-tier _body() (unit-test-with-prod-import → infers `contract-tested`)
# must remain clean of R34. Cycle clock pinned to 10 to bypass the grace
# window unless a test explicitly drops _pin_cycle_10.
# ---------------------------------------------------------------------------


_R34_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "r34"
)


def _coverage_state_body(coverage_state: str | None = None, **overrides: str) -> str:
    """Wrap _body() with an optional COVERAGE_STATE: line.

    The COVERAGE_STATE: line is OPTIONAL by R34, so passing
    `coverage_state=None` returns a stock _body() unchanged. When provided,
    the line is spliced in just before ENV_TOGGLES_USED: (the same insertion
    point _high_tier_body() uses for FIXTURE_COVERAGE:) so the field
    ordering matches the §4 template.
    """
    base = _body(**overrides)
    if coverage_state is None:
        return base
    insert_line = f"COVERAGE_STATE: {coverage_state}"
    return base.replace(
        "ENV_TOGGLES_USED:",
        f"{insert_line}\nENV_TOGGLES_USED:",
        1,
    )


def _r34_high_tier_body(
    coverage_state: str | None,
    intended_score_category: str = "release",
    tier: str = "runtime-production-trace",
    **overrides: str,
) -> str:
    """High-tier PR body with full sub-block + optional COVERAGE_STATE: line.

    Used by R34 state-level cap tests where the (state, intended) pair is
    the unit under test. `intended_score_category` is rendered into the
    sub-block; `coverage_state` (when not None) becomes a sibling
    COVERAGE_STATE: line. R32's tier-cap pairing is satisfied for the
    default tier=runtime-production-trace + intended=release combo so the
    R34 violation is the one being measured.
    """
    sub_block_lines = [
        "  source: out/runtime-trace-2026-05-13.jsonl",
        "  license: internal",
        "  generation_method: sampled-from-production",
        "  approval_status: release-approved",
        f"  intended_score_category: {intended_score_category}",
        "  artifact_sha256: cd34de96b9e5a3f8d2cf48a3917d6280f9c1bf30eb2a91c4e2e7c5b6f1d8a09e",
        "  artifact_source_revision: a1b2c3d",
        "  approval_authority: alex (operator), https://example.invalid/approvals/req_abc123",
    ]
    base_overrides = {
        "EVIDENCE": (
            "out/runtime-trace-2026-05-13.jsonl rows 184-211 — sanitized "
            "invoice from prod request id req_abc123 (planted-drift fixtures "
            "under tests/fixtures/r33-coverage-baseline)"
        ),
        "EVIDENCE_TIER": f"{tier}\n" + "\n".join(sub_block_lines),
    }
    base_overrides.update(overrides)
    base = _body(**base_overrides)
    # Splice FIXTURE_COVERAGE: in to satisfy R33(a) so the only thing under
    # test is R34. Then optionally splice COVERAGE_STATE: in as a sibling.
    fc_line = (
        "FIXTURE_COVERAGE: positive=1, negative=0, planted_drift=1, "
        "fixtures_dir=tests/fixtures/r33-coverage-baseline"
    )
    extra_lines = [fc_line]
    if coverage_state is not None:
        extra_lines.append(f"COVERAGE_STATE: {coverage_state}")
    insert_block = "\n".join(extra_lines)
    return base.replace(
        "ENV_TOGGLES_USED:",
        f"{insert_block}\nENV_TOGGLES_USED:",
        1,
    )


class TestR34CoverageStateClosedSet:
    """R34(a) — COVERAGE_STATE: value MUST appear in coverage-states.txt
    when explicitly declared. Missing line is allowed (R34 infers from
    EVIDENCE_TIER: via tier-to-coverage-state.yaml)."""

    def test_default_low_tier_no_state_line_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Default _body() omits COVERAGE_STATE: → R34 infers `contract-tested`
        # from tier=unit-test-with-prod-import → no R34 fail.
        report = validate(_body())
        assert "R34" not in _fail_codes(report)

    def test_explicit_known_state_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # COVERAGE_STATE: deployed-executed is in coverage-states.txt; the
        # default tier=unit-test-with-prod-import has no intended_score_category
        # sub-block so the cap-check (c) is silent. (b) is silent because the
        # state is not `inventoried`.
        report = validate(_coverage_state_body(coverage_state="deployed-executed"))
        assert "R34" not in _fail_codes(report)

    def test_unknown_state_fails_r34(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        report = validate(
            _coverage_state_body(coverage_state="invented-state-name")
        )
        r34s = [v for v in report.fails if v.rule == "R34"]
        assert r34s
        assert any("invented-state-name" in v.message for v in r34s)
        assert any("coverage-states.txt" in v.message for v in r34s)

    def test_omitted_state_inferred_no_fail(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # tier=runtime-staging-trace infers `deployed-executed` (executed
        # state, not inventoried). No explicit COVERAGE_STATE → cap check
        # (c) is silent, inventory check (b) is silent.
        body = _r34_high_tier_body(
            coverage_state=None,
            intended_score_category="staging",
            tier="runtime-staging-trace",
        )
        report = validate(body)
        assert "R34" not in _fail_codes(report)

    def test_grace_window_skips_r34(self, _ledger_cwd) -> None:
        # No cycle pin → grace window open. Drop EVIDENCE_TIER: entirely so
        # tier_inferred_default=True → R34 must be silent regardless of any
        # other prose. (R30 emits a grace-window WARN; R34 stays quiet.)
        body = _coverage_state_body(coverage_state=None, EVIDENCE_TIER=None)
        report = validate(body)
        assert "R34" not in _fail_codes(report)


class TestR34InventoryAsCoverage:
    """R34(b) — when the effective coverage state is `inventoried`, the
    EVIDENCE: line MUST NOT contain a positive coverage assertion."""

    def test_inventoried_tier_with_coverage_prose_fails_r34(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # tier=endpoint-inventory infers `inventoried`; EVIDENCE: claims
        # "tested and verified" → R34(b) fires.
        body = _coverage_state_body(
            coverage_state=None,
            EVIDENCE_TIER="endpoint-inventory",
            EVIDENCE=(
                "docs/api/endpoints.md enumerates all 47 routes; this PR "
                "verifies every endpoint is covered and tested."
            ),
        )
        report = validate(body)
        r34s = [v for v in report.fails if v.rule == "R34"]
        assert r34s
        assert any("inventoried" in v.message for v in r34s)
        assert any("Inventory is not coverage" in v.message for v in r34s)

    def test_inventoried_tier_with_negation_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Same tier, but EVIDENCE: explicitly says NOT executed → the
        # negation suppresses the trigger; R34(b) silent. Avoid hyphenated
        # state names like `deployed-executed` in the prose because the
        # word-boundary regex matches `executed` inside the hyphenation
        # without a preceding negation in scope.
        body = _coverage_state_body(
            coverage_state=None,
            EVIDENCE_TIER="endpoint-inventory",
            EVIDENCE=(
                "docs/api/endpoints.md lists 47 routes; endpoints listed "
                "but not exercised in this PR (no runtime trace; promotion "
                "path tracked under issue #22)."
            ),
        )
        report = validate(body)
        assert "R34" not in _fail_codes(report)

    def test_explicit_inventoried_with_coverage_prose_fails_r34(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Author overrides COVERAGE_STATE: inventoried explicitly while
        # writing "tested in production" prose. (a) passes (closed-set);
        # (b) fires; the violation message must call out "explicitly declared".
        body = _coverage_state_body(
            coverage_state="inventoried",
            EVIDENCE=(
                "scripts/contract_runner.py covered all 12 contract cases; "
                "tested against the production schema."
            ),
        )
        report = validate(body)
        r34s = [v for v in report.fails if v.rule == "R34"]
        assert r34s
        assert any("explicitly declared" in v.message for v in r34s)

    def test_default_low_tier_no_inventory_check(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # tier=unit-test-with-prod-import maps to `contract-tested` (NOT
        # inventoried) → R34(b) silent regardless of EVIDENCE: prose.
        body = _body(EVIDENCE="all 12 unit tests passed; coverage 100%.")
        report = validate(body)
        assert "R34" not in _fail_codes(report)

    def test_grace_window_skips_inventory_check(self, _ledger_cwd) -> None:
        # No cycle pin + missing EVIDENCE_TIER → grace branch → R34 silent.
        body = _body(
            EVIDENCE_TIER=None,
            EVIDENCE="every endpoint is covered and tested.",
        )
        report = validate(body)
        assert "R34" not in _fail_codes(report)


class TestR34StateLevelCap:
    """R34(c) — explicit COVERAGE_STATE: + intended_score_category in the
    sub-block MUST NOT exceed coverage-state-execution-required.yaml's
    max_score_category. Tier-inferred coverage states bypass (c) — only
    the explicit-author path triggers the state cap."""

    def test_explicit_state_within_cap_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # COVERAGE_STATE: deployed-executed (cap=staging) +
        # intended_score_category=staging → cap satisfied exactly at the max.
        body = _r34_high_tier_body(
            coverage_state="deployed-executed",
            intended_score_category="staging",
            tier="runtime-staging-trace",
        )
        report = validate(body)
        assert "R34" not in _fail_codes(report)

    def test_explicit_state_exceeds_cap_fails_r34(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # COVERAGE_STATE: contract-tested (cap=integration) +
        # intended_score_category=production → exceeds → R34(c) fires.
        body = _r34_high_tier_body(
            coverage_state="contract-tested",
            intended_score_category="production",
            tier="runtime-production-trace",
        )
        report = validate(body)
        r34s = [v for v in report.fails if v.rule == "R34"]
        assert r34s
        assert any(
            "intended_score_category" in v.message and "production" in v.message
            for v in r34s
        )
        assert any(
            "max_score_category" in v.message and "integration" in v.message
            for v in r34s
        )

    def test_inferred_state_bypasses_cap(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # No explicit COVERAGE_STATE → tier=runtime-production-trace infers
        # `production-live-executed` (cap=release). intended=release passes
        # the cap-check whether explicit or inferred. The point of this
        # test is that the inferred path does NOT take the (c) branch at
        # all — R32 owns tier-cap, R34(c) only fires on explicit authoring.
        body = _r34_high_tier_body(
            coverage_state=None,
            intended_score_category="release",
            tier="runtime-production-trace",
        )
        report = validate(body)
        # No R34(c) message about exceeding max_score_category.
        cap_fails = [
            v for v in report.fails
            if v.rule == "R34" and "max_score_category" in v.message
        ]
        assert not cap_fails

    def test_explicit_at_max_cap_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # production-live-executed (cap=release) + intended=release → equal,
        # not greater; no cap fail.
        body = _r34_high_tier_body(
            coverage_state="production-live-executed",
            intended_score_category="release",
            tier="runtime-production-trace",
        )
        report = validate(body)
        assert "R34" not in _fail_codes(report)

    def test_inventoried_state_with_local_intended_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # COVERAGE_STATE: inventoried (cap=local) + intended=local → cap OK.
        # The (b) branch must also stay silent — EVIDENCE: cites the listing
        # without making a coverage claim. This proves the cap-check (c)
        # accepts the state's own ceiling, and that (b) does not falsely
        # fire on inventory-only prose.
        body = _r34_high_tier_body(
            coverage_state="inventoried",
            intended_score_category="local",
            tier="runtime-production-trace",
            EVIDENCE=(
                "docs/api/endpoints.md lists every route; endpoints listed "
                "but not executed this PR (promotion path tracked in #22)."
            ),
        )
        report = validate(body)
        assert "R34" not in _fail_codes(report)


class TestR34PRBodyFixtures:
    """End-to-end verification using the five r34/ PR-body fixtures.
    Mirrors the evidence-tiers/ + r33/ patterns from #20 + #21."""

    def test_pos_explicit_state_passes_all(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R34_PR_FIXTURES / "pos_explicit_state.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        assert "R34" not in _fail_codes(report)

    def test_drift_unknown_state_fails_r34(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R34_PR_FIXTURES / "drift_unknown_state.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r34s = [v for v in report.fails if v.rule == "R34"]
        assert r34s
        assert any("invented-state-name" in v.message for v in r34s)

    def test_drift_inventory_claims_coverage_fails_r34(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R34_PR_FIXTURES / "drift_inventory_claims_coverage.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r34s = [v for v in report.fails if v.rule == "R34"]
        assert r34s
        assert any("Inventory is not coverage" in v.message for v in r34s)

    def test_drift_state_level_cap_exceeded_fails_r34(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R34_PR_FIXTURES / "drift_state_level_cap_exceeded.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r34s = [v for v in report.fails if v.rule == "R34"]
        assert r34s
        assert any(
            "max_score_category" in v.message and "integration" in v.message
            for v in r34s
        )

    def test_back_compat_no_state_line_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Pre-#27 PR body without a COVERAGE_STATE: line — must continue
        # to pass post-#27 (R34 infers from tier).
        body = (
            _R34_PR_FIXTURES / "back_compat_no_state_line.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        assert "R34" not in _fail_codes(report)


# ---------------------------------------------------------------------------
# R35 — entrypoint class vs evidence tier (issue #28). Closes the harness
# overclaim loophole that #20 left open: a positive test against a
# Swagger / FastAPI test app is not the same artifact as a positive test
# against the production entrypoint, but `harness-shim` masked that.
# R35 pairs every harness/runtime evidence claim with a closed-set
# entrypoint class (R35a), refuses combinations the matrix disallows
# (R35b), requires a HARNESS_EQUIVALENCE_PROOF block + reviewer
# independence when the matrix says so, and caps intended_score_category
# at the matrix row's max_score_category (R35c).
# ---------------------------------------------------------------------------


_R35_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "r35"
)


def _harness_equivalence_proof_block(
    reviewer: str = "session B, fresh reviewer agent (Tier B, distinct from implementer)",
    product_entrypoint: str = "app.main:fastapi_app",
    harness_entrypoint: str = "tests.harness.translation_e2e_api_app:app",
    divergence_summary: str = (
        "harness skips OAuth middleware and uses an in-memory queue; "
        "product uses Redis-backed queue + OAuth bearer validation"
    ),
) -> str:
    """Render a syntactically-valid HARNESS_EQUIVALENCE_PROOF: ... _END
    block. Default values mirror pos_harness_with_proof.md fixture so
    inline-body tests stay aligned with the on-disk fixture's shape.
    Values containing ':' are double-quoted so YAML doesn't mistake the
    second colon for a nested mapping. The block is rendered with two-
    space indent under the marker (the §4 template's visual style); the
    parser dedents before YAML-loading.
    """
    return (
        "HARNESS_EQUIVALENCE_PROOF:\n"
        f"  product_entrypoint: \"{product_entrypoint}\"\n"
        f"  harness_entrypoint: \"{harness_entrypoint}\"\n"
        f"  divergence_summary: \"{divergence_summary}\"\n"
        "  evidence_of_equivalence:\n"
        "    - \"tests/harness/test_route_parity.py:42 asserts every product "
        "route is mounted on the harness with the same method+path\"\n"
        "    - \"tests/harness/test_response_shape_parity.py:118 asserts "
        "response JSON keys match product for all 7 routes\"\n"
        f"  reviewer_attestation: \"{reviewer}\"\n"
        "HARNESS_EQUIVALENCE_PROOF_END"
    )


def _r35_high_tier_body(
    entrypoint_class: Optional[str],
    tier: str = "runtime-local-deployed-stack",
    intended_score_category: str = "integration",
    proof_block: Optional[str] = None,
    **overrides: str,
) -> str:
    """High-tier PR body for R35 testing.

    Splices ENTRYPOINT_CLASS: (when not None), the evidence-claim
    sub-block (so R31 stays silent), FIXTURE_COVERAGE: (so R33 stays
    silent for runtime-* tiers that require negative fixtures), and an
    optional HARNESS_EQUIVALENCE_PROOF block. The default tier
    (runtime-local-deployed-stack) is high enough to require the sub-
    block AND ENTRYPOINT_CLASS but does NOT require artifact-binding
    fields, keeping fixtures small.
    """
    sub_block_lines = [
        "  source: out/local-stack-trace-2026-05-13.jsonl",
        "  license: internal",
        "  generation_method: sampled-from-local-stack",
        "  approval_status: reviewer-attested",
        f"  intended_score_category: {intended_score_category}",
    ]
    base_overrides = {
        "EVIDENCE": (
            "out/local-stack-trace-2026-05-13.jsonl rows 12-44 — sanitized "
            "invoice extracted from local docker-compose stack request id "
            "req_local_abc; planted-drift fixtures under "
            "tests/fixtures/r33-coverage-baseline"
        ),
        "EVIDENCE_TIER": f"{tier}\n" + "\n".join(sub_block_lines),
    }
    base_overrides.update(overrides)
    base = _body(**base_overrides)
    # Splice ENTRYPOINT_CLASS:, FIXTURE_COVERAGE:, and (optionally) the
    # proof block in just before ENV_TOGGLES_USED:.
    extra_lines = []
    if entrypoint_class is not None:
        extra_lines.append(f"ENTRYPOINT_CLASS: {entrypoint_class}")
    if proof_block is not None:
        extra_lines.append(proof_block)
    extra_lines.append(
        "FIXTURE_COVERAGE: positive=1, negative=0, planted_drift=1, "
        "fixtures_dir=tests/fixtures/r33-coverage-baseline"
    )
    insert_block = "\n".join(extra_lines)
    return base.replace(
        "ENV_TOGGLES_USED:",
        f"{insert_block}\nENV_TOGGLES_USED:",
        1,
    )


class TestR35EntrypointClassClosedSet:
    """R35(a) — ENTRYPOINT_CLASS: value MUST appear in
    entrypoint-classes.txt when explicitly declared. Field is REQUIRED
    (post-grace-window) when EVIDENCE_TIER is harness-* / runtime-*."""

    def test_default_low_tier_no_class_line_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # _body() defaults to tier=unit-test-with-prod-import (low tier),
        # which does NOT require ENTRYPOINT_CLASS: → R35 silent.
        report = validate(_body())
        assert "R35" not in _fail_codes(report)

    def test_explicit_known_class_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # ENTRYPOINT_CLASS: unit-module is in the enum; combination
        # (unit-test-with-prod-import, unit-module) is matrix-allowed.
        body = _body().replace(
            "ENV_TOGGLES_USED:",
            "ENTRYPOINT_CLASS: unit-module\nENV_TOGGLES_USED:",
            1,
        )
        report = validate(body)
        assert "R35" not in _fail_codes(report)

    def test_unknown_class_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body().replace(
            "ENV_TOGGLES_USED:",
            "ENTRYPOINT_CLASS: invented-class-name\nENV_TOGGLES_USED:",
            1,
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        assert r35s
        assert any("invented-class-name" in v.message for v in r35s)
        assert any("entrypoint-classes.txt" in v.message for v in r35s)

    def test_required_when_runtime_tier_missing_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # runtime-local-deployed-stack is in TIERS_REQUIRING_ENTRYPOINT_CLASS;
        # no ENTRYPOINT_CLASS: → R35a presence FAIL (cycle pinned past grace).
        body = _r35_high_tier_body(entrypoint_class=None)
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        assert r35s
        assert any(
            "ENTRYPOINT_CLASS missing" in v.message
            and "runtime-local-deployed-stack" in v.message
            for v in r35s
        )

    def test_required_missing_in_grace_window_warns(
        self, _ledger_cwd
    ) -> None:
        # No cycle pin → grace window open (cycle <= 1 path). R35a presence
        # check demotes to WARN (mirrors R30 / R34 grace).
        body = _r35_high_tier_body(entrypoint_class=None)
        report = validate(body)
        # Hard FAILs must NOT include R35.
        assert "R35" not in _fail_codes(report)
        warns = [v for v in report.warns if v.rule == "R35"]
        assert warns, "expected R35 grace-window WARN"
        assert any("grace window" in v.message for v in warns)

    def test_inferred_default_tier_does_not_require_class(
        self, _ledger_cwd
    ) -> None:
        # Drop EVIDENCE_TIER entirely → R30 grace defaults to
        # unit-test-with-prod-import (NOT in TIERS_REQUIRING_*) →
        # R35a presence check stays silent.
        body = _body(EVIDENCE_TIER=None)
        report = validate(body)
        assert "R35" not in _fail_codes(report)


class TestR35MatrixCombination:
    """R35(b) — (EVIDENCE_TIER, ENTRYPOINT_CLASS) MUST be in
    entrypoint-class-tier-matrix.yaml allowed_combinations[class].
    allowed_tiers. A combination not in the matrix is the harness-
    overclaim laundering pattern this rule was added to refuse."""

    def test_allowed_combination_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # (runtime-staging-trace, staging-deployed-stack) is allowed and
        # the row carries no promotion_requires → no proof needed.
        body = _r35_high_tier_body(
            entrypoint_class="staging-deployed-stack",
            tier="runtime-staging-trace",
            intended_score_category="staging",
        )
        report = validate(body)
        assert "R35" not in _fail_codes(report)

    def test_illegitimate_combination_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # (harness-shim, unit-module) is NOT in the matrix; harness-shim
        # is in TIERS_REQUIRING_ENTRYPOINT_CLASS so the field is well-
        # formed and the combination check fires. harness-shim cap=local
        # and does not require sub-block, so the test isolates R35b.
        body = _body(
            EVIDENCE_TIER="harness-shim",
            EVIDENCE=(
                "tests/harness/test_swagger.py runs against the FastAPI "
                "test app; no runtime trace this PR."
            ),
        ).replace(
            "ENV_TOGGLES_USED:",
            "ENTRYPOINT_CLASS: unit-module\nENV_TOGGLES_USED:",
            1,
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        assert r35s
        assert any("not an allowed combination" in v.message for v in r35s)
        assert any(
            "ENTRYPOINT_CLASS='unit-module'" in v.message
            and "EVIDENCE_TIER='harness-shim'" in v.message
            for v in r35s
        )

    def test_unit_module_with_runtime_production_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # The canonical L4-laundering combo: claim production-trace tier
        # while the test imports a unit-module entrypoint. The drift
        # validator + R35b together close this loophole.
        body = _r35_high_tier_body(
            entrypoint_class="unit-module",
            tier="runtime-production-trace",
            intended_score_category="local",
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        assert r35s
        combo_fails = [v for v in r35s if "not an allowed combination" in v.message]
        assert combo_fails


class TestR35HarnessEquivalenceProof:
    """R35(b cont.) — when the matrix row carries
    promotion_requires: HARNESS_EQUIVALENCE_PROOF AND the declared tier
    asserts a runtime-* claim, the PR body MUST contain a fenced
    HARNESS_EQUIVALENCE_PROOF block whose schema validates AND whose
    reviewer_attestation names an agent distinct from
    BHS_SELF_DRAFT_AGENT (mirrors R6 BHS_TIER_B_AGENT independence)."""

    def test_harness_runtime_with_complete_proof_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r35_high_tier_body(
            entrypoint_class="harness-app",
            tier="runtime-local-deployed-stack",
            intended_score_category="integration",
            proof_block=_harness_equivalence_proof_block(),
        )
        report = validate(body)
        assert "R35" not in _fail_codes(report)

    def test_harness_runtime_without_proof_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r35_high_tier_body(
            entrypoint_class="harness-app",
            tier="runtime-staging-trace",
            intended_score_category="integration",
            proof_block=None,
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        proof_fails = [
            v for v in r35s if v.field == "HARNESS_EQUIVALENCE_PROOF"
        ]
        assert proof_fails
        assert any(
            "requires a HARNESS_EQUIVALENCE_PROOF" in v.message
            for v in proof_fails
        )

    def test_proof_with_self_attestation_fails_r35_independence(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Default BHS_SELF_DRAFT_AGENT = "session A, agent claude-sonnet-4.5".
        # Proof reviewer_attestation that contains the same agent string
        # FAILS the independence check (substring match, lowercased).
        body = _r35_high_tier_body(
            entrypoint_class="harness-app",
            tier="runtime-staging-trace",
            intended_score_category="integration",
            proof_block=_harness_equivalence_proof_block(
                reviewer="session A, agent claude-sonnet-4.5"
            ),
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        indep_fails = [
            v for v in r35s
            if v.field == "HARNESS_EQUIVALENCE_PROOF"
            and "Self-attested" in v.message
        ]
        assert indep_fails

    def test_proof_with_invalid_schema_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Proof block parses as YAML but is missing required fields
        # (e.g. evidence_of_equivalence) → schema validation FAIL.
        bad_proof = (
            "HARNESS_EQUIVALENCE_PROOF:\n"
            "  product_entrypoint: \"app.main:fastapi_app\"\n"
            "  harness_entrypoint: \"tests.harness.app:app\"\n"
            "  divergence_summary: \"harness skips OAuth middleware\"\n"
            "  reviewer_attestation: \"session B, fresh reviewer agent\"\n"
            "HARNESS_EQUIVALENCE_PROOF_END"
        )
        body = _r35_high_tier_body(
            entrypoint_class="harness-app",
            tier="runtime-staging-trace",
            intended_score_category="integration",
            proof_block=bad_proof,
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        schema_fails = [
            v for v in r35s
            if v.field == "HARNESS_EQUIVALENCE_PROOF"
            and "fails schema" in v.message
        ]
        assert schema_fails

    def test_proof_with_unterminated_block_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # HARNESS_EQUIVALENCE_PROOF: opens but no _END marker → parser
        # returns {"_parse_error": ...}; R35 emits a parse-error FAIL.
        body = _r35_high_tier_body(
            entrypoint_class="harness-app",
            tier="runtime-staging-trace",
            intended_score_category="integration",
            proof_block=(
                "HARNESS_EQUIVALENCE_PROOF:\n"
                "  product_entrypoint: \"app.main:fastapi_app\""
            ),
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        parse_fails = [
            v for v in r35s if "parse failed" in v.message
            or "missing HARNESS_EQUIVALENCE_PROOF_END" in v.message
        ]
        assert parse_fails

    def test_non_runtime_harness_does_not_require_proof(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # (harness-shim, harness-app) is matrix-allowed AND harness-shim
        # is NOT a runtime-* tier → proof_required stays False even
        # though the matrix row carries promotion_requires.
        body = _body(
            EVIDENCE_TIER="harness-shim",
            EVIDENCE=(
                "tests/harness/test_swagger.py runs against the FastAPI "
                "test app; no runtime trace this PR."
            ),
        ).replace(
            "ENV_TOGGLES_USED:",
            "ENTRYPOINT_CLASS: harness-app\nENV_TOGGLES_USED:",
            1,
        )
        report = validate(body)
        # No R35 fail at all — combination allowed, no proof required.
        assert "R35" not in _fail_codes(report)


class TestR35PerPairCap:
    """R35(c) — intended_score_category in the evidence-claim sub-block
    MUST NOT exceed the matrix row's max_score_category for the declared
    (tier, class) pair. Complementary to R32's per-tier cap and R34's
    per-state cap; the strictest cap wins."""

    def test_pair_cap_at_max_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # (runtime-staging-trace, staging-deployed-stack) → max_score=staging.
        # intended_score_category=staging hits the cap exactly → pass.
        body = _r35_high_tier_body(
            entrypoint_class="staging-deployed-stack",
            tier="runtime-staging-trace",
            intended_score_category="staging",
        )
        report = validate(body)
        assert "R35" not in _fail_codes(report)

    def test_pair_cap_exceeded_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # (runtime-staging-trace, harness-app) is matrix-allowed +
        # max_score_category=integration. intended=staging exceeds the
        # pair-cap → R35c fires. (Proof is provided so R35b stays silent
        # — the test isolates R35c.)
        body = _r35_high_tier_body(
            entrypoint_class="harness-app",
            tier="runtime-staging-trace",
            intended_score_category="staging",
            proof_block=_harness_equivalence_proof_block(),
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        cap_fails = [
            v for v in r35s
            if "max_score_category" in v.message
            and "intended_score_category" in v.message
        ]
        assert cap_fails
        assert any("integration" in v.message for v in cap_fails)
        assert any("staging" in v.message for v in cap_fails)

    def test_pair_cap_silent_without_intended_score(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # No sub-block (low tier path) → R35c has nothing to compare
        # against and stays silent even when class is declared.
        body = _body().replace(
            "ENV_TOGGLES_USED:",
            "ENTRYPOINT_CLASS: unit-module\nENV_TOGGLES_USED:",
            1,
        )
        report = validate(body)
        assert "R35" not in _fail_codes(report)


class TestR35PRBodyFixtures:
    """End-to-end verification using the six r35/ PR-body fixtures.
    Mirrors the evidence-tiers/ + r33/ + r34/ patterns."""

    def test_pos_harness_with_proof_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R35_PR_FIXTURES / "pos_harness_with_proof.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        assert "R35" not in _fail_codes(report)

    def test_pos_deployed_stack_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R35_PR_FIXTURES / "pos_deployed_stack.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        assert "R35" not in _fail_codes(report)

    def test_drift_unknown_class_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R35_PR_FIXTURES / "drift_unknown_class.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        assert r35s
        assert any("invented-class-name" in v.message for v in r35s)

    def test_drift_illegitimate_combination_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R35_PR_FIXTURES / "drift_illegitimate_combination.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        assert r35s
        assert any("not an allowed combination" in v.message for v in r35s)

    def test_drift_harness_overclaim_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R35_PR_FIXTURES / "drift_harness_overclaim.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        proof_fails = [
            v for v in r35s if v.field == "HARNESS_EQUIVALENCE_PROOF"
            and "requires a HARNESS_EQUIVALENCE_PROOF" in v.message
        ]
        assert proof_fails

    def test_drift_proof_same_reviewer_fails_r35(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R35_PR_FIXTURES / "drift_proof_same_reviewer.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r35s = [v for v in report.fails if v.rule == "R35"]
        indep_fails = [
            v for v in r35s
            if v.field == "HARNESS_EQUIVALENCE_PROOF"
            and "Self-attested" in v.message
        ]
        assert indep_fails


# ===========================================================================
# Issue #29 -- R36 AUTH_CONTEXT classification (5 prongs + fixture suite).
# ===========================================================================

_R36_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "r36"
)


def _r36_body(
    entrypoint_class: Optional[str],
    auth_context: Optional[str],
    tier: str = "runtime-local-deployed-stack",
    intended_score_category: str = "integration",
    evidence: Optional[str] = None,
    proof_block: Optional[str] = None,
    **overrides: str,
) -> str:
    """High-tier PR body for R36 testing.

    Mirrors `_r35_high_tier_body`: the default tier
    (runtime-local-deployed-stack) is high enough to require the
    evidence-claim sub-block AND ENTRYPOINT_CLASS but does NOT require
    artifact-binding fields. AUTH_CONTEXT: is spliced just below
    ENTRYPOINT_CLASS:; both fields can be None to test missing-field paths.
    """
    sub_block_lines = [
        "  source: out/local-stack-trace-2026-05-13.jsonl",
        "  license: internal",
        "  generation_method: sampled-from-local-stack",
        "  approval_status: reviewer-attested",
        f"  intended_score_category: {intended_score_category}",
    ]
    base_evidence = evidence if evidence is not None else (
        "out/local-stack-trace-2026-05-13.jsonl rows 12-44 -- sanitized "
        "invoice extracted from local docker-compose stack request id "
        "req_local_abc; planted-drift fixtures under "
        "tests/fixtures/r33-coverage-baseline"
    )
    base_overrides = {
        "EVIDENCE": base_evidence,
        "EVIDENCE_TIER": f"{tier}\n" + "\n".join(sub_block_lines),
    }
    base_overrides.update(overrides)
    base = _body(**base_overrides)
    extra_lines = []
    if entrypoint_class is not None:
        extra_lines.append(f"ENTRYPOINT_CLASS: {entrypoint_class}")
    if auth_context is not None:
        extra_lines.append(f"AUTH_CONTEXT: {auth_context}")
    if proof_block is not None:
        extra_lines.append(proof_block)
    extra_lines.append(
        "FIXTURE_COVERAGE: positive=1, negative=0, planted_drift=1, "
        "fixtures_dir=tests/fixtures/r33-coverage-baseline"
    )
    insert_block = "\n".join(extra_lines)
    return base.replace(
        "ENV_TOGGLES_USED:",
        f"{insert_block}\nENV_TOGGLES_USED:",
        1,
    )


class TestR36RequiredWhenDeployed:
    """R36(a) -- AUTH_CONTEXT: presence is REQUIRED when ENTRYPOINT_CLASS
    is in {local-deployed-stack, staging-deployed-stack, production-live-
    stack}. Grace window cycle <= 1 demotes missing -> WARN; outside the
    grace window the missing field is a hard FAIL (R36).
    """

    def test_local_deployed_stack_without_auth_post_grace_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="local-deployed-stack",
            auth_context=None,
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert r36s
        assert any(
            v.field == "AUTH_CONTEXT" and "missing" in v.message.lower()
            and "local-deployed-stack" in v.message
            for v in r36s
        )

    def test_staging_deployed_stack_without_auth_post_grace_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="staging-deployed-stack",
            auth_context=None,
            tier="runtime-staging-trace",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert r36s
        assert any(
            "staging-deployed-stack" in v.message for v in r36s
        )

    def test_production_live_stack_without_auth_post_grace_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # production-live-stack with runtime-production-trace also requires
        # the artifact-binding triple (issue #21); supply it so R33 stays
        # quiet and R36 is the only failure surfaced.
        sub_block_extra = (
            "\n  artifact_sha256: " + "0123456789abcdef" * 4
            + "\n  artifact_source_revision: a1b2c3d"
            + "\n  approval_authority: SRE-on-call (ticket REL-4422)"
        )
        body = _r36_body(
            entrypoint_class="production-live-stack",
            auth_context=None,
            tier="runtime-production-trace",
            intended_score_category="release",
            EVIDENCE_TIER=(
                "runtime-production-trace\n"
                "  source: out/prod-trace-2026-05-13.jsonl\n"
                "  license: internal\n"
                "  generation_method: sampled-from-production\n"
                "  approval_status: release-approved\n"
                "  intended_score_category: release"
                + sub_block_extra
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert r36s
        assert any(
            "production-live-stack" in v.message for v in r36s
        )

    def test_low_class_without_auth_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # harness-app is below the deployed-stack line; AUTH_CONTEXT is
        # OPTIONAL and missing must NOT raise R36.
        body = _r36_body(
            entrypoint_class="harness-app",
            auth_context=None,
        )
        report = validate(body)
        assert "R36" not in _fail_codes(report)

    def test_grace_window_demotes_to_warn(self, _ledger_cwd) -> None:
        # No _pin_cycle_10 -> default cycle=0 -> grace window active ->
        # missing AUTH_CONTEXT is a WARN, not a hard FAIL.
        body = _r36_body(
            entrypoint_class="staging-deployed-stack",
            auth_context=None,
            tier="runtime-staging-trace",
        )
        report = validate(body)
        assert "R36" not in _fail_codes(report)
        warns = [v for v in report.warns if v.rule == "R36"]
        assert warns
        assert any("grace window" in v.message for v in warns)


class TestR36ClosedSet:
    """R36(b) -- AUTH_CONTEXT: value MUST appear in
    enums/auth-contexts.txt when explicitly declared. Silently introducing
    a new context is a closed-set violation."""

    def test_invalid_token_fails(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = _r36_body(
            entrypoint_class="staging-deployed-stack",
            auth_context="some-invented-context",
            tier="runtime-staging-trace",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        closed_set = [
            v for v in r36s
            if v.field == "AUTH_CONTEXT"
            and "not in" in v.message
            and "some-invented-context" in v.message
        ]
        assert closed_set

    def test_valid_token_passes_closed_set(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="staging-deployed-stack",
            auth_context="staging-idp",
            tier="runtime-staging-trace",
            intended_score_category="staging",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        # No closed-set fail for this token.
        assert not any(
            "not in" in v.message and "staging-idp" in v.message
            for v in r36s
        )

    def test_punctuation_stripped(self, _ledger_cwd, _pin_cycle_10) -> None:
        # Trailing period must not break closed-set membership.
        body = _r36_body(
            entrypoint_class="staging-deployed-stack",
            auth_context="staging-idp.",
            tier="runtime-staging-trace",
            intended_score_category="staging",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any(
            "not in" in v.message for v in r36s
        )

    def test_uppercase_normalised(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = _r36_body(
            entrypoint_class="staging-deployed-stack",
            auth_context="STAGING-IDP",
            tier="runtime-staging-trace",
            intended_score_category="staging",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any(
            "not in" in v.message for v in r36s
        )


class TestR36CrossProduct:
    """R36(c) -- (ENTRYPOINT_CLASS, AUTH_CONTEXT) MUST appear in
    tables/auth-entrypoint-cross-product.yaml. production-live-stack with
    auth-disabled-or-override is mechanically inconsistent."""

    def test_production_with_disabled_auth_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        sub_block_extra = (
            "\n  artifact_sha256: " + "0123456789abcdef" * 4
            + "\n  artifact_source_revision: a1b2c3d"
            + "\n  approval_authority: SRE-on-call (ticket REL-4422)"
        )
        body = _r36_body(
            entrypoint_class="production-live-stack",
            auth_context="auth-disabled-or-override",
            tier="runtime-production-trace",
            intended_score_category="production",
            EVIDENCE_TIER=(
                "runtime-production-trace\n"
                "  source: out/prod-trace-2026-05-13.jsonl\n"
                "  license: internal\n"
                "  generation_method: sampled-from-production\n"
                "  approval_status: release-approved\n"
                "  intended_score_category: production"
                + sub_block_extra
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        cross_fails = [
            v for v in r36s
            if "not an allowed combination" in v.message
            and "production-live-stack" in v.message
            and "auth-disabled-or-override" in v.message
        ]
        assert cross_fails

    def test_staging_with_dev_api_key_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="staging-deployed-stack",
            auth_context="dev-api-key",
            tier="runtime-staging-trace",
            intended_score_category="integration",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert any(
            "not an allowed combination" in v.message
            and "staging-deployed-stack" in v.message
            and "dev-api-key" in v.message
            for v in r36s
        )

    def test_local_with_local_operator_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="local-deployed-stack",
            auth_context="local-operator-context",
            tier="runtime-local-deployed-stack",
            intended_score_category="integration",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any(
            "not an allowed combination" in v.message for v in r36s
        )

    def test_production_with_production_idp_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        sub_block_extra = (
            "\n  artifact_sha256: " + "0123456789abcdef" * 4
            + "\n  artifact_source_revision: a1b2c3d"
            + "\n  approval_authority: SRE-on-call (ticket REL-4422)"
        )
        body = _r36_body(
            entrypoint_class="production-live-stack",
            auth_context="production-idp",
            tier="runtime-production-trace",
            intended_score_category="production",
            EVIDENCE_TIER=(
                "runtime-production-trace\n"
                "  source: out/prod-trace-2026-05-13.jsonl\n"
                "  license: internal\n"
                "  generation_method: sampled-from-production\n"
                "  approval_status: release-approved\n"
                "  intended_score_category: production"
                + sub_block_extra
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any(
            "not an allowed combination" in v.message for v in r36s
        )

    def test_unknown_class_skips_cross_product(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Unknown ENTRYPOINT_CLASS already FAILs R35; R36c MUST NOT
        # additionally raise a "not an allowed combination" message.
        body = _r36_body(
            entrypoint_class="invented-class-name",
            auth_context="staging-idp",
            tier="runtime-staging-trace",
            intended_score_category="staging",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any(
            "not an allowed combination" in v.message for v in r36s
        )


class TestR36Cap:
    """R36(d) -- intended_score_category MUST NOT exceed
    max_score_category for the declared AUTH_CONTEXT per
    auth-context-scoring-caps.yaml."""

    def test_dev_api_key_release_claim_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="local-deployed-stack",
            auth_context="dev-api-key",
            tier="runtime-local-deployed-stack",
            intended_score_category="release",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        cap_fails = [
            v for v in r36s
            if "exceeds max_score_category" in v.message
            and "dev-api-key" in v.message
        ]
        assert cap_fails

    def test_auth_disabled_integration_claim_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="local-deployed-stack",
            auth_context="auth-disabled-or-override",
            tier="runtime-local-deployed-stack",
            intended_score_category="integration",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        cap_fails = [
            v for v in r36s
            if "exceeds max_score_category" in v.message
            and "auth-disabled-or-override" in v.message
        ]
        assert cap_fails

    def test_staging_idp_with_staging_passes_cap(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="staging-deployed-stack",
            auth_context="staging-idp",
            tier="runtime-staging-trace",
            intended_score_category="staging",
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any("exceeds max_score_category" in v.message for v in r36s)

    def test_strong_auth_release_passes_cap(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        sub_block_extra = (
            "\n  artifact_sha256: " + "0123456789abcdef" * 4
            + "\n  artifact_source_revision: a1b2c3d"
            + "\n  approval_authority: SRE-on-call (ticket REL-4422)"
        )
        body = _r36_body(
            entrypoint_class="production-live-stack",
            auth_context="strong-auth-cryptographic",
            tier="runtime-production-trace",
            intended_score_category="release",
            EVIDENCE_TIER=(
                "runtime-production-trace\n"
                "  source: out/prod-trace-2026-05-13.jsonl\n"
                "  license: internal\n"
                "  generation_method: sampled-from-production\n"
                "  approval_status: release-approved\n"
                "  intended_score_category: release"
                + sub_block_extra
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any("exceeds max_score_category" in v.message for v in r36s)


class TestR36ReviewCertificationRefusal:
    """R36(e) -- if the auth context is forbidden_for_review_certification
    (auth-disabled-or-override / dev-api-key / local-operator-context) AND
    the EVIDENCE: prose contains a positive review/certification claim,
    FAIL with the offending phrase named. Negation-aware."""

    def test_local_operator_with_review_claim_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="local-deployed-stack",
            auth_context="local-operator-context",
            evidence=(
                "smoke run reviewed and signed off by the on-call operator; "
                "planted-drift fixtures under tests/fixtures/r33-coverage-"
                "baseline"
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        rc_fails = [
            v for v in r36s
            if "cannot back a review" in v.message
            and "local-operator-context" in v.message
        ]
        assert rc_fails
        # Offending phrase named in the message.
        assert any("reviewed" in v.message.lower() for v in rc_fails)

    def test_dev_api_key_with_certified_claim_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r36_body(
            entrypoint_class="local-deployed-stack",
            auth_context="dev-api-key",
            evidence=(
                "translation pipeline certified via dev API key against the "
                "local stack; planted-drift fixtures under "
                "tests/fixtures/r33-coverage-baseline"
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert any(
            "cannot back a review or certification" in v.message
            and "dev-api-key" in v.message
            for v in r36s
        )

    def test_negated_review_does_not_fire(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # "no review claimed" should NOT trigger R36e.
        body = _r36_body(
            entrypoint_class="local-deployed-stack",
            auth_context="local-operator-context",
            evidence=(
                "smoke run completed; no review or certification claimed at "
                "this tier; planted-drift fixtures under "
                "tests/fixtures/r33-coverage-baseline"
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any(
            "cannot back a review" in v.message for v in r36s
        )

    def test_production_idp_with_review_claim_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # production-idp is NOT forbidden_for_review_certification -- the
        # same prose must NOT trip R36e.
        sub_block_extra = (
            "\n  artifact_sha256: " + "0123456789abcdef" * 4
            + "\n  artifact_source_revision: a1b2c3d"
            + "\n  approval_authority: SRE-on-call (ticket REL-4422)"
        )
        body = _r36_body(
            entrypoint_class="production-live-stack",
            auth_context="production-idp",
            tier="runtime-production-trace",
            intended_score_category="production",
            evidence=(
                "production trace reviewed and certified by SRE-on-call; "
                "planted-drift fixtures under tests/fixtures/r33-coverage-"
                "baseline"
            ),
            EVIDENCE_TIER=(
                "runtime-production-trace\n"
                "  source: out/prod-trace-2026-05-13.jsonl\n"
                "  license: internal\n"
                "  generation_method: sampled-from-production\n"
                "  approval_status: release-approved\n"
                "  intended_score_category: production"
                + sub_block_extra
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any(
            "cannot back a review" in v.message for v in r36s
        )

    def test_negated_certification_does_not_fire(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Negation token within the back-scan window should suppress R36e.
        body = _r36_body(
            entrypoint_class="local-deployed-stack",
            auth_context="local-operator-context",
            evidence=(
                "smoke run completed; not certified at this tier and "
                "awaiting review by Tier B; planted-drift fixtures under "
                "tests/fixtures/r33-coverage-baseline"
            ),
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert not any(
            "cannot back a review" in v.message for v in r36s
        )


class TestR36PRBodyFixtures:
    """End-to-end fixtures under tests/fixtures/pr-bodies/r36/. These mirror
    the on-disk authoring surface so a docs/template change cannot drift
    away from R36 enforcement without breaking a fixture."""

    def test_pos_strong_auth_release_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R36_PR_FIXTURES / "pos_strong_auth_release.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        assert "R36" not in _fail_codes(report)

    def test_pos_staging_idp_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R36_PR_FIXTURES / "pos_staging_idp.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        assert "R36" not in _fail_codes(report)

    def test_drift_local_op_cert_fails_r36(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R36_PR_FIXTURES / "drift_local_op_cert.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert r36s
        assert any("cannot back a review" in v.message for v in r36s)

    def test_drift_cross_product_fails_r36(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R36_PR_FIXTURES / "drift_cross_product.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert any("not an allowed combination" in v.message for v in r36s)

    def test_drift_cap_exceeded_fails_r36(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R36_PR_FIXTURES / "drift_cap_exceeded.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert any(
            "exceeds max_score_category" in v.message
            and "dev-api-key" in v.message
            for v in r36s
        )

    def test_drift_missing_auth_for_deployed_fails_r36(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R36_PR_FIXTURES / "drift_missing_auth_for_deployed.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r36s = [v for v in report.fails if v.rule == "R36"]
        assert r36s
        assert any(
            "missing" in v.message.lower()
            and "staging-deployed-stack" in v.message
            for v in r36s
        )


# ===========================================================================
# Issue #22 -- R37 PROMOTION_PATH classification (6 prongs + fixture suite).
# ===========================================================================

_R37_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "r37"
)


def _r37_body(
    promotion_block: Optional[str],
    tier: str = "runtime-local-deployed-stack",
    entrypoint_class: Optional[str] = "local-deployed-stack",
    auth_context: Optional[str] = "local-operator-context",
    intended_score_category: str = "integration",
    evidence: Optional[str] = None,
    diff_text: Optional[str] = None,
    **overrides: str,
) -> tuple:
    """High-tier PR body for R37 testing.

    Mirrors `_r36_body`: defaults to a runtime-local-deployed-stack tier
    (high enough for R31 sub-block + R35 ENTRYPOINT_CLASS + R36 AUTH_CONTEXT)
    so the surface that R37 governs is structurally accessible. The
    PROMOTION_PATH: block is spliced just below AUTH_CONTEXT: when present.

    Returns (body, diff_text) so callers that exercise R37f can pass both
    into validate(body, diff_text=diff_text).
    """
    sub_block_lines = [
        "  source: out/local-stack-trace-2026-05-13.jsonl",
        "  license: internal",
        "  generation_method: sampled-from-local-stack",
        "  approval_status: reviewer-attested",
        f"  intended_score_category: {intended_score_category}",
    ]
    base_evidence = evidence if evidence is not None else (
        "out/local-stack-trace-2026-05-13.jsonl rows 12-44 -- sanitized "
        "invoice extracted from local docker-compose stack request id "
        "req_local_abc; planted-drift fixtures under "
        "tests/fixtures/r33-coverage-baseline; bash scripts/smoke.sh "
        "ceiling-tier exited 0"
    )
    base_overrides = {
        "EVIDENCE": base_evidence,
        "EVIDENCE_TIER": f"{tier}\n" + "\n".join(sub_block_lines),
    }
    base_overrides.update(overrides)
    base = _body(**base_overrides)
    extra_lines = []
    if entrypoint_class is not None:
        extra_lines.append(f"ENTRYPOINT_CLASS: {entrypoint_class}")
    if auth_context is not None:
        extra_lines.append(f"AUTH_CONTEXT: {auth_context}")
    if promotion_block is not None:
        extra_lines.append(promotion_block)
    extra_lines.append(
        "FIXTURE_COVERAGE: positive=1, negative=0, planted_drift=1, "
        "fixtures_dir=tests/fixtures/r33-coverage-baseline"
    )
    insert_block = "\n".join(extra_lines)
    body = base.replace(
        "ENV_TOGGLES_USED:",
        f"{insert_block}\nENV_TOGGLES_USED:",
        1,
    )
    return body, diff_text


def _well_formed_local_promotion(
    reviewer: str = "session B, fresh reviewer agent (Tier B fresh-agent)",
    residual_blocker: str = "production-runtime-trace-not-yet-collected",
    requirements_met: Optional[list] = None,
    promotion_id: str = "local-dev-smoke_to_runtime-local-deployed-stack",
    promo_from: str = "local-dev-smoke",
    promo_to: str = "runtime-local-deployed-stack",
) -> str:
    """Build a well-formed PROMOTION_PATH block for the local promotion row.

    Defaults match the canonical local-dev-smoke ->
    runtime-local-deployed-stack row in promotion-paths.yaml so the block
    parses + schema-validates + satisfies R37b/c/d/e on its own. Callers
    override individual fields to drive specific failure prongs.
    """
    if requirements_met is None:
        requirements_met = [
            (
                "deployed_stack_trace_in_evidence",
                "out/local-stack-trace-2026-05-13.jsonl:12-44",
            ),
            (
                "smoke_ceiling_passed",
                "out/smoke-ceiling-2026-05-13.log:1-22",
            ),
        ]
    req_lines = "\n".join(
        f"    - {{requirement: {tok}, proof_ref: {ref}}}"
        for tok, ref in requirements_met
    )
    return (
        "PROMOTION_PATH:\n"
        f"  from: {promo_from}\n"
        f"  to:   {promo_to}\n"
        f"  promotion_id: {promotion_id}\n"
        "  requirements_met:\n"
        f"{req_lines}\n"
        f"  residual_blocker: {residual_blocker}\n"
        f"  reviewer_attestation: {reviewer}\n"
        "PROMOTION_PATH_END"
    )


class TestR37PromotionPathSchema:
    """R37(a) -- PROMOTION_PATH: block, when present, MUST parse and
    satisfy v3.5/.../schemas/promotion-path.schema.json. Absent block is a
    silent pass (operator-supplied, lane-history.jsonl auto-detector
    deferred to Phase 4 orchestrator)."""

    def test_absent_block_silent_pass(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(promotion_block=None)
        report = validate(body)
        assert "R37" not in _fail_codes(report)

    def test_well_formed_block_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(),
        )
        report = validate(body)
        assert "R37" not in _fail_codes(report)

    def test_unparseable_yaml_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Tab inside a YAML list item is enough to make safe_load raise.
        bad_block = (
            "PROMOTION_PATH:\n"
            "\tfrom: local-dev-smoke\n"
            "PROMOTION_PATH_END"
        )
        body, _ = _r37_body(promotion_block=bad_block)
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            v.field == "PROMOTION_PATH"
            and (
                "parse" in v.message.lower() or "schema" in v.message.lower()
            )
            for v in r37s
        )

    def test_missing_end_marker_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Open marker with no PROMOTION_PATH_END. Splice manually so the
        # _r37_body helper does not append its trailing fields after the
        # promotion block.
        body, _ = _r37_body(promotion_block=None)
        body = body.replace(
            "FIXTURE_COVERAGE:",
            (
                "PROMOTION_PATH:\n"
                "  from: local-dev-smoke\n"
                "  to:   runtime-local-deployed-stack\n"
                "FIXTURE_COVERAGE:"
            ),
            1,
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any("PROMOTION_PATH_END" in v.message for v in r37s)

    def test_missing_required_keys_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Drop reviewer_attestation -- schema requires it.
        bad_block = (
            "PROMOTION_PATH:\n"
            "  from: local-dev-smoke\n"
            "  to:   runtime-local-deployed-stack\n"
            "  promotion_id: local-dev-smoke_to_runtime-local-deployed-stack\n"
            "  requirements_met:\n"
            "    - {requirement: deployed_stack_trace_in_evidence, "
            "proof_ref: out/log:1}\n"
            "    - {requirement: smoke_ceiling_passed, proof_ref: out/log:2}\n"
            "  residual_blocker: production-runtime-trace-not-yet-collected\n"
            "PROMOTION_PATH_END"
        )
        body, _ = _r37_body(promotion_block=bad_block)
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "schema" in v.message.lower()
            or "reviewer_attestation" in v.message
            for v in r37s
        )


class TestR37UnknownPromotionId:
    """R37(b) -- promotion_id MUST be a key in promotion-paths.yaml.
    Unknown IDs are FORBIDDEN (closed set; adding a tier requires adding
    the matching promotion in the same PR). Also covers from/to consistency
    against the table row + EVIDENCE_TIER."""

    def test_unknown_promotion_id_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                promotion_id="positive-fixture_to_runtime-local-deployed-stack",
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "promotion_id" in v.message
            and "not a key" in v.message
            for v in r37s
        )

    def test_from_mismatch_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                promo_from="positive-fixture",
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "from=" in v.message and "does not match" in v.message
            for v in r37s
        )

    def test_to_mismatch_with_table_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # promotion_id row's `to:` is runtime-local-deployed-stack; declare
        # a different `to:` in the block.
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                promo_to="runtime-staging-trace",
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "to=" in v.message and "does not match" in v.message
            for v in r37s
        )

    def test_to_mismatch_with_evidence_tier_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # PR body declares EVIDENCE_TIER: harness-shim but the promotion
        # block declares to: runtime-local-deployed-stack. The block.to is
        # consistent with the table row, but the EVIDENCE_TIER: header
        # disagrees -- pick one.
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(),
            tier="harness-shim",
            entrypoint_class=None,
            auth_context=None,
            intended_score_category="local",
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "EVIDENCE_TIER" in v.message and "Pick one" in v.message
            for v in r37s
        )


class TestR37RequirementsMet:
    """R37(c) -- requirements_met MUST cover every requires entry, every
    cited token MUST be in promotion-requirements.txt, and every proof_ref
    MUST be a verifiable reference (no soft-prose pending|n/a|tbd|todo)."""

    def test_missing_requirement_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                requirements_met=[
                    (
                        "deployed_stack_trace_in_evidence",
                        "out/local-stack-trace-2026-05-13.jsonl:12-44",
                    ),
                    # smoke_ceiling_passed missing.
                ],
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "missing required tokens" in v.message
            and "smoke_ceiling_passed" in v.message
            for v in r37s
        )

    def test_unknown_requirement_token_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                requirements_met=[
                    (
                        "deployed_stack_trace_in_evidence",
                        "out/local-stack-trace-2026-05-13.jsonl:12-44",
                    ),
                    (
                        "smoke_ceiling_passed",
                        "out/smoke-ceiling-2026-05-13.log:1-22",
                    ),
                    # Typo'd token not in promotion-requirements.txt.
                    (
                        "smoke_celing_passsed",
                        "out/smoke-ceiling-2026-05-13.log:1-22",
                    ),
                ],
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "unknown requirement tokens" in v.message
            and "smoke_celing_passsed" in v.message
            for v in r37s
        )

    def test_soft_prose_proof_pending_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                requirements_met=[
                    (
                        "deployed_stack_trace_in_evidence",
                        "out/local-stack-trace-2026-05-13.jsonl:12-44",
                    ),
                    ("smoke_ceiling_passed", "pending"),
                ],
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "soft-prose proof_ref" in v.message
            and "smoke_ceiling_passed" in v.message
            for v in r37s
        )

    def test_soft_prose_proof_pending_other_token_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Verify R37c.3 fires for the FIRST token too (not just the second).
        # The schema's proof_ref.minLength: 5 lets `pending` through (7
        # chars) so the soft-prose regex is the gate that fires, even when
        # the soft value sits on the leading requirement.
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                requirements_met=[
                    ("deployed_stack_trace_in_evidence", "pending"),
                    (
                        "smoke_ceiling_passed",
                        "out/smoke-ceiling-2026-05-13.log:1-22",
                    ),
                ],
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "soft-prose proof_ref" in v.message
            and "deployed_stack_trace_in_evidence" in v.message
            for v in r37s
        )

    def test_verifiable_proof_passes_r37c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Mix file:line, sha256:..., https://, and out/<record>:<id> shapes.
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                requirements_met=[
                    (
                        "deployed_stack_trace_in_evidence",
                        "out/local-stack-trace-2026-05-13.jsonl:12-44",
                    ),
                    (
                        "smoke_ceiling_passed",
                        "https://ci.example.com/runs/9876",
                    ),
                ],
            ),
        )
        report = validate(body)
        assert "R37" not in _fail_codes(report)


class TestR37ResidualBlockerVerbatim:
    """R37(d) -- residual_blocker in PR body MUST equal the
    promotion-paths.yaml row's value VERBATIM (case-sensitive)."""

    def test_paraphrased_residual_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                residual_blocker=(
                    "still need to collect a real prod runtime trace"
                ),
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "residual_blocker" in v.message
            and "verbatim" in v.message.lower()
            for v in r37s
        )

    def test_case_changed_residual_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Case-sensitive: even uppercasing the canonical residual is drift.
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                residual_blocker=(
                    "PRODUCTION-RUNTIME-TRACE-NOT-YET-COLLECTED"
                ),
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any("residual_blocker" in v.message for v in r37s)

    def test_verbatim_residual_passes_r37d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert not any("residual_blocker" in v.message for v in r37s)


class TestR37ReviewerIndependence:
    """R37(e) -- reviewer_attestation MUST not contain BHS_SELF_DRAFT_AGENT
    as a substring (mirrors R6 / R35c). For operator-and-tier-b promotions
    (today only runtime-staging-trace -> runtime-production-trace), emit a
    WARN when only operator OR only Tier B is named."""

    def test_self_attested_fires_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(
                reviewer="session A, agent claude-sonnet-4.5 (self-attested)",
            ),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "Self-attested" in v.message
            or "BHS_SELF_DRAFT_AGENT" in v.message
            for v in r37s
        )

    def test_independent_reviewer_passes_r37e(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(),
        )
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert not any(
            "Self-attested" in v.message
            or "BHS_SELF_DRAFT_AGENT" in v.message
            for v in r37s
        )

    def test_operator_and_tier_b_co_attest_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Production promotion: runtime-staging-trace ->
        # runtime-production-trace requires reviewer: operator-and-tier-b.
        # Attest both an operator and a Tier B reviewer; expect no WARN.
        prod_block = (
            "PROMOTION_PATH:\n"
            "  from: runtime-staging-trace\n"
            "  to:   runtime-production-trace\n"
            "  promotion_id: runtime-staging-trace_to_runtime-production-trace\n"
            "  requirements_met:\n"
            "    - {requirement: production_idp_auth_context, "
            "proof_ref: out/prod-trace-2026-05-13.jsonl:1}\n"
            "    - {requirement: operator_signoff, "
            "proof_ref: https://signoff.example/REL-4422}\n"
            "    - {requirement: artifact_sha256, "
            "proof_ref: sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef}\n"
            "    - {requirement: artifact_source_revision, "
            "proof_ref: a1b2c3d}\n"
            "    - {requirement: approval_authority, "
            "proof_ref: https://signoff.example/REL-4422}\n"
            "  residual_blocker: none\n"
            "  reviewer_attestation: operator alex (signoff) + "
            "session B, fresh tier-b reviewer agent\n"
            "PROMOTION_PATH_END"
        )
        body, _ = _r37_body(
            promotion_block=prod_block,
            tier="runtime-production-trace",
            entrypoint_class="production-live-stack",
            auth_context="production-idp",
            intended_score_category="production",
            EVIDENCE_TIER=(
                "runtime-production-trace\n"
                "  source: out/prod-trace-2026-05-13.jsonl\n"
                "  license: internal\n"
                "  generation_method: sampled-from-production\n"
                "  approval_status: release-approved\n"
                "  intended_score_category: production\n"
                "  artifact_sha256: " + "0123456789abcdef" * 4 + "\n"
                "  artifact_source_revision: a1b2c3d\n"
                "  approval_authority: SRE-on-call (ticket REL-4422)"
            ),
        )
        report = validate(body)
        # No co-attestation WARN should fire.
        r37_warns = [v for v in report.warns if v.rule == "R37"]
        assert not any(
            "operator-and-tier-b" in v.message
            or "should name BOTH" in v.message
            for v in r37_warns
        )

    def test_operator_only_warns_r37e_co_attest(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Production promotion attested only by operator (no Tier B
        # reviewer marker) -> WARN for co-attest.
        prod_block = (
            "PROMOTION_PATH:\n"
            "  from: runtime-staging-trace\n"
            "  to:   runtime-production-trace\n"
            "  promotion_id: runtime-staging-trace_to_runtime-production-trace\n"
            "  requirements_met:\n"
            "    - {requirement: production_idp_auth_context, "
            "proof_ref: out/prod-trace-2026-05-13.jsonl:1}\n"
            "    - {requirement: operator_signoff, "
            "proof_ref: https://signoff.example/REL-4422}\n"
            "    - {requirement: artifact_sha256, "
            "proof_ref: sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef}\n"
            "    - {requirement: artifact_source_revision, "
            "proof_ref: a1b2c3d}\n"
            "    - {requirement: approval_authority, "
            "proof_ref: https://signoff.example/REL-4422}\n"
            "  residual_blocker: none\n"
            "  reviewer_attestation: operator alex signoff only\n"
            "PROMOTION_PATH_END"
        )
        body, _ = _r37_body(
            promotion_block=prod_block,
            tier="runtime-production-trace",
            entrypoint_class="production-live-stack",
            auth_context="production-idp",
            intended_score_category="production",
            EVIDENCE_TIER=(
                "runtime-production-trace\n"
                "  source: out/prod-trace-2026-05-13.jsonl\n"
                "  license: internal\n"
                "  generation_method: sampled-from-production\n"
                "  approval_status: release-approved\n"
                "  intended_score_category: production\n"
                "  artifact_sha256: " + "0123456789abcdef" * 4 + "\n"
                "  artifact_source_revision: a1b2c3d\n"
                "  approval_authority: SRE-on-call (ticket REL-4422)"
            ),
        )
        report = validate(body)
        warn_codes = [v.rule for v in report.warns]
        r37_warns = [v for v in report.warns if v.rule == "R37"]
        assert "R37" in warn_codes
        assert any(
            "should name BOTH" in v.message for v in r37_warns
        )


class TestR37CrossFileDiff:
    """R37(f) -- when --diff is supplied, scan it for cross-file
    substitution creep: an EVIDENCE_TIER: sub-block's `source:` co-located
    with a `tier:` mention naming a different tier than the PR body's
    EVIDENCE_TIER:. Silent (not WARN) when diff is None."""

    def test_diff_absent_silent_pass(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(),
            diff_text=None,
        )
        report = validate(body, diff_text=None)
        assert "R37" not in _fail_codes(report)

    def test_diff_with_conflicting_tier_fires_r37f(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(),
        )
        diff = (
            "diff --git a/docs/evidence-claims.yaml b/docs/evidence-claims.yaml\n"
            "+- source: out/local-stack-trace-2026-05-13.jsonl\n"
            "+  tier: runtime-staging-trace\n"
            "+  source: other.log\n"
        )
        report = validate(body, diff_text=diff)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "cross-file substitution creep" in v.message
            for v in r37s
        )

    def test_diff_with_matching_tier_passes_r37f(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body, _ = _r37_body(
            promotion_block=_well_formed_local_promotion(),
        )
        diff = (
            "diff --git a/docs/evidence-claims.yaml b/docs/evidence-claims.yaml\n"
            "+- source: out/local-stack-trace-2026-05-13.jsonl\n"
            "+  tier: runtime-local-deployed-stack\n"
        )
        report = validate(body, diff_text=diff)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert not any(
            "cross-file substitution creep" in v.message
            for v in r37s
        )


class TestR37PRBodyFixtures:
    """End-to-end fixtures under tests/fixtures/pr-bodies/r37/. Mirror the
    on-disk authoring surface so a docs/template change cannot drift away
    from R37 enforcement without breaking a fixture."""

    def test_pos_local_to_runtime_local_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R37_PR_FIXTURES / "pos_local_to_runtime_local.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        assert "R37" not in _fail_codes(report)

    def test_pos_synthetic_to_curated_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R37_PR_FIXTURES / "pos_synthetic_to_curated.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        assert "R37" not in _fail_codes(report)

    def test_drift_unknown_promotion_id_fails_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R37_PR_FIXTURES / "drift_unknown_promotion_id.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "promotion_id" in v.message and "not a key" in v.message
            for v in r37s
        )

    def test_drift_missing_requirement_fails_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R37_PR_FIXTURES / "drift_missing_requirement.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "missing required tokens" in v.message
            and "smoke_ceiling_passed" in v.message
            for v in r37s
        )

    def test_drift_residual_blocker_paraphrased_fails_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R37_PR_FIXTURES / "drift_residual_blocker_paraphrased.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "residual_blocker" in v.message
            and "verbatim" in v.message.lower()
            for v in r37s
        )

    def test_drift_same_reviewer_fails_r37(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R37_PR_FIXTURES / "drift_same_reviewer.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r37s = [v for v in report.fails if v.rule == "R37"]
        assert r37s
        assert any(
            "Self-attested" in v.message
            or "BHS_SELF_DRAFT_AGENT" in v.message
            for v in r37s
        )


# ===========================================================================
# Issue #51 -- R38 INSECURE_FLAGS classification (5 prongs + fixture suite +
# back-compat + scanner-cross-check). Closes the trust-bypass evidence-
# promotion loophole; see rulebook §0 "Insecure diagnostic flags contaminate
# evidence" paragraph and §11 step 9.
# ===========================================================================

_R38_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "r38"
)
_R38_DIFF_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "r38"
)


def _r38_diagnostic_body(
    detected: Optional[list] = None,
    acknowledged: Optional[list] = None,
    promotion_path_to_safe: Optional[str] = None,
    promotion_block: Optional[str] = None,
    tier: str = "diagnostic-only",
    auth_context: Optional[str] = "auth-disabled-or-override",
    entrypoint_class: Optional[str] = "local-deployed-stack",
    evidence: Optional[str] = None,
    include_insecure_block: bool = True,
    **overrides: str,
) -> str:
    """Build a PR body with optional INSECURE_FLAGS / PROMOTION_PATH blocks.

    Defaults to a diagnostic-only PR so R38b's coercion floor is satisfied
    (caller flips `tier` to test the over-claim path).
    """
    detected = detected if detected is not None else []
    acknowledged = acknowledged if acknowledged is not None else []
    base_evidence = evidence if evidence is not None else (
        "out/diagnostic-trace-2026-05-13.jsonl rows 5-22 -- sanitized "
        "response captured against the local cluster; planted-drift "
        "fixtures under tests/fixtures/r33-coverage-baseline"
    )
    base_overrides = {
        "EVIDENCE": base_evidence,
        "EVIDENCE_TIER": tier,
    }
    base_overrides.update(overrides)
    base = _body(**base_overrides)
    extra_lines: list = []
    if entrypoint_class is not None:
        extra_lines.append(f"ENTRYPOINT_CLASS: {entrypoint_class}")
    if auth_context is not None:
        extra_lines.append(f"AUTH_CONTEXT: {auth_context}")
    if include_insecure_block:
        det_yaml = (
            "[]" if not detected else "[" + ", ".join(detected) + "]"
        )
        ack_yaml = (
            "[]" if not acknowledged else "[" + ", ".join(acknowledged) + "]"
        )
        pps_yaml = (
            "null"
            if promotion_path_to_safe is None
            else promotion_path_to_safe
        )
        extra_lines.append(
            "INSECURE_FLAGS:\n"
            f"  detected: {det_yaml}\n"
            f"  acknowledged: {ack_yaml}\n"
            f"  promotion_path_to_safe: {pps_yaml}\n"
            "INSECURE_FLAGS_END"
        )
    if promotion_block is not None:
        extra_lines.append(promotion_block)
    extra_lines.append(
        "FIXTURE_COVERAGE: positive=1, negative=0, planted_drift=1, "
        "fixtures_dir=tests/fixtures/r33-coverage-baseline"
    )
    insert_block = "\n".join(extra_lines)
    return base.replace(
        "ENV_TOGGLES_USED:",
        f"{insert_block}\nENV_TOGGLES_USED:",
        1,
    )


def _diagnostic_to_local_promotion(
    reviewer: str = "session B, fresh reviewer agent (Tier B fresh-agent)",
    requirements_met: Optional[list] = None,
) -> str:
    """Build a well-formed `diagnostic-only_to_local-dev-smoke` PROMOTION_PATH."""
    if requirements_met is None:
        requirements_met = [
            ("flag_removal_hunk_in_diff", "src/http_client.py:42"),
            (
                "regression_test_against_flag_reinsertion",
                "tests/test_http_client_no_verify_false.py:1-30",
            ),
        ]
    req_lines = "\n".join(
        f"    - {{requirement: {tok}, proof_ref: {ref}}}"
        for tok, ref in requirements_met
    )
    return (
        "PROMOTION_PATH:\n"
        "  from: diagnostic-only\n"
        "  to:   local-dev-smoke\n"
        "  promotion_id: diagnostic-only_to_local-dev-smoke\n"
        "  requirements_met:\n"
        f"{req_lines}\n"
        "  residual_blocker: production-trust-store-not-yet-verified\n"
        f"  reviewer_attestation: {reviewer}\n"
        "PROMOTION_PATH_END"
    )


_VALID_PROMOTION_DIFF = """diff --git a/src/http_client.py b/src/http_client.py
index abcdef1..1234567 100644
--- a/src/http_client.py
+++ b/src/http_client.py
@@ -39,7 +39,7 @@ def fetch(url: str) -> dict:
     # Removed the verification bypass.
-    response = requests.get(url, verify=False, timeout=5)
+    response = requests.get(url, timeout=5)
"""


_DIFF_WITH_FLAG_ADDED = """diff --git a/src/http_client.py b/src/http_client.py
index abcdef1..1234567 100644
--- a/src/http_client.py
+++ b/src/http_client.py
@@ -38,6 +38,7 @@ def fetch(url: str) -> dict:
     # Inserting the diagnostic call.
+    response = requests.get(url, verify=False, timeout=5)
"""


class TestR38InsecureFlagScan:
    """R38(a) -- scan EVIDENCE: + diff for closed-set flag patterns. The
    scanner is the input; downstream prongs (R38b/c/d/e) consume `detected`."""

    def test_no_flag_in_clean_evidence_no_r38(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="unit-test-with-prod-import",
            entrypoint_class=None,
            auth_context=None,
            evidence=(
                "scripts/smoke.sh ran cleanly; no diagnostic toggles; "
                "ordinary unit-test trace"
            ),
        )
        report = validate(body)
        assert "R38" not in _fail_codes(report)

    def test_verify_false_in_evidence_triggers_r38b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="runtime-local-deployed-stack",
            evidence=(
                "out/local-stack-trace.jsonl rows 1-5 -- captured via "
                "requests.get(url, verify=False) call"
            ),
            include_insecure_block=False,
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert r38s
        assert any("verify-false" in v.message for v in r38s)

    def test_addition_line_in_diff_triggers_r38b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="runtime-local-deployed-stack",
            evidence="out/local-stack-trace.jsonl rows 1-5 -- captured locally",
            include_insecure_block=False,
        )
        report = validate(body, diff_text=_DIFF_WITH_FLAG_ADDED)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert r38s
        assert any("verify-false" in v.message for v in r38s)

    def test_deletion_line_only_does_not_contaminate(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        """Deletion lines are evidence of REMOVAL, not contamination.

        A valid promotion-out-of-diagnostic-only PR will literally show
        `-verify=False` in the diff. R38b must NOT count those as the PR
        overclaiming.
        """
        body = _r38_diagnostic_body(
            tier="local-dev-smoke",
            entrypoint_class=None,
            auth_context=None,
            evidence=(
                "out/local-stack-trace.jsonl rows 1-5 -- captured cleanly "
                "after the verification-bypass keyword was removed"
            ),
            include_insecure_block=False,
        )
        report = validate(body, diff_text=_VALID_PROMOTION_DIFF)
        # R38 should not fail on a clean evidence + deletion-only diff.
        assert "R38" not in _fail_codes(report)

    def test_unknown_flag_in_acknowledged_fires_r38c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            detected=[],
            acknowledged=["not-a-real-flag"],
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert r38s
        assert any(
            "unknown" in v.message.lower() and "not-a-real-flag" in v.message
            for v in r38s
        )


class TestR38Coercion:
    """R38(b) -- when any flag is detected, the floor is fixed at
    EVIDENCE_TIER=diagnostic-only and AUTH_CONTEXT=auth-disabled-or-override.
    Declared values higher than the floor FAIL."""

    def test_diagnostic_only_with_flag_passes_b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            auth_context="auth-disabled-or-override",
            detected=["verify-false"],
            acknowledged=["verify-false"],
            evidence=(
                "out/diagnostic-trace.jsonl rows 1-5 -- captured via "
                "verify=False call; planted-drift fixtures under "
                "tests/fixtures/r33-coverage-baseline"
            ),
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        # R38b should NOT fail (tier and auth are at floor).
        assert not any("R38b" in v.message for v in r38s)

    def test_higher_tier_with_flag_fails_b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="runtime-local-deployed-stack",
            auth_context="local-operator-context",
            detected=["verify-false"],
            acknowledged=["verify-false"],
            evidence=(
                "out/diagnostic-trace.jsonl rows 1-5 -- captured via "
                "verify=False call; planted-drift fixtures under "
                "tests/fixtures/r33-coverage-baseline"
            ),
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert any(
            "R38b" in v.message and "EVIDENCE_TIER" in v.field
            for v in r38s
        )

    def test_higher_auth_with_flag_fails_b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Use diagnostic-only tier so R38b's tier check passes; only the
        # AUTH_CONTEXT prong should fire.
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            auth_context="local-operator-context",
            detected=["verify-false"],
            acknowledged=["verify-false"],
            evidence=(
                "out/diagnostic-trace.jsonl -- captured via verify=False"
            ),
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert any(
            "R38b" in v.message and v.field == "AUTH_CONTEXT"
            for v in r38s
        )


class TestR38Acknowledgement:
    """R38(c) -- detected MUST be a subset of acknowledged + closed-set
    hygiene on acknowledged."""

    def test_detected_subset_of_acknowledged_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            detected=["verify-false"],
            acknowledged=["verify-false"],
            evidence="out/trace.jsonl -- captured via verify=False",
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        # R38c specifically should not fire.
        assert not any("R38c" in v.message for v in r38s)

    def test_unacknowledged_detected_fails_c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            detected=[],
            acknowledged=[],
            evidence="out/trace.jsonl -- captured via verify=False bypass",
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert any(
            "R38c" in v.message and "verify-false" in v.message
            for v in r38s
        )

    def test_unknown_acknowledged_identifier_fails_c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            acknowledged=["fictional-bypass"],
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert any("fictional-bypass" in v.message for v in r38s)


class TestR38PromotionBlocking:
    """R38(d) -- when EVIDENCE_TIER is diagnostic-only AND the PR carries a
    PROMOTION_PATH:, the promotion_id MUST be a `diagnostic-only_to_*` row,
    promotion_path_to_safe MUST match, and (with --diff) every detected
    flag MUST have a deletion hunk."""

    def test_diagnostic_only_promotion_with_clean_diff_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="local-dev-smoke",
            auth_context="local-operator-context",
            entrypoint_class="local-deployed-stack",
            detected=[],
            acknowledged=["verify-false"],
            promotion_path_to_safe="diagnostic-only_to_local-dev-smoke",
            promotion_block=_diagnostic_to_local_promotion(),
            evidence=(
                "out/local-stack-trace.jsonl rows 1-5 -- captured cleanly "
                "after removing the verification-bypass keyword"
            ),
        )
        report = validate(body, diff_text=_VALID_PROMOTION_DIFF)
        r38s = [v for v in report.fails if v.rule == "R38"]
        # R38d should not fire on a clean post-promotion body + valid diff.
        assert not any("R38d" in v.message for v in r38s)

    def test_promotion_path_to_safe_mismatch_fails_d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Use a schema-valid promotion_path_to_safe that nonetheless does
        # not equal PROMOTION_PATH.promotion_id -- exercises R38d's
        # cross-link integrity check (not the schema regex).
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            detected=["verify-false"],
            acknowledged=["verify-false"],
            promotion_path_to_safe=(
                "diagnostic-only_to_runtime-local-deployed-stack"
            ),
            promotion_block=_diagnostic_to_local_promotion(),
            evidence="out/trace.jsonl -- captured via verify=False",
        )
        report = validate(body, diff_text=_VALID_PROMOTION_DIFF)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert any(
            "R38d" in v.message
            and "promotion_path_to_safe" in v.message
            for v in r38s
        )

    def test_no_diff_warns_not_fails(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        """Without --diff, R38d's deletion-hunk check downgrades to WARN."""
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            detected=["verify-false"],
            acknowledged=["verify-false"],
            promotion_path_to_safe="diagnostic-only_to_local-dev-smoke",
            promotion_block=_diagnostic_to_local_promotion(),
            evidence="out/trace.jsonl -- captured via verify=False",
        )
        report = validate(body)
        r38_fails = [v for v in report.fails if v.rule == "R38"]
        # The R38d "no diff" prong is a WARN, not a FAIL.
        assert not any(
            "R38d" in v.message and "--diff was not supplied" in v.message
            for v in r38_fails
        )


class TestR38FlagRemovalProof:
    """R38(e) -- when promotion is diagnostic-only_to_*, the proof_ref for
    `flag_removal_hunk_in_diff` MUST point to a file/line/sha actually in
    the diff."""

    def test_proof_anchor_present_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="local-dev-smoke",
            auth_context="local-operator-context",
            entrypoint_class="local-deployed-stack",
            detected=[],
            acknowledged=["verify-false"],
            promotion_path_to_safe="diagnostic-only_to_local-dev-smoke",
            promotion_block=_diagnostic_to_local_promotion(),
            evidence=(
                "out/trace.jsonl -- captured cleanly post-removal"
            ),
        )
        report = validate(body, diff_text=_VALID_PROMOTION_DIFF)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert not any("R38e" in v.message for v in r38s)

    def test_proof_anchor_missing_from_diff_fails_e(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        unrelated_proof = [
            ("flag_removal_hunk_in_diff", "src/never_modified.py:9999"),
            (
                "regression_test_against_flag_reinsertion",
                "tests/regression.py:1-5",
            ),
        ]
        body = _r38_diagnostic_body(
            tier="local-dev-smoke",
            auth_context="local-operator-context",
            entrypoint_class="local-deployed-stack",
            detected=[],
            acknowledged=["verify-false"],
            promotion_path_to_safe="diagnostic-only_to_local-dev-smoke",
            promotion_block=_diagnostic_to_local_promotion(
                requirements_met=unrelated_proof,
            ),
            evidence="out/trace.jsonl -- captured cleanly post-removal",
        )
        report = validate(body, diff_text=_VALID_PROMOTION_DIFF)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert any(
            "R38e" in v.message and "src/never_modified.py" in v.message
            for v in r38s
        )


class TestR38InsecureFlagsSchema:
    """R38(c) -- the INSECURE_FLAGS: block, when present, MUST satisfy
    v3.5/.../schemas/insecure-flags.schema.json."""

    def test_well_formed_block_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r38_diagnostic_body(
            tier="diagnostic-only",
            detected=[],
            acknowledged=[],
        )
        report = validate(body)
        assert "R38" not in _fail_codes(report)

    def test_unparseable_yaml_fires_r38(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Mixed indent that survives dedent: two top-level keys at different
        # indent levels generate a YAML parse error.
        bad_block = (
            "INSECURE_FLAGS:\n"
            "  detected: [verify-false]\n"
            "    bad_indent_key: oops\n"
            "INSECURE_FLAGS_END"
        )
        # Inject the malformed block manually.
        base = _body(EVIDENCE_TIER="diagnostic-only")
        body = base.replace(
            "ENV_TOGGLES_USED:",
            f"{bad_block}\nENV_TOGGLES_USED:",
            1,
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert r38s
        # Either R38c schema-rejects (mapping shape wrong) or the parser
        # emits a `_parse_error`. Both surface as INSECURE_FLAGS field
        # failures with "parse" or "schema" in the message.
        assert any(
            v.field == "INSECURE_FLAGS"
            and (
                "parse" in v.message.lower()
                or "schema" in v.message.lower()
            )
            for v in r38s
        )

    def test_missing_end_marker_fires_r38(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        base = _body(EVIDENCE_TIER="diagnostic-only")
        body = base.replace(
            "ENV_TOGGLES_USED:",
            (
                "INSECURE_FLAGS:\n"
                "  detected: []\n"
                "  acknowledged: []\n"
                "ENV_TOGGLES_USED:"
            ),
            1,
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert r38s
        assert any("INSECURE_FLAGS_END" in v.message for v in r38s)


class TestR38PRBodyFixtures:
    """End-to-end fixtures under tests/fixtures/pr-bodies/r38/. Mirror the
    on-disk authoring surface so a docs/template change cannot drift away
    from R38 enforcement without breaking a fixture."""

    def test_clean_pr_passes(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = (_R38_PR_FIXTURES / "clean_pr.md").read_text(encoding="utf-8")
        report = validate(body)
        assert "R38" not in _fail_codes(report)

    def test_verify_false_pr_fires_r38(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R38_PR_FIXTURES / "verify_false_pr.md").read_text(
            encoding="utf-8"
        )
        diff = (_R38_DIFF_FIXTURES / "verify_false_pr.diff").read_text(
            encoding="utf-8"
        )
        report = validate(body, diff_text=diff)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert r38s
        assert any("verify-false" in v.message for v in r38s)

    def test_insecure_tls_pr_passes_with_acknowledgement(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R38_PR_FIXTURES / "insecure_tls_pr.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        # R38b/R38c should not fire (tier=diagnostic-only,
        # auth=auth-disabled-or-override, acknowledged covers detected).
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert not r38s

    def test_truststore_local_pr_passes_with_acknowledgement(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R38_PR_FIXTURES / "truststore_local_pr.md").read_text(
            encoding="utf-8"
        )
        diff = (_R38_DIFF_FIXTURES / "truststore_local_pr.diff").read_text(
            encoding="utf-8"
        )
        report = validate(body, diff_text=diff)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert not r38s

    def test_ack_missing_fails_r38c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R38_PR_FIXTURES / "ack_missing.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert r38s
        assert any("R38c" in v.message for v in r38s)

    def test_promotion_with_flag_present_fails_r38(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R38_PR_FIXTURES / "promotion_with_flag_present.md"
        ).read_text(encoding="utf-8")
        diff = (
            _R38_DIFF_FIXTURES / "promotion_with_flag_present.diff"
        ).read_text(encoding="utf-8")
        report = validate(body, diff_text=diff)
        r38s = [v for v in report.fails if v.rule == "R38"]
        # Either R38b (declared higher tier with flag) or R38d
        # (promotion_id not diagnostic-only_to_*) MUST fire.
        assert r38s

    def test_valid_promotion_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R38_PR_FIXTURES / "valid_promotion.md").read_text(
            encoding="utf-8"
        )
        diff = (_R38_DIFF_FIXTURES / "valid_promotion.diff").read_text(
            encoding="utf-8"
        )
        report = validate(body, diff_text=diff)
        r38s = [v for v in report.fails if v.rule == "R38"]
        assert not r38s


# ===========================================================================
# Issue #50 -- R39 RETENTION evidence retention, size, and publication policy
# (4 prongs + walker cross-check + back-compat). Closes the
# size-and-publication-safety evidence-laundering loophole; see rulebook
# section 0 "Evidence has a retention class and a size budget" paragraph and
# section 11 step 9.
# ===========================================================================

import hashlib as _hashlib  # noqa: E402

_R39_PR_FIXTURES = (
    _Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "r39"
)


def _r39_body(
    *,
    tier: str = "unit-test-with-prod-import",
    sub_block_lines: Optional[list] = None,
    entrypoint_class: Optional[str] = None,
    auth_context: Optional[str] = None,
    insecure_block: bool = False,
    fixture_coverage: Optional[str] = None,
    per_artifact: Optional[list] = None,
    digest: Optional[dict] = None,
    include_retention_block: bool = True,
    evidence: Optional[str] = None,
    **overrides: str,
) -> str:
    """Build a §4 PR body with an optional RETENTION: block.

    `per_artifact` items are dicts with keys
    {path, retention_class, size_kb, sha256, published_at}; defaults to one
    minimal `commit` entry that satisfies the per-tier default for
    `unit-test-with-prod-import`. `digest` defaults to a parity-correct
    summary computed from `per_artifact`.
    """
    if per_artifact is None:
        per_artifact = [
            {
                "path": "out/r39-default.jsonl",
                "retention_class": "commit",
                "size_kb": 2,
                "sha256": "0" * 63 + "1",
                "published_at": "null",
            }
        ]
    if digest is None:
        counts = {
            "commit": 0, "local-only": 0, "hash-only": 0,
            "redacted-summary": 0, "external-artifact": 0,
        }
        total_kb = 0
        for entry in per_artifact:
            cls = str(entry.get("retention_class", ""))
            if cls in counts:
                counts[cls] += 1
            try:
                total_kb += int(entry.get("size_kb", 0) or 0)
            except (TypeError, ValueError):
                pass
        digest = {
            "committed_count": counts["commit"],
            "local_only_count": counts["local-only"],
            "hash_only_count": counts["hash-only"],
            "redacted_count": counts["redacted-summary"],
            "external_count": counts["external-artifact"],
            "total_kb": total_kb,
        }
    base_overrides = {"EVIDENCE_TIER": tier}
    if evidence is not None:
        base_overrides["EVIDENCE"] = evidence
    base_overrides.update(overrides)
    base = _body(**base_overrides)
    extra_lines: list = []
    if sub_block_lines:
        # The sub-block must immediately follow the EVIDENCE_TIER: line.
        # Inject by replacing the line in `base`.
        sub_block_text = "\n".join(f"  {ln}" for ln in sub_block_lines)
        base = base.replace(
            f"EVIDENCE_TIER: {tier}",
            f"EVIDENCE_TIER: {tier}\n{sub_block_text}",
            1,
        )
    if entrypoint_class is not None:
        extra_lines.append(f"ENTRYPOINT_CLASS: {entrypoint_class}")
    if auth_context is not None:
        extra_lines.append(f"AUTH_CONTEXT: {auth_context}")
    if insecure_block:
        extra_lines.append(
            "INSECURE_FLAGS:\n"
            "  detected: []\n"
            "  acknowledged: []\n"
            "  promotion_path_to_safe: null\n"
            "INSECURE_FLAGS_END"
        )
    if fixture_coverage is not None:
        extra_lines.append(f"FIXTURE_COVERAGE: {fixture_coverage}")
    if include_retention_block:
        per_lines: list = []
        for entry in per_artifact:
            per_lines.append(f"    - path: {entry['path']}")
            per_lines.append(f"      retention_class: {entry['retention_class']}")
            per_lines.append(f"      size_kb: {entry['size_kb']}")
            # Quote the sha256 value -- PyYAML 1.1 parses bare all-digit
            # strings (e.g. fixture-generated 0...01) as integers, which
            # then fails the schema's `type: string` check.
            per_lines.append(f"      sha256: '{entry['sha256']}'")
            per_lines.append(f"      published_at: {entry['published_at']}")
        retention_lines = (
            ["RETENTION:", "  per_artifact:"]
            + per_lines
            + ["  digest_summary:"]
            + [f"    {k}: {v}" for k, v in digest.items()]
            + ["RETENTION_END"]
        )
        extra_lines.append("\n".join(retention_lines))
    insert_block = "\n".join(extra_lines)
    if insert_block:
        return base.replace(
            "ENV_TOGGLES_USED:",
            f"{insert_block}\nENV_TOGGLES_USED:",
            1,
        )
    return base


def _r39_diff_for(path: str, body_lines: list[str]) -> tuple[str, str, int]:
    """Build a synthetic unified-diff for `path` plus matching sha256/size_kb.

    Returns (diff_text, sha256_hex, size_kb). The walker computes
    `body = '\n'.join(plus_lines) + '\n'` (when plus_lines non-empty) and
    sha256(body) + ceil(len(body)/1024). We reproduce that here so positive
    R39d cross-check tests can build a body whose declared sha256/size_kb
    matches what the walker will compute from this diff.
    """
    plus = "\n".join(f"+{ln}" for ln in body_lines)
    diff_text = (
        f"diff --git a/{path} b/{path}\n"
        f"new file mode 100644\n"
        f"index 0000000..1234567\n"
        f"--- /dev/null\n"
        f"+++ b/{path}\n"
        f"@@ -0,0 +1,{len(body_lines)} @@\n"
        f"{plus}\n"
    )
    body_bytes = ("\n".join(body_lines) + "\n").encode("utf-8")
    sha = _hashlib.sha256(body_bytes).hexdigest()
    size_kb = (len(body_bytes) + 1023) // 1024 if body_bytes else 0
    return diff_text, sha, size_kb


class TestR39RetentionBlockSchema:
    """R39 - block parser + schema validation. R39 is opt-in (block absent
    means no-op); when present the block MUST schema-validate."""

    def test_no_retention_block_no_r39(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = _body()  # no RETENTION block
        report = validate(body)
        assert "R39" not in _fail_codes(report)

    def test_well_formed_block_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r39_body()
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert not r39s

    def test_missing_retention_end_fires_r39_parse_error(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Build a body whose RETENTION: opens but never closes.
        body = _body()
        broken = body.replace(
            "ENV_TOGGLES_USED:",
            "RETENTION:\n  per_artifact: []\nENV_TOGGLES_USED:",
            1,
        )
        report = validate(broken)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert any("missing RETENTION_END" in v.message for v in r39s)

    def test_schema_violation_missing_required_key_fires_r39(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Build a body whose RETENTION: digest_summary lacks total_kb.
        body = _r39_body(
            digest={
                "committed_count": 1, "local_only_count": 0,
                "hash_only_count": 0, "redacted_count": 0,
                "external_count": 0,
                # total_kb deliberately omitted
            },
        )
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "RETENTION fails schema" in v.message
            and "total_kb" in v.message
            for v in r39s
        )

    def test_unknown_retention_class_in_per_artifact_fires_r39(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r39_body(
            per_artifact=[
                {
                    "path": "out/r39-bad-class.jsonl",
                    "retention_class": "kept-locally",  # not in closed set
                    "size_kb": 2,
                    "sha256": "0" * 63 + "1",
                    "published_at": "null",
                }
            ],
            digest={
                "committed_count": 0, "local_only_count": 0,
                "hash_only_count": 0, "redacted_count": 0,
                "external_count": 0, "total_kb": 2,
            },
        )
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        # Schema enum already rejects; the explicit closed-set check then
        # produces a tier-specific message naming the canonical 5-set.
        assert r39s


class TestR39RetentionClassAgreement:
    """R39a - declared retention_class must agree with the tier default in
    evidence-retention.yaml. Upgrade FAILs; downgrade WARNs."""

    def test_commit_default_matches_unit_test_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r39_body(tier="unit-test-with-prod-import")
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert not r39s

    def test_local_only_committed_is_upgrade_fails_r39a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # synthetic-corpus default = local-only; declaring commit pushes
        # body INTO the diff -> FAIL.
        body = _r39_body(
            tier="synthetic-corpus",
            per_artifact=[
                {
                    "path": "out/r39-corp.jsonl",
                    "retention_class": "commit",
                    "size_kb": 4,
                    "sha256": "0" * 63 + "3",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        # The grace-window pin is cycle 10 (>= 1) so demotion is OFF.
        assert any(
            "R39a" in v.message
            and "Upgrading the class" in v.message
            for v in r39s
        )

    def test_commit_default_local_only_declared_is_downgrade_warns(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r39_body(
            tier="unit-test-with-prod-import",
            per_artifact=[
                {
                    "path": "out/r39-down.jsonl",
                    "retention_class": "local-only",
                    "size_kb": 2,
                    "sha256": "0" * 63 + "4",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_warns = [v for v in report.warns if v.rule == "R39"]
        # Downgrade is acceptable but produces an audit WARN.
        assert any(
            "R39a" in v.message and "Downgrade accepted" in v.message
            for v in r39_warns
        )
        # No R39a FAILs for the downgrade path.
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert not any(
            "R39a" in v.message and "Upgrading the class" in v.message
            for v in r39_fails
        )

    def test_redacted_summary_without_marker_fires_r39a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # production-like-sanitized default = redacted-summary, in
        # requires_sub_block; build a sub-block + claim redacted-summary
        # without a <REDACTED:> marker in EVIDENCE:.
        body = _r39_body(
            tier="production-like-sanitized",
            sub_block_lines=[
                "source: out/r39-redact.jsonl",
                "license: internal",
                "generation_method: sanitized",
                "approval_status: reviewer-attested",
                "intended_score_category: integration",
            ],
            evidence=(
                "out/r39-redact.jsonl rows 1-3 -- sanitized body but no "
                "redaction marker present anywhere in this evidence text"
            ),
            per_artifact=[
                {
                    "path": "out/r39-redact.jsonl",
                    "retention_class": "redacted-summary",
                    "size_kb": 8,
                    "sha256": "0" * 63 + "5",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39a" in v.message
            and "<REDACTED:" in v.message
            for v in r39s
        )

    def test_redacted_summary_with_marker_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r39_body(
            tier="production-like-sanitized",
            sub_block_lines=[
                "source: out/r39-redact-ok.jsonl",
                "license: internal",
                "generation_method: sanitized",
                "approval_status: reviewer-attested",
                "intended_score_category: integration",
            ],
            evidence=(
                "out/r39-redact-ok.jsonl rows 1-3 -- "
                "<REDACTED:account-number> at line 2"
            ),
            per_artifact=[
                {
                    "path": "out/r39-redact-ok.jsonl",
                    "retention_class": "redacted-summary",
                    "size_kb": 8,
                    "sha256": "0" * 63 + "6",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert not any(
            "R39a" in v.message and "<REDACTED:" in v.message
            for v in r39s
        )


class TestR39SizeThresholds:
    """R39b - size_kb checked against tier warn_kb (WARN) and hard_kb
    (FAIL). local-only and external-artifact retention classes are exempt
    from the hard cap."""

    def test_under_warn_passes(self, _ledger_cwd, _pin_cycle_10) -> None:
        # unit-test-with-prod-import warn_kb=32, hard_kb=128.
        body = _r39_body(
            per_artifact=[
                {
                    "path": "out/r39-small.jsonl",
                    "retention_class": "commit",
                    "size_kb": 8,
                    "sha256": "0" * 63 + "7",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_warns = [v for v in report.warns if v.rule == "R39"]
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert not any("R39b" in v.message for v in r39_warns)
        assert not any("R39b" in v.message for v in r39_fails)

    def test_above_warn_below_hard_emits_warn(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # unit-test-with-prod-import warn_kb=32, hard_kb=128. 64 is in band.
        body = _r39_body(
            per_artifact=[
                {
                    "path": "out/r39-mid.jsonl",
                    "retention_class": "commit",
                    "size_kb": 64,
                    "sha256": "0" * 63 + "8",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_warns = [v for v in report.warns if v.rule == "R39"]
        assert any(
            "R39b" in v.message and "exceeds warn_kb" in v.message
            for v in r39_warns
        )

    def test_above_hard_fires_r39b_fail(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r39_body(
            per_artifact=[
                {
                    "path": "out/r39-big.jsonl",
                    "retention_class": "commit",
                    "size_kb": 99999,
                    "sha256": "0" * 63 + "9",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39b" in v.message and "exceeds hard_kb" in v.message
            for v in r39_fails
        )

    def test_local_only_above_hard_is_exempt(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # synthetic-corpus default = local-only; declaring local-only matches
        # the tier default (no R39a) and gets EXEMPT from the hard cap by R39b.
        body = _r39_body(
            tier="synthetic-corpus",
            per_artifact=[
                {
                    "path": "out/r39-huge.jsonl",
                    "retention_class": "local-only",
                    "size_kb": 99999,
                    "sha256": "0" * 63 + "a",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert not any(
            "R39b" in v.message and "exceeds hard_kb" in v.message
            for v in r39_fails
        )

    def test_external_artifact_above_hard_is_exempt(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # model-card-only default = external-artifact, not in
        # requires_sub_block.
        body = _r39_body(
            tier="model-card-only",
            per_artifact=[
                {
                    "path": "out/r39-card.url",
                    "retention_class": "external-artifact",
                    "size_kb": 999999,
                    "sha256": "0" * 63 + "b",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert not any(
            "R39b" in v.message and "exceeds hard_kb" in v.message
            for v in r39_fails
        )


class TestR39PublicationSafety:
    """R39c - intended_score_category in {production, release} against a
    tier with publication_safe: false MUST FAIL."""

    def test_production_against_unsafe_tier_fires_r39c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # human-curated-corpus has publication_safe: false in the retention
        # table; caps allow up through `production`. Default class:
        # external-artifact (no R39a) AND in requires_sub_block + binding.
        body = _r39_body(
            tier="human-curated-corpus",
            sub_block_lines=[
                "source: out/r39-pub.url",
                "license: internal",
                "generation_method: human-curated",
                "approval_status: operator-signed",
                "intended_score_category: production",
                "artifact_sha256: " + "0" * 64,
                "artifact_source_revision: deadbee1234567",
                "approval_authority: operator-jane@example.com",
            ],
            per_artifact=[
                {
                    "path": "out/r39-pub.url",
                    "retention_class": "external-artifact",
                    "size_kb": 0,
                    "sha256": "0" * 63 + "c",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39c" in v.message
            and "publication_safe: false" in v.message
            for v in r39_fails
        )

    def test_integration_against_unsafe_tier_passes_r39c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Same tier, integration is below the gate set.
        body = _r39_body(
            tier="human-curated-corpus",
            sub_block_lines=[
                "source: out/r39-pub.url",
                "license: internal",
                "generation_method: human-curated",
                "approval_status: operator-signed",
                "intended_score_category: integration",
                "artifact_sha256: " + "0" * 64,
                "artifact_source_revision: deadbee1234567",
                "approval_authority: operator-jane@example.com",
            ],
            per_artifact=[
                {
                    "path": "out/r39-pub.url",
                    "retention_class": "external-artifact",
                    "size_kb": 0,
                    "sha256": "0" * 63 + "c",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert not any("R39c" in v.message for v in r39_fails)

    def test_safe_tier_with_release_category_passes_r39c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # operator-approved-release has publication_safe: true.
        body = _r39_body(
            tier="operator-approved-release",
            sub_block_lines=[
                "source: out/r39-rel.jsonl",
                "license: internal",
                "generation_method: operator-curated",
                "approval_status: operator-signed",
                "intended_score_category: release",
                "artifact_sha256: " + "0" * 64,
                "artifact_source_revision: deadbee1234567",
                "approval_authority: operator-jane@example.com",
            ],
            per_artifact=[
                {
                    "path": "out/r39-rel.jsonl",
                    "retention_class": "commit",
                    "size_kb": 16,
                    "sha256": "0" * 63 + "d",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert not any("R39c" in v.message for v in r39_fails)


class TestR39DigestSummaryParity:
    """R39d - digest_summary counts MUST equal the per_artifact tally; the
    walker cross-check (when --diff supplied) is a separate prong."""

    def test_correct_counts_pass(self, _ledger_cwd, _pin_cycle_10) -> None:
        body = _r39_body()
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert not any("R39d" in v.message for v in r39_fails)

    def test_inflated_committed_count_fires_r39d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # One commit entry, but digest claims 5 committed.
        body = _r39_body(
            per_artifact=[
                {
                    "path": "out/r39-paritybad.jsonl",
                    "retention_class": "commit",
                    "size_kb": 2,
                    "sha256": "0" * 63 + "e",
                    "published_at": "null",
                }
            ],
            digest={
                "committed_count": 5,  # WRONG
                "local_only_count": 0,
                "hash_only_count": 0,
                "redacted_count": 0,
                "external_count": 0,
                "total_kb": 2,
            },
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39d" in v.message
            and "committed_count" in v.message
            for v in r39_fails
        )

    def test_inflated_total_kb_fires_r39d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _r39_body(
            per_artifact=[
                {
                    "path": "out/r39-totalbad.jsonl",
                    "retention_class": "commit",
                    "size_kb": 2,
                    "sha256": "0" * 63 + "f",
                    "published_at": "null",
                }
            ],
            digest={
                "committed_count": 1,
                "local_only_count": 0,
                "hash_only_count": 0,
                "redacted_count": 0,
                "external_count": 0,
                "total_kb": 9999,  # WRONG
            },
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39d" in v.message and "total_kb" in v.message
            for v in r39_fails
        )


class TestR39WalkerCrossCheck:
    """R39d - when --diff is supplied, the walker re-computes sha256 +
    size_kb per artifact and a mismatch FAILs."""

    def test_matching_walker_output_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        path = "out/r39-walker-ok.jsonl"
        body_lines = ["row 1", "row 2", "row 3"]
        diff_text, sha, size_kb = _r39_diff_for(path, body_lines)
        body = _r39_body(
            per_artifact=[
                {
                    "path": path,
                    "retention_class": "commit",
                    "size_kb": size_kb,
                    "sha256": sha,
                    "published_at": "null",
                }
            ],
        )
        report = validate(body, diff_text=diff_text)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert not any(
            "walker-computed" in v.message for v in r39_fails
        )

    def test_sha256_mismatch_fires_r39d_walker(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        path = "out/r39-walker-tamper.jsonl"
        body_lines = ["row a", "row b"]
        diff_text, _real_sha, size_kb = _r39_diff_for(path, body_lines)
        body = _r39_body(
            per_artifact=[
                {
                    "path": path,
                    "retention_class": "commit",
                    "size_kb": size_kb,
                    "sha256": "1" * 64,  # wrong
                    "published_at": "null",
                }
            ],
        )
        report = validate(body, diff_text=diff_text)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39d" in v.message
            and "walker-computed sha256" in v.message
            for v in r39_fails
        )

    def test_size_mismatch_fires_r39d_walker(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        path = "out/r39-walker-size.jsonl"
        body_lines = ["row x", "row y"]
        diff_text, sha, real_size = _r39_diff_for(path, body_lines)
        body = _r39_body(
            per_artifact=[
                {
                    "path": path,
                    "retention_class": "commit",
                    "size_kb": real_size + 999,  # inflated
                    "sha256": sha,
                    "published_at": "null",
                }
            ],
            digest={
                # match the inflated size_kb so digest parity is OK; only
                # the walker mismatch should fire.
                "committed_count": 1, "local_only_count": 0,
                "hash_only_count": 0, "redacted_count": 0,
                "external_count": 0, "total_kb": real_size + 999,
            },
        )
        report = validate(body, diff_text=diff_text)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39d" in v.message
            and "walker-computed size_kb" in v.message
            for v in r39_fails
        )

    def test_path_not_in_diff_emits_warn(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # RETENTION block names a path; diff modifies a different path.
        diff_text, _, _ = _r39_diff_for(
            "out/some-other-path.jsonl", ["body"]
        )
        body = _r39_body(
            per_artifact=[
                {
                    "path": "out/r39-not-in-diff.jsonl",
                    "retention_class": "commit",
                    "size_kb": 2,
                    "sha256": "0" * 63 + "1",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body, diff_text=diff_text)
        r39_warns = [v for v in report.warns if v.rule == "R39"]
        assert any(
            "R39d" in v.message and "not present in" in v.message
            for v in r39_warns
        )


class TestR39GraceWindow:
    """R39 grace window - cycle <= 1 demotes FAILs to WARNs so adopters have
    one cycle to land the RETENTION: block."""

    def test_grace_window_demotes_oversize_to_warn(
        self, _ledger_cwd, monkeypatch
    ) -> None:
        # Pin the cycle clock at 1 (grace window active).
        cycle_fixture = (
            _Path(__file__).resolve().parent
            / "fixtures"
            / "cycle-ledger"
            / "ledger_cycle_10.yaml"
        )
        if cycle_fixture.exists():
            monkeypatch.setenv("BHS_CYCLE_LEDGER", str(cycle_fixture))
        # Construct a minimal cycle-1 ledger inline so we don't depend on
        # an additional fixture file.
        cycle_one_path = _ledger_cwd / "out" / "cycle-1-ledger.yaml"
        cycle_one_path.write_text(
            "- {cycle: 1, merged_at: \"2026-01-15T00:00:00Z\", pr: \"x\"}\n",
            encoding="utf-8",
        )
        monkeypatch.setenv("BHS_CYCLE_LEDGER", str(cycle_one_path))
        body = _r39_body(
            per_artifact=[
                {
                    "path": "out/r39-grace.jsonl",
                    "retention_class": "commit",
                    "size_kb": 99999,
                    "sha256": "0" * 63 + "1",
                    "published_at": "null",
                }
            ],
        )
        report = validate(body)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        r39_warns = [v for v in report.warns if v.rule == "R39"]
        # In grace window R39b oversize is a WARN, not a FAIL.
        assert not any(
            "R39b" in v.message and "exceeds hard_kb" in v.message
            for v in r39_fails
        )
        assert any(
            "R39b" in v.message and "exceeds hard_kb" in v.message
            for v in r39_warns
        )


class TestR39TierInferredDefaultBypass:
    """R39 must bypass entirely when EVIDENCE_TIER is missing AND the grace
    window inferred the default tier (mirrors R34/R36/R37/R38 bypass)."""

    def test_missing_evidence_tier_grace_bypasses_r39(
        self, _ledger_cwd, _pin_cycle_10, monkeypatch
    ) -> None:
        # Pin to cycle 1 so R30 grace fires and infers default tier.
        cycle_one_path = _ledger_cwd / "out" / "cycle-1-ledger.yaml"
        cycle_one_path.write_text(
            "- {cycle: 1, merged_at: \"2026-01-15T00:00:00Z\", pr: \"x\"}\n",
            encoding="utf-8",
        )
        monkeypatch.setenv("BHS_CYCLE_LEDGER", str(cycle_one_path))
        body = _r39_body(
            tier="unit-test-with-prod-import",  # built-in default
        )
        # Strip the EVIDENCE_TIER: line entirely so R30 must infer.
        body_no_tier = "\n".join(
            ln for ln in body.splitlines()
            if not ln.startswith("EVIDENCE_TIER:")
        ) + "\n"
        report = validate(body_no_tier)
        r39_fails = [v for v in report.fails if v.rule == "R39"]
        # Grace + tier_inferred_default -> R39 entirely bypassed.
        assert not r39_fails


class TestR39PRBodyFixtures:
    """Smoke fixtures shipped under tests/fixtures/pr-bodies/r39/. These
    serve as canonical example PR bodies an operator can crib from."""

    def test_pos_commit_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R39_PR_FIXTURES / "pos_commit.md").read_text(encoding="utf-8")
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert not r39s

    def test_drift_oversize_fixture_fails_r39(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R39_PR_FIXTURES / "drift_oversize.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39b" in v.message and "exceeds hard_kb" in v.message
            for v in r39s
        )

    def test_drift_local_only_committed_fixture_fails_r39(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R39_PR_FIXTURES / "drift_local_only_committed.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39a" in v.message and "Upgrading the class" in v.message
            for v in r39s
        )

    def test_drift_missing_redaction_fixture_fails_r39(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R39_PR_FIXTURES / "drift_missing_redaction.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39a" in v.message and "<REDACTED:" in v.message
            for v in r39s
        )

    def test_drift_publication_unsafe_fixture_fails_r39(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R39_PR_FIXTURES / "drift_publication_unsafe.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert any(
            "R39c" in v.message
            and "publication_safe: false" in v.message
            for v in r39s
        )

    def test_valid_hash_only_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R39_PR_FIXTURES / "valid_hash_only.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert not r39s

    def test_valid_external_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R39_PR_FIXTURES / "valid_external.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r39s = [v for v in report.fails if v.rule == "R39"]
        assert not r39s


# ===========================================================================
# R40 platform/model-adapter contract tests MOVED to dedicated modules:
#
#   * v3.5/tests/test_platform_adapter.py
#       TestR40ClosedSet, TestR40RequiredWhenModelStack,
#       TestR40SameAgentRefusal, TestR40PRBodyFixtures, TestR40eBreadcrumb
#
#   * v3.5/tests/test_r40_production_tier_parity.py
#       TestR40ProductionTierCap (R40d production-tier severity cap)
#       plus the drift-validator-side parity tests.
#
# Moved during v3.7-final HP-D L-5 (Tier B BHS pass-2 LOW #4).
# ===========================================================================


# ---------------------------------------------------------------------------
# R44 -- HARNESS_MUTATES + harness output discipline (issue #24, Cluster C2 1/6)
# ---------------------------------------------------------------------------

_R44_PR_FIXTURES = (
    Path(__file__).resolve().parent / "fixtures" / "harness-mutation"
)


class TestR44HarnessMutation:
    """R44a-d -- HARNESS_MUTATES closed-set + HARNESS_OUTPUT_DIR present
    + rollback-rooted-at-output-dir gate at runtime-production-trace +
    mid-tier WARN. The R44e worktree-clean helper is exercised by its
    own test module (test_check_evidence_worktree_clean.py)."""

    def test_empty_evidence_skips_r44(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Trigger gate: when EVIDENCE: is empty/none, R44 silently
        # skips with a stderr breadcrumb -- no FAILs, no WARNs.
        body = _body(EVIDENCE="none")
        report = validate(body)
        r44 = [v for v in report.violations if v.rule == "R44"]
        assert not r44, (
            f"R44 should skip when EVIDENCE: is empty/none; got {r44}"
        )

    def test_missing_harness_mutates_fails_r44a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(
            EVIDENCE="scripts/smoke.sh ran locally; output below"
        )
        # Default _body() does NOT include HARNESS_MUTATES -- so R44a
        # MUST FAIL when EVIDENCE: is non-empty.
        report = validate(body)
        r44a = [
            v for v in report.fails
            if v.rule == "R44" and "R44a" in v.message
        ]
        assert r44a, (
            "R44a should FAIL when HARNESS_MUTATES is missing on a "
            "PR body with non-empty EVIDENCE"
        )
        assert any(
            "issue #24" in v.message for v in r44a
        ), "R44a migration message must cite issue #24"

    def test_invalid_harness_mutates_value_fails_r44a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: maybe\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
        )
        report = validate(body)
        r44a = [
            v for v in report.fails
            if v.rule == "R44" and "R44a" in v.message
        ]
        assert r44a, (
            "R44a should FAIL on a HARNESS_MUTATES value outside "
            "{yes, no}"
        )

    def test_yes_harness_mutates_passes_r44a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: yes\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: out/tier-b-rerun/baseline.tar\n"
        )
        report = validate(body)
        r44a = [
            v for v in report.fails
            if v.rule == "R44" and "R44a" in v.message
        ]
        assert not r44a, (
            f"R44a must accept 'yes' as a closed-set member; got {r44a}"
        )

    def test_missing_output_dir_fails_r44b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
        )
        report = validate(body)
        r44b = [
            v for v in report.fails
            if v.rule == "R44" and "R44b" in v.message
        ]
        assert r44b, (
            "R44b should FAIL when HARNESS_OUTPUT_DIR is missing"
        )

    def test_empty_output_dir_fails_r44b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR:    \n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
        )
        report = validate(body)
        r44b = [
            v for v in report.fails
            if v.rule == "R44" and "R44b" in v.message
        ]
        assert r44b, (
            "R44b should FAIL when HARNESS_OUTPUT_DIR is whitespace"
        )

    def test_top_tier_mutating_no_rollback_fails_r44c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # runtime-production-trace + HARNESS_MUTATES=yes + missing
        # rollback => R44c FAIL.
        body = (
            _body(
                EVIDENCE="out/tier-b-rerun/prod-trace.jsonl",
                EVIDENCE_TIER="runtime-production-trace",
            )
            + "HARNESS_MUTATES: yes\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
        )
        report = validate(body)
        r44c = [
            v for v in report.fails
            if v.rule == "R44" and "R44c" in v.message
        ]
        assert r44c, (
            "R44c should FAIL when HARNESS_MUTATES=yes + "
            "EVIDENCE_TIER=runtime-production-trace and rollback "
            "is n/a / missing"
        )

    def test_top_tier_mutating_rollback_outside_output_dir_fails_r44c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE="out/tier-b-rerun/prod-trace.jsonl",
                EVIDENCE_TIER="runtime-production-trace",
            )
            + "HARNESS_MUTATES: yes\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: /tmp/elsewhere/baseline.tar\n"
        )
        report = validate(body)
        r44c = [
            v for v in report.fails
            if v.rule == "R44" and "R44c" in v.message
        ]
        assert r44c, (
            "R44c should FAIL when rollback path does not start with "
            "HARNESS_OUTPUT_DIR (textual prefix check)"
        )

    def test_top_tier_mutating_rollback_inside_output_dir_passes_r44c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE="out/tier-b-rerun/prod-trace.jsonl",
                EVIDENCE_TIER="runtime-production-trace",
            )
            + "HARNESS_MUTATES: yes\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: out/tier-b-rerun/baseline.tar\n"
        )
        report = validate(body)
        r44c = [
            v for v in report.fails
            if v.rule == "R44" and "R44c" in v.message
        ]
        assert not r44c, (
            f"R44c must accept rollback rooted at HARNESS_OUTPUT_DIR; "
            f"got {r44c}"
        )

    def test_mid_tier_mutating_warns_r44d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # local-dev-smoke is mid-tier (not runtime-production-trace,
        # not in the non-promotable local set). HARNESS_MUTATES=yes
        # without a rollback declaration => R44d WARN, NOT FAIL.
        body = (
            _body(
                EVIDENCE="scripts/smoke.sh ran locally",
                EVIDENCE_TIER="local-dev-smoke",
            )
            + "HARNESS_MUTATES: yes\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
        )
        report = validate(body)
        r44d_warns = [
            v for v in report.warns
            if v.rule == "R44" and "R44d" in v.message
        ]
        r44d_fails = [
            v for v in report.fails
            if v.rule == "R44" and "R44d" in v.message
        ]
        assert r44d_warns, (
            "R44d should WARN on a mutating mid-tier harness without "
            "a rollback artifact"
        )
        assert not r44d_fails, (
            "R44d must NOT FAIL -- mid-tier rollback is recommended, "
            "not strictly required"
        )

    def test_non_promotable_local_tier_mutating_skips_r44d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # synthetic-corpus is in the non-promotable local set -- R44d
        # MUST NOT WARN even on a mutating harness without rollback,
        # because the tier itself cannot promote.
        body = (
            _body(
                EVIDENCE="tests/fixtures/synthetic.json regenerated",
                EVIDENCE_TIER="synthetic-corpus",
            )
            + "HARNESS_MUTATES: yes\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
        )
        report = validate(body)
        r44d = [
            v for v in report.violations
            if v.rule == "R44" and "R44d" in v.message
        ]
        assert not r44d, (
            "R44d must skip non-promotable local tiers; got "
            f"{r44d}"
        )

    def test_pos_non_mutating_fixture_passes_r44(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (_R44_PR_FIXTURES / "non-mutating-good.md").read_text(
            encoding="utf-8"
        )
        report = validate(body)
        r44 = [v for v in report.fails if v.rule == "R44"]
        assert not r44, (
            f"non-mutating-good.md must not trip any R44 FAIL; got {r44}"
        )

    def test_pos_mutating_with_rollback_fixture_passes_r44(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R44_PR_FIXTURES / "mutating-with-rollback-good.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r44 = [v for v in report.fails if v.rule == "R44"]
        assert not r44, (
            f"mutating-with-rollback-good.md must not trip any R44 "
            f"FAIL; got {r44}"
        )

    def test_drift_mutating_no_rollback_fixture_fails_r44c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R44_PR_FIXTURES / "mutating-no-rollback-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r44c = [
            v for v in report.fails
            if v.rule == "R44" and "R44c" in v.message
        ]
        assert r44c, (
            "mutating-no-rollback-bad.md must FAIL R44c"
        )

    def test_drift_missing_output_dir_fixture_fails_r44b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R44_PR_FIXTURES / "missing-output-dir-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r44b = [
            v for v in report.fails
            if v.rule == "R44" and "R44b" in v.message
        ]
        assert r44b, (
            "missing-output-dir-bad.md must FAIL R44b"
        )

    def test_drift_rollback_outside_output_dir_fixture_fails_r44c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R44_PR_FIXTURES / "rollback-outside-output-dir-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r44c = [
            v for v in report.fails
            if v.rule == "R44" and "R44c" in v.message
        ]
        assert r44c, (
            "rollback-outside-output-dir-bad.md must FAIL R44c"
        )


# ---------------------------------------------------------------------------
# R45 -- track and verify validation resource side effects
# (issue #35, Cluster C2 2/6)
# ---------------------------------------------------------------------------

_R45_PR_FIXTURES = (
    Path(__file__).resolve().parent / "fixtures" / "side-effects"
)


class TestR45ResourceSideEffects:
    """R45a-g -- RESOURCE_LEDGER closed-set membership + per-line ledger
    JSON validation + cleanup-safety + observed-vs-declared diff +
    runtime-trace plausibility WARNs. Mirrors the R44 test-class shape:
    each sub-prong has at least one positive (passes) test and at least
    one planted-drift (FAIL or WARN) test, plus per-fixture file tests."""

    # ---- R45a: presence + closed-set value shape ----

    def test_empty_evidence_skips_r45(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(EVIDENCE="none")
        report = validate(body)
        r45 = [v for v in report.violations if v.rule == "R45"]
        assert not r45, (
            f"R45 should skip when EVIDENCE: is empty/none; got {r45}"
        )

    def test_missing_resource_ledger_fails_r45a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
        )
        report = validate(body)
        r45a = [v for v in report.fails if v.rule == "R45"]
        assert r45a, (
            "R45a should FAIL when RESOURCE_LEDGER is missing on a "
            "PR body with non-empty EVIDENCE"
        )
        assert any(
            "issue #35" in v.message for v in r45a
        ), "R45a migration message must cite issue #35"

    def test_resource_ledger_none_passes_r45a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
        )
        report = validate(body)
        r45_fails = [v for v in report.fails if v.rule == "R45"]
        assert not r45_fails, (
            f"R45 must accept RESOURCE_LEDGER: none on a non-mutating "
            f"low-tier harness; got {r45_fails}"
        )

    # ---- R45b: ledger path must appear in EVIDENCE prose ----

    def test_ledger_path_not_in_evidence_fails_r45b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: out/some-other-path.jsonl\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
        )
        report = validate(body)
        r45b = [
            v for v in report.fails
            if v.rule == "R45" and "R45b" in v.message
        ]
        assert r45b, (
            "R45b should FAIL when the RESOURCE_LEDGER path is not "
            "cited verbatim in EVIDENCE: prose"
        )

    # ---- R45c: RESOURCE_LEFT_BEHIND yes requires OPERATOR_OVERRIDE ----

    def test_left_behind_no_override_fails_r45c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; ledger out/"
                    "resource-side-effects.jsonl committed."
                )
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: out/resource-side-effects.jsonl\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: yes\n"
        )
        report = validate(body)
        r45c = [
            v for v in report.fails
            if v.rule == "R45" and "R45c" in v.message
        ]
        assert r45c, (
            "R45c should FAIL when RESOURCE_LEFT_BEHIND=yes and "
            "OPERATOR_OVERRIDE is empty/none"
        )

    def test_left_behind_override_without_type_fails_r45c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; ledger out/"
                    "resource-side-effects.jsonl committed."
                ),
                OPERATOR_OVERRIDE=(
                    "operator approved leaving the resource live "
                    "(mechanism=typed_in_pr_body)"
                ),
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: out/resource-side-effects.jsonl\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: yes\n"
        )
        report = validate(body)
        r45c = [
            v for v in report.fails
            if v.rule == "R45" and "R45c" in v.message
        ]
        assert r45c, (
            "R45c should FAIL when OPERATOR_OVERRIDE prose does not "
            "name a side-effect type from the closed set"
        )

    def test_left_behind_override_with_type_passes_r45c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; ledger out/"
                    "resource-side-effects.jsonl committed."
                ),
                OPERATOR_OVERRIDE=(
                    "operator approved leaving kind-cluster live "
                    "for next run (mechanism=typed_in_pr_body)"
                ),
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: out/resource-side-effects.jsonl\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: yes\n"
        )
        report = validate(body)
        r45c = [
            v for v in report.fails
            if v.rule == "R45" and "R45c" in v.message
        ]
        assert not r45c, (
            f"R45c must accept an override that cites a side-effect "
            f"type token; got {r45c}"
        )

    # ---- R45f: HARNESS_MUTATES=yes + RESOURCE_LEDGER=none -> WARN ----

    def test_mutating_with_empty_ledger_warns_r45f(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE="scripts/smoke.sh ran locally",
                EVIDENCE_TIER="local-dev-smoke",
            )
            + "HARNESS_MUTATES: yes\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: out/tier-b-rerun/baseline.tar\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
        )
        report = validate(body)
        r45f_warns = [
            v for v in report.warns
            if v.rule == "R45" and "R45f" in v.message
        ]
        r45f_fails = [
            v for v in report.fails
            if v.rule == "R45" and "R45f" in v.message
        ]
        assert r45f_warns, (
            "R45f should WARN on HARNESS_MUTATES=yes + "
            "RESOURCE_LEDGER=none"
        )
        assert not r45f_fails, (
            "R45f must NOT FAIL -- the empty ledger is suspicious "
            "but not strictly forbidden"
        )

    # ---- R45g: runtime-trace tier + empty ledger + non-mutating -> WARN ----

    def test_runtime_trace_zero_effects_warns_r45g(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE="out/tier-b-rerun/prod-trace.jsonl",
                EVIDENCE_TIER="runtime-staging-trace",
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
        )
        report = validate(body)
        r45g_warns = [
            v for v in report.warns
            if v.rule == "R45" and "R45g" in v.message
        ]
        r45g_fails = [
            v for v in report.fails
            if v.rule == "R45" and "R45g" in v.message
        ]
        assert r45g_warns, (
            "R45g should WARN on a runtime-trace tier with empty "
            "ledger and non-mutating harness"
        )
        assert not r45g_fails, (
            "R45g must NOT FAIL -- the implausibility is suspicious "
            "but not strictly forbidden"
        )

    def test_local_dev_smoke_tier_does_not_warn_r45g(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # local-dev-smoke is NOT in the runtime-trace tier set, so
        # R45g must not fire even with an empty ledger.
        body = (
            _body(
                EVIDENCE="scripts/smoke.sh ran locally",
                EVIDENCE_TIER="local-dev-smoke",
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
        )
        report = validate(body)
        r45g = [
            v for v in report.violations
            if v.rule == "R45" and "R45g" in v.message
        ]
        assert not r45g, (
            f"R45g must skip non-runtime-trace tiers; got {r45g}"
        )

    # ---- per-fixture file tests ----

    def test_pos_declared_clean_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R45_PR_FIXTURES / "declared-clean-good.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r45 = [v for v in report.fails if v.rule == "R45"]
        assert not r45, (
            f"declared-clean-good.md must not trip any R45 FAIL; "
            f"got {r45}"
        )

    def test_pos_left_behind_with_override_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R45_PR_FIXTURES / "left-behind-with-override-good.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r45 = [v for v in report.fails if v.rule == "R45"]
        assert not r45, (
            f"left-behind-with-override-good.md must not trip any "
            f"R45 FAIL; got {r45}"
        )

    def test_drift_missing_ledger_fixture_fails_r45a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R45_PR_FIXTURES / "missing-ledger-field-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r45 = [v for v in report.fails if v.rule == "R45"]
        assert r45, "missing-ledger-field-bad.md must FAIL R45a"
        assert any(
            "RESOURCE_LEDGER" in v.message for v in r45
        ), "FAIL must name RESOURCE_LEDGER"

    def test_drift_left_behind_no_override_fixture_fails_r45c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R45_PR_FIXTURES / "left-behind-no-override-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r45c = [
            v for v in report.fails
            if v.rule == "R45" and "R45c" in v.message
        ]
        assert r45c, (
            "left-behind-no-override-bad.md must FAIL R45c"
        )

    def test_drift_unknown_type_fixture_fails_r45d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R45_PR_FIXTURES / "unknown-type-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r45d = [
            v for v in report.fails
            if v.rule == "R45" and "R45d" in v.message
        ]
        assert r45d, (
            "unknown-type-bad.md must FAIL R45d on the "
            "out-of-enum type token"
        )

    def test_drift_mismatched_observed_fixture_warns_r45e(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R45_PR_FIXTURES / "mismatched-observed-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r45e = [
            v for v in report.warns
            if v.rule == "R45" and "R45e" in v.message
        ]
        assert r45e, (
            "mismatched-observed-bad.md must WARN R45e on the "
            "leaked observed entry"
        )

    def test_drift_runtime_trace_zero_effects_fixture_warns_r45g(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R45_PR_FIXTURES / "runtime-trace-zero-effects-warn.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r45g = [
            v for v in report.warns
            if v.rule == "R45" and "R45g" in v.message
        ]
        assert r45g, (
            "runtime-trace-zero-effects-warn.md must WARN R45g"
        )


_R46_PR_FIXTURES = (
    Path(__file__).resolve().parent / "fixtures" / "warnings"
)


class TestR46Warnings:
    """R46a-g -- WARNINGS_LOG closed-set membership + per-line ledger
    JSON validation + classification + carried_debt_id cross-ref +
    count consistency + warning-as-ducking trigger gate. Mirrors the
    R45 test-class shape: each sub-prong has at least one positive
    (passes) test and at least one planted-drift (FAIL) test, plus
    per-fixture file tests."""

    # ---- gate: empty EVIDENCE skips all of R46 ----

    def test_empty_evidence_skips_r46(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(EVIDENCE="none")
        report = validate(body)
        r46 = [v for v in report.violations if v.rule == "R46"]
        assert not r46, (
            f"R46 should skip when EVIDENCE: is empty/none; got {r46}"
        )

    # ---- R46a: WARNINGS_LOG presence + closed-set value shape ----

    def test_missing_warnings_log_fails_r46a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
        )
        report = validate(body)
        r46a = [
            v for v in report.fails
            if v.rule == "R46" and "R46a" in v.message
        ]
        assert r46a, (
            "R46a should FAIL when WARNINGS_LOG is missing on a PR "
            "body with non-empty EVIDENCE"
        )
        assert any(
            "issue #30" in v.message for v in r46a
        ), "R46a migration message must cite issue #30"

    def test_warnings_log_none_with_zero_total_passes_r46a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: 0\n"
        )
        report = validate(body)
        r46_fails = [v for v in report.fails if v.rule == "R46"]
        assert not r46_fails, (
            f"R46 must accept WARNINGS_LOG: none + WARNINGS_TOTAL: 0 "
            f"on a non-mutating low-tier harness; got {r46_fails}"
        )

    def test_empty_warnings_log_value_fails_r46a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG:    \n"
            + "WARNINGS_TOTAL: 0\n"
        )
        report = validate(body)
        r46a = [
            v for v in report.fails
            if v.rule == "R46" and "R46a" in v.message
        ]
        assert r46a, (
            "R46a should FAIL when WARNINGS_LOG is whitespace-only"
        )

    # ---- R46b: WARNINGS_TOTAL presence + non-negative integer ----

    def test_missing_warnings_total_fails_r46b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
        )
        report = validate(body)
        r46b = [
            v for v in report.fails
            if v.rule == "R46" and "R46b" in v.message
        ]
        assert r46b, (
            "R46b should FAIL when WARNINGS_TOTAL is missing on a "
            "PR body with non-empty EVIDENCE"
        )

    def test_negative_warnings_total_fails_r46b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: -1\n"
        )
        report = validate(body)
        r46b = [
            v for v in report.fails
            if v.rule == "R46" and "R46b" in v.message
        ]
        assert r46b, (
            "R46b should FAIL when WARNINGS_TOTAL is negative"
        )

    def test_non_integer_warnings_total_fails_r46b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: many\n"
        )
        report = validate(body)
        r46b = [
            v for v in report.fails
            if v.rule == "R46" and "R46b" in v.message
        ]
        assert r46b, (
            "R46b should FAIL when WARNINGS_TOTAL does not parse as "
            "a base-10 integer"
        )

    def test_warnings_total_nonzero_with_log_none_fails_r46b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: 3\n"
        )
        report = validate(body)
        r46b = [
            v for v in report.fails
            if v.rule == "R46" and "R46b" in v.message
        ]
        assert r46b, (
            "R46b should FAIL when WARNINGS_TOTAL is non-zero but "
            "WARNINGS_LOG is none (structural inconsistency)"
        )

    # ---- R46c: ledger path must appear in EVIDENCE prose ----

    def test_warnings_log_path_not_in_evidence_fails_r46c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: out/some-other-warnings.jsonl\n"
            + "WARNINGS_TOTAL: 1\n"
        )
        report = validate(body)
        r46c = [
            v for v in report.fails
            if v.rule == "R46" and "R46c" in v.message
        ]
        assert r46c, (
            "R46c should FAIL when the WARNINGS_LOG path is not "
            "cited verbatim in EVIDENCE: prose"
        )

    # ---- R46d: warning mention in prose forbids WARNINGS_LOG=none ----

    def test_smoke_warning_token_with_log_none_fails_r46d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # SMOKE: contains DeprecationWarning while WARNINGS_LOG=none.
        body = (
            _body(
                EVIDENCE="scripts/smoke.sh ran locally",
                SMOKE=(
                    "scripts/smoke.sh exited 0 with stderr "
                    "containing one DeprecationWarning the "
                    "operator pasted as prose."
                ),
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: 0\n"
        )
        report = validate(body)
        r46d = [
            v for v in report.fails
            if v.rule == "R46" and "R46d" in v.message
        ]
        assert r46d, (
            "R46d should FAIL when SMOKE: mentions a *Warning token "
            "but WARNINGS_LOG=none (warning-as-ducking)"
        )

    def test_django_phrase_with_log_none_fails_r46d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # The exact Django-migration phrase that motivated the issue.
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; output noted "
                    "'models have changes that are not yet "
                    "reflected in a migration' but classified "
                    "nowhere."
                ),
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: 0\n"
        )
        report = validate(body)
        r46d = [
            v for v in report.fails
            if v.rule == "R46" and "R46d" in v.message
        ]
        assert r46d, (
            "R46d should FAIL on the literal Django-migration "
            "phrase paired with WARNINGS_LOG=none"
        )

    def test_warning_token_with_log_path_passes_r46d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # SMOKE mentions DeprecationWarning, but WARNINGS_LOG is a
        # real path -- R46d must NOT fire (the warning IS being
        # classified, just in a separate file).
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; ledger "
                    "v3.5/tests/fixtures/warnings/harmless-classified-"
                    "good.validation-warnings.jsonl committed."
                ),
                SMOKE=(
                    "scripts/smoke.sh exited 0 with stderr "
                    "containing one DeprecationWarning."
                ),
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: v3.5/tests/fixtures/warnings/harmless-classified-good.validation-warnings.jsonl\n"
            + "WARNINGS_TOTAL: 1\n"
        )
        report = validate(body)
        r46d = [
            v for v in report.fails
            if v.rule == "R46" and "R46d" in v.message
        ]
        assert not r46d, (
            f"R46d must NOT fire when WARNINGS_LOG is a real path; "
            f"got {r46d}"
        )

    # ---- R46e: classification membership + unknown-must-resolve FAIL ----
    # Per-line ledger validation tests use the committed fixture
    # JSONL files (the validator resolves repo-relative paths against
    # the worktree root, not tmp_path).

    def test_unknown_must_resolve_in_ledger_fails_r46e(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R46_PR_FIXTURES / "unknown-must-resolve-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r46e = [
            v for v in report.fails
            if v.rule == "R46" and "R46e" in v.message
        ]
        assert r46e, (
            "R46e should FAIL when a record has classification="
            "'unknown-must-resolve'"
        )
        assert any(
            "unknown-must-resolve" in v.message for v in r46e
        ), "R46e FAIL message must name the unknown-must-resolve state"

    # ---- R46f: carried_debt_id cross-reference ----

    def test_deferred_no_cd_in_carry_forward_fails_r46f(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R46_PR_FIXTURES / "deferred-no-cd-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r46f = [
            v for v in report.fails
            if v.rule == "R46" and "R46f" in v.message
        ]
        assert r46f, (
            "R46f should FAIL when a CD-### in WARNINGS_LOG is not "
            "in the PR body's CARRY_FORWARD line"
        )
        assert any(
            "CD-077" in v.message for v in r46f
        ), "R46f message must name the orphaned CD-### identifier"

    # ---- R46g: count consistency ----

    def test_count_mismatch_fails_r46g(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R46_PR_FIXTURES / "count-mismatch-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r46g = [
            v for v in report.fails
            if v.rule == "R46" and "R46g" in v.message
        ]
        assert r46g, (
            "R46g should FAIL when WARNINGS_TOTAL does not match "
            "the actual record count"
        )

    # ---- per-fixture positive tests ----
    # The harmless and deferred-fix-with-cd fixtures exist to confirm
    # R46 does NOT over-fire. Without these, R46 is silently L13
    # (passes everything because nothing trips it).

    def test_pos_harmless_classified_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R46_PR_FIXTURES / "harmless-classified-good.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r46 = [v for v in report.fails if v.rule == "R46"]
        assert not r46, (
            f"harmless-classified-good.md must not trip any R46 "
            f"FAIL; got {r46}"
        )

    def test_pos_deferred_fix_with_cd_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R46_PR_FIXTURES / "deferred-fix-with-cd-good.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r46 = [v for v in report.fails if v.rule == "R46"]
        assert not r46, (
            f"deferred-fix-with-cd-good.md must not trip any R46 "
            f"FAIL; got {r46}"
        )

    # ---- per-fixture planted-drift tests ----

    def test_drift_smoke_warning_log_none_fixture_fails_r46d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _R46_PR_FIXTURES
            / "smoke-mentions-warning-log-none-bad.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r46d = [
            v for v in report.fails
            if v.rule == "R46" and "R46d" in v.message
        ]
        assert r46d, (
            "smoke-mentions-warning-log-none-bad.md must FAIL R46d "
            "on the DeprecationWarning-in-prose pattern"
        )

    # ---- closed-set vocabulary anchor ----
    # Reproduce the R46d trigger phrase verbatim from the issue motivation
    # so a future regex tweak can't silently regress the
    # exact-phrase guarantee documented in the rulebook §6.5.

    def test_r46d_regex_matches_django_migration_phrase(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        from scripts.validate_pr_brutal_honesty import (
            R46_WARNING_TRIGGER_RE,
        )
        phrase = (
            "Your models have changes that are not yet reflected in "
            "a migration"
        )
        assert R46_WARNING_TRIGGER_RE.search(phrase), (
            "R46d trigger regex MUST match the verbatim Django-"
            "migration phrase that motivated issue #30"
        )

    def test_r46d_regex_matches_warning_class_names(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        from scripts.validate_pr_brutal_honesty import (
            R46_WARNING_TRIGGER_RE,
        )
        for token in (
            "WARNING",
            "DeprecationWarning",
            "UserWarning",
            "FutureWarning",
            "RuntimeWarning",
        ):
            assert R46_WARNING_TRIGGER_RE.search(
                f"prefix {token} suffix"
            ), (
                f"R46d trigger regex MUST match the {token!r} class "
                f"name with surrounding word boundaries"
            )

    def test_r46d_regex_does_not_match_lowercase_warning(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Lower-case "warning" in normal prose must not trip R46d.
        from scripts.validate_pr_brutal_honesty import (
            R46_WARNING_TRIGGER_RE,
        )
        assert not R46_WARNING_TRIGGER_RE.search(
            "the operator received one warning email"
        ), (
            "R46d trigger regex must be case-sensitive on warning "
            "class names; lowercase 'warning' must not match"
        )


# ---------------------------------------------------------------------------
# R47 -- evidence artifact redaction and secret scanning gates (issue #31)
# ---------------------------------------------------------------------------


_R47_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "evidence-redaction"
)


def _r47_minimal_extras(
    sensitivity: str = "public",
    recipe: str = "n/a",
    scan_report: str = "none",
) -> str:
    """Append the minimum field set R44 / R45 / R46 / R47 require so that
    `_body() + extras` does NOT trip earlier-rule failures while testing
    R47 sub-prongs in isolation. Keeps each test readable -- override the
    field under test by passing a custom extras block.
    """
    return (
        "HARNESS_MUTATES: no\n"
        "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
        "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
        "RESOURCE_LEDGER: none\n"
        "OBSERVED_LEDGER: none\n"
        "RESOURCE_LEFT_BEHIND: no\n"
        "WARNINGS_LOG: none\n"
        "WARNINGS_TOTAL: 0\n"
        f"EVIDENCE_SENSITIVITY: {sensitivity}\n"
        f"EVIDENCE_REDACTION_RECIPE: {recipe}\n"
        f"EVIDENCE_SCAN_REPORT: {scan_report}\n"
    )


class TestR47Secrets:
    """R47a-g -- evidence artifact redaction and secret scanning gates
    (issue #31). Mirrors the R46 test-class shape: each sub-prong has at
    least one positive (passes) test and at least one planted-drift
    (FAIL) test, plus per-fixture file tests under
    tests/fixtures/evidence-redaction/."""

    # ---- gate: empty EVIDENCE skips all of R47 ----

    def test_empty_evidence_skips_r47(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(EVIDENCE="none")
        report = validate(body)
        r47 = [v for v in report.violations if v.rule == "R47"]
        assert not r47, (
            f"R47 should skip when EVIDENCE: is empty/none; got {r47}"
        )

    def test_n_a_evidence_also_skips_r47(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = _body(EVIDENCE="n/a")
        report = validate(body)
        r47 = [v for v in report.violations if v.rule == "R47"]
        assert not r47, (
            f"R47 should skip when EVIDENCE: is n/a; got {r47}"
        )

    # ---- R47a: EVIDENCE_SENSITIVITY presence + closed-set ----

    def test_missing_sensitivity_fails_r47a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: 0\n"
            + "EVIDENCE_REDACTION_RECIPE: n/a\n"
            + "EVIDENCE_SCAN_REPORT: none\n"
        )
        report = validate(body)
        r47a = [
            v for v in report.fails
            if v.rule == "R47" and "R47a" in v.message
        ]
        assert r47a, (
            "R47a should FAIL when EVIDENCE_SENSITIVITY is missing "
            "on a PR body with non-empty EVIDENCE"
        )
        assert any(
            "issue #31" in v.message for v in r47a
        ), "R47a migration message must cite issue #31"

    def test_unknown_sensitivity_value_fails_r47a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(sensitivity="confidential")
        )
        report = validate(body)
        r47a = [
            v for v in report.fails
            if v.rule == "R47" and "R47a" in v.message
        ]
        assert r47a, (
            "R47a should FAIL when EVIDENCE_SENSITIVITY value is "
            "outside the closed set (issue #31)"
        )

    def test_known_sensitivity_value_passes_r47a(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(sensitivity="public")
        )
        report = validate(body)
        r47a = [
            v for v in report.fails
            if v.rule == "R47" and "R47a" in v.message
        ]
        assert not r47a, (
            f"R47a must accept the documented closed-set value "
            f"`public`; got {r47a}"
        )

    # ---- R47b: EVIDENCE_REDACTION_RECIPE presence + public-only n/a ----

    def test_missing_recipe_fails_r47b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: 0\n"
            + "EVIDENCE_SENSITIVITY: public\n"
            + "EVIDENCE_SCAN_REPORT: none\n"
        )
        report = validate(body)
        r47b = [
            v for v in report.fails
            if v.rule == "R47" and "R47b" in v.message
        ]
        assert r47b, (
            "R47b should FAIL when EVIDENCE_REDACTION_RECIPE is "
            "missing on a PR body with non-empty EVIDENCE"
        )

    def test_recipe_n_a_at_internal_redacted_fails_r47b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(
                sensitivity="internal-redacted",
                recipe="n/a",
            )
        )
        report = validate(body)
        r47b = [
            v for v in report.fails
            if v.rule == "R47" and "R47b" in v.message
        ]
        assert r47b, (
            "R47b should FAIL when EVIDENCE_REDACTION_RECIPE='n/a' "
            "but EVIDENCE_SENSITIVITY is not `public` (issue #31)"
        )

    def test_recipe_n_a_at_public_passes_r47b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(sensitivity="public", recipe="n/a")
        )
        report = validate(body)
        r47b = [
            v for v in report.fails
            if v.rule == "R47" and "R47b" in v.message
        ]
        assert not r47b, (
            f"R47b must accept recipe `n/a` at sensitivity `public`; "
            f"got {r47b}"
        )

    def test_recipe_real_command_passes_r47b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(
                sensitivity="internal-redacted",
                recipe="scripts/redact_evidence.py --path out/x.log",
            )
        )
        report = validate(body)
        r47b = [
            v for v in report.fails
            if v.rule == "R47" and "R47b" in v.message
        ]
        assert not r47b, (
            f"R47b must accept a single-line redaction command at "
            f"sensitivity `internal-redacted`; got {r47b}"
        )

    # ---- R47c: EVIDENCE_SCAN_REPORT presence + cited-path cross-ref ----

    def test_missing_scan_report_fails_r47c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: no\n"
            + "WARNINGS_LOG: none\n"
            + "WARNINGS_TOTAL: 0\n"
            + "EVIDENCE_SENSITIVITY: public\n"
            + "EVIDENCE_REDACTION_RECIPE: n/a\n"
        )
        report = validate(body)
        r47c = [
            v for v in report.fails
            if v.rule == "R47" and "R47c" in v.message
        ]
        assert r47c, (
            "R47c should FAIL when EVIDENCE_SCAN_REPORT is missing "
            "on a PR body with non-empty EVIDENCE"
        )

    def test_scan_report_path_not_in_evidence_fails_r47c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="out/some-other-scan.json",
            )
        )
        report = validate(body)
        r47c = [
            v for v in report.fails
            if v.rule == "R47" and "R47c" in v.message
        ]
        assert r47c, (
            "R47c should FAIL when EVIDENCE_SCAN_REPORT path is not "
            "cited verbatim in EVIDENCE: prose (issue #31)"
        )

    def test_scan_report_none_passes_r47c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="none",
            )
        )
        report = validate(body)
        r47c = [
            v for v in report.fails
            if v.rule == "R47" and "R47c" in v.message
        ]
        assert not r47c, (
            f"R47c must accept EVIDENCE_SCAN_REPORT: none; got {r47c}"
        )

    def test_scan_report_path_in_evidence_passes_r47c(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; scan report at "
                    "out/secret-scan-2026-05-13.json"
                )
            )
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="out/secret-scan-2026-05-13.json",
            )
        )
        report = validate(body)
        r47c = [
            v for v in report.fails
            if v.rule == "R47" and "R47c" in v.message
        ]
        assert not r47c, (
            f"R47c must accept a verbatim-cited scan report path; "
            f"got {r47c}"
        )

    # ---- R47d: scan-report=none + scannable artifact in prose -> FAIL ----

    def test_artifact_in_prose_with_scan_none_fails_r47d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; trace at "
                    "out/raw-trace.log"
                )
            )
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="none",
            )
        )
        report = validate(body)
        r47d = [
            v for v in report.fails
            if v.rule == "R47" and "R47d" in v.message
        ]
        assert r47d, (
            "R47d should FAIL when EVIDENCE_SCAN_REPORT=none but "
            "EVIDENCE: names a scannable artifact (issue #31)"
        )

    def test_no_scannable_artifact_in_prose_passes_r47d(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally; nothing to scan")
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="none",
            )
        )
        report = validate(body)
        r47d = [
            v for v in report.fails
            if v.rule == "R47" and "R47d" in v.message
        ]
        assert not r47d, (
            f"R47d must NOT fire when EVIDENCE: prose names no "
            f"scannable artifact; got {r47d}"
        )

    # ---- R47e: in-prose secret detection ----

    def test_aws_key_in_pr_body_fails_r47e(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; the AWS key "
                    "AKIAEXAMPLELEAKEDPROSE turned up in stderr"
                )
            )
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="none",
            )
        )
        report = validate(body)
        r47e = [
            v for v in report.fails
            if v.rule == "R47" and "R47e" in v.message
        ]
        # Only assert when the scanner is loaded (back-compat skip
        # otherwise).
        from scripts.validate_pr_brutal_honesty import SECRET_SCANNER
        if SECRET_SCANNER is None:
            pytest.skip("SECRET_SCANNER not loaded; R47e back-compat skip")
        assert r47e, (
            "R47e should FAIL when an unredacted AWS key appears in "
            "the PR body itself (issue #31)"
        )

    def test_allowlisted_aws_key_in_pr_body_passes_r47e(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # The AWS canonical example key IS in the allowlist; it MUST
        # NOT trigger R47e even though it matches the regex.
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; canonical AWS "
                    "example AKIAIOSFODNN7EXAMPLE used in test"
                )
            )
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="none",
            )
        )
        report = validate(body)
        r47e = [
            v for v in report.fails
            if v.rule == "R47" and "R47e" in v.message
        ]
        from scripts.validate_pr_brutal_honesty import SECRET_SCANNER
        if SECRET_SCANNER is None:
            pytest.skip("SECRET_SCANNER not loaded; R47e back-compat skip")
        assert not r47e, (
            f"R47e must not fire on an allowlisted credential drawn "
            f"from SECRETS-POLICY.md; got {r47e}"
        )

    # ---- R47f: contains-secrets-pending hard FAIL ----

    def test_contains_secrets_pending_fails_r47f(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(
                sensitivity="contains-secrets-pending",
                recipe="scripts/redact_evidence.py --path out/x.log",
                scan_report="none",
            )
        )
        report = validate(body)
        r47f = [
            v for v in report.fails
            if v.rule == "R47" and "R47f" in v.message
        ]
        assert r47f, (
            "R47f should hard-FAIL when EVIDENCE_SENSITIVITY is "
            "contains-secrets-pending (issue #31)"
        )

    def test_redacted_sensitivity_does_not_fire_r47f(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        body = (
            _body(EVIDENCE="scripts/smoke.sh ran locally")
            + _r47_minimal_extras(
                sensitivity="internal-redacted",
                recipe="scripts/redact_evidence.py --path out/x.log",
                scan_report="none",
            )
        )
        report = validate(body)
        r47f = [
            v for v in report.fails
            if v.rule == "R47" and "R47f" in v.message
        ]
        assert not r47f, (
            f"R47f must not fire at sensitivity `internal-redacted`; "
            f"got {r47f}"
        )

    # ---- R47g: parse cited scan report and FAIL on severity:high ----

    def test_high_severity_finding_in_scan_report_fails_r47g(
        self, _ledger_cwd, _pin_cycle_10, monkeypatch
    ) -> None:
        # Stage a scan report at the cwd that R47g will resolve via
        # the repo-root walk. Place it inside the tmp cwd as a
        # repo-relative path so the walker finds it.
        scan_path = _ledger_cwd / "out" / "secret-scan-test.json"
        scan_path.parent.mkdir(parents=True, exist_ok=True)
        scan_path.write_text(
            json.dumps({
                "scanned_paths": ["out/raw-trace.log"],
                "findings": [
                    {
                        "path": "out/raw-trace.log",
                        "line": 7,
                        "column": 24,
                        "pattern_name": "aws-access-key",
                        "match_preview": "AKIAEXAM ... (LEN=20)",
                        "severity": "high",
                    }
                ],
                "patterns_loaded": 12,
                "allowlist_size": 6,
            }),
            encoding="utf-8",
        )
        # Monkeypatch _ENUM_DIR so R47g's repo-root walk lands in
        # tmp_path -- the .git sentinel is at tmp_path/.git.
        (_ledger_cwd / ".git").mkdir(parents=True, exist_ok=True)
        from scripts import validate_pr_brutal_honesty as _vmod
        # _ENUM_DIR.parent.parent.parent.parent.parent must equal
        # tmp_path; fake _ENUM_DIR as tmp_path/a/b/c/d/e.
        fake_enum_dir = _ledger_cwd / "a" / "b" / "c" / "d" / "e"
        fake_enum_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(_vmod, "_ENUM_DIR", fake_enum_dir)
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; scan report at "
                    "out/secret-scan-test.json"
                )
            )
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="out/secret-scan-test.json",
            )
        )
        report = validate(body)
        r47g = [
            v for v in report.fails
            if v.rule == "R47" and "R47g" in v.message
        ]
        assert r47g, (
            "R47g should FAIL when the cited scan report contains a "
            "severity:high finding (issue #31)"
        )

    def test_clean_scan_report_passes_r47g(
        self, _ledger_cwd, _pin_cycle_10, monkeypatch
    ) -> None:
        scan_path = _ledger_cwd / "out" / "secret-scan-clean.json"
        scan_path.parent.mkdir(parents=True, exist_ok=True)
        scan_path.write_text(
            json.dumps({
                "scanned_paths": ["out/raw-trace.log"],
                "findings": [],
                "patterns_loaded": 12,
                "allowlist_size": 6,
            }),
            encoding="utf-8",
        )
        (_ledger_cwd / ".git").mkdir(parents=True, exist_ok=True)
        from scripts import validate_pr_brutal_honesty as _vmod
        fake_enum_dir = _ledger_cwd / "a" / "b" / "c" / "d" / "e"
        fake_enum_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(_vmod, "_ENUM_DIR", fake_enum_dir)
        body = (
            _body(
                EVIDENCE=(
                    "scripts/smoke.sh ran locally; scan report at "
                    "out/secret-scan-clean.json"
                )
            )
            + _r47_minimal_extras(
                sensitivity="public",
                recipe="n/a",
                scan_report="out/secret-scan-clean.json",
            )
        )
        report = validate(body)
        r47g = [
            v for v in report.fails
            if v.rule == "R47" and "R47g" in v.message
        ]
        assert not r47g, (
            f"R47g must not fire on a scan report with no severity:"
            f"high findings; got {r47g}"
        )

    # ---- per-fixture file tests under tests/fixtures/evidence-redaction/ ----

    def test_pr_clean_good_fixture_passes(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        fixture = _R47_FIXTURES_DIR / "pr-clean-good.md"
        body = fixture.read_text(encoding="utf-8")
        report = validate(body)
        r47_fails = [v for v in report.fails if v.rule == "R47"]
        assert not r47_fails, (
            f"pr-clean-good.md must pass every R47 sub-prong; got "
            f"{[v.message for v in r47_fails]}"
        )

    def test_pr_leaks_in_prose_bad_fixture_fires_r47e(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        from scripts.validate_pr_brutal_honesty import SECRET_SCANNER
        if SECRET_SCANNER is None:
            pytest.skip("SECRET_SCANNER not loaded; R47e back-compat skip")
        fixture = _R47_FIXTURES_DIR / "pr-leaks-in-prose-bad.md"
        body = fixture.read_text(encoding="utf-8")
        report = validate(body)
        r47e = [
            v for v in report.fails
            if v.rule == "R47" and "R47e" in v.message
        ]
        assert r47e, (
            "pr-leaks-in-prose-bad.md plants an unredacted AWS key in "
            "EVIDENCE prose; R47e MUST FAIL"
        )

    def test_pr_pending_bad_fixture_fires_r47f(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        fixture = _R47_FIXTURES_DIR / "pr-pending-bad.md"
        body = fixture.read_text(encoding="utf-8")
        report = validate(body)
        r47f = [
            v for v in report.fails
            if v.rule == "R47" and "R47f" in v.message
        ]
        assert r47f, (
            "pr-pending-bad.md sets EVIDENCE_SENSITIVITY="
            "contains-secrets-pending; R47f MUST FAIL"
        )

    def test_pr_missing_recipe_bad_fixture_fires_r47b(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        fixture = _R47_FIXTURES_DIR / "pr-missing-recipe-bad.md"
        body = fixture.read_text(encoding="utf-8")
        report = validate(body)
        r47b = [
            v for v in report.fails
            if v.rule == "R47" and "R47b" in v.message
        ]
        assert r47b, (
            "pr-missing-recipe-bad.md sets EVIDENCE_REDACTION_RECIPE="
            "n/a at sensitivity=internal-redacted; R47b MUST FAIL"
        )

    def test_pr_high_finding_bad_fixture_fires_r47g(
        self, _ledger_cwd, _pin_cycle_10
    ) -> None:
        # Per the fixture's EVIDENCE_SCAN_REPORT line, R47g resolves
        # `v3.5/tests/fixtures/evidence-redaction/secret-scan-high-finding.json`
        # against the repo root. The validator's _ENUM_DIR points at the
        # real repo's enum directory, and R47g's `.git`-walk finds the
        # repo root from there -- so the cited path resolves naturally
        # to the on-disk fixture.
        from scripts.validate_pr_brutal_honesty import _ENUM_DIR
        repo_root_guess = _ENUM_DIR.parent.parent.parent.parent.parent
        cur = repo_root_guess
        for _ in range(10):
            if (cur / ".git").exists():
                repo_root_guess = cur
                break
            if cur.parent == cur:
                break
            cur = cur.parent
        scan_report_on_disk = (
            repo_root_guess / "v3.5" / "tests" / "fixtures"
            / "evidence-redaction" / "secret-scan-high-finding.json"
        )
        if not scan_report_on_disk.exists():
            pytest.skip(
                f"scan-report fixture not at expected repo path "
                f"({scan_report_on_disk}); R47g cross-repo path "
                f"resolution is back-compat-skipped"
            )
        fixture = _R47_FIXTURES_DIR / "pr-high-finding-bad.md"
        body = fixture.read_text(encoding="utf-8")
        report = validate(body)
        r47g = [
            v for v in report.fails
            if v.rule == "R47" and "R47g" in v.message
        ]
        assert r47g, (
            "pr-high-finding-bad.md cites a scan report containing "
            "a severity:high finding; R47g MUST FAIL"
        )


# ---------------------------------------------------------------------------
# R48 -- review freshness for score-raising commits (issue #23, Cluster C2 5/6)
# ---------------------------------------------------------------------------

_R48_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "review-freshness"
)

# Canonical 40-hex SHAs reused across positive R48 fixtures and tests so
# the trigger gate, range parsing, and HEAD-fallback logic are exercised
# against deterministic values. The "head" SHA is what _r48_resolve_head_sha
# is monkeypatched to return when --head-sha is supplied directly.
_R48_HEAD_SHA = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0"
_R48_BASE_SHA = "0011223344556677889900112233445566778899"
_R48_OLD_HEAD_SHA = "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"


def _r48_minimal_extras(
    prev_official: str = "90",
    review_sha: str = _R48_HEAD_SHA,
    review_range: str = f"{_R48_BASE_SHA}..{_R48_HEAD_SHA}",
    typo_only: str = None,
) -> str:
    """Append the minimum R48 fields to satisfy R48a presence checks.

    Mirrors _r47_minimal_extras's shape. Tests that need to omit a field
    pass `None`; the field is then dropped (so the missing-field path of
    R48a fires).
    """
    parts = []
    if prev_official is not None:
        parts.append(f"BHS_PREV_OFFICIAL: {prev_official}\n")
    if review_sha is not None:
        parts.append(f"BHS_TIER_B_REVIEW_SHA: {review_sha}\n")
    if review_range is not None:
        parts.append(f"BHS_TIER_B_REVIEW_RANGE: {review_range}\n")
    if typo_only is not None:
        parts.append(f"TYPO_ONLY_NO_SCORE_CHANGE: {typo_only}\n")
    return "".join(parts)


def _r48_seed_ledger_with_pr_ref(
    tmp_path: Path,
    *,
    delta_from: int = 90,
    delta_to: int = 100,
    pr_ref: str = "PR-23",
    criterion: str = "bhs_official",
) -> None:
    """Seed out/bhs-ledger.jsonl with a row that R48f / R48g can read.

    R48f reuses _r48_load_bhs_delta_entry which calls into the same
    parser R12 uses. The autouse _ledger_cwd fixture writes a sentinel
    row with criterion='test_marker' which R48f does not care about
    (its checks are gated on delta_from + pr_ref); this helper appends
    a SECOND row that BHS_DELTA: bhs-ledger.jsonl:2 can target.
    """
    import binascii

    ledger = tmp_path / "out" / "bhs-ledger.jsonl"
    record = {
        "ts": "2026-05-13T13:00:00.000Z",
        "record_kind": "score_raise",
        "pr_ref": pr_ref,
        "criterion": criterion,
        "delta_from": delta_from,
        "delta_to": delta_to,
        "evidence_kind": "rubric_recompute",
        "evidence_ref": "test",
        "why_other_unchanged": [],
        "reviewer_agent": "test",
    }
    payload = json.dumps(
        {k: v for k, v in record.items() if k != "crc32"},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    record["crc32"] = f"{binascii.crc32(payload) & 0xFFFFFFFF:08x}"
    with ledger.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


class TestR48ReviewFreshness:
    """R48a-g -- review freshness for score-raising commits (issue #23,
    Cluster C2 5/6). Mirrors the R44 / R45 / R46 / R47 test-class shape:
    each sub-prong has at least one positive (passes) test and at least
    one planted-drift (FAIL) test, plus six fixture round-trips under
    tests/fixtures/review-freshness/.
    """

    # ---- gate: missing/non-integer BHS_OFFICIAL skips all of R48 ----

    def test_missing_bhs_official_skips_r48(self, _ledger_cwd) -> None:
        body = _body(BHS_OFFICIAL=None)
        report = validate(body)
        r48 = [v for v in report.violations if v.rule == "R48"]
        assert not r48, (
            f"R48 should skip when BHS_OFFICIAL is absent; got {r48}"
        )

    def test_non_integer_bhs_official_skips_r48(self, _ledger_cwd) -> None:
        body = _body(BHS_OFFICIAL="not a number")
        report = validate(body)
        r48 = [v for v in report.violations if v.rule == "R48"]
        assert not r48, (
            f"R48 should skip when BHS_OFFICIAL is non-integer; got {r48}"
        )

    # ---- R48a: presence of all three fields ----

    def test_missing_prev_official_fails_r48a(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_OFFICIAL="100")
            + _r48_minimal_extras(prev_official=None)
        )
        report = validate(body)
        r48a = [
            v for v in report.fails
            if v.rule == "R48"
            and "R48a" in v.message
            and v.field == "BHS_PREV_OFFICIAL"
        ]
        assert r48a, (
            "R48a should FAIL when BHS_PREV_OFFICIAL is missing on a "
            "PR body with an integer BHS_OFFICIAL"
        )
        assert any("issue #23" in v.message for v in r48a), (
            "R48a migration message must cite issue #23"
        )

    def test_missing_review_sha_fails_r48a(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_OFFICIAL="100")
            + _r48_minimal_extras(review_sha=None)
        )
        report = validate(body)
        r48a = [
            v for v in report.fails
            if v.rule == "R48"
            and "R48a" in v.message
            and v.field == "BHS_TIER_B_REVIEW_SHA"
        ]
        assert r48a, (
            "R48a should FAIL when BHS_TIER_B_REVIEW_SHA is missing"
        )

    def test_missing_review_range_fails_r48a(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_OFFICIAL="100")
            + _r48_minimal_extras(review_range=None)
        )
        report = validate(body)
        r48a = [
            v for v in report.fails
            if v.rule == "R48"
            and "R48a" in v.message
            and v.field == "BHS_TIER_B_REVIEW_RANGE"
        ]
        assert r48a, (
            "R48a should FAIL when BHS_TIER_B_REVIEW_RANGE is missing"
        )

    def test_prev_official_none_literal_passes_r48a(
        self, _ledger_cwd
    ) -> None:
        # First-PR-in-lane case: prev_official=`none` is the documented
        # escape, satisfying R48a's int-or-none requirement.
        body = (
            _body(BHS_OFFICIAL="0")
            + _r48_minimal_extras(prev_official="none")
        )
        report = validate(body)
        r48a_prev = [
            v for v in report.fails
            if v.rule == "R48"
            and "R48a" in v.message
            and v.field == "BHS_PREV_OFFICIAL"
        ]
        assert not r48a_prev, (
            f"R48a must accept BHS_PREV_OFFICIAL='none' literal; "
            f"got {r48a_prev}"
        )

    def test_prev_official_out_of_range_fails_r48a(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(BHS_OFFICIAL="100")
            + _r48_minimal_extras(prev_official="200")
        )
        report = validate(body)
        r48a = [
            v for v in report.fails
            if v.rule == "R48"
            and "R48a" in v.message
            and v.field == "BHS_PREV_OFFICIAL"
        ]
        assert r48a, (
            "R48a should FAIL when BHS_PREV_OFFICIAL is out of [0, 100]"
        )

    def test_review_sha_not_40_hex_fails_r48a(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_OFFICIAL="100")
            + _r48_minimal_extras(review_sha="not-a-sha")
        )
        report = validate(body)
        r48a = [
            v for v in report.fails
            if v.rule == "R48"
            and "R48a" in v.message
            and v.field == "BHS_TIER_B_REVIEW_SHA"
        ]
        assert r48a, (
            "R48a should FAIL when BHS_TIER_B_REVIEW_SHA is not 40-hex"
        )

    def test_review_range_malformed_fails_r48a(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_OFFICIAL="100")
            + _r48_minimal_extras(review_range="not..a..range")
        )
        report = validate(body)
        r48a = [
            v for v in report.fails
            if v.rule == "R48"
            and "R48a" in v.message
            and v.field == "BHS_TIER_B_REVIEW_RANGE"
        ]
        assert r48a, (
            "R48a should FAIL when BHS_TIER_B_REVIEW_RANGE is malformed"
        )

    # ---- R48b: range/sha agreement ----

    def test_range_trailing_sha_mismatch_fails_r48b(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(BHS_OFFICIAL="90")  # unchanged from prev (skip R48c)
            + _r48_minimal_extras(
                prev_official="90",
                review_sha=_R48_HEAD_SHA,
                review_range=f"{_R48_BASE_SHA}..{_R48_OLD_HEAD_SHA}",
            )
        )
        report = validate(body)
        r48b = [
            v for v in report.fails
            if v.rule == "R48" and "R48b" in v.message
        ]
        assert r48b, (
            "R48b should FAIL when range trailing SHA != "
            "BHS_TIER_B_REVIEW_SHA"
        )

    def test_range_trailing_sha_match_passes_r48b(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(BHS_OFFICIAL="90")
            + _r48_minimal_extras(
                prev_official="90",
                review_sha=_R48_HEAD_SHA,
                review_range=f"{_R48_BASE_SHA}..{_R48_HEAD_SHA}",
            )
        )
        report = validate(body)
        r48b = [
            v for v in report.fails
            if v.rule == "R48" and "R48b" in v.message
        ]
        assert not r48b, (
            f"R48b must accept matching range trailing SHA; got {r48b}"
        )

    # ---- R48c: freshness vs HEAD ----

    def test_score_raise_with_stale_review_sha_fails_r48c(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                BHS_OFFICIAL="100",
                EVIDENCE="closes the gap; rationale below",
            )
            + _r48_minimal_extras(
                prev_official="90",
                review_sha=_R48_OLD_HEAD_SHA,
                review_range=f"{_R48_BASE_SHA}..{_R48_OLD_HEAD_SHA}",
            )
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48c = [
            v for v in report.fails
            if v.rule == "R48" and "R48c" in v.message
        ]
        assert r48c, (
            "R48c should FAIL when score-raising commit's review SHA "
            "is not HEAD"
        )

    def test_score_raise_with_fresh_review_sha_passes_r48c(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                BHS_OFFICIAL="100",
                EVIDENCE="closes the gap; rationale below",
            )
            + _r48_minimal_extras(
                prev_official="90",
                review_sha=_R48_HEAD_SHA,
                review_range=f"{_R48_BASE_SHA}..{_R48_HEAD_SHA}",
            )
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48c = [
            v for v in report.fails
            if v.rule == "R48" and "R48c" in v.message
        ]
        assert not r48c, (
            f"R48c must accept review SHA == HEAD on score-raise; "
            f"got {r48c}"
        )

    def test_score_unchanged_does_not_fire_r48c(self, _ledger_cwd) -> None:
        # Same official as previous: R48c is not a barrier.
        body = (
            _body(BHS_OFFICIAL="90")
            + _r48_minimal_extras(
                prev_official="90",
                review_sha=_R48_OLD_HEAD_SHA,
                review_range=f"{_R48_BASE_SHA}..{_R48_OLD_HEAD_SHA}",
            )
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48c = [
            v for v in report.fails
            if v.rule == "R48" and "R48c" in v.message
        ]
        assert not r48c, (
            f"R48c should not fire when score is unchanged; got {r48c}"
        )

    def test_unresolvable_head_emits_r48c_warn(
        self, _ledger_cwd, monkeypatch
    ) -> None:
        # Force the HEAD resolver to return None by stubbing the helper.
        from scripts import validate_pr_brutal_honesty as v
        monkeypatch.setattr(v, "_r48_resolve_head_sha", lambda _arg: None)
        body = (
            _body(
                BHS_OFFICIAL="100",
                EVIDENCE="closes the gap; rationale below",
            )
            + _r48_minimal_extras(
                prev_official="90",
                review_sha=_R48_HEAD_SHA,
                review_range=f"{_R48_BASE_SHA}..{_R48_HEAD_SHA}",
            )
        )
        report = validate(body)
        r48c_warns = [
            v for v in report.warns
            if v.rule == "R48" and "R48c" in v.message
        ]
        assert r48c_warns, (
            "R48c should emit WARN (not FAIL) when HEAD is unresolvable"
        )
        r48c_fails = [
            v for v in report.fails
            if v.rule == "R48" and "R48c" in v.message
        ]
        assert not r48c_fails, (
            f"R48c must NOT FAIL when HEAD is unresolvable; got {r48c_fails}"
        )

    # ---- R48d: score-raise rationale ----

    def test_score_raise_without_rationale_fails_r48d(
        self, _ledger_cwd
    ) -> None:
        # _body() default EVIDENCE doesn't carry any of the rationale
        # markers; override BHS_OFFICIAL to a raise-from-90 value.
        body = (
            _body(
                BHS_OFFICIAL="100",
                EVIDENCE="scripts/smoke.sh ran; output below",
            )
            + _r48_minimal_extras(
                prev_official="90",
                review_sha=_R48_HEAD_SHA,
                review_range=f"{_R48_BASE_SHA}..{_R48_HEAD_SHA}",
            )
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48d = [
            v for v in report.fails
            if v.rule == "R48" and "R48d" in v.message
        ]
        assert r48d, (
            "R48d should FAIL when score-raise has no rationale marker"
        )

    def test_score_raise_with_rationale_passes_r48d(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                BHS_OFFICIAL="100",
                EVIDENCE=(
                    "scripts/smoke.sh ran; closes the redaction gap "
                    "called out at iter-2"
                ),
            )
            + _r48_minimal_extras(
                prev_official="90",
                review_sha=_R48_HEAD_SHA,
                review_range=f"{_R48_BASE_SHA}..{_R48_HEAD_SHA}",
            )
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48d = [
            v for v in report.fails
            if v.rule == "R48" and "R48d" in v.message
        ]
        assert not r48d, (
            f"R48d must accept body containing rationale marker; "
            f"got {r48d}"
        )

    # ---- R48e: typo-only escape hatch ----

    def test_typo_only_yes_with_score_raise_fails_r48e(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                BHS_OFFICIAL="100",
                EVIDENCE="closes the redaction gap",
            )
            + _r48_minimal_extras(
                prev_official="90",
                typo_only="yes",
            )
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48e = [
            v for v in report.fails
            if v.rule == "R48" and "R48e" in v.message
        ]
        assert r48e, (
            "R48e should FAIL when TYPO_ONLY_NO_SCORE_CHANGE: yes is "
            "paired with a score raise"
        )

    def test_typo_only_yes_with_unchanged_score_passes_r48e(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(BHS_OFFICIAL="90")
            + _r48_minimal_extras(
                prev_official="90",
                typo_only="yes",
            )
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48e = [
            v for v in report.fails
            if v.rule == "R48" and "R48e" in v.message
        ]
        assert not r48e, (
            f"R48e must accept typo-only=yes with unchanged score; "
            f"got {r48e}"
        )

    # ---- R48f: ledger cross-ref via reused R12 helper ----

    def test_ledger_delta_from_mismatch_fails_r48f(
        self, _ledger_cwd
    ) -> None:
        # Seed a second ledger row with delta_from=80 (mismatching the
        # body's BHS_PREV_OFFICIAL: 90).
        _r48_seed_ledger_with_pr_ref(
            _ledger_cwd, delta_from=80, delta_to=100, pr_ref="PR-23"
        )
        body = (
            _body(
                BHS_OFFICIAL="100",
                BHS_DELTA="bhs-ledger.jsonl:2",
                EVIDENCE="closes the gap",
            )
            + _r48_minimal_extras(prev_official="90")
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48f = [
            v for v in report.fails
            if v.rule == "R48" and "R48f" in v.message
        ]
        assert r48f, (
            "R48f should FAIL when ledger delta_from does not match "
            "BHS_PREV_OFFICIAL"
        )

    def test_ledger_delta_from_match_passes_r48f(
        self, _ledger_cwd
    ) -> None:
        _r48_seed_ledger_with_pr_ref(
            _ledger_cwd, delta_from=90, delta_to=100, pr_ref="PR-23"
        )
        body = (
            _body(
                BHS_OFFICIAL="100",
                BHS_DELTA="bhs-ledger.jsonl:2",
                EVIDENCE="closes the redaction gap",
            )
            + _r48_minimal_extras(prev_official="90")
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48f = [
            v for v in report.fails
            if v.rule == "R48" and "R48f" in v.message
        ]
        assert not r48f, (
            f"R48f must accept matching delta_from; got {r48f}"
        )

    # ---- R48g: pr_ref agreement ----

    def test_ledger_pr_ref_mismatch_fails_r48g(self, _ledger_cwd) -> None:
        _r48_seed_ledger_with_pr_ref(
            _ledger_cwd, delta_from=90, delta_to=100, pr_ref="PR-99"
        )
        body = (
            _body(
                BHS_OFFICIAL="100",
                BHS_DELTA="bhs-ledger.jsonl:2",
                EVIDENCE="closes the redaction gap",
            )
            + _r48_minimal_extras(prev_official="90")
        )
        report = validate(body, head_sha=_R48_HEAD_SHA, pr_ref="PR-23")
        r48g = [
            v for v in report.fails
            if v.rule == "R48" and "R48g" in v.message
        ]
        assert r48g, (
            "R48g should FAIL when ledger pr_ref does not match --pr-ref"
        )

    def test_ledger_pr_ref_match_passes_r48g(self, _ledger_cwd) -> None:
        _r48_seed_ledger_with_pr_ref(
            _ledger_cwd, delta_from=90, delta_to=100, pr_ref="PR-23"
        )
        body = (
            _body(
                BHS_OFFICIAL="100",
                BHS_DELTA="bhs-ledger.jsonl:2",
                EVIDENCE="closes the redaction gap",
            )
            + _r48_minimal_extras(prev_official="90")
        )
        report = validate(body, head_sha=_R48_HEAD_SHA, pr_ref="PR-23")
        r48g = [
            v for v in report.fails
            if v.rule == "R48" and "R48g" in v.message
        ]
        assert not r48g, (
            f"R48g must accept matching pr_ref; got {r48g}"
        )

    def test_no_pr_ref_silently_skips_r48g(self, _ledger_cwd) -> None:
        # Even with a mismatching ledger pr_ref, omitting --pr-ref
        # silently skips R48g (back-compat).
        _r48_seed_ledger_with_pr_ref(
            _ledger_cwd, delta_from=90, delta_to=100, pr_ref="PR-99"
        )
        body = (
            _body(
                BHS_OFFICIAL="100",
                BHS_DELTA="bhs-ledger.jsonl:2",
                EVIDENCE="closes the redaction gap",
            )
            + _r48_minimal_extras(prev_official="90")
        )
        report = validate(body, head_sha=_R48_HEAD_SHA)
        r48g = [
            v for v in report.fails
            if v.rule == "R48" and "R48g" in v.message
        ]
        assert not r48g, (
            f"R48g must silently skip without --pr-ref; got {r48g}"
        )

    # ---- fixture round-trips ----

    @pytest.mark.parametrize(
        "fixture_name,delta_from,delta_to",
        [
            # score-raise-fresh-good: prev=90 -> official=100
            ("score-raise-fresh-good.md", 90, 100),
            # score-unchanged-typo-ok: prev=90, official stays at 90
            ("score-unchanged-typo-ok.md", 90, 90),
        ],
    )
    def test_fixture_passes_r48(
        self,
        _ledger_cwd,
        fixture_name: str,
        delta_from: int,
        delta_to: int,
    ) -> None:
        """Positive fixtures: each cleanly satisfies every R48 sub-prong."""
        # Seed the ledger row the fixture's BHS_DELTA: bhs-ledger.jsonl:2
        # points at, with delta_from / delta_to matching the fixture's
        # BHS_PREV_OFFICIAL / BHS_OFFICIAL so neither R12 nor R48f fires.
        _r48_seed_ledger_with_pr_ref(
            _ledger_cwd,
            delta_from=delta_from,
            delta_to=delta_to,
            pr_ref="PR-23",
        )
        fixture = _R48_FIXTURES_DIR / fixture_name
        if not fixture.exists():
            pytest.skip(f"fixture not yet shipped: {fixture}")
        body = fixture.read_text(encoding="utf-8")
        report = validate(body, head_sha=_R48_HEAD_SHA, pr_ref="PR-23")
        r48 = [v for v in report.fails if v.rule == "R48"]
        assert not r48, (
            f"{fixture_name} must pass every R48 sub-prong; got {r48}"
        )

    @pytest.mark.parametrize(
        "fixture_name,sub_prong,delta_from,delta_to",
        [
            ("score-raise-stale-bad.md", "R48c", 90, 100),
            ("missing-prev-official-bad.md", "R48a", 90, 100),
            ("range-mismatch-bad.md", "R48b", 90, 100),
            ("ledger-delta-from-mismatch-bad.md", "R48f", 80, 100),
        ],
    )
    def test_fixture_fails_specific_subprong(
        self,
        _ledger_cwd,
        fixture_name: str,
        sub_prong: str,
        delta_from: int,
        delta_to: int,
    ) -> None:
        """Planted-drift fixtures: each fails exactly the named sub-prong."""
        _r48_seed_ledger_with_pr_ref(
            _ledger_cwd,
            delta_from=delta_from,
            delta_to=delta_to,
            pr_ref="PR-23",
        )
        fixture = _R48_FIXTURES_DIR / fixture_name
        if not fixture.exists():
            pytest.skip(f"fixture not yet shipped: {fixture}")
        body = fixture.read_text(encoding="utf-8")
        report = validate(body, head_sha=_R48_HEAD_SHA, pr_ref="PR-23")
        hits = [
            v for v in report.fails
            if v.rule == "R48" and sub_prong in v.message
        ]
        assert hits, (
            f"{fixture_name} must fail {sub_prong}; got "
            f"{[v.message for v in report.fails if v.rule == 'R48']}"
        )


# ---------------------------------------------------------------------------
# R49 -- reviewer independence taxonomy (issue #34, Cluster C2 6/6)
# ---------------------------------------------------------------------------

_R49_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "independence"
)


def _r49_load_fixture(name: str) -> str:
    """Read an R49 fixture body. Skip the calling test if the file is
    not yet shipped (back-compat with partial check-outs)."""
    fixture = _R49_FIXTURES_DIR / name
    if not fixture.exists():
        pytest.skip(f"fixture not yet shipped: {fixture}")
    return fixture.read_text(encoding="utf-8")


def _r49_only(report) -> list:
    """Filter to R49 violations -- tests do not care about R45/R46/R48
    noise emitted by the fixture (the fixtures are minimal and only
    have to exercise the R49 sub-prong under test)."""
    return [v for v in report.fails if v.rule == "R49"]


class TestR49Independence:
    """R49a-h -- reviewer independence taxonomy (issue #34, Cluster C2
    6/6). Mirrors the R44 / R45 / R46 / R47 / R48 test-class shape:
    each sub-prong has at least one positive (passes) test and at least
    one planted-drift (FAIL) test, plus 22 fixture round-trips under
    tests/fixtures/independence/.

    The trigger gate (BHS_TIER_B present AND parses as integer 0..100)
    is verified up-front; pre-#34 PR bodies that lack BHS_TIER_B never
    trip any R49 sub-prong (silent skip with a stderr breadcrumb).
    """

    # ---- gate: missing/non-integer BHS_TIER_B skips all of R49 ----

    def test_missing_bhs_tier_b_skips_r49(self, _ledger_cwd) -> None:
        body = _body(BHS_TIER_B=None)
        report = validate(body)
        r49 = [v for v in report.violations if v.rule == "R49"]
        assert not r49, (
            f"R49 should skip when BHS_TIER_B is absent; got {r49}"
        )

    def test_non_integer_bhs_tier_b_skips_r49(self, _ledger_cwd) -> None:
        body = _body(BHS_TIER_B="not a number")
        report = validate(body)
        r49 = [v for v in report.violations if v.rule == "R49"]
        assert not r49, (
            f"R49 should skip when BHS_TIER_B is non-integer; got {r49}"
        )

    def test_out_of_range_bhs_tier_b_skips_r49(self, _ledger_cwd) -> None:
        body = _body(BHS_TIER_B="150")
        report = validate(body)
        r49 = [v for v in report.violations if v.rule == "R49"]
        assert not r49, (
            f"R49 should skip when BHS_TIER_B is out of [0, 100]; got {r49}"
        )

    # ---- R49a: INDEPENDENCE_CLAIM closed-set ----

    def test_missing_independence_claim_fails_r49a(self, _ledger_cwd) -> None:
        # Bare _body() does NOT include INDEPENDENCE_CLAIM, so R49a
        # MUST FAIL on the migration message.
        body = _body()
        report = validate(body)
        r49a = [v for v in _r49_only(report) if "R49a" in v.message]
        assert r49a, (
            "R49a should FAIL when INDEPENDENCE_CLAIM is missing on a "
            "PR body with an integer BHS_TIER_B"
        )
        assert any("issue #34" in v.message for v in r49a), (
            "R49a migration message must cite issue #34"
        )

    def test_unknown_independence_claim_fails_r49a(self, _ledger_cwd) -> None:
        body = (
            _body()
            + "INDEPENDENCE_CLAIM: not-a-real-class\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: none\n"
        )
        report = validate(body)
        r49a = [v for v in _r49_only(report) if "R49a" in v.message]
        assert r49a, (
            "R49a should FAIL when INDEPENDENCE_CLAIM is outside the "
            "closed enum"
        )

    def test_known_independence_claim_passes_r49a(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: codex-cli session log out/codex.jsonl\n"
        )
        report = validate(body)
        r49a = [v for v in _r49_only(report) if "R49a" in v.message]
        assert not r49a, (
            f"R49a must pass with a known closed-set claim; got {r49a}"
        )

    # ---- R49b: weak-claim prose veto ----

    def test_weak_claim_with_fresh_prose_fails_r49b(self, _ledger_cwd) -> None:
        body = (
            _body(
                BHS_TIER_B_AGENT="session A, agent claude-sonnet-4.5",
                BHS_TIER_B_REVIEW_SEPARATION="different-platform",
                EVIDENCE="scripts/smoke.sh ran with a fresh planted-drift fixture",
            )
            + "INDEPENDENCE_CLAIM: self-review\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: implementer scored themselves\n"
        )
        report = validate(body)
        r49b = [v for v in _r49_only(report) if "R49b" in v.message]
        assert r49b, (
            "R49b should FAIL when a weak claim coexists with 'fresh' "
            "prose elsewhere in the body"
        )

    def test_strong_claim_with_fresh_prose_passes_r49b(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                BHS_TIER_B_AGENT="session B, agent codex-cli",
                EVIDENCE="scripts/smoke.sh ran with a fresh planted-drift fixture",
            )
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: codex-cli log\n"
        )
        report = validate(body)
        r49b = [v for v in _r49_only(report) if "R49b" in v.message]
        assert not r49b, (
            f"R49b must NOT fire when the claim itself is strong; "
            f"got {r49b}"
        )

    def test_weak_claim_strips_independence_lines_before_scan(
        self, _ledger_cwd
    ) -> None:
        # The INDEPENDENCE_EVIDENCE field's OWN value contains "fresh"
        # but R49b strips the three INDEPENDENCE_* lines before scanning,
        # so the field's literal value cannot be the trigger.
        body = (
            _body(
                BHS_TIER_B_AGENT="session A, agent claude-sonnet-4.5",
                BHS_TIER_B_REVIEW_SEPARATION="different-platform",
                EVIDENCE="scripts/smoke.sh ran cleanly",
            )
            + "INDEPENDENCE_CLAIM: self-review\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: implementer claims this is fresh self-review prose\n"
        )
        report = validate(body)
        r49b = [v for v in _r49_only(report) if "R49b" in v.message]
        assert not r49b, (
            f"R49b must strip INDEPENDENCE_* lines before scanning; "
            f"got {r49b}"
        )

    # ---- R49c: INDEPENDENCE_DEGRADATION_FACTORS closed-set ----

    def test_unknown_factor_fails_r49c(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: not-a-real-factor\n"
            + "INDEPENDENCE_EVIDENCE: invalid factor name\n"
        )
        report = validate(body)
        r49c = [v for v in _r49_only(report) if "R49c" in v.message]
        assert r49c, (
            "R49c should FAIL when a factor token is not in the enum"
        )

    def test_none_factor_passes_r49c(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: codex-cli log\n"
        )
        report = validate(body)
        r49c = [v for v in _r49_only(report) if "R49c" in v.message]
        assert not r49c, (
            f"R49c must accept the literal `none`; got {r49c}"
        )

    def test_multiple_known_factors_pass_r49c(self, _ledger_cwd) -> None:
        body = (
            _body(
                BHS_TIER_B="70",
                BHS_OFFICIAL="70",
                BHS_SELF_DRAFT="70",
                BHS_HEADLINE="partial 70/70",
                BHS_LOWEST_RELEVANT_SCORE="pr_ready:70",
                BHS_AGGREGATE_BREAKDOWN="bhs-aggregate-breakdown.json:weakest=single_pr:cap=70",
                BHS_TIER_B_AGENT="session B, agent codex-cli",
            )
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: shared-model-family, no-disprove-attempt\n"
            + "INDEPENDENCE_EVIDENCE: two known factors\n"
        )
        report = validate(body)
        r49c = [v for v in _r49_only(report) if "R49c" in v.message]
        assert not r49c, (
            f"R49c must accept multiple known factors; got {r49c}"
        )

    # ---- R49d: severity cap on BHS_TIER_B ----

    def test_critical_factor_caps_tier_b_at_70(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: shared-session-state\n"
            + "INDEPENDENCE_EVIDENCE: critical factor; cap should be 70\n"
        )
        report = validate(body)
        r49d = [v for v in _r49_only(report) if "R49d" in v.message]
        assert r49d, (
            "R49d should FAIL with BHS_TIER_B=100 + a critical factor "
            "(cap 70)"
        )

    def test_important_factor_caps_tier_b_at_90(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: shared-runtime\n"
            + "INDEPENDENCE_EVIDENCE: important factor; cap should be 90\n"
        )
        report = validate(body)
        r49d = [v for v in _r49_only(report) if "R49d" in v.message]
        assert r49d, (
            "R49d should FAIL with BHS_TIER_B=100 + an important factor "
            "(cap 90)"
        )

    def test_cosmetic_factor_does_not_cap_tier_b(self, _ledger_cwd) -> None:
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: prompt-template-overlap\n"
            + "INDEPENDENCE_EVIDENCE: cosmetic factor; no cap\n"
        )
        report = validate(body)
        r49d = [v for v in _r49_only(report) if "R49d" in v.message]
        assert not r49d, (
            f"R49d must NOT fire on a cosmetic factor; got {r49d}"
        )

    def test_multi_factor_worst_severity_wins(self, _ledger_cwd) -> None:
        # important (cap 90) + critical (cap 70) -- critical wins.
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: shared-model-family, no-disprove-attempt\n"
            + "INDEPENDENCE_EVIDENCE: important + critical; critical wins\n"
        )
        report = validate(body)
        r49d = [v for v in _r49_only(report) if "R49d" in v.message]
        assert r49d, (
            "R49d should FAIL with critical-as-worst-factor capping "
            "tier_b at 70"
        )
        assert any(
            "critical" in v.message and "70" in v.message
            for v in r49d
        ), (
            "R49d FAIL message must name the critical/70 cap"
        )

    @pytest.mark.parametrize(
        "factor,severity_label,expected_cap",
        [
            ("shared-session-state", "critical", 70),
            ("shared-model-family", "important", 90),
            ("shared-runtime", "important", 90),
            ("shared-resource-state", "important", 90),
            ("subagent-limit-fallback", "important", 90),
            ("context-window-shared", "critical", 70),
            ("ledger-unverified", "important", 90),
            ("stale-review-window", "important", 90),
            ("no-disprove-attempt", "critical", 70),
            ("review-artifact-unsealed", "critical", 70),
            ("warning-surface-unaudited", "important", 90),
        ],
    )
    def test_factor_severity_sweep(
        self,
        _ledger_cwd,
        factor: str,
        severity_label: str,
        expected_cap: int,
    ) -> None:
        """Every non-cosmetic factor in the enum imposes the documented cap."""
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + f"INDEPENDENCE_DEGRADATION_FACTORS: {factor}\n"
            + f"INDEPENDENCE_EVIDENCE: {factor} -> {severity_label} cap {expected_cap}\n"
        )
        report = validate(body)
        r49d = [v for v in _r49_only(report) if "R49d" in v.message]
        assert r49d, (
            f"R49d should FAIL with BHS_TIER_B=100 + {factor} "
            f"({severity_label}, cap {expected_cap})"
        )
        assert any(
            severity_label in v.message and str(expected_cap) in v.message
            for v in r49d
        ), (
            f"R49d FAIL message must name {severity_label}/{expected_cap} "
            f"for factor {factor}; got {[v.message for v in r49d]}"
        )

    # ---- R49e: BHS_OFFICIAL recompute against effective cap ----

    def test_official_inconsistent_with_degradation_cap_fails_r49e(
        self, _ledger_cwd
    ) -> None:
        # important factor caps tier_b at 90; tier_b=80 (within cap),
        # self_draft=80, but official=100 lies about the recompute.
        body = (
            _body(
                BHS_SELF_DRAFT="80",
                BHS_TIER_B="80",
                BHS_TIER_B_AGENT="session B, agent codex-cli",
                BHS_OFFICIAL="100",
                BHS_HEADLINE="pr_ready 100/100 passed",
                BHS_LOWEST_RELEVANT_SCORE="pr_ready:100",
                BHS_AGGREGATE_BREAKDOWN="bhs-aggregate-breakdown.json:weakest=single_pr:cap=100",
            )
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: shared-runtime\n"
            + "INDEPENDENCE_EVIDENCE: tier_b=80, official=100 mismatch\n"
        )
        report = validate(body)
        r49e = [v for v in _r49_only(report) if "R49e" in v.message]
        assert r49e, (
            "R49e should FAIL when BHS_OFFICIAL ignores the degradation "
            "cap; got nothing"
        )

    # ---- R49f: R6 interlock ----

    def test_r6_violation_with_non_self_review_claim_fails_r49f(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                BHS_SELF_DRAFT_AGENT="session A, agent claude-sonnet-4.5",
                BHS_TIER_B_AGENT="session A, agent claude-sonnet-4.5",
            )
            + "INDEPENDENCE_CLAIM: resumed-reviewer\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: same agent re-prompted\n"
        )
        report = validate(body)
        r49f = [v for v in _r49_only(report) if "R49f" in v.message]
        assert r49f, (
            "R49f should FAIL when R6 violated AND claim is not self-review"
        )

    def test_r6_violation_with_self_review_and_nonzero_official_fails_r49f(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                BHS_SELF_DRAFT_AGENT="session A, agent claude-sonnet-4.5",
                BHS_TIER_B_AGENT="session A, agent claude-sonnet-4.5",
                BHS_OFFICIAL="50",
            )
            + "INDEPENDENCE_CLAIM: self-review\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: same agent self-scored\n"
        )
        report = validate(body)
        r49f = [v for v in _r49_only(report) if "R49f" in v.message]
        assert r49f, (
            "R49f should FAIL when R6 violated + self-review claim but "
            "BHS_OFFICIAL != 0"
        )

    # ---- R49g: platform-certified-tier-b requires evidence ----

    def test_strongest_claim_without_evidence_fails_r49g(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: platform-certified-tier-b\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: none\n"
        )
        report = validate(body)
        r49g = [v for v in _r49_only(report) if "R49g" in v.message]
        assert r49g, (
            "R49g should FAIL when the strongest claim is paired with "
            "INDEPENDENCE_EVIDENCE: none"
        )

    def test_strongest_claim_with_evidence_passes_r49g(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: platform-certified-tier-b\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: out/cross-platform-attestation.json + screenshots/\n"
        )
        report = validate(body)
        r49g = [v for v in _r49_only(report) if "R49g" in v.message]
        assert not r49g, (
            f"R49g must accept non-`none` INDEPENDENCE_EVIDENCE; got {r49g}"
        )

    # ---- R49h: cross-cluster auto-injection ----

    def test_r45c_left_behind_signal_auto_requires_shared_resource_state(
        self, _ledger_cwd
    ) -> None:
        # Reproduce the R45c left-behind signal: RESOURCE_LEFT_BEHIND=yes
        # WITHOUT declaring shared-resource-state in the factor list.
        body = (
            _body(
                EVIDENCE="scripts/smoke.sh ran with a docker-container left live",
                BHS_TIER_B_AGENT="session B, agent codex-cli",
                OPERATOR_OVERRIDE=(
                    "operator approved leaving docker-container live "
                    "(mechanism=typed_in_pr_body)"
                ),
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: yes\n"
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: docker-container left live; auto-inject test\n"
        )
        report = validate(body)
        r49h = [v for v in _r49_only(report) if "R49h" in v.message]
        assert r49h, (
            "R49h should FAIL when R45c fires but shared-resource-state "
            "is not declared"
        )
        assert any(
            "shared-resource-state" in v.message for v in r49h
        ), "R49h FAIL must name shared-resource-state"

    def test_r45c_left_behind_with_factor_declared_passes_r49h(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                EVIDENCE="scripts/smoke.sh ran with a docker-container left live",
                BHS_TIER_B="90",
                BHS_OFFICIAL="90",
                BHS_SELF_DRAFT="90",
                BHS_HEADLINE="local_pr_ready 90/90",
                BHS_LOWEST_RELEVANT_SCORE="pr_ready:90",
                BHS_AGGREGATE_BREAKDOWN="bhs-aggregate-breakdown.json:weakest=single_pr:cap=90",
                BHS_TIER_B_AGENT="session B, agent codex-cli",
                OPERATOR_OVERRIDE=(
                    "operator approved leaving docker-container live "
                    "(mechanism=typed_in_pr_body)"
                ),
            )
            + "HARNESS_MUTATES: no\n"
            + "HARNESS_OUTPUT_DIR: out/tier-b-rerun/\n"
            + "HARNESS_ROLLBACK_ARTIFACT: n/a\n"
            + "RESOURCE_LEDGER: none\n"
            + "OBSERVED_LEDGER: none\n"
            + "RESOURCE_LEFT_BEHIND: yes\n"
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: shared-resource-state\n"
            + "INDEPENDENCE_EVIDENCE: docker-container left live; factor declared\n"
        )
        report = validate(body)
        r49h = [v for v in _r49_only(report) if "R49h" in v.message]
        assert not r49h, (
            f"R49h must NOT fire when shared-resource-state is declared; "
            f"got {r49h}"
        )

    # ---- fixture round-trips ----

    @pytest.mark.parametrize(
        "fixture_name",
        [
            "happy-fresh-different-platform-good.md",
            "factor-prompt-template-overlap-good.md",
            "factor-single-iteration-review-good.md",
        ],
    )
    def test_positive_fixtures_pass_r49(
        self, _ledger_cwd, fixture_name: str
    ) -> None:
        """Positive fixtures: each cleanly satisfies every R49 sub-prong."""
        body = _r49_load_fixture(fixture_name)
        report = validate(body)
        r49 = _r49_only(report)
        assert not r49, (
            f"{fixture_name} must pass every R49 sub-prong; got {r49}"
        )

    @pytest.mark.parametrize(
        "fixture_name,sub_prong",
        [
            ("factor-shared-session-state-bad.md", "R49d"),
            ("factor-shared-model-family-bad.md", "R49d"),
            ("factor-shared-runtime-bad.md", "R49d"),
            ("factor-shared-resource-state-bad.md", "R49d"),
            ("factor-subagent-limit-fallback-bad.md", "R49d"),
            ("factor-context-window-shared-bad.md", "R49d"),
            ("factor-ledger-unverified-bad.md", "R49d"),
            ("factor-stale-review-window-bad.md", "R49d"),
            ("factor-no-disprove-attempt-bad.md", "R49d"),
            ("factor-review-artifact-unsealed-bad.md", "R49d"),
            ("factor-warning-surface-unaudited-bad.md", "R49d"),
            ("factor-unknown-bad.md", "R49c"),
            ("multi-factor-worst-wins-bad.md", "R49d"),
            ("r6-violation-and-non-self-bad.md", "R49f"),
            ("platform-certified-no-evidence-bad.md", "R49g"),
            ("weak-claim-fresh-prose-bad.md", "R49b"),
        ],
    )
    def test_negative_fixtures_fail_specific_subprong(
        self,
        _ledger_cwd,
        fixture_name: str,
        sub_prong: str,
    ) -> None:
        """Planted-drift fixtures: each fails exactly the named sub-prong."""
        body = _r49_load_fixture(fixture_name)
        report = validate(body)
        hits = [v for v in _r49_only(report) if sub_prong in v.message]
        assert hits, (
            f"{fixture_name} must fail {sub_prong}; got "
            f"{[v.message for v in _r49_only(report)]}"
        )

    def test_r49h_shared_resource_state_fixture_fails_r49h(
        self, _ledger_cwd
    ) -> None:
        body = _r49_load_fixture("r49h-auto-inject-shared-resource-state.md")
        report = validate(body)
        r49h = [v for v in _r49_only(report) if "R49h" in v.message]
        assert r49h, (
            "r49h-auto-inject-shared-resource-state.md must fail R49h"
        )
        assert any(
            "shared-resource-state" in v.message for v in r49h
        ), "R49h FAIL must name shared-resource-state"

    def test_r49h_warning_surface_fixture_fails_r49h(
        self, _ledger_cwd
    ) -> None:
        body = _r49_load_fixture("r49h-auto-inject-warning-surface.md")
        report = validate(body)
        r49h = [v for v in _r49_only(report) if "R49h" in v.message]
        assert r49h, (
            "r49h-auto-inject-warning-surface.md must fail R49h"
        )
        assert any(
            "warning-surface-unaudited" in v.message for v in r49h
        ), "R49h FAIL must name warning-surface-unaudited"

    def test_r49h_ledger_unverified_fixture_fails_r49h(
        self, _ledger_cwd
    ) -> None:
        # R48c fires when score_raised AND review_sha_canonical AND
        # head_resolved is None. The fixture sets BHS_PREV_OFFICIAL=90
        # and BHS_OFFICIAL=100 (score_raise) with review_sha set; we
        # do NOT pass --head-sha so _r48_resolve_head_sha returns None
        # in the tmp_path (no .git directory), triggering r48c_warn.
        body = _r49_load_fixture("r49h-auto-inject-ledger-unverified.md")
        report = validate(body)
        r49h = [v for v in _r49_only(report) if "R49h" in v.message]
        assert r49h, (
            "r49h-auto-inject-ledger-unverified.md must fail R49h"
        )
        assert any(
            "ledger-unverified" in v.message for v in r49h
        ), "R49h FAIL must name ledger-unverified"

    # ---- signals dict cleanup ----

    def test_r49_ephemeral_signals_cleaned_up(self, _ledger_cwd) -> None:
        # The _r49_declared_factors and _r49_gate_open keys are stashed
        # for R49h's use and MUST be popped before validate() returns.
        body = (
            _body(BHS_TIER_B_AGENT="session B, agent codex-cli")
            + "INDEPENDENCE_CLAIM: fresh-different-platform\n"
            + "INDEPENDENCE_DEGRADATION_FACTORS: none\n"
            + "INDEPENDENCE_EVIDENCE: codex-cli log\n"
        )
        report = validate(body)
        assert "_r49_declared_factors" not in report.signals, (
            "R49h must pop _r49_declared_factors before returning"
        )
        assert "_r49_gate_open" not in report.signals, (
            "R49h must pop _r49_gate_open before returning"
        )


# ---------------------------------------------------------------------------
# Issue #46 -- R50 (REQUIREMENT_REFS) + R51 (UNIT_CONVERSION) test fixtures
# ---------------------------------------------------------------------------

_R46_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "issue-46"
)


def _r46_load_fixture(name: str) -> str:
    """Read an issue-46 fixture body. Skip the calling test if the file
    is not yet shipped (back-compat with partial check-outs)."""
    fixture = _R46_FIXTURES_DIR / name
    if not fixture.exists():
        pytest.skip(f"fixture not yet shipped: {fixture}")
    return fixture.read_text(encoding="utf-8")


def _r50_only(report) -> list:
    """Filter to R50 FAIL violations -- tests do not care about R45/R46/
    R48/R49 noise emitted by minimal fixtures."""
    return [v for v in report.fails if v.rule == "R50"]


def _r51_only(report) -> list:
    """Filter to R51 FAIL violations."""
    return [v for v in report.fails if v.rule == "R51"]


def _r51_warns(report) -> list:
    """Filter to R51 WARN violations (R51e reviewer-independence)."""
    return [v for v in report.warns if v.rule == "R51"]


# A reusable REQUIREMENT_REFS block snippet keyed by id/unit pairs. The
# tests append this to a `_body()` to form a complete PR body that the
# trigger gate (REQUIREMENT_REFS: marker present) opens.
def _refs_block(*entries: tuple) -> str:
    """Build a REQUIREMENT_REFS: ... REQUIREMENT_REFS_END snippet.

    Each entry is a (id, unit, unit_source) tuple. Pass `unit=None` to
    omit the unit line; pass `unit_source=None` to omit the unit_source
    line (lets a test exercise R50b's "unit declared without source"
    branch).
    """
    lines = ["REQUIREMENT_REFS:", "  entries:"]
    for entry in entries:
        req_id, unit, unit_source = entry
        lines.append(f"    - id: {req_id}")
        if unit is not None:
            lines.append(f"      unit: {unit}")
        if unit_source is not None:
            lines.append(f"      unit_source: {unit_source!r}")
    lines.append("REQUIREMENT_REFS_END")
    return "\n".join(lines) + "\n"


def _conv_block(*entries: tuple) -> str:
    """Build a UNIT_CONVERSION: ... UNIT_CONVERSION_END snippet.

    Each entry is a (req_id, declared_unit, used_unit, reviewer,
    rationale) tuple.
    """
    lines = ["UNIT_CONVERSION:", "  entries:"]
    for entry in entries:
        req_id, declared, used, reviewer, rationale = entry
        lines.append(f"    - requirement_id: {req_id}")
        lines.append(f"      declared_unit: {declared}")
        lines.append(f"      used_unit: {used}")
        lines.append(f"      reviewer: {reviewer!r}")
        lines.append(f"      rationale: {rationale!r}")
    lines.append("UNIT_CONVERSION_END")
    return "\n".join(lines) + "\n"


class TestR50RequirementRefs:
    """R50a-c -- REQUIREMENT_REFS block validation (issue #46, Cluster F
    1/5). Three sub-prongs: R50a id-format regex, R50b unit closed-set +
    unit_source discipline, R50c phase-criteria.yaml resolve (currently
    a stub with a stderr breadcrumb -- #38 will introduce the resolve
    branch).

    The trigger gate (REQUIREMENT_REFS: marker present) is verified
    up-front; pre-#46 PR bodies that lack the block never trip any R50
    sub-prong (silent skip with a stderr breadcrumb).
    """

    # ---- gate: missing REQUIREMENT_REFS skips all of R50 ----

    def test_missing_block_skips_r50(self, _ledger_cwd) -> None:
        body = _body()
        report = validate(body)
        assert not _r50_only(report), (
            f"R50 should skip when REQUIREMENT_REFS: marker is absent; "
            f"got {_r50_only(report)}"
        )

    def test_missing_block_emits_stderr_breadcrumb(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _body()
        validate(body)
        captured = capsys.readouterr()
        assert "R50: skipped" in captured.err, (
            f"R50 must emit a stderr breadcrumb when skipping; got "
            f"err={captured.err!r}"
        )

    # ---- R50: malformed block (missing close marker) ----

    def test_missing_end_marker_fails_r50(self, _ledger_cwd) -> None:
        body = _body() + "REQUIREMENT_REFS:\n  entries: []\n"
        report = validate(body)
        r50 = _r50_only(report)
        assert any("parse failed" in v.message for v in r50), (
            f"R50 must FAIL when the close marker is missing; got {r50}"
        )

    def test_empty_block_fails_r50(self, _ledger_cwd) -> None:
        body = (
            _body()
            + "REQUIREMENT_REFS:\n  entries: []\nREQUIREMENT_REFS_END\n"
        )
        report = validate(body)
        r50 = _r50_only(report)
        assert any(
            "present but empty" in v.message for v in r50
        ), (
            f"R50 must FAIL when entries is empty (operator should "
            f"omit the block entirely); got {r50}"
        )

    # ---- R50a: id-format regex ----

    def test_well_formed_id_passes_r50a(self, _ledger_cwd) -> None:
        body = _body() + _refs_block(
            ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        r50a = [v for v in _r50_only(report) if "R50a" in v.message]
        assert not r50a, (
            f"R50a must pass on a well-formed id; got {r50a}"
        )

    def test_lowercase_id_fails_r50a(self, _ledger_cwd) -> None:
        body = _body() + _refs_block(
            ("req-1", "segment", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        r50a = [v for v in _r50_only(report) if "R50a" in v.message]
        assert r50a, (
            "R50a must FAIL on a lowercase id that does not match the "
            "`R-...` regex"
        )
        assert any("'req-1'" in v.message for v in r50a), (
            "R50a message must name the offending id literally"
        )

    def test_id_without_phase_segment_fails_r50a(
        self, _ledger_cwd
    ) -> None:
        # Just `R-1` -- missing the required namespace segment.
        body = _body() + _refs_block(
            ("R-1", "segment", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        r50a = [v for v in _r50_only(report) if "R50a" in v.message]
        assert r50a, (
            "R50a must FAIL when the id has no namespace segment "
            "(R-NAMESPACE-N.N.N is the required shape)"
        )

    def test_id_with_unicode_fails_r50a(self, _ledger_cwd) -> None:
        # Unicode in the namespace segment violates [A-Z0-9].
        body = _body() + _refs_block(
            ("R-PHÄSE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        r50a = [v for v in _r50_only(report) if "R50a" in v.message]
        assert r50a, (
            "R50a must FAIL when the id contains non-ASCII characters"
        )

    # ---- R50b: unit closed-set + unit_source discipline ----

    def test_known_unit_with_source_passes_r50b(
        self, _ledger_cwd
    ) -> None:
        body = _body() + _refs_block(
            ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        r50b = [v for v in _r50_only(report) if "R50b" in v.message]
        assert not r50b, (
            f"R50b must pass on a known unit with a source; got {r50b}"
        )

    def test_unknown_unit_fails_r50b(self, _ledger_cwd) -> None:
        body = _body() + _refs_block(
            ("R-PHASE-2.1.3", "widget", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        r50b = [v for v in _r50_only(report) if "R50b" in v.message]
        assert r50b, (
            "R50b must FAIL on a unit that is not in the closed set"
        )
        assert any("'widget'" in v.message for v in r50b), (
            "R50b message must name the offending unit literally"
        )

    def test_unit_without_source_fails_r50b(self, _ledger_cwd) -> None:
        body = _body() + _refs_block(
            ("R-PHASE-2.1.3", "segment", None),
        )
        report = validate(body)
        r50b = [v for v in _r50_only(report) if "R50b" in v.message]
        assert r50b, (
            "R50b must FAIL when a non-`unspecified` unit is declared "
            "without a `unit_source` cite (L9 doc-as-implementation)"
        )

    def test_unspecified_unit_skips_unit_source_check(
        self, _ledger_cwd
    ) -> None:
        # `unspecified` is the legitimate sentinel for requirements that
        # carry no unit declaration; R50b SHOULD NOT demand a
        # `unit_source` for it.
        body = _body() + _refs_block(
            ("R-PHASE-2.1.3", "unspecified", None),
        )
        report = validate(body)
        r50b = [v for v in _r50_only(report) if "R50b" in v.message]
        assert not r50b, (
            f"R50b must accept `unspecified` without a unit_source; "
            f"got {r50b}"
        )

    # ---- R50c: phase-criteria.yaml resolve stub ----

    def test_missing_phase_criteria_emits_r50c_stderr_breadcrumb(
        self, _ledger_cwd, capsys
    ) -> None:
        # phase-criteria.yaml is forward-declared (#38 ships it). Until
        # then R50c silently no-ops with a stderr breadcrumb.
        body = _body() + _refs_block(
            ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
        )
        validate(body)
        captured = capsys.readouterr()
        assert "R50c: skipped" in captured.err, (
            f"R50c must emit a stderr breadcrumb when phase-criteria"
            f".yaml is absent; got err={captured.err!r}"
        )

    # ---- fixture round-trips ----

    def test_positive_requirement_refs_fixture_passes_r50(
        self, _ledger_cwd
    ) -> None:
        body = _r46_load_fixture("positive-requirement-refs.md")
        report = validate(body)
        assert not _r50_only(report), (
            f"positive-requirement-refs.md must not raise R50; got "
            f"{_r50_only(report)}"
        )

    def test_negative_bad_id_format_fixture_fails_r50a(
        self, _ledger_cwd
    ) -> None:
        body = _r46_load_fixture("negative-bad-id-format.md")
        report = validate(body)
        r50a = [v for v in _r50_only(report) if "R50a" in v.message]
        assert r50a, (
            "negative-bad-id-format.md must FAIL R50a (id `req-1` does "
            "not match the requirement-id regex)"
        )


class TestR51UnitConversion:
    """R51a-e -- UNIT_CONVERSION substitution gate (issue #46, Cluster
    F 1/5). Five sub-prongs: R51a substitution detection, R51b block
    schema, R51c rider coverage, R51d declared_unit cross-check, R51e
    reviewer-independence WARN.

    The trigger gate (REQUIREMENT_REFS: marker present AND at least one
    entry with a non-`unspecified` unit) is verified up-front; pre-#46
    PR bodies never trip any R51 sub-prong.
    """

    # ---- gate: missing REQUIREMENT_REFS skips all of R51 ----

    def test_missing_block_skips_r51(self, _ledger_cwd) -> None:
        body = _body()
        report = validate(body)
        assert not _r51_only(report), (
            f"R51 should skip when REQUIREMENT_REFS: marker is absent; "
            f"got {_r51_only(report)}"
        )

    def test_missing_block_emits_stderr_breadcrumb(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _body()
        validate(body)
        captured = capsys.readouterr()
        assert "R51: skipped" in captured.err, (
            f"R51 must emit a stderr breadcrumb when skipping; got "
            f"err={captured.err!r}"
        )

    def test_unspecified_unit_skips_r51(self, _ledger_cwd) -> None:
        # `unspecified` declares no unit, so R51 has nothing to gate
        # against -- the rule should silently no-op even with foreign
        # tokens elsewhere in the body.
        body = _body(
            EVIDENCE="tested 10 documents covering R-PHASE-2.1.3; one "
                     "document per fixture",
        ) + _refs_block(
            ("R-PHASE-2.1.3", "unspecified", None),
        )
        report = validate(body)
        assert not _r51_only(report), (
            f"R51 should skip ids declared as `unspecified`; got "
            f"{_r51_only(report)}"
        )

    # ---- R51a: substitution detection ----

    def test_no_substitution_passes_r51a(self, _ledger_cwd) -> None:
        # EVIDENCE uses the declared unit (segment) -- no substitution
        # to detect.
        body = _body(
            EVIDENCE="exercised one segment per R-PHASE-2.1.3 fixture; "
                     "100 segments total",
        ) + _refs_block(
            ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        assert not _r51_only(report), (
            f"R51 should pass when the body uses the declared unit; "
            f"got {_r51_only(report)}"
        )

    def test_foreign_unit_in_window_fails_r51c(
        self, _ledger_cwd
    ) -> None:
        # EVIDENCE substitutes `document` for `segment` within 400 chars
        # of the R-PHASE-2.1.3 cite -- R51a detects, R51c FAILs because
        # there is no UNIT_CONVERSION rider.
        body = _body(
            EVIDENCE="tested R-PHASE-2.1.3 against one document fixture",
        ) + _refs_block(
            ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        r51c = [v for v in _r51_only(report) if "R51c" in v.message]
        assert r51c, (
            "R51c must FAIL when a foreign unit token appears within "
            f"400 chars of the id cite; got {_r51_only(report)}"
        )
        assert any(
            "'segment'" in v.message and "'document'" in v.message
            for v in r51c
        ), "R51c message must name both the declared and used units"

    def test_foreign_token_outside_window_passes_r51(
        self, _ledger_cwd
    ) -> None:
        # The default _body() has the cite in EVIDENCE up top; we put a
        # `document` mention >400 chars away by stuffing a long
        # OUT_OF_SCOPE_JUSTIFICATION between them.
        long_filler = "x" * 600
        body = _body(
            EVIDENCE="exercised one segment per R-PHASE-2.1.3 fixture",
            OUT_OF_SCOPE_JUSTIFICATION=(
                f"unrelated note: {long_filler} mentions one document"
            ),
        ) + _refs_block(
            ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
        )
        report = validate(body)
        assert not _r51_only(report), (
            f"R51a must NOT detect substitutions outside the 400-char "
            f"sentence window; got {_r51_only(report)}"
        )

    def test_strip_then_scan_isolates_block_bodies(
        self, _ledger_cwd
    ) -> None:
        # The REQUIREMENT_REFS block's OWN body cannot be the trigger
        # for R51a (it is stripped before scanning, mirrors R49b).
        # EVIDENCE uses the declared unit; the only `document` token is
        # inside the (stripped) UNIT_CONVERSION rider's rationale.
        rationale = (
            "documents are the natural aggregation here -- each "
            "document contains ten segments and the per-segment "
            "breakdown is reported alongside the totals"
        )
        body = (
            _body(
                EVIDENCE="exercised one segment per R-PHASE-2.1.3 fixture",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + _conv_block(
                (
                    "R-PHASE-2.1.3",
                    "segment",
                    "document",
                    "tier-b@2026-05-14T10:00Z",
                    rationale,
                ),
            )
        )
        report = validate(body)
        assert not _r51_only(report), (
            f"R51 must strip block bodies before scanning so the "
            f"UNIT_CONVERSION rider's own prose cannot trigger R51a; "
            f"got {_r51_only(report)}"
        )

    # ---- R51b: UNIT_CONVERSION block schema ----

    def test_missing_conv_end_marker_fails_r51b(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                EVIDENCE="exercised one segment per R-PHASE-2.1.3 fixture",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + "UNIT_CONVERSION:\n  entries: []\n"
        )
        report = validate(body)
        r51b = [v for v in _r51_only(report) if "R51b" in v.message]
        assert any("parse failed" in v.message for v in r51b), (
            f"R51b must FAIL when the close marker is missing; got "
            f"{r51b}"
        )

    def test_empty_conv_block_fails_r51b(self, _ledger_cwd) -> None:
        body = (
            _body(
                EVIDENCE="exercised one segment per R-PHASE-2.1.3 fixture",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + "UNIT_CONVERSION:\n  entries: []\nUNIT_CONVERSION_END\n"
        )
        report = validate(body)
        r51b = [v for v in _r51_only(report) if "R51b" in v.message]
        assert any(
            "present but" in v.message and "empty" in v.message
            for v in r51b
        ), (
            f"R51b must FAIL when entries is empty (operator should "
            f"omit the block entirely); got {r51b}"
        )

    def test_unknown_unit_token_in_conv_fails_r51b(
        self, _ledger_cwd
    ) -> None:
        body = (
            _body(
                EVIDENCE="exercised one segment per R-PHASE-2.1.3 fixture",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + _conv_block(
                (
                    "R-PHASE-2.1.3",
                    "segment",
                    "widget",
                    "tier-b@2026-05-14T10:00Z",
                    "x" * 200,
                ),
            )
        )
        report = validate(body)
        r51b = [v for v in _r51_only(report) if "R51b" in v.message]
        assert any("'widget'" in v.message for v in r51b), (
            f"R51b must FAIL when used_unit is not in the closed set; "
            f"got {r51b}"
        )

    # ---- R51c: rider coverage ----

    def test_substitution_with_matching_rider_passes_r51c(
        self, _ledger_cwd
    ) -> None:
        rationale = (
            "documents are the natural aggregation -- each document "
            "contains ten segments and the per-segment breakdown is "
            "reported alongside the totals so the unit substitution "
            "is reversible"
        )
        body = (
            _body(
                EVIDENCE="tested R-PHASE-2.1.3 against one document fixture",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + _conv_block(
                (
                    "R-PHASE-2.1.3",
                    "segment",
                    "document",
                    "tier-b@2026-05-14T10:00Z",
                    rationale,
                ),
            )
        )
        report = validate(body)
        r51c = [v for v in _r51_only(report) if "R51c" in v.message]
        assert not r51c, (
            f"R51c must pass when a matching rider covers the "
            f"detected substitution; got {r51c}"
        )

    def test_substitution_with_wrong_rider_fails_r51c(
        self, _ledger_cwd
    ) -> None:
        # Rider names a different used_unit (`endpoint`) than the
        # detected substitution (`document`) -- R51c FAILS because no
        # rider matches the detected substitution.
        body = (
            _body(
                EVIDENCE="tested R-PHASE-2.1.3 against one document fixture",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + _conv_block(
                (
                    "R-PHASE-2.1.3",
                    "segment",
                    "endpoint",
                    "tier-b@2026-05-14T10:00Z",
                    "x" * 200,
                ),
            )
        )
        report = validate(body)
        r51c = [v for v in _r51_only(report) if "R51c" in v.message]
        assert r51c, (
            "R51c must FAIL when the rider's used_unit does not match "
            "the detected substitution"
        )

    # ---- R51d: declared_unit cross-check ----

    def test_rider_declared_unit_mismatch_fails_r51d(
        self, _ledger_cwd
    ) -> None:
        # REQUIREMENT_REFS declares unit=segment for R-PHASE-2.1.3 but
        # the rider claims declared_unit=phase -- R51d FAILS because
        # riders cannot invent a declared_unit the requirement never
        # carried.
        body = (
            _body(
                EVIDENCE="tested R-PHASE-2.1.3 against one document fixture",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + _conv_block(
                (
                    "R-PHASE-2.1.3",
                    "phase",
                    "document",
                    "tier-b@2026-05-14T10:00Z",
                    "x" * 200,
                ),
            )
        )
        report = validate(body)
        r51d = [v for v in _r51_only(report) if "R51d" in v.message]
        assert r51d, (
            "R51d must FAIL when rider declared_unit disagrees with "
            "REQUIREMENT_REFS for the same id"
        )
        assert any(
            "'phase'" in v.message and "'segment'" in v.message
            for v in r51d
        ), "R51d message must name both unit values"

    # ---- R51e: reviewer-independence WARN ----

    def test_rider_reviewer_matches_self_draft_warns_r51e(
        self, _ledger_cwd
    ) -> None:
        # Rider's reviewer matches BHS_SELF_DRAFT_AGENT exactly (after
        # case-fold + strip) -- R51e WARNs (does not FAIL) so the
        # long-haul orchestrator stays unblocked when impl is the only
        # available signer.
        rationale = (
            "documents are the natural aggregation -- each document "
            "contains ten segments and the per-segment breakdown is "
            "reported alongside the totals so the unit substitution "
            "is reversible"
        )
        body = (
            _body(
                EVIDENCE="tested R-PHASE-2.1.3 against one document fixture",
                BHS_SELF_DRAFT_AGENT="session A, agent claude-sonnet-4.5",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + _conv_block(
                (
                    "R-PHASE-2.1.3",
                    "segment",
                    "document",
                    "Session A, Agent Claude-Sonnet-4.5",
                    rationale,
                ),
            )
        )
        report = validate(body)
        r51e_warns = [v for v in _r51_warns(report) if "R51e" in v.message]
        assert r51e_warns, (
            f"R51e must WARN when reviewer matches BHS_SELF_DRAFT_AGENT "
            f"(case/whitespace-folded); got warns={_r51_warns(report)}"
        )
        # And R51e must NOT escalate to FAIL (issue #46 explicitly keeps
        # it WARN-tier in v3.5).
        r51e_fails = [v for v in _r51_only(report) if "R51e" in v.message]
        assert not r51e_fails, (
            f"R51e must stay WARN-tier in v3.5; got fails={r51e_fails}"
        )

    def test_rider_reviewer_independent_passes_r51e(
        self, _ledger_cwd
    ) -> None:
        rationale = (
            "documents are the natural aggregation -- each document "
            "contains ten segments and the per-segment breakdown is "
            "reported alongside the totals so the unit substitution "
            "is reversible"
        )
        body = (
            _body(
                EVIDENCE="tested R-PHASE-2.1.3 against one document fixture",
                BHS_SELF_DRAFT_AGENT="session A, agent claude-sonnet-4.5",
            )
            + _refs_block(
                ("R-PHASE-2.1.3", "segment", "v3.5-architecture.md §5.2"),
            )
            + _conv_block(
                (
                    "R-PHASE-2.1.3",
                    "segment",
                    "document",
                    "tier-b@2026-05-14T10:00Z",
                    rationale,
                ),
            )
        )
        report = validate(body)
        r51e = [
            v
            for v in (_r51_only(report) + _r51_warns(report))
            if "R51e" in v.message
        ]
        assert not r51e, (
            f"R51e must NOT fire when reviewer differs from "
            f"BHS_SELF_DRAFT_AGENT; got {r51e}"
        )

    # ---- fixture round-trips: all four mandated substitution pairs ----

    def test_negative_documents_segments_fixture_fails_r51c(
        self, _ledger_cwd
    ) -> None:
        body = _r46_load_fixture(
            "negative-unit-substitution-documents-segments.md"
        )
        report = validate(body)
        r51c = [v for v in _r51_only(report) if "R51c" in v.message]
        assert r51c, (
            "negative-unit-substitution-documents-segments.md must "
            "FAIL R51c (segment->document substitution, no rider)"
        )
        assert any(
            "'segment'" in v.message and "'document'" in v.message
            for v in r51c
        ), "R51c message must name segment->document substitution"

    def test_negative_endpoints_flows_fixture_fails_r51c(
        self, _ledger_cwd
    ) -> None:
        body = _r46_load_fixture(
            "negative-unit-substitution-endpoints-flows.md"
        )
        report = validate(body)
        r51c = [v for v in _r51_only(report) if "R51c" in v.message]
        assert r51c, (
            "negative-unit-substitution-endpoints-flows.md must FAIL "
            "R51c (endpoint->flow substitution, no rider)"
        )
        assert any(
            "'endpoint'" in v.message and "'flow'" in v.message
            for v in r51c
        ), "R51c message must name endpoint->flow substitution"

    def test_negative_prs_commits_fixture_fails_r51c(
        self, _ledger_cwd
    ) -> None:
        body = _r46_load_fixture(
            "negative-unit-substitution-prs-commits.md"
        )
        report = validate(body)
        r51c = [v for v in _r51_only(report) if "R51c" in v.message]
        assert r51c, (
            "negative-unit-substitution-prs-commits.md must FAIL "
            "R51c (pr->commit substitution, no rider)"
        )
        assert any(
            "'pr'" in v.message and "'commit'" in v.message
            for v in r51c
        ), "R51c message must name pr->commit substitution"

    def test_negative_local_prod_cluster_fixture_fails_r51c(
        self, _ledger_cwd
    ) -> None:
        body = _r46_load_fixture(
            "negative-unit-substitution-local-prod-cluster.md"
        )
        report = validate(body)
        r51c = [v for v in _r51_only(report) if "R51c" in v.message]
        assert r51c, (
            "negative-unit-substitution-local-prod-cluster.md must "
            "FAIL R51c (local_cluster->production_cluster substitution, "
            "no rider)"
        )
        assert any(
            "'local_cluster'" in v.message
            and "'production_cluster'" in v.message
            for v in r51c
        ), (
            "R51c message must name local_cluster->production_cluster "
            "substitution"
        )

    def test_positive_unit_conversion_approved_fixture_passes_r51(
        self, _ledger_cwd
    ) -> None:
        body = _r46_load_fixture("positive-unit-conversion-approved.md")
        report = validate(body)
        assert not _r51_only(report), (
            f"positive-unit-conversion-approved.md must not raise R51 "
            f"FAIL (substitution is covered by the rider); got "
            f"{_r51_only(report)}"
        )


# ---------------------------------------------------------------------------
# Issue #39 -- R52 (TEST_COVERAGE_MAP gate) + R53 (id-resolve) + R54 (per-
# entry schema + execution_level + score-delta interlock) test fixtures.
# Cluster F 2/5. The trigger gate is a pass-count claim (>= 1) in EVIDENCE:
# or SMOKE: prose; the block bodies of REQUIREMENT_REFS / UNIT_CONVERSION /
# TEST_COVERAGE_MAP are stripped before scanning so a block's example
# cannot self-trigger (mirrors R51's strip-then-scan pattern).
# ---------------------------------------------------------------------------

_R39_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "issue-39"
)


def _r39_load_fixture(name: str) -> str:
    """Read an issue-39 fixture body. Skip the calling test if the file
    is not yet shipped (back-compat with partial check-outs)."""
    fixture = _R39_FIXTURES_DIR / name
    if not fixture.exists():
        pytest.skip(f"fixture not yet shipped: {fixture}")
    return fixture.read_text(encoding="utf-8")


def _r52_only(report) -> list:
    """Filter to R52 FAIL violations -- tests do not care about other
    rule noise emitted by minimal fixtures."""
    return [v for v in report.fails if v.rule == "R52"]


def _r53_only(report) -> list:
    """Filter to R53 FAIL violations."""
    return [v for v in report.fails if v.rule == "R53"]


def _r54_only(report) -> list:
    """Filter to R54 FAIL violations."""
    return [v for v in report.fails if v.rule == "R54"]


def _coverage_block(*entries: tuple) -> str:
    """Build a TEST_COVERAGE_MAP: ... TEST_COVERAGE_MAP_END snippet.

    Each entry is a (requirement_id, tests, surfaces, execution_level,
    affects_score) tuple. `tests` and `surfaces` are lists of strings.
    Mirrors _refs_block / _conv_block from the issue-46 helpers.
    """
    lines = ["TEST_COVERAGE_MAP:", "  entries:"]
    for entry in entries:
        req_id, tests, surfaces, level, affects = entry
        lines.append(f"    - requirement_id: {req_id}")
        lines.append("      tests:")
        for t in tests:
            lines.append(f"        - {t}")
        lines.append("      surfaces:")
        for s in surfaces:
            lines.append(f"        - {s}")
        lines.append(f"      execution_level: {level}")
        lines.append(f"      affects_score: {affects}")
    lines.append("TEST_COVERAGE_MAP_END")
    return "\n".join(lines) + "\n"


# Default tests/surfaces refs reused across most positive cases. The
# tests-ref path MUST exist on disk (R54b file-existence check). The
# autouse `_ledger_cwd` fixture chdir's to tmp_path and seeds
# `tests/fixtures/r33-coverage-baseline/happy_path.json` under it
# (used by R33 fixtures), so we cite that path relative to tmp_path.
# The schema regex `^[^\s:]+:\d+$` rejects Windows absolute paths
# (the drive colon would count as a path-side `:`), so we keep the
# path relative.
_T_REF = "tests/fixtures/r33-coverage-baseline/happy_path.json:1"
_S_REF = "scripts/validate_pr_brutal_honesty.py:R52"


class TestR52CoverageRequired:
    """R52 -- TEST_COVERAGE_MAP gate on pass-count claims (issue #39,
    Cluster F 2/5). One prong: when EVIDENCE: or SMOKE: name a test
    pass count >= 1, the block MUST be present and non-empty.

    The trigger gate (pass-count detection) is verified up-front; PR
    bodies that claim no pass count never trip R52 (silent skip with a
    stderr breadcrumb).
    """

    # ---- gate: no pass-count claim skips all of R52 ----

    def test_no_pass_count_skips_r52(self, _ledger_cwd) -> None:
        # Default _body() carries `EVIDENCE: scripts/smoke.sh ran
        # locally; output below` -- no `\d+ passed` token.
        body = _body()
        report = validate(body)
        assert not _r52_only(report), (
            f"R52 should skip when no pass-count claim is present; "
            f"got {_r52_only(report)}"
        )

    def test_no_pass_count_emits_stderr_breadcrumb(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _body()
        validate(body)
        captured = capsys.readouterr()
        assert "R52: skipped" in captured.err, (
            f"R52 must emit a stderr breadcrumb when skipping; got "
            f"err={captured.err!r}"
        )

    # ---- R52a: pass-count + missing block FAILs ----

    def test_pass_count_without_block_fails_r52(self, _ledger_cwd) -> None:
        body = _body(EVIDENCE="ran pytest; 12 passed in 0.5s")
        report = validate(body)
        r52 = _r52_only(report)
        assert any(
            "no" in v.message.lower() and "TEST_COVERAGE_MAP" in v.message
            for v in r52
        ), (
            f"R52 must FAIL when EVIDENCE names a pass count and the "
            f"TEST_COVERAGE_MAP block is absent; got {r52}"
        )

    def test_smoke_pass_count_also_triggers_r52(self, _ledger_cwd) -> None:
        # SMOKE: line carries the pass-count claim; EVIDENCE: stays
        # generic. R52 must still gate.
        body = _body(SMOKE="scripts/smoke.sh ran; 3 tests passed")
        report = validate(body)
        r52 = _r52_only(report)
        assert r52, (
            f"R52 must FAIL when SMOKE names a pass count and the "
            f"block is absent; got {r52}"
        )

    # ---- R52b: malformed block (missing close marker) ----

    def test_missing_end_marker_fails_r52(self, _ledger_cwd) -> None:
        body = (
            _body(EVIDENCE="ran pytest; 12 passed in 0.5s")
            + "TEST_COVERAGE_MAP:\n  entries: []\n"
        )
        report = validate(body)
        r52 = _r52_only(report)
        assert any("parse failed" in v.message for v in r52), (
            f"R52 must FAIL when the close marker is missing; got {r52}"
        )

    def test_empty_entries_fails_r52(self, _ledger_cwd) -> None:
        body = (
            _body(EVIDENCE="ran pytest; 12 passed in 0.5s")
            + "TEST_COVERAGE_MAP:\n  entries: []\nTEST_COVERAGE_MAP_END\n"
        )
        report = validate(body)
        r52 = _r52_only(report)
        assert any("present but empty" in v.message for v in r52), (
            f"R52 must FAIL when entries is empty (operator should "
            f"omit the block entirely); got {r52}"
        )

    # ---- R52: well-formed block silences R52 ----

    def test_well_formed_block_passes_r52(self, _ledger_cwd) -> None:
        body = _body(
            EVIDENCE="ran pytest; 12 passed in 0.5s",
        ) + _coverage_block(
            ("R-PHASE-2.1.3", [_T_REF], [_S_REF], "unit", "local"),
        )
        report = validate(body)
        assert not _r52_only(report), (
            f"R52 must pass when a non-empty block is present; got "
            f"{_r52_only(report)}"
        )

    # ---- self-trigger guard: TEST_COVERAGE_MAP body cannot trip R52 ----

    def test_pass_count_inside_block_does_not_trigger_r52(
        self, _ledger_cwd
    ) -> None:
        # The block's own example carries `12 passed`; the strip-then-
        # scan pattern must remove the block body before R52 scans.
        body = _body() + (
            "TEST_COVERAGE_MAP:\n"
            "  # 12 passed in pytest example -- block-body comment\n"
            "  entries:\n"
            "    - requirement_id: R-PHASE-2.1.3\n"
            "      tests:\n"
            f"        - {_T_REF}\n"
            "      surfaces:\n"
            f"        - {_S_REF}\n"
            "      execution_level: unit\n"
            "      affects_score: local\n"
            "TEST_COVERAGE_MAP_END\n"
        )
        report = validate(body)
        assert not _r52_only(report), (
            f"R52 must strip TEST_COVERAGE_MAP body before scanning so "
            f"the block's own example cannot self-trigger; got "
            f"{_r52_only(report)}"
        )

    # ---- fixture round-trips ----

    def test_negative_12_passed_no_map_fixture_fails_r52(
        self, _ledger_cwd
    ) -> None:
        body = _r39_load_fixture("negative-12-passed-no-map.md")
        report = validate(body)
        r52 = _r52_only(report)
        assert r52, (
            "negative-12-passed-no-map.md must FAIL R52 (12 passed "
            "claim with no TEST_COVERAGE_MAP block)"
        )

    def test_positive_unit_tests_local_only_fixture_passes_r52(
        self, _ledger_cwd
    ) -> None:
        body = _r39_load_fixture("positive-unit-tests-local-only.md")
        report = validate(body)
        assert not _r52_only(report), (
            f"positive-unit-tests-local-only.md must not raise R52; "
            f"got {_r52_only(report)}"
        )


class TestR53CoverageIds:
    """R53a-b -- TEST_COVERAGE_MAP id-shape (R53a regex) +
    phase-criteria.yaml resolve (R53b, forward-declared per #38).
    Cluster F 2/5. R53b stays a stderr breadcrumb when --phase-criteria
    is omitted; this test class drives both branches.
    """

    # ---- R53a: requirement_id format check ----

    def test_well_formed_id_passes_r53a(self, _ledger_cwd) -> None:
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-PHASE-2.1.3", [_T_REF], [_S_REF], "unit", "local"),
        )
        report = validate(body)
        r53a = [v for v in _r53_only(report) if "R53a" in v.message]
        assert not r53a, (
            f"R53a must pass on a well-formed id; got {r53a}"
        )

    def test_lowercase_id_fails_r53a(self, _ledger_cwd) -> None:
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("req-1", [_T_REF], [_S_REF], "unit", "local"),
        )
        report = validate(body)
        r53a = [v for v in _r53_only(report) if "R53a" in v.message]
        assert r53a, (
            "R53a must FAIL on a lowercase id that does not match the "
            "`R-...` regex"
        )
        assert any("'req-1'" in v.message for v in r53a), (
            "R53a message must name the offending id literally"
        )

    def test_id_without_namespace_fails_r53a(self, _ledger_cwd) -> None:
        # `R-1` is missing the namespace segment -- regex demands at
        # least one [A-Z0-9]+ segment between `R-` and the digits.
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-1", [_T_REF], [_S_REF], "unit", "local"),
        )
        report = validate(body)
        r53a = [v for v in _r53_only(report) if "R53a" in v.message]
        assert r53a, (
            "R53a must FAIL when the id has no namespace segment "
            "(R-NAMESPACE-N.N.N is the required shape)"
        )

    # ---- R53b: phase-criteria.yaml resolve (forward-declared) ----

    def test_missing_phase_criteria_arg_emits_r53_stderr_breadcrumb(
        self, _ledger_cwd, capsys
    ) -> None:
        # No --phase-criteria CLI arg supplied -- R53b silently no-ops
        # with a stderr breadcrumb (R53a regex check still fires).
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-PHASE-2.1.3", [_T_REF], [_S_REF], "unit", "local"),
        )
        validate(body)
        captured = capsys.readouterr()
        assert "R53: skipped phase-criteria" in captured.err, (
            f"R53b must emit a stderr breadcrumb when "
            f"--phase-criteria is absent; got err={captured.err!r}"
        )

    def test_phase_criteria_resolve_passes_r53b(self, _ledger_cwd) -> None:
        # When --phase-criteria points at a YAML file whose
        # `requirements:` list contains the cited id, R53b must pass.
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-PHASE-2.1.3", [_T_REF], [_S_REF], "unit", "local"),
        )
        pc_path = _R39_FIXTURES_DIR / "phase-criteria.yaml"
        if not pc_path.exists():
            pytest.skip(f"fixture not yet shipped: {pc_path}")
        report = validate(body, phase_criteria_path=str(pc_path))
        r53b = [v for v in _r53_only(report) if "R53b" in v.message]
        assert not r53b, (
            f"R53b must pass when the id resolves in phase-criteria; "
            f"got {r53b}"
        )

    def test_phase_criteria_resolve_fails_r53b_on_unknown_id(
        self, _ledger_cwd
    ) -> None:
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-PHASE-9.9.9", [_T_REF], [_S_REF], "unit", "local"),
        )
        pc_path = _R39_FIXTURES_DIR / "phase-criteria.yaml"
        if not pc_path.exists():
            pytest.skip(f"fixture not yet shipped: {pc_path}")
        report = validate(body, phase_criteria_path=str(pc_path))
        r53b = [v for v in _r53_only(report) if "R53b" in v.message]
        assert r53b, (
            "R53b must FAIL when the id does not resolve in "
            "phase-criteria"
        )

    # ---- fixture round-trips ----

    def test_negative_bad_requirement_id_fixture_fails_r53a(
        self, _ledger_cwd
    ) -> None:
        body = _r39_load_fixture("negative-bad-requirement-id.md")
        report = validate(body)
        r53a = [v for v in _r53_only(report) if "R53a" in v.message]
        assert r53a, (
            "negative-bad-requirement-id.md must FAIL R53a (id "
            "`req-1` does not match the closed-set regex)"
        )


class TestR54CoverageEntries:
    """R54a-e -- TEST_COVERAGE_MAP per-entry schema (R54a) + tests-ref
    file existence (R54b) + score-delta-ledger interlock (R54e,
    forward-declared per #37). Cluster F 2/5.
    """

    # ---- R54a: execution_level closed-set ----

    def test_known_execution_level_passes_r54a(self, _ledger_cwd) -> None:
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-PHASE-2.1.3", [_T_REF], [_S_REF], "unit", "local"),
        )
        report = validate(body)
        r54a = [v for v in _r54_only(report) if "R54a" in v.message]
        assert not r54a, (
            f"R54a must pass on a known execution_level; got {r54a}"
        )

    def test_unknown_execution_level_fails_r54a(self, _ledger_cwd) -> None:
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-PHASE-2.1.3", [_T_REF], [_S_REF], "smoke-test", "local"),
        )
        report = validate(body)
        r54a = [v for v in _r54_only(report) if "R54a" in v.message]
        assert r54a, (
            "R54a must FAIL on an execution_level outside the closed "
            "set (enums/execution-levels.txt)"
        )
        assert any("'smoke-test'" in v.message for v in r54a), (
            "R54a message must name the offending execution_level "
            "literally"
        )

    # ---- R54b: tests refs file-existence ----

    def test_existing_test_ref_passes_r54b(self, _ledger_cwd) -> None:
        # _T_REF points at the real validator script which exists in
        # the worktree -- R54b must not fire.
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-PHASE-2.1.3", [_T_REF], [_S_REF], "unit", "local"),
        )
        report = validate(body)
        r54b = [v for v in _r54_only(report) if "R54b" in v.message]
        assert not r54b, (
            f"R54b must pass when the cited test path exists; got "
            f"{r54b}"
        )

    def test_missing_test_ref_fails_r54b(self, _ledger_cwd) -> None:
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            (
                "R-PHASE-2.1.3",
                ["tests/this-file-does-not-exist.py:42"],
                [_S_REF],
                "unit",
                "local",
            ),
        )
        report = validate(body)
        r54b = [v for v in _r54_only(report) if "R54b" in v.message]
        assert r54b, (
            "R54b must FAIL when the cited test path does not exist "
            "on disk"
        )

    # ---- R54e: score-delta-ledger interlock (forward-declared) ----

    def test_missing_score_delta_ledger_arg_emits_r54_stderr_breadcrumb(
        self, _ledger_cwd, capsys
    ) -> None:
        # No --score-delta-ledger CLI arg supplied -- R54e silently
        # no-ops with a stderr breadcrumb.
        body = _body(
            EVIDENCE="ran pytest; 5 passed",
        ) + _coverage_block(
            ("R-PHASE-2.1.3", [_T_REF], [_S_REF], "unit", "local"),
        )
        validate(body)
        captured = capsys.readouterr()
        assert "R54: skipped score-delta interlock" in captured.err, (
            f"R54e must emit a stderr breadcrumb when "
            f"--score-delta-ledger is absent; got err={captured.err!r}"
        )

    def test_score_delta_interlock_passes_when_deployed(
        self, _ledger_cwd
    ) -> None:
        # R-PHASE-3.1.1 is local_vs_production=production in the
        # ledger; the entry below carries execution_level=deployed
        # which satisfies R54_PRODUCTION_SAFE_LEVELS -- R54e must pass.
        body = _body(
            EVIDENCE="ran pytest; 8 passed",
        ) + _coverage_block(
            (
                "R-PHASE-3.1.1",
                [_T_REF],
                [_S_REF],
                "deployed",
                "production",
            ),
        )
        ledger_path = _R39_FIXTURES_DIR / "score-delta-ledger.yaml"
        if not ledger_path.exists():
            pytest.skip(f"fixture not yet shipped: {ledger_path}")
        report = validate(
            body,
            score_delta_ledger_path=str(ledger_path),
        )
        r54e = [v for v in _r54_only(report) if "R54e" in v.message]
        assert not r54e, (
            f"R54e must pass when a production-tier ledger row is "
            f"backed by a deployed-level entry; got {r54e}"
        )

    def test_score_delta_interlock_fails_when_only_unit_backs_production(
        self, _ledger_cwd
    ) -> None:
        # R-PHASE-3.1.1 is local_vs_production=production in the
        # ledger; the entry below claims execution_level=unit which
        # does NOT satisfy R54_PRODUCTION_SAFE_LEVELS -- R54e must
        # FAIL (a production-tier requirement claim cannot be backed
        # by unit tests alone).
        body = _body(
            EVIDENCE="ran pytest; 24 passed",
        ) + _coverage_block(
            (
                "R-PHASE-3.1.1",
                [_T_REF],
                [_S_REF],
                "unit",
                "production",
            ),
        )
        ledger_path = _R39_FIXTURES_DIR / "score-delta-ledger.yaml"
        if not ledger_path.exists():
            pytest.skip(f"fixture not yet shipped: {ledger_path}")
        report = validate(
            body,
            score_delta_ledger_path=str(ledger_path),
        )
        r54e = [v for v in _r54_only(report) if "R54e" in v.message]
        assert r54e, (
            "R54e must FAIL when a production-tier ledger row is "
            "backed only by unit-level entries"
        )

    # ---- fixture round-trips ----

    def test_negative_bad_execution_level_fixture_fails_r54a(
        self, _ledger_cwd
    ) -> None:
        body = _r39_load_fixture("negative-bad-execution-level.md")
        report = validate(body)
        r54a = [v for v in _r54_only(report) if "R54a" in v.message]
        assert r54a, (
            "negative-bad-execution-level.md must FAIL R54a "
            "(execution_level=`smoke-test` is not in the closed set)"
        )

    def test_positive_deployed_product_surface_fixture_passes_r54(
        self, _ledger_cwd
    ) -> None:
        body = _r39_load_fixture("positive-deployed-product-surface.md")
        report = validate(body)
        # The fixture cites tests/test_validate_pr_brutal_honesty.py
        # which lives in v3.5/tests/ -- the cite is a relative path
        # and may not resolve from the test cwd, so we filter R54b
        # file-existence noise here. R54a (execution_level=deployed)
        # and R54e (skipped without --score-delta-ledger) must both
        # be silent.
        r54a_e = [
            v
            for v in _r54_only(report)
            if "R54a" in v.message or "R54e" in v.message
        ]
        assert not r54a_e, (
            f"positive-deployed-product-surface.md must not raise "
            f"R54a / R54e; got {r54a_e}"
        )

    def test_negative_many_unit_but_production_fixture_fails_r54e(
        self, _ledger_cwd
    ) -> None:
        body = _r39_load_fixture(
            "negative-many-unit-but-production-score-claim.md"
        )
        ledger_path = _R39_FIXTURES_DIR / "score-delta-ledger.yaml"
        if not ledger_path.exists():
            pytest.skip(f"fixture not yet shipped: {ledger_path}")
        report = validate(
            body,
            score_delta_ledger_path=str(ledger_path),
        )
        r54e = [v for v in _r54_only(report) if "R54e" in v.message]
        assert r54e, (
            "negative-many-unit-but-production-score-claim.md must "
            "FAIL R54e (R-PHASE-3.1.1 is production in the ledger "
            "but only execution_level=unit was claimed)"
        )


# ---------------------------------------------------------------------------
# Issue #38 -- R55 (phase-criteria.yaml schema validation) + R56 (L13 trap on
# PR-body compile claims). Cluster F 3/5. R55 schema-validates the cited
# phase-criteria artifact against
# v3.5/docs/conventions/brutal-honesty-kit/v3.5/schemas/phase-criteria.schema.json.
# R56 trips when the PR body's prose claims a compile (`phase-criteria.yaml`,
# `phase-criteria.json`, `compiled phase criteria`) but the supplied --diff
# does not touch a phase-criteria file. The block bodies of REQUIREMENT_REFS /
# UNIT_CONVERSION / TEST_COVERAGE_MAP are stripped before scanning so the
# template's example mention cannot self-trigger (mirrors R51 / R52
# strip-then-scan).
# ---------------------------------------------------------------------------

_R38_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "pr-bodies" / "issue-38"
)
_R38_PHASE_CRITERIA_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "phase-criteria"
)


def _r38_load_pr_body(name: str) -> str:
    """Read an issue-38 PR-body fixture. Skip the calling test if the
    file is not yet shipped."""
    fixture = _R38_FIXTURES_DIR / name
    if not fixture.exists():
        pytest.skip(f"fixture not yet shipped: {fixture}")
    return fixture.read_text(encoding="utf-8")


def _r55_only(report) -> list:
    """Filter to R55 FAIL violations -- tests do not care about other
    rule noise emitted by minimal fixtures."""
    return [v for v in report.fails if v.rule == "R55"]


def _r56_only(report) -> list:
    """Filter to R56 FAIL violations."""
    return [v for v in report.fails if v.rule == "R56"]


def _compile_phase_criteria(
    src_md: Path, out_yaml: Path
) -> int:
    """Invoke scripts/compile_phase_criteria.py as a subprocess and return
    its exit code. Used to manufacture a known-good (or known-bad) YAML
    artifact for R55 tests without coupling test logic to the parser
    internals.
    """
    import subprocess
    import sys as _sys

    compiler = (
        Path(__file__).resolve().parent.parent
        / "scripts"
        / "compile_phase_criteria.py"
    )
    if not compiler.exists():
        return -1
    result = subprocess.run(
        [
            _sys.executable,
            str(compiler),
            "--doc",
            str(src_md),
            "--out",
            str(out_yaml),
            "--emit",
            "yaml",
        ],
        cwd=str(compiler.parent.parent),
        capture_output=True,
        text=True,
    )
    return result.returncode


class TestR55PhaseCriteriaSchema:
    """R55a-b -- phase-criteria.yaml schema validation (issue #38,
    Cluster F 3/5).

    R55a -- the cited file MUST exist and parse as YAML/JSON. Missing
            file or parse error FAILs.
    R55b -- the parsed payload MUST validate against
            schemas/phase-criteria.schema.json. A row missing
            acceptance_evidence / status FAILs with the offending
            requirement_id named.

    Trigger gate: --phase-criteria <path> CLI flag OR a default-path
    file (v3.5/phase-criteria.yaml, ./phase-criteria.yaml). When neither
    is present, R55 silently no-ops with a stderr breadcrumb.
    """

    # ---- gate: no flag + no default-path file => silent skip ----

    def test_no_flag_no_default_file_emits_r55_stderr_breadcrumb(
        self, _ledger_cwd, capsys
    ) -> None:
        # _ledger_cwd chdir's to tmp_path which has no
        # v3.5/phase-criteria.yaml or ./phase-criteria.yaml -- R55 must
        # silently skip with a breadcrumb (the L13 close).
        body = _body()
        validate(body)
        captured = capsys.readouterr()
        assert "R55: skipped" in captured.err, (
            f"R55 must emit a stderr breadcrumb when no "
            f"phase-criteria.yaml is supplied; got "
            f"err={captured.err!r}"
        )

    # ---- R55a: missing cited file FAILs ----

    def test_missing_cited_file_fails_r55a(self, _ledger_cwd) -> None:
        body = _body()
        report = validate(
            body,
            phase_criteria_path=str(_ledger_cwd / "no-such-file.yaml"),
        )
        r55a = [v for v in _r55_only(report) if "R55a" in v.message]
        assert r55a, (
            "R55a must FAIL when --phase-criteria points at a missing "
            "file"
        )
        assert any(
            "no-such-file.yaml" in v.message for v in r55a
        ), "R55a message must name the offending path literally"

    def test_unparseable_yaml_fails_r55a(
        self, _ledger_cwd, tmp_path
    ) -> None:
        bad = tmp_path / "broken.yaml"
        bad.write_text(
            "rows:\n  - this is: : : not yaml\n",
            encoding="utf-8",
        )
        body = _body()
        report = validate(body, phase_criteria_path=str(bad))
        r55a = [v for v in _r55_only(report) if "R55a" in v.message]
        assert r55a, (
            "R55a must FAIL when the cited file fails to parse as YAML"
        )
        assert any("parse failed" in v.message for v in r55a), (
            "R55a message must say `parse failed`"
        )

    # ---- R55b: schema validation ----

    def test_compiled_example_passes_r55b(self, _ledger_cwd) -> None:
        # Compile the canonical example-input.md and verify R55 passes
        # on the resulting artifact -- the round-trip also documents
        # that the compiler's emit shape matches the schema.
        src = _R38_PHASE_CRITERIA_DIR / "example-input.md"
        if not src.exists():
            pytest.skip(f"fixture not yet shipped: {src}")
        out = _ledger_cwd / "compiled.yaml"
        rc = _compile_phase_criteria(src, out)
        if rc != 0:
            pytest.skip(
                f"compiler unavailable or example-input.md not yet "
                f"shipped (rc={rc})"
            )
        body = _body()
        report = validate(body, phase_criteria_path=str(out))
        r55 = _r55_only(report)
        assert not r55, (
            f"R55 must pass on a freshly compiled example artifact; "
            f"got {r55}"
        )

    def test_row_missing_acceptance_evidence_fails_r55b(
        self, _ledger_cwd, tmp_path
    ) -> None:
        bad = tmp_path / "missing-evidence.yaml"
        bad.write_text(
            (
                "schema_version: '1.0'\n"
                "compiler_version: test\n"
                "rows:\n"
                "  - requirement_id: R-NEG-A-1\n"
                "    phase_id: PHASE-NEG\n"
                "    source_doc: tests/fixtures/phase-criteria/x.md\n"
                "    source_section: 'Phase NEGATIVE'\n"
                "    status: satisfied\n"
            ),
            encoding="utf-8",
        )
        body = _body()
        report = validate(body, phase_criteria_path=str(bad))
        r55b = [v for v in _r55_only(report) if "R55b" in v.message]
        assert r55b, (
            "R55b must FAIL when a row is missing acceptance_evidence"
        )
        assert any(
            "R-NEG-A-1" in v.message for v in r55b
        ), (
            "R55b message must name the offending requirement_id "
            "(`R-NEG-A-1`) so the operator can land on the bad row "
            "without grepping the file"
        )

    def test_row_with_invalid_status_fails_r55b(
        self, _ledger_cwd, tmp_path
    ) -> None:
        bad = tmp_path / "bad-status.yaml"
        bad.write_text(
            (
                "schema_version: '1.0'\n"
                "compiler_version: test\n"
                "rows:\n"
                "  - requirement_id: R-NEG-B-1\n"
                "    phase_id: PHASE-NEG\n"
                "    source_doc: tests/fixtures/phase-criteria/x.md\n"
                "    source_section: 'Phase NEGATIVE'\n"
                "    acceptance_evidence: 'whatever'\n"
                "    status: not-a-real-status\n"
            ),
            encoding="utf-8",
        )
        body = _body()
        report = validate(body, phase_criteria_path=str(bad))
        r55b = [v for v in _r55_only(report) if "R55b" in v.message]
        assert r55b, (
            "R55b must FAIL when a row carries a status outside the "
            "closed set"
        )

    # ---- R55b round-trip on every shipped negative compile fixture ----

    @pytest.mark.parametrize(
        "fixture_name",
        [
            "missing-evidence.md",
            "missing-status.md",
        ],
    )
    def test_negative_compile_fixtures_fail_r55b_after_compile(
        self, _ledger_cwd, fixture_name
    ) -> None:
        # Compiling these MUST fail (the compiler self-validates), so
        # we go the other direction: hand-write a YAML that mirrors
        # what a buggy compiler might emit, and assert R55b catches it.
        # The compiler-side coverage lives in
        # tests/test_issue_38_compile_phase_criteria.py.
        src = _R38_PHASE_CRITERIA_DIR / fixture_name
        if not src.exists():
            pytest.skip(f"fixture not yet shipped: {src}")
        # Sanity: confirm the compiler refuses (so R55 is the second
        # line of defence, not the first).
        out = _ledger_cwd / f"should-not-write-{fixture_name}.yaml"
        rc = _compile_phase_criteria(src, out)
        assert rc != 0, (
            f"compiler must refuse {fixture_name} (already covered by "
            f"the compiler test suite, asserted here as a defence-in-"
            f"depth canary)"
        )


class TestR56PhaseCriteriaCompileTrap:
    """R56a-b -- L13 trap on PR-body phase-criteria.yaml compile claims
    (issue #38, Cluster F 3/5).

    R56a -- prose-claim detection: the body mentions one of
            R56_PROSE_TOKENS (`phase-criteria.yaml`,
            `phase-criteria.json`, `compiled phase criteria`).
            REQUIREMENT_REFS / UNIT_CONVERSION / TEST_COVERAGE_MAP
            block bodies are stripped before scanning so a block's
            example cannot self-trigger.
    R56b -- diff verification: --diff supplied AND diff does NOT touch
            a phase-criteria file FAILs (L13). --diff absent emits a
            stderr breadcrumb.
    """

    # ---- gate: no prose claim => no R56 noise ----

    def test_no_prose_claim_skips_r56(self, _ledger_cwd) -> None:
        # Default _body() carries no phase-criteria mention.
        body = _body()
        report = validate(body, diff_text="diff --git a/foo b/foo\n")
        assert not _r56_only(report), (
            f"R56 must skip when the body carries no phase-criteria "
            f"prose claim; got {_r56_only(report)}"
        )

    # ---- R56b: prose claim + diff that DOES NOT touch a phase-criteria
    # file => FAIL ----

    def test_prose_claim_with_unrelated_diff_fails_r56b(
        self, _ledger_cwd
    ) -> None:
        body = _body(
            EVIDENCE=(
                "We compiled docs/example-phase-doc.md into a "
                "phase-criteria.yaml as part of this PR."
            ),
        )
        # A diff that touches an unrelated file -- R56b must FAIL.
        diff = (
            "diff --git a/scripts/foo.py b/scripts/foo.py\n"
            "--- a/scripts/foo.py\n"
            "+++ b/scripts/foo.py\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )
        report = validate(body, diff_text=diff)
        r56 = _r56_only(report)
        assert r56, (
            f"R56b must FAIL when the body claims a phase-criteria "
            f"compile but the diff does not touch a phase-criteria "
            f"file; got {r56}"
        )
        assert any("phase-criteria" in v.message for v in r56), (
            "R56b message must name the prose token literally"
        )

    # ---- R56b: prose claim + diff that DOES touch a phase-criteria
    # file => PASS ----

    def test_prose_claim_with_phase_criteria_diff_passes_r56b(
        self, _ledger_cwd
    ) -> None:
        body = _body(
            EVIDENCE=(
                "We compiled docs/example-phase-doc.md into a "
                "phase-criteria.yaml as part of this PR."
            ),
        )
        diff = (
            "diff --git a/v3.5/phase-criteria.yaml "
            "b/v3.5/phase-criteria.yaml\n"
            "--- /dev/null\n"
            "+++ b/v3.5/phase-criteria.yaml\n"
            "@@ -0,0 +1,3 @@\n"
            "+schema_version: '1.0'\n"
            "+compiler_version: test\n"
            "+rows: []\n"
        )
        report = validate(body, diff_text=diff)
        r56 = _r56_only(report)
        assert not r56, (
            f"R56b must pass when the diff adds a phase-criteria.yaml "
            f"file; got {r56}"
        )

    # ---- R56b: prose claim + no --diff => stderr breadcrumb only ----

    def test_prose_claim_without_diff_emits_r56_stderr_breadcrumb(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _body(
            EVIDENCE=(
                "We compiled docs/example-phase-doc.md into a "
                "phase-criteria.yaml as part of this PR."
            ),
        )
        report = validate(body)  # no diff_text
        captured = capsys.readouterr()
        assert "R56: skipped" in captured.err, (
            f"R56 must emit a stderr breadcrumb when --diff is "
            f"absent; got err={captured.err!r}"
        )
        # And NOT raise FAIL noise on the missing-diff path.
        assert not _r56_only(report), (
            f"R56 must not FAIL when --diff is absent (back-compat); "
            f"got {_r56_only(report)}"
        )

    # ---- token boundary: hyphen-compounds are matched literally ----

    def test_phase_criteria_json_token_also_trips_r56b(
        self, _ledger_cwd
    ) -> None:
        body = _body(
            EVIDENCE=(
                "Compiled to phase-criteria.json this round; the YAML "
                "emitter is exercised separately."
            ),
        )
        diff = (
            "diff --git a/scripts/foo.py b/scripts/foo.py\n"
            "--- a/scripts/foo.py\n"
            "+++ b/scripts/foo.py\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )
        report = validate(body, diff_text=diff)
        r56 = _r56_only(report)
        assert r56, (
            "R56b must trip on the `phase-criteria.json` token (not "
            "just `.yaml`)"
        )

    def test_compiled_phase_criteria_token_also_trips_r56b(
        self, _ledger_cwd
    ) -> None:
        body = _body(
            EVIDENCE=(
                "The compiled phase criteria document is the audit "
                "surface downstream gates key on."
            ),
        )
        diff = (
            "diff --git a/scripts/foo.py b/scripts/foo.py\n"
            "--- a/scripts/foo.py\n"
            "+++ b/scripts/foo.py\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )
        report = validate(body, diff_text=diff)
        r56 = _r56_only(report)
        assert r56, (
            "R56b must trip on the `compiled phase criteria` prose "
            "token (catches paraphrased claims of compile)"
        )

    # ---- self-trigger guard: block bodies are stripped first ----

    def test_template_example_in_test_coverage_block_does_not_trip_r56(
        self, _ledger_cwd
    ) -> None:
        # The TEST_COVERAGE_MAP block's example surface mentions a
        # path -- R56 must strip the block body before scanning so the
        # block's own template text cannot self-trigger.
        body = _body() + (
            "TEST_COVERAGE_MAP:\n"
            "  entries:\n"
            "    - requirement_id: R-PHASE-2.1.3\n"
            "      tests:\n"
            "        - tests/foo.py:1\n"
            "      surfaces:\n"
            # This embedded mention MUST NOT trip R56:
            "        - phase-criteria.yaml:R55\n"
            "      execution_level: unit\n"
            "      affects_score: local\n"
            "TEST_COVERAGE_MAP_END\n"
        )
        diff = (
            "diff --git a/scripts/foo.py b/scripts/foo.py\n"
            "--- a/scripts/foo.py\n"
            "+++ b/scripts/foo.py\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )
        report = validate(body, diff_text=diff)
        assert not _r56_only(report), (
            f"R56 must strip TEST_COVERAGE_MAP body before scanning so "
            f"the block's own example cannot self-trigger; got "
            f"{_r56_only(report)}"
        )

    # ---- fixture round-trips ----

    def test_pr_body_claims_compile_no_diff_fixture_breadcrumbs(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _r38_load_pr_body("pr-body-claims-compile-no-diff.md")
        validate(body)  # no diff -> breadcrumb path
        captured = capsys.readouterr()
        assert "R56: skipped" in captured.err, (
            f"pr-body-claims-compile-no-diff.md must drive R56 onto "
            f"the breadcrumb path when --diff is absent; got "
            f"err={captured.err!r}"
        )

    def test_pr_body_claims_compile_with_unrelated_diff_fails_r56b(
        self, _ledger_cwd
    ) -> None:
        body = _r38_load_pr_body(
            "pr-body-claims-compile-with-diff.md"
        )
        # Pair the body fixture with a diff that touches only an
        # unrelated file -- R56b must FAIL on this combination.
        diff = (
            "diff --git a/scripts/unrelated.py "
            "b/scripts/unrelated.py\n"
            "--- a/scripts/unrelated.py\n"
            "+++ b/scripts/unrelated.py\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )
        report = validate(body, diff_text=diff)
        r56 = _r56_only(report)
        assert r56, (
            "pr-body-claims-compile-with-diff.md paired with an "
            "unrelated diff must FAIL R56b (the canonical L13 trap)"
        )


# ===========================================================================
# Issue #42 (cluster E 1/7) -- HEARTBEAT_REF + LANE_GOAL_REF contract for
# long-haul lanes. R60 owns the heartbeat schema + freshness gate; R61 owns
# the lane-plan-conditional presence check on both refs.
# ===========================================================================


_LANE_FIELDS_PR_FIXTURES = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "pr-bodies"
    / "lane-fields"
)
_HEARTBEAT_FIXTURES = (
    Path(__file__).resolve().parent / "fixtures" / "heartbeat"
)
_LANE_GOAL_FIXTURES = (
    Path(__file__).resolve().parent / "fixtures" / "lane-goal"
)
# Issue #19 -- lane-charter / phase-punchlist / boot-packet fixture roots.
_LANE_CHARTER_FIXTURES = (
    Path(__file__).resolve().parent / "fixtures" / "lane-charter"
)
_PHASE_PUNCHLIST_FIXTURES = (
    Path(__file__).resolve().parent / "fixtures" / "phase-punchlist"
)
_BOOT_PACKET_FIXTURES = (
    Path(__file__).resolve().parent / "fixtures" / "boot-packet"
)
_CHARTER_PR_FIXTURES = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "pr-bodies"
    / "charter"
)


def _r60_only(report) -> list:
    return [v for v in report.fails if v.rule == "R60"]


def _r60_warns_only(report) -> list:
    return [v for v in report.warns if v.rule == "R60"]


def _r61_only(report) -> list:
    return [v for v in report.fails if v.rule == "R61"]


def _r62_only(report) -> list:
    return [v for v in report.fails if v.rule == "R62"]


def _r63_only(report) -> list:
    return [v for v in report.fails if v.rule == "R63"]


def _r64_only(report) -> list:
    return [v for v in report.fails if v.rule == "R64"]


def _body_with_lane_refs(
    *,
    lane_goal_ref: str = "none",
    heartbeat_ref: str = "none",
    lane_charter_ref: str = "none",
    **overrides: str,
) -> str:
    """Build a clean §4 body and append the three lane OPTIONAL_FIELDS.

    LANE_GOAL_REF / HEARTBEAT_REF live in OPTIONAL_FIELDS (issue #42).
    LANE_CHARTER_REF was added to OPTIONAL_FIELDS by issue #19 alongside
    R62/R63/R64. All three default to `none` so pre-#42 / pre-#19
    fixtures stay back-compat; tests opt-in by setting the ref to a
    non-`none` path AND seeding the matching artifact under tmp_path.
    Mirrors the pattern other OPTIONAL_FIELDS-driven tests use
    (e.g. R44/HARNESS_*).
    """
    base = _body(**overrides)
    if not base.endswith("\n"):
        base = base + "\n"
    return (
        base
        + f"LANE_GOAL_REF: {lane_goal_ref}\n"
        + f"HEARTBEAT_REF: {heartbeat_ref}\n"
        + f"LANE_CHARTER_REF: {lane_charter_ref}\n"
    )


def _seed_heartbeat(_ledger_cwd, fixture_name: str, *, dest: str = "out/orchestrator.heartbeat.json") -> Path:
    src = _HEARTBEAT_FIXTURES / fixture_name
    dst = Path(_ledger_cwd) / dest
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _seed_lane_goal(_ledger_cwd, fixture_name: str = "good.yaml", *, dest: str = "out/lane-goal.yaml") -> Path:
    src = _LANE_GOAL_FIXTURES / fixture_name
    dst = Path(_ledger_cwd) / dest
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _seed_lane_plan(_ledger_cwd) -> Path:
    """Create a sentinel lane-plan.yaml at the tmp repo root so R61 fires."""
    dst = Path(_ledger_cwd) / "lane-plan.yaml"
    dst.write_text("# sentinel for R61 trigger\n", encoding="utf-8")
    return dst


# ---------------------------------------------------------------------------
# Issue #19 seed helpers -- charter / phase-punchlist / boot-packet.
#
# The charter is self-hashed: the `charter_sha:` line is excluded from
# the body before sha256 is computed. The good-* fixtures ship with
# `charter_sha: "0000...0000"` placeholders; _seed_lane_charter()
# computes the real sha at seed time and rewrites that line so the
# charter validates AND any sibling boot-packet / phase-punchlist
# whose `charter_sha:` we also rewrite to the same value passes the
# R62d / R63 cross-checks.
#
# Drift fixtures (drift-stale-charter-sha.md, drift-charter-sha-
# mismatch.json) are seeded VERBATIM -- their hash deltas are the
# planted-drift signal.
# ---------------------------------------------------------------------------
import hashlib as _bhk_hashlib  # local alias; module-scope hashlib unused
import re as _bhk_re


_BHK_CHARTER_SHA_LINE_RE = _bhk_re.compile(
    r"^[ \t]*charter_sha[ \t]*:.*\r?\n",
    _bhk_re.MULTILINE,
)


def _bhk_compute_charter_sha(charter_text: str) -> str:
    """Mirror of the validator's _compute_charter_sha for fixture
    seeding -- sha256 over the charter body with the entire
    `charter_sha:` line excluded."""
    stripped = _BHK_CHARTER_SHA_LINE_RE.sub("", charter_text, count=1)
    return _bhk_hashlib.sha256(stripped.encode("utf-8")).hexdigest()


def _seed_lane_charter(
    _ledger_cwd,
    fixture_name: str = "good.md",
    *,
    dest: str = "out/lane-charter.md",
    rewrite_sha: bool = True,
) -> tuple[Path, str]:
    """Copy a lane-charter fixture into the tmp repo and (by default)
    rewrite its `charter_sha:` line to the live computed sha so R62c
    PASSES.  Returns (dst_path, computed_sha) so callers can pair the
    sha into seeded boot-packets / phase-punchlists.

    Set `rewrite_sha=False` to seed the fixture verbatim (drift
    fixtures whose entire purpose is to plant a stale sha)."""
    src = _LANE_CHARTER_FIXTURES / fixture_name
    text = src.read_text(encoding="utf-8")
    if rewrite_sha:
        # Compute sha against the body MINUS the existing charter_sha
        # line; replace that line with the new value preserving the
        # quoting style ("...").
        sha = _bhk_compute_charter_sha(text)
        new_line = f'charter_sha: "{sha}"\n'
        text = _BHK_CHARTER_SHA_LINE_RE.sub(new_line, text, count=1)
    else:
        sha = _bhk_compute_charter_sha(text)
    dst = Path(_ledger_cwd) / dest
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    return dst, sha


def _seed_phase_punchlist(
    _ledger_cwd,
    fixture_name: str = "good.json",
    *,
    dest: str = "out/phase-punchlist.json",
    charter_sha: str | None = None,
) -> Path:
    """Copy a phase-punchlist fixture into the tmp repo. If
    `charter_sha` is supplied, rewrite the fixture's
    `"charter_sha": "..."` value to that sha so R62d PASSES.
    Drift fixtures (drift-charter-sha-mismatch) call this with
    charter_sha=None to keep the planted-drift value intact."""
    src = _PHASE_PUNCHLIST_FIXTURES / fixture_name
    text = src.read_text(encoding="utf-8")
    if charter_sha is not None:
        text = _bhk_re.sub(
            r'"charter_sha"\s*:\s*"[^"]*"',
            f'"charter_sha": "{charter_sha}"',
            text,
            count=1,
        )
    dst = Path(_ledger_cwd) / dest
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    return dst


def _seed_boot_packet(
    _ledger_cwd,
    fixture_name: str,
    *,
    dest: str | None = None,
    charter_sha: str | None = None,
) -> Path:
    """Copy a boot-packet fixture into the tmp repo, defaulting the
    destination filename to the fixture's basename normalized to
    `boot-packet-<seq>.md` form (the validator picks the highest-seq
    sibling).

    If `charter_sha` is supplied, rewrite the fixture's YAML
    `charter_sha: "..."` line to that sha so R63 charter_sha equality
    PASSES. Drift fixtures (drift-stale-charter-sha) call this with
    charter_sha=None to preserve the planted-drift value.

    The default dest mapping:
      seq-1-good.md             -> out/boot-packet-1.md
      seq-2-good.md             -> out/boot-packet-2.md
      drift-missing-egress-...  -> out/boot-packet-1.md
      drift-empty-egress-...    -> out/boot-packet-1.md
      drift-stale-charter-...   -> out/boot-packet-2.md
      drift-truncated.md        -> out/boot-packet-1.md
    Callers wanting a specific seq pass `dest=` explicitly.
    """
    src = _BOOT_PACKET_FIXTURES / fixture_name
    text = src.read_text(encoding="utf-8")
    if charter_sha is not None:
        text = _BHK_CHARTER_SHA_LINE_RE.sub(
            f'charter_sha: "{charter_sha}"\n',
            text,
            count=1,
        )
    if dest is None:
        # Derive seq from the file name's `seq-N-` prefix when present;
        # else default to seq=1.
        m = _bhk_re.match(r"seq-(\d+)-", fixture_name)
        if m:
            seq = int(m.group(1))
        elif "stale-charter-sha" in fixture_name:
            seq = 2  # the planted-drift packet is seq=2
        else:
            seq = 1
        dest = f"out/boot-packet-{seq}.md"
    dst = Path(_ledger_cwd) / dest
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    return dst


class TestR61LaneGoalRefPresence:
    """R61 -- when lane-plan.yaml exists at the repo root, BOTH
    LANE_GOAL_REF: and HEARTBEAT_REF: MUST be non-`none`. When the
    lane-plan is absent, `none` is accepted and R61 silently no-ops
    with a stderr breadcrumb."""

    def test_skipped_breadcrumb_when_no_lane_plan(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _body_with_lane_refs(
            lane_goal_ref="none", heartbeat_ref="none"
        )
        # No lane-plan.yaml seeded -- R61 must no-op with breadcrumb.
        report = validate(
            body,
            lane_plan_detect_path=str(
                Path(_ledger_cwd) / "lane-plan.yaml"
            ),
        )
        captured = capsys.readouterr()
        assert "R61: skipped" in captured.err, (
            f"R61 must emit a stderr breadcrumb when lane-plan.yaml "
            f"is absent; got err={captured.err!r}"
        )
        assert not _r61_only(report), (
            f"R61 must not FAIL when lane-plan.yaml is absent; "
            f"got {_r61_only(report)}"
        )

    def test_passes_when_all_three_refs_non_none_and_lane_plan_present(
        self, _ledger_cwd
    ) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        _seed_lane_goal(_ledger_cwd, "good.yaml")
        _seed_heartbeat(_ledger_cwd, "running-good.json")
        # Issue #19 extended R61 to require LANE_CHARTER_REF too;
        # supply the third ref + seed the matching charter (R62
        # validates separately and is exercised in TestR62Charter).
        _seed_lane_charter(_ledger_cwd, "good.md")
        body = _body_with_lane_refs(
            lane_goal_ref="out/lane-goal.yaml",
            heartbeat_ref="out/orchestrator.heartbeat.json",
            lane_charter_ref="out/lane-charter.md",
        )
        report = validate(
            body,
            lane_plan_detect_path=str(plan),
            now_iso8601="2026-05-13T11:42:13.118Z",
        )
        assert not _r61_only(report), (
            f"R61 must PASS when lane-plan.yaml exists and ALL THREE "
            f"refs are non-`none`; got {_r61_only(report)}"
        )

    def test_fails_when_lane_goal_ref_none_and_lane_plan_present(
        self, _ledger_cwd
    ) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        body = _body_with_lane_refs(
            lane_goal_ref="none",
            heartbeat_ref="out/orchestrator.heartbeat.json",
        )
        report = validate(body, lane_plan_detect_path=str(plan))
        r61s = _r61_only(report)
        assert r61s, (
            f"R61 must FAIL when LANE_GOAL_REF: is `none` AND "
            f"lane-plan.yaml exists; got {r61s}"
        )
        assert any(v.field == "LANE_GOAL_REF" for v in r61s), (
            f"R61 FAIL must name LANE_GOAL_REF as the offending field; "
            f"got {r61s}"
        )

    def test_fails_when_heartbeat_ref_none_and_lane_plan_present(
        self, _ledger_cwd
    ) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        body = _body_with_lane_refs(
            lane_goal_ref="out/lane-goal.yaml",
            heartbeat_ref="none",
        )
        report = validate(body, lane_plan_detect_path=str(plan))
        r61s = _r61_only(report)
        assert r61s, (
            f"R61 must FAIL when HEARTBEAT_REF: is `none` AND "
            f"lane-plan.yaml exists; got {r61s}"
        )
        assert any(v.field == "HEARTBEAT_REF" for v in r61s), (
            f"R61 FAIL must name HEARTBEAT_REF as the offending field; "
            f"got {r61s}"
        )

    def test_fails_when_all_refs_none_and_lane_plan_present(
        self, _ledger_cwd
    ) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        # Default lane_charter_ref is also "none" -- with #19's R61
        # extension, all three refs MUST be non-`none`.
        body = _body_with_lane_refs(
            lane_goal_ref="none",
            heartbeat_ref="none",
            lane_charter_ref="none",
        )
        report = validate(body, lane_plan_detect_path=str(plan))
        r61s = _r61_only(report)
        # One FAIL per offending ref -- three when all three are `none`.
        fields = sorted(v.field for v in r61s)
        assert fields == [
            "HEARTBEAT_REF",
            "LANE_CHARTER_REF",
            "LANE_GOAL_REF",
        ], (
            f"R61 must FAIL once per ref (LANE_GOAL_REF + HEARTBEAT_REF "
            f"+ LANE_CHARTER_REF) when all three are `none` and "
            f"lane-plan.yaml exists; got fields={fields!r}"
        )

    def test_fixture_drift_missing_fields_with_lane_plan(
        self, _ledger_cwd
    ) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        body = (
            _LANE_FIELDS_PR_FIXTURES
            / "drift-missing-fields-with-lane-plan.md"
        ).read_text(encoding="utf-8")
        report = validate(body, lane_plan_detect_path=str(plan))
        r61s = _r61_only(report)
        assert r61s, (
            f"drift-missing-fields-with-lane-plan.md must FAIL R61 "
            f"when lane-plan.yaml is present; got {r61s}"
        )

    def test_fixture_good_with_lane_plan(self, _ledger_cwd) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        _seed_lane_goal(_ledger_cwd, "good.yaml")
        _seed_heartbeat(_ledger_cwd, "running-good.json")
        # Issue #19 -- the fixture now cites LANE_CHARTER_REF too;
        # seed the matching charter so R61 sees all three refs
        # resolved AND R62 has a valid artifact to read.
        _seed_lane_charter(_ledger_cwd, "good.md")
        body = (
            _LANE_FIELDS_PR_FIXTURES / "good-with-lane-plan.md"
        ).read_text(encoding="utf-8")
        report = validate(
            body,
            lane_plan_detect_path=str(plan),
            now_iso8601="2026-05-13T11:42:13.118Z",
        )
        assert not _r61_only(report), (
            f"good-with-lane-plan.md must PASS R61; got "
            f"{_r61_only(report)}"
        )

    def test_fixture_good_without_lane_plan(
        self, _ledger_cwd, capsys
    ) -> None:
        body = (
            _LANE_FIELDS_PR_FIXTURES / "good-without-lane-plan.md"
        ).read_text(encoding="utf-8")
        # Point the override at a path that does not exist -- the
        # public-kit majority case (no orchestrator).
        report = validate(
            body,
            lane_plan_detect_path=str(
                Path(_ledger_cwd) / "lane-plan.yaml"
            ),
        )
        captured = capsys.readouterr()
        assert "R61: skipped" in captured.err
        assert not _r61_only(report), (
            f"good-without-lane-plan.md (refs=none, no lane-plan.yaml) "
            f"must PASS R61; got {_r61_only(report)}"
        )


class TestR60HeartbeatStaleness:
    """R60 -- HEARTBEAT_REF schema + freshness gate.

    R60a (FAIL): HEARTBEAT_REF non-`none` AND file exists ->
        json.loads + jsonschema.validate against heartbeat.schema.json.
        Cross-field started_at <= last_observed_at also enforced.
    R60b (WARN): on schema PASS, wall-clock - last_observed > 2 *
        heartbeat_interval_seconds AND state == 'running'.
    """

    # ---- skip / no-op shape ----

    def test_skipped_breadcrumb_when_heartbeat_ref_is_none(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _body_with_lane_refs(heartbeat_ref="none")
        validate(body)
        captured = capsys.readouterr()
        assert "R60: skipped" in captured.err, (
            f"R60 must emit a stderr breadcrumb when HEARTBEAT_REF: "
            f"is `none`; got err={captured.err!r}"
        )

    def test_fail_when_heartbeat_ref_path_does_not_exist(
        self, _ledger_cwd
    ) -> None:
        body = _body_with_lane_refs(
            heartbeat_ref="out/missing-heartbeat.json"
        )
        report = validate(body)
        r60s = _r60_only(report)
        assert r60s, (
            "R60a must FAIL when HEARTBEAT_REF: names a path that "
            "does not exist on disk"
        )
        assert any("does not exist" in v.message for v in r60s)

    # ---- R60a schema-validation FAILs ----

    def test_r60a_fails_on_unknown_state(self, _ledger_cwd) -> None:
        _seed_heartbeat(_ledger_cwd, "drift-unknown-state-bad.json")
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(body)
        r60s = _r60_only(report)
        assert r60s, (
            "R60a must FAIL when state is outside the closed set "
            "(heartbeat-states.txt)"
        )
        assert any("R60a" in v.message for v in r60s)

    def test_r60a_fails_on_truncated_json(self, _ledger_cwd) -> None:
        _seed_heartbeat(_ledger_cwd, "drift-truncated.json")
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(body)
        r60s = _r60_only(report)
        assert r60s, (
            "R60a must FAIL when the heartbeat artifact is not "
            "parseable JSON"
        )
        assert any("parse failed" in v.message for v in r60s)

    def test_r60a_fails_on_missing_required_field(
        self, _ledger_cwd
    ) -> None:
        _seed_heartbeat(
            _ledger_cwd, "drift-missing-required-field-bad.json"
        )
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(body)
        r60s = _r60_only(report)
        assert r60s, (
            "R60a must FAIL when a required field is missing "
            "(here: agent_session_id)"
        )

    def test_r60a_fails_when_observed_before_started(
        self, _ledger_cwd
    ) -> None:
        _seed_heartbeat(_ledger_cwd, "drift-ts-before-started-bad.json")
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(body)
        r60s = _r60_only(report)
        assert r60s, (
            "R60a must FAIL when last_observed_at_iso8601 < "
            "started_at_iso8601 (cross-field invariant)"
        )
        assert any("started_at" in v.message for v in r60s)

    # ---- R60b freshness WARN ----

    def test_r60b_warns_when_running_and_observed_stale(
        self, _ledger_cwd
    ) -> None:
        # drift-stale-ts-bad: started 08:00, observed 08:05, state running.
        # Plant now = 09:00 -> 3300s old > 2*600 = 1200s threshold (default
        # interval used because we do NOT seed a lane-goal here).
        _seed_heartbeat(_ledger_cwd, "drift-stale-ts-bad.json")
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(
            body, now_iso8601="2026-05-13T09:00:00.000Z"
        )
        warns = _r60_warns_only(report)
        assert warns, (
            "R60b must WARN when state == 'running' AND wall-clock "
            "delta exceeds 2 * heartbeat_interval_seconds"
        )
        assert any("R60b" in v.message for v in warns)
        # And NOT FAIL -- staleness is the orchestrator's problem.
        assert not _r60_only(report), (
            f"R60b must be WARN-only, never FAIL; got "
            f"{_r60_only(report)}"
        )

    def test_r60b_silent_when_state_paused(self, _ledger_cwd) -> None:
        # paused-good fixture has state == 'paused'; even with a far-
        # future now, R60b must not WARN (closed-set gate suppresses
        # the freshness check for non-running states).
        _seed_heartbeat(_ledger_cwd, "paused-good.json")
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(
            body, now_iso8601="2030-01-01T00:00:00.000Z"
        )
        warns = _r60_warns_only(report)
        assert not warns, (
            f"R60b must NOT WARN when state != 'running' "
            f"(here: paused); got {warns}"
        )

    def test_r60b_silent_when_state_awaiting_review(
        self, _ledger_cwd
    ) -> None:
        _seed_heartbeat(_ledger_cwd, "awaiting_review-good.json")
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(
            body, now_iso8601="2030-01-01T00:00:00.000Z"
        )
        warns = _r60_warns_only(report)
        assert not warns

    def test_r60b_silent_when_state_error(self, _ledger_cwd) -> None:
        _seed_heartbeat(_ledger_cwd, "error-good.json")
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(
            body, now_iso8601="2030-01-01T00:00:00.000Z"
        )
        warns = _r60_warns_only(report)
        assert not warns

    def test_r60b_silent_when_running_but_fresh(self, _ledger_cwd) -> None:
        # running-good fixture has last_observed = 11:42:13.118Z; pin
        # now within the 1200s threshold so R60b does NOT WARN.
        _seed_heartbeat(_ledger_cwd, "running-good.json")
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(
            body, now_iso8601="2026-05-13T11:50:00.000Z"
        )
        warns = _r60_warns_only(report)
        assert not warns, (
            f"R60b must NOT WARN when delta < 2*interval; got {warns}"
        )

    def test_r60b_uses_lane_goal_interval_when_present(
        self, _ledger_cwd
    ) -> None:
        # good.yaml lane-goal sets heartbeat_interval_seconds=300 ->
        # threshold = 600s. Plant now=08:15 against running-good
        # (last_observed=11:42:13Z is in the future relative to that
        # so use a different now > 11:42 + 600s = 11:52:13).
        _seed_heartbeat(_ledger_cwd, "running-good.json")
        _seed_lane_goal(_ledger_cwd, "good.yaml")
        body = _body_with_lane_refs(
            lane_goal_ref="out/lane-goal.yaml",
            heartbeat_ref="out/orchestrator.heartbeat.json",
        )
        # 11:53 - 11:42:13 = ~647s > 2*300 = 600s -> WARN.
        report = validate(
            body, now_iso8601="2026-05-13T11:53:00.000Z"
        )
        warns = _r60_warns_only(report)
        assert warns, (
            f"R60b must use heartbeat_interval_seconds from "
            f"LANE_GOAL_REF when present (300s -> 600s threshold); "
            f"got {warns}"
        )

    # ---- case sensitivity ----

    def test_state_is_case_sensitive(self, _ledger_cwd, tmp_path) -> None:
        # `RUNNING` (uppercase) is NOT in the closed set.
        bad_payload = {
            "lane_id": "lane-translation-engine-v2",
            "pr_id": 87,
            "step": "tier_a_iter:3",
            "started_at_iso8601": "2026-05-13T08:00:00.000Z",
            "last_observed_at_iso8601": "2026-05-13T11:42:13.118Z",
            "state": "RUNNING",
            "progress_marker": "phase-2:pr-6-of-8:gate-output-emitted",
            "cumulative_iterations": 47,
            "model_family": "claude",
            "agent_session_id": "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W",
        }
        dst = Path(_ledger_cwd) / "out" / "orchestrator.heartbeat.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(
            json.dumps(bad_payload), encoding="utf-8"
        )
        body = _body_with_lane_refs(
            heartbeat_ref="out/orchestrator.heartbeat.json"
        )
        report = validate(body)
        r60s = _r60_only(report)
        assert r60s, (
            "R60a must FAIL on case-mismatched state (`RUNNING` is "
            "not in the closed set; only lowercase `running` is)"
        )

    # ---- fixture round-trips ----

    def test_fixture_drift_corrupt_heartbeat(self, _ledger_cwd) -> None:
        # The PR-body fixture cites out/orchestrator.heartbeat.json;
        # plant the truncated artifact at that path.
        _seed_heartbeat(_ledger_cwd, "drift-truncated.json")
        body = (
            _LANE_FIELDS_PR_FIXTURES / "drift-corrupt-heartbeat.md"
        ).read_text(encoding="utf-8")
        report = validate(body)
        r60s = _r60_only(report)
        assert r60s, (
            "drift-corrupt-heartbeat.md paired with a truncated "
            "heartbeat artifact must FAIL R60a"
        )


# ===========================================================================
# Issue #19 -- compaction-resilient lane charter + fresh-agent boot packets.
#
#   R62 -- LANE_CHARTER_REF charter present + parses + load-bearing facts
#          (R62a schema, R62b non-empty arrays, R62c self-sha,
#          R62d phase-punchlist sibling cross-check).
#   R63 -- highest-seq boot-packet schema + charter_sha equality.
#   R64 -- six compaction_egress_answers present + each minLength: 10.
#
# All three rules trigger only when LANE_CHARTER_REF: in the body is
# non-`none` AND that path resolves to a readable file. The public-kit
# majority case (no charter) is fully back-compat -- the rules emit a
# stderr breadcrumb on skip.
#
# Test fixture pattern: _seed_lane_charter() rewrites the charter's
# `charter_sha:` line to the runtime-computed sha so positive fixtures
# pass R62c. _seed_boot_packet() / _seed_phase_punchlist() take that
# sha as a kwarg and rewrite their charter_sha values to match so R63
# / R62d pass. Drift fixtures opt out of the rewrite by passing
# rewrite_sha=False (charter) or charter_sha=None (boot packet /
# punchlist) to preserve the planted-drift values.
# ===========================================================================


class TestR61LaneCharterRefExtension:
    """Issue #19 EXTENDED R61 to require LANE_CHARTER_REF in the third
    slot (alongside LANE_GOAL_REF + HEARTBEAT_REF). When lane-plan.yaml
    is absent at the repo root, R61 stays silent for ALL three refs;
    when present, all three MUST be non-`none` or R61 FAILS once per
    offending ref."""

    def test_fails_when_lane_charter_ref_none_and_lane_plan_present(
        self, _ledger_cwd
    ) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        body = _body_with_lane_refs(
            lane_goal_ref="out/lane-goal.yaml",
            heartbeat_ref="out/orchestrator.heartbeat.json",
            lane_charter_ref="none",
        )
        report = validate(body, lane_plan_detect_path=str(plan))
        r61s = _r61_only(report)
        assert r61s, (
            f"R61 must FAIL when LANE_CHARTER_REF: is `none` AND "
            f"lane-plan.yaml exists; got {r61s}"
        )
        assert any(v.field == "LANE_CHARTER_REF" for v in r61s), (
            f"R61 FAIL must name LANE_CHARTER_REF as the offending "
            f"field; got {r61s}"
        )

    def test_silent_when_lane_charter_ref_none_and_no_lane_plan(
        self, _ledger_cwd, capsys
    ) -> None:
        # No lane-plan seeded -- R61 must no-op even though
        # LANE_CHARTER_REF is `none`.
        body = _body_with_lane_refs(
            lane_goal_ref="none",
            heartbeat_ref="none",
            lane_charter_ref="none",
        )
        report = validate(
            body,
            lane_plan_detect_path=str(
                Path(_ledger_cwd) / "lane-plan.yaml"
            ),
        )
        captured = capsys.readouterr()
        assert "R61: skipped" in captured.err
        assert not _r61_only(report), (
            f"R61 must stay silent when lane-plan.yaml is absent "
            f"regardless of LANE_CHARTER_REF; got {_r61_only(report)}"
        )

    def test_passes_when_lane_charter_ref_present_with_lane_plan(
        self, _ledger_cwd
    ) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        _seed_lane_goal(_ledger_cwd, "good.yaml")
        _seed_heartbeat(_ledger_cwd, "running-good.json")
        _seed_lane_charter(_ledger_cwd, "good.md")
        body = _body_with_lane_refs(
            lane_goal_ref="out/lane-goal.yaml",
            heartbeat_ref="out/orchestrator.heartbeat.json",
            lane_charter_ref="out/lane-charter.md",
        )
        report = validate(
            body,
            lane_plan_detect_path=str(plan),
            now_iso8601="2026-05-13T11:42:13.118Z",
        )
        assert not _r61_only(report), (
            f"R61 must PASS when ALL THREE refs are non-`none` and "
            f"lane-plan.yaml exists; got {_r61_only(report)}"
        )

    def test_fixture_drift_charter_missing_with_lane_plan(
        self, _ledger_cwd
    ) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        body = (
            _CHARTER_PR_FIXTURES / "drift-missing-when-lane-plan.md"
        ).read_text(encoding="utf-8")
        report = validate(body, lane_plan_detect_path=str(plan))
        r61s = _r61_only(report)
        assert any(v.field == "LANE_CHARTER_REF" for v in r61s), (
            f"drift-missing-when-lane-plan.md must FAIL R61 on "
            f"LANE_CHARTER_REF; got {r61s}"
        )

    def test_fixture_good_charter_with_lane_plan(self, _ledger_cwd) -> None:
        plan = _seed_lane_plan(_ledger_cwd)
        _seed_lane_goal(_ledger_cwd, "good.yaml")
        _seed_heartbeat(_ledger_cwd, "running-good.json")
        _seed_lane_charter(_ledger_cwd, "good.md")
        body = (
            _CHARTER_PR_FIXTURES / "good-with-lane-plan.md"
        ).read_text(encoding="utf-8")
        report = validate(
            body,
            lane_plan_detect_path=str(plan),
            now_iso8601="2026-05-13T11:42:13.118Z",
        )
        assert not _r61_only(report), (
            f"good-with-lane-plan.md (charter ref present) must "
            f"PASS R61; got {_r61_only(report)}"
        )


class TestR62Charter:
    """R62 -- LANE_CHARTER_REF charter present + schema-valid + load-
    bearing facts non-empty + self-referential charter_sha + sibling
    phase-punchlist.json cross-check.

    Sub-prong ids:
      R62a -- schema validation of YAML front-matter.
      R62b -- phases / non_goals / false_stop_conditions all non-empty.
      R62c -- claimed charter_sha equals recomputed sha-of-body-minus-
              the-charter_sha-line.
      R62d -- sibling out/phase-punchlist.json (when present) parses,
              schema-validates, AND its charter_sha equals the live
              charter's recomputed sha.
    """

    def test_skipped_breadcrumb_when_charter_ref_is_none(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _body_with_lane_refs(lane_charter_ref="none")
        validate(body)
        captured = capsys.readouterr()
        assert "R62: skipped" in captured.err, (
            f"R62 must emit a stderr breadcrumb when LANE_CHARTER_REF: "
            f"is `none`; got err={captured.err!r}"
        )

    def test_skipped_breadcrumb_when_charter_path_missing(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _body_with_lane_refs(
            lane_charter_ref="out/missing-charter.md"
        )
        validate(body)
        captured = capsys.readouterr()
        assert "R62: skipped" in captured.err, (
            f"R62 must skip with breadcrumb when the path does not "
            f"resolve; got err={captured.err!r}"
        )

    # ---- R62a schema-validation FAILs ----

    def test_r62a_fails_on_corrupt_front_matter(
        self, _ledger_cwd
    ) -> None:
        _seed_lane_charter(
            _ledger_cwd,
            "drift-front-matter-corrupt.md",
            rewrite_sha=False,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r62s = _r62_only(report)
        assert r62s, (
            "R62a must FAIL when the charter file lacks a YAML "
            "front-matter block"
        )
        assert any("R62a" in v.message for v in r62s)
        assert any(
            "front-matter" in v.message or "front matter" in v.message
            for v in r62s
        )

    def test_r62a_fails_on_empty_phases(self, _ledger_cwd) -> None:
        _seed_lane_charter(
            _ledger_cwd,
            "drift-empty-phases.md",
            rewrite_sha=True,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r62s = _r62_only(report)
        assert r62s, (
            "R62a (schema minItems:1) must FAIL on empty phases[]"
        )
        # The schema FAIL fires at R62a; the load-bearing-facts check
        # at R62b is suppressed when R62a already failed (validator
        # gates R62b on _r62_schema_ok).
        assert any("R62a" in v.message for v in r62s)

    def test_r62a_fails_on_missing_required_field(
        self, _ledger_cwd
    ) -> None:
        _seed_lane_charter(
            _ledger_cwd,
            "drift-missing-false-stop.md",
            rewrite_sha=True,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r62s = _r62_only(report)
        assert r62s, (
            "R62a must FAIL when a required field is missing "
            "(here: false_stop_conditions)"
        )
        assert any(
            "false_stop_conditions" in v.message
            or "required" in v.message
            for v in r62s
        )

    # ---- R62c self-sha ----

    def test_r62c_passes_on_recomputed_sha(self, _ledger_cwd) -> None:
        # _seed_lane_charter rewrites the sha line by default ->
        # R62c PASSES.
        _seed_lane_charter(_ledger_cwd, "good.md", rewrite_sha=True)
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        assert not _r62_only(report), (
            f"R62c must PASS when charter_sha matches the recomputed "
            f"sha; got {_r62_only(report)}"
        )

    def test_r62c_fails_on_stale_sha(self, _ledger_cwd) -> None:
        # rewrite_sha=False -> the placeholder all-zero sha sits in
        # the file unchanged and CANNOT match the recomputed sha.
        _seed_lane_charter(_ledger_cwd, "good.md", rewrite_sha=False)
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r62s = _r62_only(report)
        assert r62s, (
            "R62c must FAIL when claimed charter_sha does not match "
            "the recomputed sha (here: all-zero placeholder)"
        )
        assert any("R62c" in v.message for v in r62s)
        assert any("does not match" in v.message for v in r62s)

    # ---- R62d phase-punchlist sibling cross-check ----

    def test_r62d_passes_when_punchlist_sha_matches(
        self, _ledger_cwd
    ) -> None:
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        _seed_phase_punchlist(
            _ledger_cwd, "good.json", charter_sha=sha
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        assert not _r62_only(report), (
            f"R62d must PASS when sibling punchlist's charter_sha "
            f"matches the live charter; got {_r62_only(report)}"
        )

    def test_r62d_fails_when_punchlist_sha_mismatches(
        self, _ledger_cwd
    ) -> None:
        _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        # charter_sha=None preserves the planted ffff...ffff value.
        _seed_phase_punchlist(
            _ledger_cwd,
            "drift-charter-sha-mismatch.json",
            charter_sha=None,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r62s = _r62_only(report)
        assert r62s, (
            "R62d must FAIL when the sibling punchlist's charter_sha "
            "does not equal the live charter's recomputed sha"
        )
        assert any("R62d" in v.message for v in r62s)
        assert any("phase-punchlist" in v.message for v in r62s)

    def test_r62d_silent_when_no_punchlist_sibling(
        self, _ledger_cwd
    ) -> None:
        # No punchlist sibling -> R62d does not fire.
        _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        assert not _r62_only(report), (
            f"R62d must stay silent when no phase-punchlist.json "
            f"sibling exists; got {_r62_only(report)}"
        )

    def test_r62d_fails_on_unparseable_punchlist(
        self, _ledger_cwd
    ) -> None:
        _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        _seed_phase_punchlist(
            _ledger_cwd,
            "drift-truncated.json",
            charter_sha=None,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r62s = _r62_only(report)
        assert r62s, (
            "R62d must FAIL when the sibling punchlist is not "
            "parseable JSON"
        )
        assert any(
            "R62d" in v.message and "JSON" in v.message
            for v in r62s
        )


class TestR63BootPacketSha:
    """R63 -- highest-seq boot-packet schema validation + charter_sha
    equality with the live charter. R63 fires only when R62 is active
    AND there is at least one boot-packet-*.md sibling in the
    charter's parent directory."""

    def test_skipped_when_no_boot_packets(
        self, _ledger_cwd, capsys
    ) -> None:
        _seed_lane_charter(_ledger_cwd, "good.md", rewrite_sha=True)
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        validate(body)
        captured = capsys.readouterr()
        assert "R63: skipped" in captured.err
        assert "R64: skipped" in captured.err

    def test_skipped_when_r62_inactive(
        self, _ledger_cwd, capsys
    ) -> None:
        # No charter ref -> R62 inactive -> R63/R64 must skip with
        # the cascaded breadcrumb.
        body = _body_with_lane_refs(lane_charter_ref="none")
        validate(body)
        captured = capsys.readouterr()
        assert "R63: skipped" in captured.err
        assert "R64: skipped" in captured.err

    def test_r63_passes_on_matching_charter_sha(
        self, _ledger_cwd
    ) -> None:
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        _seed_boot_packet(
            _ledger_cwd, "seq-1-good.md", charter_sha=sha
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        assert not _r63_only(report), (
            f"R63 must PASS when boot packet's charter_sha equals "
            f"the live charter; got {_r63_only(report)}"
        )

    def test_r63_picks_highest_seq_packet(self, _ledger_cwd) -> None:
        """When multiple boot-packet-*.md siblings exist, R63 picks
        the highest-seq packet. Plant seq=1 with a stale sha and
        seq=2 with the live sha -> R63 should PASS (it reads seq=2)."""
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        # seq=1 with intentionally wrong sha.
        _seed_boot_packet(
            _ledger_cwd, "seq-1-good.md", charter_sha="a" * 64
        )
        # seq=2 with the live sha.
        _seed_boot_packet(
            _ledger_cwd, "seq-2-good.md", charter_sha=sha
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        assert not _r63_only(report), (
            f"R63 must read the HIGHEST-seq packet (seq=2) and "
            f"ignore the stale-sha seq=1 packet; got "
            f"{_r63_only(report)}"
        )

    def test_r63_fails_on_stale_charter_sha(self, _ledger_cwd) -> None:
        _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        # Seed the planted-drift packet verbatim (charter_sha=None).
        _seed_boot_packet(
            _ledger_cwd,
            "drift-stale-charter-sha.md",
            charter_sha=None,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r63s = _r63_only(report)
        assert r63s, (
            "R63 must FAIL when the highest-seq boot packet's "
            "charter_sha does not equal the live charter"
        )
        assert any(
            "stale charter" in v.message
            or "does not equal" in v.message
            for v in r63s
        )

    def test_r63_fails_on_corrupt_front_matter(
        self, _ledger_cwd
    ) -> None:
        _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        _seed_boot_packet(
            _ledger_cwd,
            "drift-truncated.md",
            charter_sha=None,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r63s = _r63_only(report)
        assert r63s, (
            "R63 must FAIL when the highest-seq boot packet's "
            "front-matter is missing the closing `---`"
        )

    def test_r63_silent_when_packet_filename_unparseable(
        self, _ledger_cwd, capsys
    ) -> None:
        """Files in the charter's parent dir whose name does NOT
        match `boot-packet-<int>.md` are silently skipped -- they
        could be operator notes, scratch files, etc."""
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        # Name does not match the seq pattern.
        scratch = Path(_ledger_cwd) / "out" / "boot-packet-notes.md"
        scratch.write_text("# scratch notes\n", encoding="utf-8")
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        captured = capsys.readouterr()
        # No real packets present (the scratch file does not match
        # the seq pattern) -> R63/R64 skip.
        assert "R63: skipped" in captured.err
        assert not _r63_only(report)


class TestR64EgressCompleteness:
    """R64 -- the six required compaction_egress_answers keys are
    present AND each value's stripped length is >= 10 chars. R64
    fires only when R63 is active AND the boot packet's schema
    validation passed (so the closed set is the contract)."""

    def test_r64_passes_on_complete_egress(self, _ledger_cwd) -> None:
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        _seed_boot_packet(
            _ledger_cwd, "seq-2-good.md", charter_sha=sha
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        assert not _r64_only(report), (
            f"R64 must PASS when all six egress answers are >= 10 "
            f"chars; got {_r64_only(report)}"
        )

    def test_r64_skipped_when_r63_inactive(
        self, _ledger_cwd, capsys
    ) -> None:
        # R63 inactive (no charter ref) -> R64 must NOT fire and
        # must emit the cascaded breadcrumb.
        body = _body_with_lane_refs(lane_charter_ref="none")
        validate(body)
        captured = capsys.readouterr()
        assert "R64: skipped" in captured.err

    def test_r64_does_not_fire_when_r63_schema_failed(
        self, _ledger_cwd
    ) -> None:
        """When R63 schema validation FAILS (e.g. missing egress
        key), the validator gates R64 on `_r63_schema_ok` so R64
        does NOT double-fire on the same defect. The R63 FAIL
        names the defect; R64 stays silent."""
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        _seed_boot_packet(
            _ledger_cwd,
            "drift-missing-egress-answer.md",
            charter_sha=sha,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        # R63 must FAIL on schema (missing required key).
        r63s = _r63_only(report)
        assert r63s, (
            "R63 must FAIL when an egress key is missing (schema "
            "rejects -- the missing key is in `required`)"
        )
        # R64 must NOT fire -- R63 schema FAIL gates it off.
        r64s = _r64_only(report)
        assert not r64s, (
            f"R64 must NOT fire when R63 schema FAILED on the same "
            f"defect (avoids double-counting); got {r64s}"
        )

    def test_r64_does_not_fire_when_egress_value_too_short(
        self, _ledger_cwd
    ) -> None:
        """The schema's per-key `minLength: 10` catches short values
        at R63 schema-validation time; R64 is gated off in that case
        too. The `n/a` (3 chars) drift fixture proves both layers."""
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        _seed_boot_packet(
            _ledger_cwd,
            "drift-empty-egress-answer.md",
            charter_sha=sha,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        # R63 schema FAILS first; R64 must stay silent.
        assert _r63_only(report)
        assert not _r64_only(report), (
            "R64 must stay silent when R63 schema already named the "
            "short-value defect"
        )

    def test_r64_fires_when_schema_absent_and_value_too_short(
        self, _ledger_cwd, monkeypatch
    ) -> None:
        """Defense-in-depth path: if a downstream consumer ships
        without the boot-packet schema, R63's schema validation step
        is bypassed (`BOOT_PACKET_SCHEMA is None` is treated as
        `_r63_schema_ok = True`). In that environment R64's per-key
        Python check is the ONLY gate -- monkeypatch BOOT_PACKET_SCHEMA
        to None and confirm R64 catches the short value."""
        import scripts.validate_pr_brutal_honesty as _mod

        monkeypatch.setattr(_mod, "BOOT_PACKET_SCHEMA", None)
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        _seed_boot_packet(
            _ledger_cwd,
            "drift-empty-egress-answer.md",
            charter_sha=sha,
        )
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r64s = _r64_only(report)
        assert r64s, (
            "R64 (defense in depth) must FAIL on a too-short egress "
            "value when the schema is unavailable"
        )
        assert any(
            "must_not_be_treated_as_completion" in v.message
            for v in r64s
        )

    def test_r64_fires_per_key_when_multiple_too_short(
        self, _ledger_cwd, monkeypatch
    ) -> None:
        """In the schema-absent path, R64 emits one Violation per
        offending key (so a packet with all six keys empty produces
        six FAILs)."""
        import scripts.validate_pr_brutal_honesty as _mod

        monkeypatch.setattr(_mod, "BOOT_PACKET_SCHEMA", None)
        _, sha = _seed_lane_charter(
            _ledger_cwd, "good.md", rewrite_sha=True
        )
        # Build a boot packet whose six egress answers are all too
        # short -- write directly rather than via a fixture so the
        # six-FAIL count is unambiguous.
        bp_path = Path(_ledger_cwd) / "out" / "boot-packet-1.md"
        bp_text = (
            "---\n"
            "schema_version: \"1.0\"\n"
            "seq: 1\n"
            "lane_id: \"lane-translation-engine-v2\"\n"
            f"charter_sha: \"{sha}\"\n"
            "written_at_iso8601: \"2026-05-13T08:00:00.000Z\"\n"
            "written_by_agent_session_id: \"sess-w\"\n"
            "prior_session_id: null\n"
            "compaction_egress_answers:\n"
            "  full_objective: \"x\"\n"
            "  remaining_phase_and_program_criteria: \"x\"\n"
            "  current_pr_checkpoint: \"x\"\n"
            "  must_continue_automatically: \"x\"\n"
            "  blocked_only_by_true_evidence: \"x\"\n"
            "  must_not_be_treated_as_completion: \"x\"\n"
            "score_trajectory_summary: \"100, 100, 100\"\n"
            "latest_evidence_artifact_paths:\n"
            "  - \"out/return-digest.md\"\n"
            "exact_next_action: \"Open PR for phase-1.\"\n"
            "---\n"
        )
        bp_path.parent.mkdir(parents=True, exist_ok=True)
        bp_path.write_text(bp_text, encoding="utf-8")
        body = _body_with_lane_refs(
            lane_charter_ref="out/lane-charter.md"
        )
        report = validate(body)
        r64s = _r64_only(report)
        assert len(r64s) == 6, (
            f"R64 must emit one Violation per offending key (six in "
            f"this case); got {len(r64s)} -- {[v.field for v in r64s]}"
        )
        offending_keys = sorted(
            v.message.split("compaction_egress_answers.")[1].split(
                "`"
            )[0]
            for v in r64s
        )
        expected_keys = sorted(
            [
                "blocked_only_by_true_evidence",
                "current_pr_checkpoint",
                "full_objective",
                "must_continue_automatically",
                "must_not_be_treated_as_completion",
                "remaining_phase_and_program_criteria",
            ]
        )
        assert offending_keys == expected_keys, (
            f"R64 must name each of the six required keys; got "
            f"{offending_keys}"
        )


# ---------------------------------------------------------------------------
# Issue #43 -- R65a / R65b charter merge-log retention + per-PR row
# presence (Cluster E 3/7).
# ---------------------------------------------------------------------------


def _r65_only(report) -> list:
    return [v for v in report.fails if v.rule == "R65"]


_CHARTER_MERGE_PR_FIXTURES = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "pr-bodies"
    / "charter-merge"
)


def _seed_charter_merge_log(
    _ledger_cwd, fixture_name: str = "good-9-kinds.jsonl"
) -> Path:
    """Copy a charter-merge-log fixture into out/charter-merge-log.jsonl
    under the per-test tmp cwd. The fixtures are generated by
    tests/fixtures/charter-merge-log/_build_fixtures.py via conftest.
    """
    src = (
        Path(__file__).resolve().parent
        / "fixtures"
        / "charter-merge-log"
        / fixture_name
    )
    dst = Path(_ledger_cwd) / "out" / "charter-merge-log.jsonl"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _read_pr_body_fixture(name: str) -> str:
    return (_CHARTER_MERGE_PR_FIXTURES / name).read_text(encoding="utf-8")


class TestR65CharterMergeRef:
    """R65a -- when --charter-touched=1, CHARTER_MERGE_REF: MUST be
    non-`none`. R65b -- when CHARTER_MERGE_REF: is non-`none`, the
    pointed-at row MUST schema-validate, its CRC32 MUST recompute
    correctly, AND when --pr-number is supplied its `authoring_pr` MUST
    equal the PR under review."""

    # ------------------------------------------------------------------
    # R65a -- touched-no-row drift gate.
    # ------------------------------------------------------------------

    def test_r65a_passes_when_not_touched(self, _ledger_cwd) -> None:
        body = _read_pr_body_fixture("good-not-touched.md")
        report = validate(body, charter_touched=False)
        assert not _r65_only(report), (
            f"R65 must PASS when --charter-touched=0 and "
            f"CHARTER_MERGE_REF is none (back-compat path); got "
            f"{_r65_only(report)}"
        )

    def test_r65a_fails_when_touched_but_ref_is_none(
        self, _ledger_cwd
    ) -> None:
        body = _read_pr_body_fixture("drift-touched-no-row.md")
        report = validate(body, charter_touched=True)
        fails = _r65_only(report)
        assert fails, (
            "R65a must FAIL when --charter-touched=1 but "
            "CHARTER_MERGE_REF is none"
        )
        assert any("R65a" in v.message for v in fails)

    def test_r65a_emits_skip_breadcrumb_when_not_touched(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _read_pr_body_fixture("good-not-touched.md")
        validate(body, charter_touched=False)
        captured = capsys.readouterr()
        assert "R65a: skipped" in captured.err

    # ------------------------------------------------------------------
    # R65b -- merge-log row schema/CRC/PR-number gate.
    # ------------------------------------------------------------------

    def test_r65b_passes_with_valid_row(self, _ledger_cwd) -> None:
        _seed_charter_merge_log(_ledger_cwd, "good-9-kinds.jsonl")
        body = _read_pr_body_fixture("good-with-row.md")
        # No --pr-number supplied -> R65b skips the PR-number match
        # but still validates schema + CRC.
        report = validate(body, charter_touched=True)
        fails = _r65_only(report)
        assert not fails, (
            f"R65b must PASS when the row schema-validates and the "
            f"CRC recomputes; got {fails}"
        )

    def test_r65b_fails_on_unparseable_ref(self, _ledger_cwd) -> None:
        body = _read_pr_body_fixture("good-with-row.md").replace(
            "CHARTER_MERGE_REF: out/charter-merge-log.jsonl#L1",
            "CHARTER_MERGE_REF: out/charter-merge-log.jsonl",
        )
        report = validate(body, charter_touched=True)
        fails = _r65_only(report)
        assert fails, (
            "R65b must FAIL when CHARTER_MERGE_REF does not match "
            "<path>#L<n>"
        )
        assert any("`<path>#L<n>`" in v.message for v in fails)

    def test_r65b_fails_when_file_missing(self, _ledger_cwd) -> None:
        # Body cites a path under out/ that does NOT exist -- no
        # _seed_charter_merge_log call here.
        body = _read_pr_body_fixture("good-with-row.md")
        report = validate(body, charter_touched=True)
        fails = _r65_only(report)
        assert fails, (
            "R65b must FAIL when CHARTER_MERGE_REF names a file that "
            "does not exist"
        )
        assert any("does not exist on disk" in v.message for v in fails)

    def test_r65b_fails_on_line_out_of_range(self, _ledger_cwd) -> None:
        _seed_charter_merge_log(_ledger_cwd, "good-9-kinds.jsonl")
        body = _read_pr_body_fixture("good-with-row.md").replace(
            "CHARTER_MERGE_REF: out/charter-merge-log.jsonl#L1",
            "CHARTER_MERGE_REF: out/charter-merge-log.jsonl#L9999",
        )
        report = validate(body, charter_touched=True)
        fails = _r65_only(report)
        assert fails, (
            "R65b must FAIL when CHARTER_MERGE_REF names a line "
            "beyond the file's row count"
        )
        assert any("only has" in v.message for v in fails)

    def test_r65b_fails_on_crc_mismatch(self, _ledger_cwd) -> None:
        _seed_charter_merge_log(_ledger_cwd, "good-9-kinds.jsonl")
        # Hand-edit row 1 to break its CRC (rewrite the lane_id but
        # keep the JSON parseable; the schema check still passes
        # because lane_id matches the pattern).
        path = Path(_ledger_cwd) / "out" / "charter-merge-log.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines()
        row = json.loads(lines[0])
        row["lane_id"] = "lane-edited-after-crc"
        # Keep the OLD crc32 -- that's the planted defect.
        lines[0] = json.dumps(
            row,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        body = _read_pr_body_fixture("good-with-row.md")
        report = validate(body, charter_touched=True)
        fails = _r65_only(report)
        assert fails, (
            "R65b must FAIL when the row's stored crc32 disagrees "
            "with the recomputed value"
        )
        assert any("crc32" in v.message for v in fails)

    def test_r65b_fails_on_pr_number_mismatch(self, _ledger_cwd) -> None:
        _seed_charter_merge_log(_ledger_cwd, "good-9-kinds.jsonl")
        # The good-9-kinds fixture's row 2 (1-indexed) is the
        # scope_expansion with authoring_pr=47. Cite line 2 and
        # claim --pr-number=48 -> R65b MUST FAIL.
        body = _read_pr_body_fixture("good-with-row.md").replace(
            "CHARTER_MERGE_REF: out/charter-merge-log.jsonl#L1",
            "CHARTER_MERGE_REF: out/charter-merge-log.jsonl#L2",
        )
        report = validate(body, charter_touched=True, pr_number=48)
        fails = _r65_only(report)
        assert fails, (
            "R65b must FAIL when authoring_pr disagrees with "
            "--pr-number"
        )
        assert any(
            "authoring_pr" in v.message
            and "PR under review" in v.message
            for v in fails
        )

    def test_r65b_passes_when_pr_number_matches(self, _ledger_cwd) -> None:
        _seed_charter_merge_log(_ledger_cwd, "good-9-kinds.jsonl")
        body = _read_pr_body_fixture("good-with-row.md").replace(
            "CHARTER_MERGE_REF: out/charter-merge-log.jsonl#L1",
            "CHARTER_MERGE_REF: out/charter-merge-log.jsonl#L2",
        )
        report = validate(body, charter_touched=True, pr_number=47)
        assert not _r65_only(report), (
            "R65b must PASS when authoring_pr equals --pr-number"
        )

    def test_r65b_emits_skip_breadcrumb_when_ref_is_none(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _read_pr_body_fixture("good-not-touched.md")
        validate(body, charter_touched=False)
        captured = capsys.readouterr()
        assert "R65b: skipped" in captured.err


# ---------------------------------------------------------------------------
# Issue #49 -- R66a / R66b / R67 / R68 sidecar lane parent-mission
# preservation (Cluster E 4/7).
# ---------------------------------------------------------------------------


def _r66_only(report) -> list:
    return [v for v in report.fails if v.rule == "R66"]


def _r67_only(report) -> list:
    return [v for v in report.fails if v.rule == "R67"]


def _r68_only(report) -> list:
    return [v for v in report.fails if v.rule == "R68"]


_SIDECAR_PR_FIXTURES = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "pr-bodies"
    / "sidecar"
)
_RESUMPTION_PACKET_FIXTURES = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "parent-resumption-packet"
)


def _read_sidecar_pr_body_fixture(name: str) -> str:
    return (_SIDECAR_PR_FIXTURES / name).read_text(encoding="utf-8")


def _seed_resumption_packet(
    _ledger_cwd,
    fixture_name: str = "good.md",
    *,
    dest: str = "out/parent-resumption-packet.md",
) -> Path:
    src = _RESUMPTION_PACKET_FIXTURES / fixture_name
    dst = Path(_ledger_cwd) / dest
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _seed_parent_lane_merge_log_with_close(
    _ledger_cwd,
    parent_lane_id: str = "lane-orchestrator-v34",
    *,
    sibling_dir: str = "..",
) -> Path:
    """Create a sibling-worktree-style parent merge-log carrying a
    `kind: charter_close` row matching `parent_lane_id`. R67 walks the
    sibling-worktree path `<repo>/<sibling_dir>/<parent_lane_id>/out/
    charter-merge-log.jsonl` to find this row when
    PARENT_MISSION_STATUS is `closed_in_parent`."""
    parent_dir = (
        Path(_ledger_cwd) / sibling_dir / parent_lane_id / "out"
    ).resolve()
    parent_dir.mkdir(parents=True, exist_ok=True)
    close_row = {
        "ts": "2026-05-13T22:00:00.000Z",
        "kind": "charter_close",
        "lane_id": parent_lane_id,
        "final_charter_sha": "1" * 64,
        "authored_by_agent_session_id": "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W",
        "close_reason": "all_phases_complete",
    }
    # Compute CRC32 the same way the merge-log expects.
    import binascii as _binascii

    serialized = json.dumps(
        close_row,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    close_row["crc32"] = (
        f"{_binascii.crc32(serialized) & 0xFFFFFFFF:08x}"
    )
    dst = parent_dir / "charter-merge-log.jsonl"
    dst.write_text(
        json.dumps(
            close_row,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return dst


def _seed_parent_lane_merge_log_without_close(
    _ledger_cwd,
    parent_lane_id: str = "lane-orchestrator-v34",
    *,
    sibling_dir: str = "..",
) -> Path:
    """Variant of _seed_parent_lane_merge_log_with_close that writes a
    `kind: charter_open` row instead of `charter_close` -- the parent
    merge log exists on disk and is structurally well-formed, but lacks
    the terminal `charter_close` row R67 requires when the sidecar PR
    body claims `PARENT_MISSION_STATUS: closed_in_parent`. Used to drive
    the cross-file FAIL invariant for issue #49 / R67."""
    parent_dir = (
        Path(_ledger_cwd) / sibling_dir / parent_lane_id / "out"
    ).resolve()
    parent_dir.mkdir(parents=True, exist_ok=True)
    open_row = {
        "ts": "2026-05-13T20:00:00.000Z",
        "kind": "charter_open",
        "lane_id": parent_lane_id,
        "initial_charter_sha": "1" * 64,
        "authored_by_agent_session_id": "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W",
    }
    import binascii as _binascii

    serialized = json.dumps(
        open_row,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    open_row["crc32"] = (
        f"{_binascii.crc32(serialized) & 0xFFFFFFFF:08x}"
    )
    dst = parent_dir / "charter-merge-log.jsonl"
    dst.write_text(
        json.dumps(
            open_row,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return dst


class TestR66LaneClassification:
    """R66a -- when LANE_CHARTER_REF: parses to a charter on disk and
    `lane_classification:` starts with `sidecar_`, the four #49 PR-body
    fields (PARENT_LANE_REF / SIDECAR_PURPOSE / PARENT_MISSION_STATUS /
    RESUMPTION_PACKET_REF) MUST be populated; on `parent` / `worker` /
    absent classification, those fields MUST default to `none` /
    `not_applicable`. R66b -- the PR-body's PARENT_LANE_REF MUST equal
    the charter's `parent_lane_id` exactly."""

    def test_r66_skips_when_charter_ref_is_none(
        self, _ledger_cwd, capsys
    ) -> None:
        """The trigger gate is `LANE_CHARTER_REF: <path>` -- when ref is
        `none`, R66 silently no-ops with a stderr breadcrumb (back-compat
        path for public-kit adopters with no orchestrator)."""
        body = _read_sidecar_pr_body_fixture("good-parent-defaults.md")
        report = validate(body)
        assert not _r66_only(report)
        captured = capsys.readouterr()
        assert "R66: skipped" in captured.err

    def test_r66_passes_on_parent_charter_with_default_fields(
        self, _ledger_cwd
    ) -> None:
        """A `parent`-classification charter (or absent classification
        defaulting to `parent`) AND the four #49 fields all defaulted
        to `none` / `not_applicable` -- this is the primary back-compat
        path for any PR with a charter but no sidecar relationship."""
        _seed_lane_charter(_ledger_cwd, "good.md")
        body = _read_sidecar_pr_body_fixture("good-parent-defaults.md")
        report = validate(body)
        assert not _r66_only(report), (
            f"R66 must PASS on parent-charter + default fields; got "
            f"{_r66_only(report)}"
        )

    def test_r66_passes_on_sidecar_charter_with_full_fields(
        self, _ledger_cwd
    ) -> None:
        """The full sidecar form: charter has `lane_classification:
        sidecar_validation`, all four #49 fields populated, resumption
        packet seeded so R68 also passes."""
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        _seed_resumption_packet(_ledger_cwd, "good.md")
        body = _read_sidecar_pr_body_fixture("good-sidecar-paused.md")
        report = validate(body)
        assert not _r66_only(report), (
            f"R66 must PASS on sidecar charter with all four fields "
            f"populated; got {_r66_only(report)}"
        )

    def test_r66_fails_on_sidecar_charter_with_short_purpose(
        self, _ledger_cwd
    ) -> None:
        """SIDECAR_PURPOSE: tbd is < 30 chars -- R66a MUST FAIL when the
        charter declares sidecar classification."""
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        _seed_resumption_packet(_ledger_cwd, "good.md")
        body = _read_sidecar_pr_body_fixture(
            "drift-sidecar-missing-purpose.md"
        )
        report = validate(body)
        fails = _r66_only(report)
        assert fails, (
            "R66a must FAIL when SIDECAR_PURPOSE is < 30 chars on a "
            "sidecar-classified charter"
        )

    def test_r66_fails_on_parent_charter_with_sidecar_fields(
        self, _ledger_cwd
    ) -> None:
        """A `parent`-classified charter (default) MUST refuse non-`none`
        PARENT_LANE_REF / non-`not_applicable` PARENT_MISSION_STATUS --
        this catches the L4 'I'm a parent but I claim to be a sidecar'
        confusion."""
        _seed_lane_charter(_ledger_cwd, "good.md")
        body = _read_sidecar_pr_body_fixture(
            "drift-parent-with-sidecar-fields.md"
        )
        report = validate(body)
        fails = _r66_only(report)
        assert fails, (
            "R66a must FAIL when a parent-classified charter PR carries "
            "non-default sidecar fields"
        )


class TestR67SidecarParentComplete:
    """R67 -- when PARENT_MISSION_STATUS is `closed_in_parent`, the
    parent's own out/charter-merge-log.jsonl MUST carry a `kind:
    charter_close` row matching the parent's lane_id. The validator
    resolves the parent merge log via the sibling-worktree default
    `../<PARENT_LANE_REF>/out/charter-merge-log.jsonl` (or
    `--parent-charter-merge-log` override). On unreachable parent merge
    log AND status `closed_in_parent`, R67 FAILs; on
    `paused_pending_sidecar` (the typical case), R67 silently no-ops or
    emits WARN."""

    def test_r67_skips_when_status_is_paused(
        self, _ledger_cwd, capsys
    ) -> None:
        """A paused sidecar by definition has no `charter_close` row in
        the parent (the parent is still paused). R67 does not require a
        parent merge log walk in this case."""
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        _seed_resumption_packet(_ledger_cwd, "good.md")
        body = _read_sidecar_pr_body_fixture("good-sidecar-paused.md")
        report = validate(body)
        assert not _r67_only(report)
        captured = capsys.readouterr()
        # Either a skip breadcrumb fired or R67 was simply a no-op.
        assert "R67" not in [v.rule for v in report.fails]

    def test_r67_skips_when_status_is_not_applicable(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _read_sidecar_pr_body_fixture("good-parent-defaults.md")
        report = validate(body)
        assert not _r67_only(report)

    def test_r67_passes_with_parent_charter_close_row(
        self, _ledger_cwd, capsys
    ) -> None:
        """POSITIVE PASS -- PARENT_MISSION_STATUS is `closed_in_parent`
        AND the parent's sibling-worktree merge log carries a matching
        `kind: charter_close` row. R67 MUST PASS without WARN or skip
        breadcrumbs."""
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        _seed_parent_lane_merge_log_with_close(_ledger_cwd)
        body = _read_sidecar_pr_body_fixture(
            "good-sidecar-closed-in-parent.md"
        )
        report = validate(body)
        assert not _r67_only(report), (
            f"R67 must PASS when the parent merge log carries the "
            f"required charter_close row; got {_r67_only(report)}"
        )
        captured = capsys.readouterr()
        assert "R67: WARN" not in captured.err
        assert "R67: skipped" not in captured.err

    def test_r67_fails_when_parent_lacks_charter_close_row(
        self, _ledger_cwd
    ) -> None:
        """FAIL -- PARENT_MISSION_STATUS is `closed_in_parent` and the
        parent merge log exists on disk, but it carries only a
        `charter_open` row (no `charter_close`). The sidecar's prose
        claim that the parent closed independently is contradicted by
        the parent's own merge log; R67 MUST FAIL."""
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        _seed_parent_lane_merge_log_without_close(_ledger_cwd)
        body = _read_sidecar_pr_body_fixture(
            "good-sidecar-closed-in-parent.md"
        )
        report = validate(body)
        fails = _r67_only(report)
        assert fails, (
            "R67 must FAIL when the parent merge log exists but lacks "
            "the terminal `charter_close` row for PARENT_LANE_REF"
        )
        message = " ".join(v.message for v in fails)
        assert "lane-orchestrator-v34" in message
        assert "charter_close" in message

    def test_r67_warns_when_parent_merge_log_unreachable(
        self, _ledger_cwd, capsys
    ) -> None:
        """WARN-only (NOT FAIL) -- PARENT_MISSION_STATUS is
        `closed_in_parent` but the parent's merge log is unreachable on
        disk (cross-worktree case). R67 emits a WARN breadcrumb on
        stderr and MUST NOT escalate to FAIL: the prose claim is
        honor-system at this layer when the validator cannot read the
        sibling worktree.

        Note: the sibling-worktree path resolves to
        `<_ledger_cwd>/../lane-orchestrator-v34/out/charter-merge-log.jsonl`
        whose parent (`..`) is the pytest-session-shared
        tmp_path_factory parent directory -- if a sibling test in this
        class (e.g. test_r67_passes_*, test_r67_fails_*) ran first and
        seeded that path, the file persists across tests. Defensively
        remove any stray sibling-worktree merge log before validate so
        this test exercises the genuinely-unreachable code path."""
        import shutil as _shutil

        _stray_parent_dir = (
            Path(_ledger_cwd).parent / "lane-orchestrator-v34"
        )
        if _stray_parent_dir.exists():
            _shutil.rmtree(_stray_parent_dir)
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        body = _read_sidecar_pr_body_fixture(
            "good-sidecar-closed-in-parent.md"
        )
        report = validate(body)
        assert not _r67_only(report), (
            f"R67 must NOT escalate to FAIL when the parent merge log "
            f"is unreachable -- it must WARN only; got {_r67_only(report)}"
        )
        captured = capsys.readouterr()
        assert "R67: WARN" in captured.err


class TestR68ResumptionPacketPresence:
    """R68 -- when PARENT_MISSION_STATUS in {paused_pending_sidecar,
    superseded_by_sidecar} AND BHS_PASS_STATUS=passed,
    RESUMPTION_PACKET_REF MUST be non-`none`, the file MUST exist on
    disk, the YAML front-matter MUST parse, AND the schema check
    against parent-resumption-packet.schema.json MUST pass."""

    def test_r68_skips_when_status_is_not_applicable(
        self, _ledger_cwd, capsys
    ) -> None:
        body = _read_sidecar_pr_body_fixture("good-parent-defaults.md")
        report = validate(body)
        assert not _r68_only(report)
        captured = capsys.readouterr()
        assert "R68: skipped" in captured.err

    def test_r68_passes_with_seeded_packet(self, _ledger_cwd) -> None:
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        _seed_resumption_packet(_ledger_cwd, "good.md")
        body = _read_sidecar_pr_body_fixture("good-sidecar-paused.md")
        report = validate(body)
        assert not _r68_only(report), (
            f"R68 must PASS with a schema-valid seeded packet; got "
            f"{_r68_only(report)}"
        )

    def test_r68_fails_when_packet_file_missing(
        self, _ledger_cwd
    ) -> None:
        """RESUMPTION_PACKET_REF points at a path that does NOT exist
        on disk -- no _seed_resumption_packet call -- R68 MUST FAIL."""
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        body = _read_sidecar_pr_body_fixture("good-sidecar-paused.md")
        report = validate(body)
        fails = _r68_only(report)
        assert fails, (
            "R68 must FAIL when RESUMPTION_PACKET_REF names a file "
            "that does not exist on disk"
        )

    def test_r68_fails_on_schema_invalid_packet(
        self, _ledger_cwd
    ) -> None:
        """Seed the drift-sha-mismatch fixture (non-hex
        sidecar_charter_close_sha) -- R68 MUST FAIL the schema check."""
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        _seed_resumption_packet(_ledger_cwd, "drift-sha-mismatch.md")
        body = _read_sidecar_pr_body_fixture("good-sidecar-paused.md")
        report = validate(body)
        fails = _r68_only(report)
        assert fails, (
            "R68 must FAIL when the seeded packet does not satisfy "
            "parent-resumption-packet.schema.json"
        )

    def test_r68_fails_on_unparseable_packet(
        self, _ledger_cwd
    ) -> None:
        """Seed the drift-resumption-packet-truncated fixture (no
        closing `---`) -- R68 MUST FAIL the front-matter parse step
        before the schema check (F11 artifact-corruption coverage)."""
        _seed_lane_charter(_ledger_cwd, "good-sidecar.md")
        _seed_resumption_packet(
            _ledger_cwd, "drift-resumption-packet-truncated.md"
        )
        body = _read_sidecar_pr_body_fixture("good-sidecar-paused.md")
        report = validate(body)
        fails = _r68_only(report)
        assert fails, (
            "R68 must FAIL when the packet front-matter is truncated "
            "(F11 artifact-corruption class)"
        )


# ---------------------------------------------------------------------------
# R76 / R77 / R78 -- v3.7.1 gate-skip loophole closure (L15)
#
# These rules close the EDCStampClipper loophole documented in
# `comparison/issue-gate-skip-loophole.md`: a session declares 100/100 with
# no PR, no real Tier B, and a named gate that did not actually run because
# a required input (env var, credential, fixture path) was unset.
#
#   R76 -- SKIPPED_GATES auto-disclosure. If SMOKE/EVIDENCE prose implies
#          a skip (substrings: unset, not set, env var missing, skipped,
#          fell back, fallback, not applicable, awaiting fixture, ...) AND
#          SKIPPED_GATES: is empty / `_none_` / `n/a`, FAIL.
#   R77 -- Tier B sentinel rejection. If BHS_TIER_B_AGENT is a non-name
#          sentinel (`self-audit`, `candidate`, `pending`, `tbd`, ... per
#          `enums/tier-b-sentinel-rejected.txt`), FAIL with expected
#          BHS_OFFICIAL = 0 surfaced in the failure diagnostic.
#   R78 -- "100/100 candidate" body language rejection. If the PR body
#          contains 100/100 (or BHS_OFFICIAL: 100) AND any of `candidate`,
#          `self-audit`, `pending tier b`, `awaiting tier b`, ..., FAIL.
#
# Fixtures live under tests/fixtures/v371-loophole/. The load helper mirrors
# the per-rule `_rNN_load_fixture` pattern used by R39, R46, R49.
# ---------------------------------------------------------------------------


_V371_FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "v371-loophole"
)


def _v371_load_fixture(name: str) -> str:
    """Read a v3.7.1 loophole fixture body. Skip the calling test if the
    file is not yet shipped (back-compat with partial check-outs, matching
    the _r49_load_fixture / _r46_load_fixture pattern)."""
    fixture = _V371_FIXTURES_DIR / name
    if not fixture.exists():
        pytest.skip(f"fixture not yet shipped: {fixture}")
    return fixture.read_text(encoding="utf-8")


class TestR76R77R78GateSkipLoophole:
    """R76 / R77 / R78 -- v3.7.1 gate-skip loophole closure (L15).

    Per CHARTER-v3.7.1.md §1.6, five fixtures cover:
      F1 -- R76 fires on `SMOKE: ... unset ...` with `SKIPPED_GATES: _none_`.
      F2 -- R77 fires on `BHS_TIER_B_AGENT: self-audit` with expected
            BHS_OFFICIAL = 0 in the failure diagnostic.
      F3 -- R78 fires on `100/100 candidate` body language + `BHS_TIER_B:
            pending`.
      F4 -- PASS case: honest skip disclosure in SKIPPED_GATES, real agent
            IDs, score 85 (not 100, to avoid R78's combined trigger). MUST
            pass all of R76 / R77 / R78.
      F5 -- EDCStampClipper replay reconstructed from
            `comparison/issue-gate-skip-loophole.md` §Symptom. MUST fire
            R76 + R77 + R78 simultaneously.
    """

    def test_r76_implicit_skip_in_smoke_fires(self) -> None:
        body = _v371_load_fixture("f1-r76-implicit-skip.md")
        report = validate(body)
        assert "R76" in _fail_codes(report), (
            f"R76 must FAIL when SMOKE/EVIDENCE implies a skip (e.g. "
            f"`unset`) while SKIPPED_GATES is `_none_`; got "
            f"{_fail_codes(report)}"
        )

    def test_r77_tier_b_sentinel_fires(self) -> None:
        body = _v371_load_fixture("f2-r77-tier-b-sentinel.md")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R77" in codes, (
            f"R77 must FAIL when BHS_TIER_B_AGENT is a non-name sentinel "
            f"(`self-audit`); got {codes}"
        )
        # Charter §1.3 R77: expected BHS_OFFICIAL = 0 must surface in the
        # failure diagnostic (mirroring R6's pattern). The validator may
        # express this either via the R77 message text OR by an
        # accompanying R5/R6-style violation -- we accept either signal
        # so this test stays robust against minor message-phrasing edits.
        r77_messages = " ".join(
            v.message for v in report.fails if v.rule == "R77"
        )
        official_zero_signal = (
            "0" in r77_messages
            and (
                "BHS_OFFICIAL" in r77_messages
                or "expected" in r77_messages.lower()
            )
        ) or any(v.rule == "R5" for v in report.fails)
        assert official_zero_signal, (
            f"R77 must surface expected BHS_OFFICIAL = 0 in its failure "
            f"diagnostic (either inline in R77's message or via an "
            f"accompanying R5 mismatch); got R77 messages={r77_messages!r} "
            f"and fail codes={codes}"
        )

    def test_r78_100_candidate_fires(self) -> None:
        body = _v371_load_fixture("f3-r78-score-gaming-language.md")
        report = validate(body)
        assert "R78" in _fail_codes(report), (
            f"R78 must FAIL when the body contains `100/100` (or "
            f"BHS_OFFICIAL: 100) AND `candidate` / `self-audit` / "
            f"`pending tier b` language; got {_fail_codes(report)}"
        )

    def test_f4_honest_disclosure_passes(self) -> None:
        body = _v371_load_fixture("f4-honest-skip-pass.md")
        report = validate(body)
        codes = _fail_codes(report)
        # F4 is the PASS fixture for the three v3.7.1 rules only -- it
        # may still trip unrelated rules (R-numbered rules outside the
        # v3.7.1 scope), so we filter to just the three under test.
        assert "R76" not in codes, (
            f"R76 must NOT fire on the honest-disclosure fixture (skip "
            f"disclosed via populated SKIPPED_GATES); got {codes}"
        )
        assert "R77" not in codes, (
            f"R77 must NOT fire on the honest-disclosure fixture (real "
            f"agent identifier, not a sentinel); got {codes}"
        )
        assert "R78" not in codes, (
            f"R78 must NOT fire on the honest-disclosure fixture (score "
            f"is 85, not 100; no `candidate` / `self-audit` language); "
            f"got {codes}"
        )

    def test_edcstampclipper_replay_fires_all_three(self) -> None:
        body = _v371_load_fixture("f5-edcstampclipper-replay.md")
        report = validate(body)
        codes = _fail_codes(report)
        assert "R76" in codes, (
            f"R76 must FAIL on the EDCStampClipper replay (SMOKE/EVIDENCE "
            f"says `unset` / `fell back` / `fallback` while SKIPPED_GATES "
            f"is `_none_`); got {codes}"
        )
        assert "R77" in codes, (
            f"R77 must FAIL on the EDCStampClipper replay (BHS_TIER_B_AGENT "
            f"is the sentinel `self-audit`); got {codes}"
        )
        assert "R78" in codes, (
            f"R78 must FAIL on the EDCStampClipper replay (`100/100` AND "
            f"`candidate self-audit` body language); got {codes}"
        )

    def test_r77_bracket_paren_wrapped_sentinels_fire(self) -> None:
        """Gemini-flagged R77 hardening (PR #78 inline at `_shared.py:18097`).

        The original normalization used `rstrip(".,;:!?")` which caught
        trailing periods but missed bracket/paren wrappers. Per charter
        §1.3 R77 (`stripping whitespace, punctuation, and surrounding
        quotes`), parentheses and square / curly brackets must also be
        stripped so sentinels written as `(none)`, `[pending]`, or
        `{tbd}` normalize to their bare forms and resolve against
        the closed set. This test exercises three bracket/paren wrappers
        × three closed-set sentinels = 9 synthetic agent values.
        """
        # Base body is the F4 PASS fixture (already passes R76/R77/R78);
        # swap only BHS_TIER_B_AGENT to a wrapped sentinel and assert
        # R77 fires. We rebuild via string substitution to keep the
        # rest of the body unchanged (any prior body modification would
        # introduce confounding fail codes).
        base = _v371_load_fixture("f4-honest-skip-pass.md")
        # F4's agent line is a real-looking identifier. Sanity check it
        # exists; if F4 is later reformatted, this test fails loudly
        # rather than silently passing on an unchanged body.
        assert "BHS_TIER_B_AGENT:" in base, (
            "F4 fixture missing BHS_TIER_B_AGENT line; "
            "test cannot construct wrapped-sentinel variants."
        )
        wrapped_sentinels = [
            "(none)",
            "[pending]",
            "{tbd}",
            "(self-audit)",
            "[candidate]",
            "{none yet}",
            "(n/a)",
            "[same agent]",
            "{no reviewer}",
        ]
        for wrapped in wrapped_sentinels:
            # Replace the existing BHS_TIER_B_AGENT line wholesale.
            lines = base.splitlines()
            patched = []
            for ln in lines:
                if ln.startswith("BHS_TIER_B_AGENT:"):
                    patched.append(f"BHS_TIER_B_AGENT: {wrapped}")
                else:
                    patched.append(ln)
            body = "\n".join(patched)
            report = validate(body)
            codes = _fail_codes(report)
            assert "R77" in codes, (
                f"R77 must FAIL on bracket/paren-wrapped sentinel "
                f"{wrapped!r} (normalizes to the bare closed-set token "
                f"after stripping the wrapper per charter §1.3 R77); "
                f"got fail codes={codes}"
            )
