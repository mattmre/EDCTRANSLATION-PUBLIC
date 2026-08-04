"""Regression tests for scripts/validate_v33_schema_drift.py.

Coverage split — read this before adding tests:

* Exactly ONE test runs the validator against the real on-disk
  v3.5-architecture.md + v3.3/ artifact tree:
  ``test_current_tree_exits_zero_after_phase_c_reconciliation``.
  This is the only function that proves the validator's "PASS on a
  real, untouched tree" property; it is the load-bearing test for
  shipping v3.5.

* Every other test in this module copies the real tree to ``tmp_path``,
  rewrites the fixture into mutual consistency via
  ``make_known_good_fixture`` (or applies a known-bad oracle on top of
  it), then runs the validator against THAT fixture. They prove the
  validator's exit-code classes (1, 2, 3, 4) on planted drift; they do
  NOT prove the real tree stays clean. Their function names carry the
  ``_fixture_`` infix so the split is visible in pytest output.

  ``test_synthetic_known_good_fixture_exits_zero`` is also fixture-
  driven (its name predates this convention; the "fixture" word in the
  name signals the same thing).

A "tests passed: N" count from this module therefore over-states real-
tree coverage by 1:N. Resist the temptation to add fixture-driven
"happy path" tests as a substitute for real-tree assertions; surface
new real-tree assertions as additional ``test_current_tree_*`` functions
instead.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate_v33_schema_drift.py"
REAL_ARCH_DOC = ROOT / "docs/conventions/brutal-honesty-kit/v3.5-architecture.md"
REAL_ARTIFACT_DIR = ROOT / "docs/conventions/brutal-honesty-kit/v3.3"
# Issue #20 — the v3.5 evidence-tier artifacts live in this sibling tree
# and must be copied alongside v3.3 so the validator's parity cross-checks
# can run against fixture mutations.
REAL_V35_ARTIFACT_DIR = ROOT / "docs/conventions/brutal-honesty-kit/v3.5"
BASELINE_OUTPUT = ROOT / "tests/fixtures/v33-validator-baseline-output.txt"
UUIDV7 = "018f6c2a-7b3c-7d00-8a00-111111111111"


LANE_HISTORY_EXAMPLES = """```jsonl
{"ts":"2026-05-10T14:32:00Z","kind":"lane_open","lane_id":"lane-test","plan_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","plan_pr_count":3}
{"ts":"2026-05-10T14:33:00Z","kind":"pr_open","lane_id":"lane-test","pr":42,"phase":"Phase 2","intent":"implement validator fixture","branch":"docs/test-branch"}
{"ts":"2026-05-10T14:34:00Z","kind":"tier_a_iter","lane_id":"lane-test","pr":42,"iter":1,"bhs_self_draft":85,"bhs_self_draft_severity":"important"}
{"ts":"2026-05-10T14:35:00Z","kind":"tier_b_run","lane_id":"lane-test","pr":42,"agent":"gpt-5","family":"openai","bhs_tier_b":100,"severity":"none","bhs_official":100}
{"ts":"2026-05-10T14:36:00Z","kind":"pivot","lane_id":"lane-test","pr":42,"kind_of_pivot":"deferred-on-dependency","recovery_plan":"follow-up PR planned: unblock dependency","blocker_pr":47}
{"ts":"2026-05-10T14:37:00Z","kind":"merge","lane_id":"lane-test","pr":42,"bhs_official":100,"override":null,"merge_sha":"abcdef1"}
{"ts":"2026-05-10T14:38:00Z","kind":"lane_pause","lane_id":"lane-test","cause":"forward_progress:rolling_average_floor_violated","details":"rolling average below floor","last_event_index":6}
{"ts":"2026-05-10T14:39:00Z","kind":"lane_resume","lane_id":"lane-test","operator_signoff":"operator","paused_at_event_index":6}
```"""


CARRIED_DEBT_EXAMPLES = f"""```jsonl
{{"ts":"2026-05-10T14:32:05Z","kind":"cd_open","cd_id":"CD-014","lane_history_ref":"lane-history.jsonl:482","ttl_cycles_initial":1,"ttl_cycles_remaining":1,"blocking":true,"status":"open","item_text":"Resolve validator drift item","source_text":"Tier B found validator drift","opened_at_lane_history_index":483,"crc32":"deadbeef"}}
{{"ts":"2026-05-10T14:33:05Z","kind":"cd_tick","cd_id":"CD-014","ttl_cycles_remaining":0,"target_cycle_id":"{UUIDV7}","crc32":"deadbeef"}}
{{"ts":"2026-05-10T14:34:05Z","kind":"cd_close","cd_id":"CD-014","closed_at_lane_history_index":612,"close_reason":"operator_reverted_drift_in_PR_88","crc32":"deadbeef"}}
{{"ts":"2026-05-10T14:35:05Z","kind":"cd_block","cd_id":"CD-015","blocked_at_lane_history_index":700,"blocked_reason":"ttl_remaining_zero_and_status_still_open","target_cycle_id":"{UUIDV7}","crc32":"deadbeef"}}
```"""


def run_validator(
    architecture_doc: Path = REAL_ARCH_DOC,
    artifact_dir: Path = REAL_ARTIFACT_DIR,
    json_report: Path | None = None,
    v35_artifact_dir: Path | None = REAL_V35_ARTIFACT_DIR,
) -> subprocess.CompletedProcess[str]:
    args = [
        sys.executable,
        str(SCRIPT),
        "--architecture-doc",
        str(architecture_doc),
        "--artifact-dir",
        str(artifact_dir),
    ]
    if v35_artifact_dir is not None:
        args.extend(["--v35-artifact-dir", str(v35_artifact_dir)])
    if json_report is not None:
        args.extend(["--json-report", str(json_report)])
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True)


def copy_real_tree(tmp_path: Path) -> tuple[Path, Path]:
    arch_doc = tmp_path / "v3.5-architecture.md"
    artifact_dir = tmp_path / "v3.3"
    shutil.copy2(REAL_ARCH_DOC, arch_doc)
    shutil.copytree(REAL_ARTIFACT_DIR, artifact_dir)
    return arch_doc, artifact_dir


def copy_v35_tree(tmp_path: Path) -> Path:
    """Issue #20 — copy the v3.5 evidence-tier artifact tree into ``tmp_path``.

    Tests that plant drift in the evidence-tier surfaces use this to get
    a writable copy of the v3.5 directory and then pass it via
    ``v35_artifact_dir`` to ``run_validator``. Tests that don't touch
    v3.5 don't need to call this — ``run_validator``'s default points
    at the real on-disk v3.5 tree.
    """
    v35_dir = tmp_path / "v3.5"
    shutil.copytree(REAL_V35_ARTIFACT_DIR, v35_dir)
    return v35_dir


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def replace_first_jsonl_blocks(text: str) -> str:
    first_start = text.index("```jsonl")
    first_end = text.index("```", first_start + len("```jsonl")) + 3
    text = text[:first_start] + LANE_HISTORY_EXAMPLES + text[first_end:]

    second_start = text.index("```jsonl", first_start + len(LANE_HISTORY_EXAMPLES))
    second_end = text.index("```", second_start + len("```jsonl")) + 3
    return text[:second_start] + CARRIED_DEBT_EXAMPLES + text[second_end:]


def replace_table_row(text: str, kind: str, replacement: str) -> str:
    lines = []
    prefix = f"| `{kind}` |"
    for line in text.splitlines():
        if line.startswith(prefix):
            lines.append(replacement)
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def remove_table_row(text: str, kind: str) -> str:
    prefix = f"| `{kind}` |"
    return "\n".join(
        line for line in text.splitlines()
        if not line.startswith(prefix)
    ) + "\n"


def make_known_good_fixture(tmp_path: Path) -> tuple[Path, Path]:
    arch_doc, artifact_dir = copy_real_tree(tmp_path)

    (artifact_dir / "enums/pivot-kinds.txt").write_text(
        "deferred-on-dependency\nscope-reduced\nabandoned-with-replacement\n",
        encoding="utf-8",
    )
    (artifact_dir / "enums/state-recovery-reasons.txt").write_text(
        "crc_mismatch\ntruncated_json\nmissing_required_field\n"
        "heartbeat_gap_exceeded\npost_merge_drift_detected\n",
        encoding="utf-8",
    )

    lane_schema_path = artifact_dir / "schemas/lane-history.schema.json"
    lane_schema = load_json(lane_schema_path)
    pivot_branch = next(
        branch for branch in lane_schema["oneOf"] if branch["title"] == "pivot"
    )
    pivot_branch["allOf"] = [
        {
            "if": {"properties": {"kind_of_pivot": {"const": "deferred-on-dependency"}}},
            "then": {"required": ["blocker_pr"]},
        }
    ]
    write_json(lane_schema_path, lane_schema)

    cd_schema_path = artifact_dir / "schemas/carried-debt.schema.json"
    cd_schema = load_json(cd_schema_path)
    cd_open_branch = next(
        branch for branch in cd_schema["oneOf"] if branch["title"] == "cd_open"
    )
    cd_open_branch["properties"]["lane_history_ref"] = {
        "oneOf": [
            {"type": "string", "pattern": "^lane-history\\.jsonl:[0-9]+$"},
            {"const": "none"},
        ]
    }
    write_json(cd_schema_path, cd_schema)

    cd_table_path = artifact_dir / "tables/cd-state-machine.yaml"
    cd_table = cd_table_path.read_text(encoding="utf-8")
    cd_table = cd_table.replace("current_status == \"open\"", "status == \"open\"")
    cd_table = cd_table.replace("current_status == \"blocked\"", "status == \"blocked\"")
    cd_table_path.write_text(cd_table, encoding="utf-8")

    text = arch_doc.read_text(encoding="utf-8")
    text = replace_first_jsonl_blocks(text)
    text = replace_table_row(
        text,
        "cd_tick",
        "| `cd_tick` | `ttl_cycles_remaining` (int >= 0, the decremented value), `target_cycle_id` (UUIDv7 cycle id that caused the tick) | One `cd_tick` per cycle boundary while `status` remains `open`. |",
    )
    text = replace_table_row(
        text,
        "cd_block",
        "| `cd_block` | `blocked_at_lane_history_index` (int), `blocked_reason` (string, typically `ttl_remaining_zero_and_status_still_open` or `operator_explicit_block`), `target_cycle_id` (UUIDv7 cycle id that caused the block) | Indicates this `cd_id` has caused the block flag to flip. |",
    )
    text = text.replace("current_status == \"open\"", "status == \"open\"")
    text = text.replace("current_status == \"blocked\"", "status == \"blocked\"")
    arch_doc.write_text(text, encoding="utf-8")
    return arch_doc, artifact_dir


def issue_checks(output: str) -> set[str]:
    checks: set[str] = set()
    for line in output.splitlines():
        match = re.match(r"\s*-\s+\[([^\]\s]+)", line)
        if match:
            checks.add(match.group(1))
    return checks


def apply_known_iter8_drift(arch_doc: Path, artifact_dir: Path) -> None:
    (artifact_dir / "enums/pivot-kinds.txt").write_text(
        "phase_reassignment\nscope_reduction\nscope_substitution\n",
        encoding="utf-8",
    )
    (artifact_dir / "enums/state-recovery-reasons.txt").write_text(
        "corrupted_record_crc_mismatch\nmanual_log_edit_detected\n"
        "operator_initiated_rebuild\nschema_version_upgrade\n"
        "truncated_record_eof_mid_line\n",
        encoding="utf-8",
    )

    lane_schema_path = artifact_dir / "schemas/lane-history.schema.json"
    lane_schema = load_json(lane_schema_path)
    pivot_branch = next(
        branch for branch in lane_schema["oneOf"] if branch["title"] == "pivot"
    )
    pivot_branch.pop("allOf", None)
    write_json(lane_schema_path, lane_schema)

    cd_schema_path = artifact_dir / "schemas/carried-debt.schema.json"
    cd_schema = load_json(cd_schema_path)
    cd_open_branch = next(
        branch for branch in cd_schema["oneOf"] if branch["title"] == "cd_open"
    )
    cd_open_branch["properties"]["lane_history_ref"] = {
        "type": "string",
        "pattern": "^lane-history\\.jsonl:[0-9]+$",
    }
    write_json(cd_schema_path, cd_schema)

    text = arch_doc.read_text(encoding="utf-8")
    text = text.replace("`lane_id`; each line", "`lane_id`, and `crc32`; each line")
    text = replace_table_row(
        text,
        "cd_tick",
        "| `cd_tick` | `ttl_cycles_remaining` (int >= 0, the decremented value), `reason` (string, e.g. `cycle_boundary_2026-05-15`) | One `cd_tick` per cycle boundary while `status` remains `open`. |",
    )
    text = replace_table_row(
        text,
        "cd_block",
        "| `cd_block` | `blocked_at_lane_history_index` (int), `blocked_reason` (string, typically `ttl_remaining_zero_and_status_still_open` or `operator_explicit_block`) | Indicates this `cd_id` has caused the block flag to flip. |",
    )
    text = text.replace(
        '(status == "open" AND ttl_cycles_remaining >= 1) OR (status == "blocked")',
        '(current_status == "open" AND ttl_cycles_remaining >= 1) OR (current_status == "blocked")',
        1,
    )
    arch_doc.write_text(text, encoding="utf-8")


def test_current_tree_exits_zero_after_phase_c_reconciliation(tmp_path: Path) -> None:
    report_path = tmp_path / "report.json"
    result = run_validator(json_report=report_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: PASS" in result.stdout
    payload = load_json(report_path)
    assert payload["issues"] == []


def test_synthetic_known_good_fixture_exits_zero(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)

    result = run_validator(arch_doc, artifact_dir)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: PASS" in result.stdout


def test_fixture_known_iter8_drift_oracle_is_exercised(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    apply_known_iter8_drift(arch_doc, artifact_dir)

    result = run_validator(arch_doc, artifact_dir)

    baseline_checks = issue_checks(BASELINE_OUTPUT.read_text(encoding="utf-8"))
    oracle_prefixes = (
        "prose.6.5.base_required_fields",
        "prose.6.5b.cd_block.required_fields",
        "prose.6.5b.cd_tick.required_fields",
        "prose.cd_open.lane_history_ref_none",
        "prose.cd_state_machine.audit_predicate.multiple_definitions",
        "prose.pivot.blocker_pr_conditional_required",
        "prose.pivot.kind_of_pivot",
        "prose.state_recovery.recovery_reason",
    )
    expected_checks = {
        check for check in baseline_checks
        if check.startswith(oracle_prefixes)
    }

    assert len(expected_checks) >= 10
    assert result.returncode == 1
    assert expected_checks <= issue_checks(result.stdout)


@pytest.mark.parametrize(
    "drift_name",
    [
        "enum_plan_fault",
        "event_kind_sentence",
        "extra_lane_history_table_row",
        "missing_lane_history_table_row",
        "extra_carried_debt_table_row",
        "missing_carried_debt_table_row",
        "merge_authority_suffixes",
        "schema_required_field",
        "table_predicate",
        "lane_history_base_field",
    ],
)
def test_fixture_planted_prose_vs_artifact_drift_exits_one(
    tmp_path: Path,
    drift_name: str,
) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)

    if drift_name == "enum_plan_fault":
        text = arch_doc.read_text(encoding="utf-8")
        text = text.replace(
            "digest_missing}`",
            "digest_missing,fixture_extra_fault}`",
            1,
        )
        arch_doc.write_text(text, encoding="utf-8")
        expected = "fixture_extra_fault"
    elif drift_name == "event_kind_sentence":
        text = arch_doc.read_text(encoding="utf-8")
        text = text.replace(
            "and `cycle_boundary`",
            "and `cycle_boundary`, and `fake_event`",
            1,
        )
        arch_doc.write_text(text, encoding="utf-8")
        expected = "fake_event"
    elif drift_name == "extra_lane_history_table_row":
        text = arch_doc.read_text(encoding="utf-8")
        text = text.replace(
            "| `state_recovery` |",
            "| `fake_event` | `fake_field` (string) | Fixture-only bogus row. |\n| `state_recovery` |",
            1,
        )
        arch_doc.write_text(text, encoding="utf-8")
        expected = "fake_event"
    elif drift_name == "missing_lane_history_table_row":
        text = remove_table_row(arch_doc.read_text(encoding="utf-8"), "lane_open")
        arch_doc.write_text(text, encoding="utf-8")
        expected = "lane_open"
    elif drift_name == "extra_carried_debt_table_row":
        text = arch_doc.read_text(encoding="utf-8")
        text = text.replace(
            "| `cd_block` |",
            "| `cd_fake` | `fake_field` (string) | Fixture-only bogus row. |\n| `cd_block` |",
            1,
        )
        arch_doc.write_text(text, encoding="utf-8")
        expected = "cd_fake"
    elif drift_name == "missing_carried_debt_table_row":
        text = remove_table_row(arch_doc.read_text(encoding="utf-8"), "cd_open")
        arch_doc.write_text(text, encoding="utf-8")
        expected = "cd_open"
    elif drift_name == "merge_authority_suffixes":
        merge_path = artifact_dir / "enums/merge-authority-suffixes.txt"
        text = merge_path.read_text(encoding="utf-8")
        text = text.replace(
            "rulebook_§6.1:bhs_official_100",
            "rulebook_§6.1:bogus_valid_suffix",
            1,
        )
        merge_path.write_text(text, encoding="utf-8")
        expected = "bogus_valid_suffix"
    elif drift_name == "schema_required_field":
        schema_path = artifact_dir / "schemas/carried-debt.schema.json"
        schema = load_json(schema_path)
        cd_tick = next(branch for branch in schema["oneOf"] if branch["title"] == "cd_tick")
        cd_tick["properties"]["fixture_required_field"] = {"type": "string"}
        cd_tick["required"] = [
            "ttl_cycles_remaining",
            "target_cycle_id",
            "fixture_required_field",
        ]
        write_json(schema_path, schema)
        text = arch_doc.read_text(encoding="utf-8")
        text = text.replace(
            f'"target_cycle_id":"{UUIDV7}","crc32":"deadbeef"',
            f'"target_cycle_id":"{UUIDV7}","fixture_required_field":"present","crc32":"deadbeef"',
        )
        arch_doc.write_text(text, encoding="utf-8")
        expected = "fixture_required_field"
    elif drift_name == "table_predicate":
        table_path = artifact_dir / "tables/cd-state-machine.yaml"
        table_text = table_path.read_text(encoding="utf-8")
        table_text = table_text.replace('status == "blocked"', 'status == "parked"', 1)
        table_path.write_text(table_text, encoding="utf-8")
        expected = "audit_predicate"
    else:
        text = arch_doc.read_text(encoding="utf-8")
        text = text.replace("`lane_id`; each line", "`lane_id`, and `crc32`; each line")
        arch_doc.write_text(text, encoding="utf-8")
        expected = "base_required_fields"

    result = run_validator(arch_doc, artifact_dir)

    assert result.returncode == 1
    assert expected in result.stdout or expected in result.stderr


def test_fixture_planted_jsonl_example_drift_exits_two(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    text = arch_doc.read_text(encoding="utf-8")
    text = text.replace('"crc32":"deadbeef"}', '"crc32":"nothex"}', 1)
    arch_doc.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir)

    assert result.returncode == 2
    assert "crc32" in result.stdout


def test_fixture_planted_invalid_timestamp_exits_two(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    text = arch_doc.read_text(encoding="utf-8")
    text = text.replace('"ts":"2026-05-10T14:32:00Z"', '"ts":"not-a-date"', 1)
    arch_doc.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir)

    assert result.returncode == 2
    assert "jsonl.ts.utc_timestamp" in result.stdout


def test_fixture_planted_lane_history_crc32_json_body_exits_two(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    text = arch_doc.read_text(encoding="utf-8")
    text = text.replace('"plan_pr_count":3}', '"plan_pr_count":3,"crc32":"deadbeef"}', 1)
    arch_doc.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir)

    assert result.returncode == 2
    assert "crc32_in_json_body" in result.stdout


def test_fixture_planted_unknown_jsonl_kind_exits_three(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    text = arch_doc.read_text(encoding="utf-8")
    text = text.replace('"kind":"merge"', '"kind":"mystery_event"', 1)
    arch_doc.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir)

    assert result.returncode == 3
    assert "mystery_event" in result.stdout


def test_fixture_malformed_artifact_exits_four_with_line_number(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    plan_fault_path = artifact_dir / "enums/plan-faults.txt"
    plan_fault_path.write_text("valid_suffix\nBAD_SUFFIX\n", encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir)

    assert result.returncode == 4
    assert "line 2" in result.stdout or "line 2" in result.stderr
    assert "BAD_SUFFIX" in result.stdout or "BAD_SUFFIX" in result.stderr


def test_fixture_malformed_merge_authority_suffix_exits_four(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    merge_path = artifact_dir / "enums/merge-authority-suffixes.txt"
    merge_path.write_text("rulebook_6.1:bhs_official_100\n", encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir)

    assert result.returncode == 4
    assert "merge_authority_suffixes" in result.stdout


# ---------------------------------------------------------------------------
# Issue #20 — v3.5 evidence-tier parity. The validator now cross-checks
# six surfaces against enums/evidence-tiers.txt: the scoring-caps `caps`
# keys, the `requires_sub_block` subset, evidence-claim.schema.json's
# `tier` enum, gate-output.schema.json's `evidence_tier` enum, and the
# pr_open / tier_a_iter / merge `evidence_tier` enums in v3.5
# lane-history.schema.json. Each test below plants drift on ONE surface
# and asserts the validator surfaces it as exit-class 3 (schema_vs_enum).
# ---------------------------------------------------------------------------


def test_fixture_evidence_tier_enum_extra_tier_exits_three(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "evidence-tiers.txt"
    enum_path.write_text(
        enum_path.read_text(encoding="utf-8").rstrip()
        + "\nfixture-extra-tier\n",
        encoding="utf-8",
    )

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3
    # Each of the six parity surfaces should report drift against the
    # extra tier. We probe a representative subset rather than asserting
    # the full count to keep the test resilient to future enum churn.
    assert "fixture-extra-tier" in result.stdout
    assert "evidence_tier_scoring_caps.keys" in result.stdout
    assert "evidence_claim.tier_enum" in result.stdout
    assert "gate_output.evidence_tier_enum" in result.stdout
    assert "lane_history_v35.pr_open.evidence_tier_enum" in result.stdout


def test_fixture_evidence_tier_scoring_caps_drift_exits_three(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    caps_path = v35_dir / "tables" / "evidence-tier-scoring-caps.yaml"
    caps_text = caps_path.read_text(encoding="utf-8")
    # Drop the local-dev-smoke row from caps:. The enum still lists it,
    # so the parity check fires (caps keys ⊋ enum).
    caps_text = "\n".join(
        line for line in caps_text.splitlines()
        if not line.lstrip().startswith("local-dev-smoke:")
    ) + "\n"
    caps_path.write_text(caps_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3
    assert "evidence_tier_scoring_caps.keys" in result.stdout
    assert "local-dev-smoke" in result.stdout


def test_fixture_evidence_claim_tier_enum_drift_exits_three(tmp_path: Path) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    claim_path = v35_dir / "schemas" / "evidence-claim.schema.json"
    claim = load_json(claim_path)
    claim["properties"]["tier"]["enum"].append("fixture-claim-only-tier")
    write_json(claim_path, claim)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3
    assert "evidence_claim.tier_enum" in result.stdout
    assert "fixture-claim-only-tier" in result.stdout


def test_fixture_evidence_tier_requires_sub_block_subset_exits_three(
    tmp_path: Path,
) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    caps_path = v35_dir / "tables" / "evidence-tier-scoring-caps.yaml"
    caps_text = caps_path.read_text(encoding="utf-8")
    # Plant a tier in requires_sub_block that does NOT exist in
    # evidence-tiers.txt — the subset check must fire. Insert directly
    # under the `requires_sub_block:` header so #21's subsequent
    # `requires_negative_fixture` / `requires_artifact_binding` lists are
    # untouched (otherwise an end-of-file append would land under the LAST
    # list and confuse the assertion).
    caps_text = caps_text.replace(
        "requires_sub_block:\n",
        "requires_sub_block:\n  - fixture-not-a-real-tier\n",
        1,
    )
    caps_path.write_text(caps_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3
    assert "requires_sub_block" in result.stdout
    assert "fixture-not-a-real-tier" in result.stdout


# ---------------------------------------------------------------------------
# Issue #21 — v3.5 evidence-tier parity for the new sibling-key lists added
# by R33: `requires_negative_fixture` (subset of evidence-tiers enum) and
# `requires_artifact_binding` (must equal the if-clause enum in
# evidence-claim.schema.json's allOf binding-triple clause).
# ---------------------------------------------------------------------------


def test_fixture_evidence_tier_requires_negative_fixture_subset_exits_three(
    tmp_path: Path,
) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    caps_path = v35_dir / "tables" / "evidence-tier-scoring-caps.yaml"
    caps_text = caps_path.read_text(encoding="utf-8")
    # Plant a tier in requires_negative_fixture that is NOT in the enum.
    caps_text = caps_text.replace(
        "requires_negative_fixture:\n",
        "requires_negative_fixture:\n  - fixture-bogus-neg-tier\n",
        1,
    )
    caps_path.write_text(caps_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3
    assert "requires_negative_fixture" in result.stdout
    assert "fixture-bogus-neg-tier" in result.stdout


def test_fixture_evidence_tier_requires_artifact_binding_subset_exits_three(
    tmp_path: Path,
) -> None:
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    caps_path = v35_dir / "tables" / "evidence-tier-scoring-caps.yaml"
    caps_text = caps_path.read_text(encoding="utf-8")
    # Plant a tier in requires_artifact_binding that is NOT in the enum.
    caps_text = caps_text.replace(
        "requires_artifact_binding:\n",
        "requires_artifact_binding:\n  - fixture-bogus-bind-tier\n",
        1,
    )
    caps_path.write_text(caps_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3
    assert "requires_artifact_binding" in result.stdout
    assert "fixture-bogus-bind-tier" in result.stdout


def test_fixture_artifact_binding_table_vs_schema_enum_drift_exits_three(
    tmp_path: Path,
) -> None:
    """The if-clause enum in evidence-claim.schema.json (binding-triple
    clause) MUST equal `requires_artifact_binding` in the caps table.
    Drop one tier from the schema's if-clause enum but leave the caps
    table intact; the cross-check fires and exits 3."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    claim_path = v35_dir / "schemas" / "evidence-claim.schema.json"
    claim = load_json(claim_path)
    # Find the binding-triple clause and drop one member from its enum.
    for clause in claim.get("allOf", []):
        then_required = clause.get("then", {}).get("required", [])
        if (
            "artifact_sha256" in then_required
            and "artifact_source_revision" in then_required
            and "approval_authority" in then_required
        ):
            tier_enum = (
                clause.get("if", {})
                .get("properties", {})
                .get("tier", {})
                .get("enum", [])
            )
            # Remove `human-curated-corpus` so the schema's set is now a
            # strict subset of the table's set.
            if "human-curated-corpus" in tier_enum:
                tier_enum.remove("human-curated-corpus")
            break
    write_json(claim_path, claim)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3
    assert "binding_if_then_enum" in result.stdout
    assert "human-curated-corpus" in result.stdout


def test_v35_artifact_dir_missing_skips_evidence_tier_checks(
    tmp_path: Path,
) -> None:
    """If the operator points --v35-artifact-dir at a non-existent path
    (e.g. a v3.3-only checkout), the v3.5 cross-checks are silently
    skipped rather than failing the whole gate. The v3.3 checks still
    run; the synthetic known-good fixture must still exit 0."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    missing_v35 = tmp_path / "no-v35-here"

    result = run_validator(
        arch_doc, artifact_dir, v35_artifact_dir=missing_v35
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: PASS" in result.stdout


# ---------------------------------------------------------------------------
# Issue #27 -- v3.5 coverage-state closed-set parity. The drift validator
# cross-checks four surfaces against enums/coverage-states.txt:
#
#   * schemas/coverage-claim.schema.json properties.state.enum
#   * tables/coverage-state-execution-required.yaml `states` keys
#       + max_score_category values (subset of score-category vocabulary)
#   * tables/tier-to-coverage-state.yaml `mapping` keys (subset of
#       evidence-tiers.txt) and values (subset of coverage-states.txt)
#   * tables/coverage-cd-escalation.yaml `unblock_states` (subset of
#       coverage-states.txt)
#
# Each test below plants drift on ONE surface and asserts the validator
# surfaces it as exit-class 3 (schema_vs_enum). The tests exercise both
# set-equal checks (#2, #3) and subset checks (#4-#7).
# ---------------------------------------------------------------------------


def test_fixture_coverage_state_enum_extra_state_exits_three(
    tmp_path: Path,
) -> None:
    """Add a state to coverage-states.txt that is missing from every
    consumer surface. Multiple cross-checks should fire with exit-class 3."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "coverage-states.txt"
    enum_path.write_text(
        enum_path.read_text(encoding="utf-8").rstrip()
        + "\nfixture-extra-state\n",
        encoding="utf-8",
    )

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "fixture-extra-state" in result.stdout
    # The schema's properties.state.enum is the canonical mirror surface;
    # it is the most reliable assertion target.
    assert "coverage_claim" in result.stdout


def test_fixture_coverage_claim_schema_state_enum_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop one state from coverage-claim.schema.json's enum; the enum
    file still lists it, so the parity check fires (set inequality)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    claim_path = v35_dir / "schemas" / "coverage-claim.schema.json"
    claim = load_json(claim_path)
    state_enum = claim["properties"]["state"]["enum"]
    if "browser-executed" in state_enum:
        state_enum.remove("browser-executed")
    write_json(claim_path, claim)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "coverage_claim" in result.stdout
    assert "browser-executed" in result.stdout


def test_fixture_coverage_state_execution_required_keys_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop a state row from coverage-state-execution-required.yaml; the
    `states:` keys no longer match coverage-states.txt as a set."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    exec_path = v35_dir / "tables" / "coverage-state-execution-required.yaml"
    exec_text = exec_path.read_text(encoding="utf-8")
    # Drop the contract-tested row so the table is missing one key.
    exec_text = "\n".join(
        line for line in exec_text.splitlines()
        if not line.lstrip().startswith("contract-tested:")
    ) + "\n"
    exec_path.write_text(exec_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "coverage_state_execution_required" in result.stdout
    assert "contract-tested" in result.stdout


def test_fixture_coverage_state_execution_required_bad_cap_exits_three(
    tmp_path: Path,
) -> None:
    """Set max_score_category to a value outside the score-category
    vocabulary; the subset check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    exec_path = v35_dir / "tables" / "coverage-state-execution-required.yaml"
    exec_text = exec_path.read_text(encoding="utf-8")
    # Replace `local` cap on inventoried with a bogus category.
    exec_text = exec_text.replace(
        "max_score_category: local}",
        "max_score_category: fixture-bogus-cap}",
        1,
    )
    exec_path.write_text(exec_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "max_score_category" in result.stdout
    assert "fixture-bogus-cap" in result.stdout


def test_fixture_tier_to_coverage_state_unknown_tier_key_exits_three(
    tmp_path: Path,
) -> None:
    """Add a mapping key that is NOT in evidence-tiers.txt; the subset
    check fires (mapping_keys ⊋ tier_enum)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    tier_path = v35_dir / "tables" / "tier-to-coverage-state.yaml"
    tier_text = tier_path.read_text(encoding="utf-8")
    tier_text = tier_text.replace(
        "mapping:\n",
        "mapping:\n  fixture-not-a-real-tier: inventoried\n",
        1,
    )
    tier_path.write_text(tier_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "tier_to_coverage_state" in result.stdout
    assert "fixture-not-a-real-tier" in result.stdout


def test_fixture_tier_to_coverage_state_unknown_state_value_exits_three(
    tmp_path: Path,
) -> None:
    """Set a mapping value to a state that is NOT in coverage-states.txt;
    the subset check fires (mapping_values ⊋ coverage_states)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    tier_path = v35_dir / "tables" / "tier-to-coverage-state.yaml"
    tier_text = tier_path.read_text(encoding="utf-8")
    # Re-point the `default:` row at a bogus state name.
    tier_text = tier_text.replace(
        "default:                     inventoried",
        "default:                     fixture-bogus-state",
        1,
    )
    tier_path.write_text(tier_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "tier_to_coverage_state" in result.stdout
    assert "fixture-bogus-state" in result.stdout


def test_fixture_coverage_cd_escalation_unblock_state_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Add an unblock_states value that is NOT in coverage-states.txt;
    the subset check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    esc_path = v35_dir / "tables" / "coverage-cd-escalation.yaml"
    esc_text = esc_path.read_text(encoding="utf-8")
    esc_text = esc_text.replace(
        "  unblock_states:\n",
        "  unblock_states:\n    - fixture-bogus-unblock\n",
        1,
    )
    esc_path.write_text(esc_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "coverage_cd_escalation" in result.stdout
    assert "fixture-bogus-unblock" in result.stdout


def test_fixture_coverage_state_artifacts_missing_skip_silently(
    tmp_path: Path,
) -> None:
    """Pre-#27 v3.5 trees that lack the coverage-state artifacts should
    not fail the gate. Delete every #27 artifact from the fixture v3.5
    tree and confirm the synthetic known-good fixture still exits 0."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    for relpath in [
        "enums/coverage-states.txt",
        "schemas/coverage-claim.schema.json",
        "tables/coverage-state-execution-required.yaml",
        "tables/tier-to-coverage-state.yaml",
        "tables/coverage-cd-escalation.yaml",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: PASS" in result.stdout


# ---------------------------------------------------------------------------
# Issue #28 — entrypoint-class parity surfaces. Each test plants drift in
# ONE of the eight cross-checks in validate_entrypoint_class_parity() and
# asserts EXIT_SCHEMA_ENUM (3) + the named surface appears in stdout.
# ---------------------------------------------------------------------------


def test_fixture_entrypoint_classes_enum_extra_class_exits_three(
    tmp_path: Path,
) -> None:
    """Add a class to entrypoint-classes.txt that is missing from the
    schema enum AND from the matrix `allowed_combinations` keys.
    Multiple cross-checks should fire with exit-class 3."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "entrypoint-classes.txt"
    enum_path.write_text(
        enum_path.read_text(encoding="utf-8").rstrip()
        + "\nfixture-extra-class\n",
        encoding="utf-8",
    )

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "fixture-extra-class" in result.stdout
    # Two surfaces report the drift: schema enum AND matrix keys.
    assert "schema.evidence_claim.entrypoint_class_enum" in result.stdout
    assert (
        "schema.entrypoint_class_tier_matrix.allowed_combinations.keys"
        in result.stdout
    )


def test_fixture_entrypoint_class_matrix_row_drop_exits_three(
    tmp_path: Path,
) -> None:
    """Drop an entire row from entrypoint-class-tier-matrix.yaml's
    allowed_combinations; the matrix-vs-enum keys check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    matrix_path = v35_dir / "tables" / "entrypoint-class-tier-matrix.yaml"
    matrix_text = matrix_path.read_text(encoding="utf-8")
    # Remove the entire `local-deployed-stack:` row block. The block is
    # the row's name line plus its indented children up to (but not
    # including) the next row at column 2.
    lines = matrix_text.splitlines()
    out_lines: list[str] = []
    skip = False
    for line in lines:
        if line.startswith("  local-deployed-stack:"):
            skip = True
            continue
        if skip:
            # Stop skipping when we hit the next row at column 2 (or a
            # blank / comment line at column 0). Subsequent matrix rows
            # are at indent 2.
            if (
                line.startswith("  ")
                and not line.startswith("    ")
                and not line.startswith("  #")
                and ":" in line
            ):
                skip = False
                out_lines.append(line)
            elif not line.strip():
                # Blank line ends the row block.
                skip = False
                out_lines.append(line)
            continue
        out_lines.append(line)
    matrix_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.entrypoint_class_tier_matrix.allowed_combinations.keys"
        in result.stdout
    )
    assert "local-deployed-stack" in result.stdout


def test_fixture_entrypoint_class_matrix_allowed_tiers_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Insert a tier into the matrix that is NOT in evidence-tiers.txt;
    the subset check fires (matrix_tiers ⊋ tier_enum)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    matrix_path = v35_dir / "tables" / "entrypoint-class-tier-matrix.yaml"
    matrix_text = matrix_path.read_text(encoding="utf-8")
    # Inject a bogus tier into the unit-module row's allowed_tiers list.
    matrix_text = matrix_text.replace(
        "      - unit-test-with-prod-import\n",
        "      - unit-test-with-prod-import\n      - fixture-bogus-tier\n",
        1,
    )
    matrix_path.write_text(matrix_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.entrypoint_class_tier_matrix.allowed_tiers.subset"
        in result.stdout
    )
    assert "fixture-bogus-tier" in result.stdout


def test_fixture_entrypoint_class_matrix_max_score_bad_value_exits_three(
    tmp_path: Path,
) -> None:
    """Set max_score_category to a value outside the score-category
    vocabulary; the subset check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    matrix_path = v35_dir / "tables" / "entrypoint-class-tier-matrix.yaml"
    matrix_text = matrix_path.read_text(encoding="utf-8")
    matrix_text = matrix_text.replace(
        "max_score_category: local",
        "max_score_category: fixture-bogus-cap",
        1,
    )
    matrix_path.write_text(matrix_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.entrypoint_class_tier_matrix.max_score_category.subset"
        in result.stdout
    )
    assert "fixture-bogus-cap" in result.stdout


def test_fixture_harness_equivalence_proof_required_parity_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop a required field from the standalone
    harness-equivalence-proof schema; the embedded copy in
    evidence-claim.schema.json still names it, so the parity check
    fires (set inequality)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    proof_path = v35_dir / "schemas" / "harness-equivalence-proof.schema.json"
    proof = load_json(proof_path)
    if "reviewer_attestation" in proof.get("required", []):
        proof["required"].remove("reviewer_attestation")
    write_json(proof_path, proof)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.harness_equivalence_proof.required.parity" in result.stdout
    assert "reviewer_attestation" in result.stdout


def test_fixture_harness_proof_if_clause_subset_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop `harness-app` from evidence-claim.schema.json's
    harness_equivalence_proof if-clause `entrypoint_class.enum`. The
    matrix still marks `harness-app` with
    `promotion_requires: HARNESS_EQUIVALENCE_PROOF`, so the
    matrix-required-classes ⊆ schema-clause-classes check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    claim_path = v35_dir / "schemas" / "evidence-claim.schema.json"
    claim = load_json(claim_path)
    for clause in claim.get("allOf", []):
        then_required = (clause.get("then") or {}).get("required") or []
        if "harness_equivalence_proof" not in then_required:
            continue
        ec_enum = (
            ((clause.get("if") or {}).get("properties") or {})
            .get("entrypoint_class", {})
            .get("enum")
        )
        if isinstance(ec_enum, list) and "harness-app" in ec_enum:
            ec_enum.remove("harness-app")
    write_json(claim_path, claim)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.evidence_claim.harness_proof_if_then.entrypoint_class_enum.subset"
        in result.stdout
    )
    assert "harness-app" in result.stdout


def test_fixture_evidence_tier_missing_harness_prod_stack_exits_three(
    tmp_path: Path,
) -> None:
    """Remove `harness-prod-stack` from enums/evidence-tiers.txt; the
    matrix and tier-to-coverage-state both reference it, so the
    `harness_prod_stack.missing` check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "evidence-tiers.txt"
    enum_text = enum_path.read_text(encoding="utf-8")
    enum_text = "\n".join(
        line for line in enum_text.splitlines()
        if line.strip() != "harness-prod-stack"
    ) + "\n"
    enum_path.write_text(enum_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.evidence_tiers.harness_prod_stack.missing" in result.stdout
    )


def test_fixture_entrypoint_class_artifacts_missing_skip_silently(
    tmp_path: Path,
) -> None:
    """Pre-#28 v3.5 trees that lack the entrypoint-class artifacts
    should not fail the gate. Delete every #28-introduced artifact from
    the fixture v3.5 tree, strip the #28 hooks from evidence-claim.schema.json
    (entrypoint_class + harness_equivalence_proof properties + the
    second allOf if/then), AND strip `harness-prod-stack` from every
    surface that names it (tier enum, schemas with tier enums, the
    tier-to-coverage-state and tier-scoring-caps tables). With every
    #28 surface removed in lockstep, the validator should exit 0."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    # Remove the #28 standalone artifacts.
    for relpath in [
        "enums/entrypoint-classes.txt",
        "schemas/harness-equivalence-proof.schema.json",
        "tables/entrypoint-class-tier-matrix.yaml",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)
    # Strip #28's additions from evidence-claim.schema.json so the
    # remaining surface presents a pre-#28 shape.
    claim_path = v35_dir / "schemas" / "evidence-claim.schema.json"
    claim = load_json(claim_path)
    claim.get("properties", {}).pop("entrypoint_class", None)
    claim.get("properties", {}).pop("harness_equivalence_proof", None)
    claim["allOf"] = [
        clause for clause in claim.get("allOf", [])
        if "harness_equivalence_proof" not in (
            (clause.get("then") or {}).get("required") or []
        )
    ]
    # Drop `harness-prod-stack` from the evidence-tier enum AND from
    # every schema that mirrors that enum (the v3.5 tier-enum parity
    # cross-check spans evidence-claim / gate-output / lane-history).
    def _strip_harness_prod_stack_lines(text: str) -> str:
        return "\n".join(
            line for line in text.splitlines()
            if line.strip().rstrip(",") not in (
                "harness-prod-stack",
                '"harness-prod-stack"',
            )
            and not line.lstrip().startswith("harness-prod-stack:")
        ) + "\n"

    tier_enum_path = v35_dir / "enums" / "evidence-tiers.txt"
    tier_enum_path.write_text(
        _strip_harness_prod_stack_lines(
            tier_enum_path.read_text(encoding="utf-8")
        ),
        encoding="utf-8",
    )
    # The schemas store the enum as a JSON list, so mutate them as JSON.
    def _strip_from_enum_lists(node):  # type: ignore[no-untyped-def]
        if isinstance(node, dict):
            for key, value in list(node.items()):
                if key == "enum" and isinstance(value, list):
                    node[key] = [v for v in value if v != "harness-prod-stack"]
                else:
                    _strip_from_enum_lists(value)
        elif isinstance(node, list):
            for item in node:
                _strip_from_enum_lists(item)

    write_json(claim_path, claim)
    # Re-load + strip `harness-prod-stack` from claim's tier enum too
    # (we just rewrote it without #28 hooks; now strip the #28 tier).
    claim2 = load_json(claim_path)
    _strip_from_enum_lists(claim2)
    write_json(claim_path, claim2)
    for schema_rel in [
        "schemas/gate-output.schema.json",
        "schemas/lane-history.schema.json",
        # v3.7 final HP-D I-7 -- worker-session-event also carries the
        # evidence-tier enum (interim test
        # test_schema_evidence_tier_enum_matches_source_of_truth +
        # the new validate_evidence_tier_enum_ordering hook). Strip
        # `harness-prod-stack` from this schema in lockstep so the
        # pre-#28 surface stays internally consistent.
        "schemas/worker-session-event.schema.json",
    ]:
        sp = v35_dir / schema_rel
        if sp.exists():
            data = load_json(sp)
            _strip_from_enum_lists(data)
            write_json(sp, data)
    # Drop the harness-prod-stack rows from the YAML tables.
    tier_to_state_path = v35_dir / "tables" / "tier-to-coverage-state.yaml"
    tier_to_state_path.write_text(
        _strip_harness_prod_stack_lines(
            tier_to_state_path.read_text(encoding="utf-8")
        ),
        encoding="utf-8",
    )
    caps_path = v35_dir / "tables" / "evidence-tier-scoring-caps.yaml"
    caps_path.write_text(
        _strip_harness_prod_stack_lines(
            caps_path.read_text(encoding="utf-8")
        ),
        encoding="utf-8",
    )
    # Issue #22 -- the promotion-paths.yaml table references both the #28
    # tier `harness-prod-stack` (in the harness-shim_to_harness-prod-stack
    # row's `to:`) AND `harness-shim` (in the same row's `from:`). Once
    # `harness-prod-stack` is stripped the pre-#28 surface is incompatible
    # with that row and even removing just it would leave `harness-shim`
    # as a dead-end source. The faithful pre-#28 shape simply did not
    # include the #22 promotion-paths artifact at all (the parity check
    # skips silently when any of the three #22 artifacts are missing), so
    # delete them to present a pre-#22-and-pre-#28 surface in lockstep.
    for relpath in [
        "tables/promotion-paths.yaml",
        "schemas/promotion-path.schema.json",
        "enums/promotion-requirements.txt",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)
    # Issue #50 -- evidence-retention.yaml has a row keyed `harness-prod-stack`
    # whose key was just stripped from evidence-tiers.txt; the R39 parity check
    # would surface a `schema.evidence_retention.keys` finding for the extra
    # row. The faithful pre-#28 shape did not include the #50 artifacts at all
    # (the R39 parity check skips silently when either artifact is missing),
    # so delete them in lockstep to present a pre-#28-and-pre-#50 surface.
    for relpath in [
        "tables/evidence-retention.yaml",
        "schemas/retention-claim.schema.json",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)
    # Issue #48 -- research-source-ledger.schema.json carries
    # `harness-prod-stack` in its $defs.evidence_tier.enum (one of the 20
    # evidence-tier kebab tokens). The R75 ledger-schema parity check
    # (validate_research_source_ledger_schema_parity) would surface an
    # `extra_in_schemas/research-source-ledger.schema.json` finding once
    # the #28 token is stripped from evidence-tiers.txt. The faithful
    # pre-#28 shape did not include the #48 artifacts at all (the R75
    # parity check skips silently when either side is absent), so
    # delete them in lockstep -- same lockstep pattern as #22 / #50.
    for relpath in [
        "schemas/research-source-ledger.schema.json",
        "schemas/research-sources-block.schema.json",
        "tables/source-tier-backing-rule.yaml",
        "enums/research-source-tiers.txt",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: PASS" in result.stdout


# ===========================================================================
# Issue #29 -- validate_auth_context_parity drift fixtures (8 tests).
# ===========================================================================


def test_fixture_auth_contexts_enum_extra_value_exits_three(
    tmp_path: Path,
) -> None:
    """Add a context to auth-contexts.txt that is missing from the schema
    enum AND from the caps-table keys. Both surfaces report the drift."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "auth-contexts.txt"
    enum_path.write_text(
        enum_path.read_text(encoding="utf-8").rstrip()
        + "\nfixture-extra-context\n",
        encoding="utf-8",
    )

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "fixture-extra-context" in result.stdout
    assert "schema.evidence_claim.auth_context_enum" in result.stdout
    assert "schema.auth_context_scoring_caps.caps.keys" in result.stdout


def test_fixture_auth_context_schema_enum_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop a value from the evidence-claim schema's auth_context enum.
    The schema-vs-enum check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    claim_path = v35_dir / "schemas" / "evidence-claim.schema.json"
    claim = load_json(claim_path)
    auth_enum = (
        claim.get("properties", {}).get("auth_context", {}).get("enum")
    )
    if isinstance(auth_enum, list) and "staging-idp" in auth_enum:
        auth_enum.remove("staging-idp")
    write_json(claim_path, claim)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.evidence_claim.auth_context_enum" in result.stdout
    assert "staging-idp" in result.stdout


def test_fixture_auth_context_caps_keys_drop_exits_three(
    tmp_path: Path,
) -> None:
    """Drop a row from auth-context-scoring-caps.yaml; the caps-keys
    check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    caps_path = v35_dir / "tables" / "auth-context-scoring-caps.yaml"
    caps_text = caps_path.read_text(encoding="utf-8")
    # Remove the entire `staging-idp:` row (key line + indented children).
    lines = caps_text.splitlines()
    out_lines: list[str] = []
    skip = False
    for line in lines:
        if line.startswith("  staging-idp:"):
            skip = True
            continue
        if skip:
            if (
                line.startswith("  ")
                and not line.startswith("    ")
                and not line.startswith("  #")
                and ":" in line
            ):
                skip = False
                out_lines.append(line)
            elif not line.strip():
                skip = False
                out_lines.append(line)
            continue
        out_lines.append(line)
    caps_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.auth_context_scoring_caps.caps.keys" in result.stdout
    assert "staging-idp" in result.stdout


def test_fixture_auth_context_caps_max_score_bad_value_exits_three(
    tmp_path: Path,
) -> None:
    """Set max_score_category to a value outside the score-category
    vocabulary; the subset check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    caps_path = v35_dir / "tables" / "auth-context-scoring-caps.yaml"
    caps_text = caps_path.read_text(encoding="utf-8")
    caps_text = caps_text.replace(
        "max_score_category: staging",
        "max_score_category: fixture-bogus-cap",
        1,
    )
    caps_path.write_text(caps_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.auth_context_scoring_caps.max_score_category.subset"
        in result.stdout
    )
    assert "fixture-bogus-cap" in result.stdout


def test_fixture_auth_xprod_unknown_class_exits_three(
    tmp_path: Path,
) -> None:
    """Add a row to auth-entrypoint-cross-product.yaml whose key is NOT
    in entrypoint-classes.txt; the keys-subset check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    xprod_path = v35_dir / "tables" / "auth-entrypoint-cross-product.yaml"
    text = xprod_path.read_text(encoding="utf-8").rstrip() + "\n"
    text += "  fixture-unknown-class:\n    - production-idp\n"
    xprod_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.auth_entrypoint_cross_product.allowed.keys.subset"
        in result.stdout
    )
    assert "fixture-unknown-class" in result.stdout


def test_fixture_auth_xprod_unknown_value_exits_three(
    tmp_path: Path,
) -> None:
    """Add a value to auth-entrypoint-cross-product.yaml that is NOT in
    auth-contexts.txt; the values-subset check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    xprod_path = v35_dir / "tables" / "auth-entrypoint-cross-product.yaml"
    text = xprod_path.read_text(encoding="utf-8")
    text = text.replace(
        "    - production-idp\n    - strong-auth-cryptographic\n",
        "    - production-idp\n    - strong-auth-cryptographic\n"
        "    - fixture-bogus-context\n",
        1,
    )
    xprod_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.auth_entrypoint_cross_product.allowed.values.subset"
        in result.stdout
    )
    assert "fixture-bogus-context" in result.stdout


def test_fixture_auth_context_if_then_class_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop `production-live-stack` from the schema's auth_context
    if-clause entrypoint_class enum; the deployed-stack-parity check
    fires (the validator's R36a deployed-set still includes it)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    claim_path = v35_dir / "schemas" / "evidence-claim.schema.json"
    claim = load_json(claim_path)
    for clause in claim.get("allOf", []):
        then_required = (clause.get("then") or {}).get("required") or []
        if "auth_context" not in then_required:
            continue
        ec_enum = (
            ((clause.get("if") or {}).get("properties") or {})
            .get("entrypoint_class", {})
            .get("enum")
        )
        if isinstance(ec_enum, list) and "production-live-stack" in ec_enum:
            ec_enum.remove("production-live-stack")
    write_json(claim_path, claim)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.evidence_claim.auth_context_if_then."
        "entrypoint_class_enum.deployed_stack_parity"
        in result.stdout
    )
    assert "production-live-stack" in result.stdout


def test_fixture_auth_context_artifacts_missing_skip_silently(
    tmp_path: Path,
) -> None:
    """Pre-#29 v3.5 trees that lack the auth-context artifacts should not
    fail the gate. Delete every #29-introduced artifact from the fixture
    v3.5 tree AND strip the auth_context property + the third allOf
    if/then from evidence-claim.schema.json. With every #29 surface
    removed in lockstep, the validator should exit 0."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    # Remove the #29 standalone artifacts.
    for relpath in [
        "enums/auth-contexts.txt",
        "tables/auth-context-scoring-caps.yaml",
        "tables/auth-entrypoint-cross-product.yaml",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)
    # Strip #29's additions from evidence-claim.schema.json so the
    # remaining surface presents a pre-#29 shape.
    claim_path = v35_dir / "schemas" / "evidence-claim.schema.json"
    claim = load_json(claim_path)
    claim.get("properties", {}).pop("auth_context", None)
    claim["allOf"] = [
        clause for clause in claim.get("allOf", [])
        if "auth_context" not in (
            (clause.get("then") or {}).get("required") or []
        )
    ]
    write_json(claim_path, claim)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: PASS" in result.stdout


# ===========================================================================
# Issue #22 -- validate_promotion_path_parity drift fixtures (7 tests).
#
# Mirrors the issue #29 auth-context drift suite: each test plants exactly
# one piece of drift in one of the three #22 artifacts (or the underlying
# evidence-tiers / promotion-requirements enums the table cross-checks
# against) and asserts the validator surfaces the matching check id at
# EXIT_SCHEMA_ENUM (3). Plus one back-compat skip-on-missing test and one
# bonus dead-end-tier test.
# ===========================================================================


def test_fixture_promotion_paths_unknown_from_tier_exits_three(
    tmp_path: Path,
) -> None:
    """Add a row to promotion-paths.yaml whose `from:` value is NOT in
    enums/evidence-tiers.txt. The from-subset check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    paths_path = v35_dir / "tables" / "promotion-paths.yaml"
    text = paths_path.read_text(encoding="utf-8").rstrip() + "\n"
    text += (
        "\n  fixture-bogus-tier_to_runtime-local-deployed-stack:\n"
        "    from: fixture-bogus-tier\n"
        "    to:   runtime-local-deployed-stack\n"
        "    requires:\n"
        "      - deployed_stack_trace_in_evidence\n"
        "    residual_blocker: none\n"
        "    reviewer: tier-b-fresh-agent\n"
    )
    paths_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.promotion_paths.from.subset" in result.stdout
    assert "fixture-bogus-tier" in result.stdout


def test_fixture_promotion_paths_unknown_to_tier_exits_three(
    tmp_path: Path,
) -> None:
    """Add a row to promotion-paths.yaml whose `to:` value is NOT in
    enums/evidence-tiers.txt. The to-subset check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    paths_path = v35_dir / "tables" / "promotion-paths.yaml"
    text = paths_path.read_text(encoding="utf-8").rstrip() + "\n"
    text += (
        "\n  local-dev-smoke_to_fixture-bogus-target:\n"
        "    from: local-dev-smoke\n"
        "    to:   fixture-bogus-target\n"
        "    requires:\n"
        "      - deployed_stack_trace_in_evidence\n"
        "    residual_blocker: none\n"
        "    reviewer: tier-b-fresh-agent\n"
    )
    paths_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.promotion_paths.to.subset" in result.stdout
    assert "fixture-bogus-target" in result.stdout


def test_fixture_promotion_paths_unknown_requirement_token_exits_three(
    tmp_path: Path,
) -> None:
    """Append a requirement token to a promotion's `requires:` list that is
    NOT declared in enums/promotion-requirements.txt. The requires-subset
    check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    paths_path = v35_dir / "tables" / "promotion-paths.yaml"
    text = paths_path.read_text(encoding="utf-8")
    text = text.replace(
        "      - deployed_stack_trace_in_evidence\n"
        "      - smoke_ceiling_passed\n",
        "      - deployed_stack_trace_in_evidence\n"
        "      - smoke_ceiling_passed\n"
        "      - fixture_bogus_requirement\n",
        1,
    )
    paths_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.promotion_paths.requires.subset" in result.stdout
    assert "fixture_bogus_requirement" in result.stdout


def test_fixture_promotion_paths_unknown_reviewer_exits_three(
    tmp_path: Path,
) -> None:
    """Set a row's `reviewer:` to a value outside the closed vocabulary
    {tier-b-fresh-agent, operator-and-tier-b}. The reviewer-subset check
    fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    paths_path = v35_dir / "tables" / "promotion-paths.yaml"
    text = paths_path.read_text(encoding="utf-8")
    text = text.replace(
        "    residual_blocker: production-runtime-trace-not-yet-collected\n"
        "    reviewer: tier-b-fresh-agent\n",
        "    residual_blocker: production-runtime-trace-not-yet-collected\n"
        "    reviewer: fixture-bogus-reviewer\n",
        1,
    )
    paths_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.promotion_paths.reviewer.subset" in result.stdout
    assert "fixture-bogus-reviewer" in result.stdout


def test_fixture_promotion_path_schema_required_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop `reviewer_attestation` from promotion-path.schema.json's
    `required` list. The schema-required set-equality check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "promotion-path.schema.json"
    schema = load_json(schema_path)
    required = schema.get("required", [])
    if isinstance(required, list) and "reviewer_attestation" in required:
        required.remove("reviewer_attestation")
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.promotion_path.required" in result.stdout
    assert "reviewer_attestation" in result.stdout


def test_fixture_promotion_path_artifacts_missing_skip_silently(
    tmp_path: Path,
) -> None:
    """Pre-#22 v3.5 trees that lack the promotion-path artifacts should not
    fail the gate. Delete every #22-introduced artifact from the fixture
    v3.5 tree -- the parity check should silently skip and the validator
    should exit 0."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    for relpath in [
        "tables/promotion-paths.yaml",
        "schemas/promotion-path.schema.json",
        "enums/promotion-requirements.txt",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: PASS" in result.stdout
    assert "schema.promotion_paths" not in result.stdout
    assert "schema.promotion_path.required" not in result.stdout


def test_fixture_promotion_paths_dead_end_tier_exits_three(
    tmp_path: Path,
) -> None:
    """Remove the local-dev-smoke -> runtime-local-deployed-stack row from
    promotion-paths.yaml. `local-dev-smoke` is non-terminal and now has no
    outgoing promotion. The dead-end check fires (surfaced under
    EXIT_SCHEMA_ENUM with a distinct check id so adopters can grep-filter
    the WARN-equivalent dead-end notices independently of hard FAILs)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    paths_path = v35_dir / "tables" / "promotion-paths.yaml"
    text = paths_path.read_text(encoding="utf-8")
    # Remove the entire `local-dev-smoke_to_runtime-local-deployed-stack:`
    # row (key line + indented children up to the next promotion key or
    # blank line).
    lines = text.splitlines()
    out_lines: list[str] = []
    skip = False
    for line in lines:
        if line.startswith("  local-dev-smoke_to_runtime-local-deployed-stack:"):
            skip = True
            continue
        if skip:
            stripped = line.strip()
            if (
                line.startswith("  ")
                and not line.startswith("    ")
                and not line.startswith("  #")
                and stripped.endswith(":")
            ):
                # Next promotion key reached -- stop skipping, keep this line.
                skip = False
                out_lines.append(line)
            elif not stripped:
                skip = False
                out_lines.append(line)
            continue
        out_lines.append(line)
    paths_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.promotion_paths.dead_end_tier" in result.stdout
    assert "local-dev-smoke" in result.stdout


# --------------------------------------------------------------------------
# Issue #51 -- validate_insecure_flags_parity drift cross-checks (R38).
#
# Each test below copies the real v3.5 tree into ``tmp_path``, plants
# drift in one of the seven surfaces the parity validator inspects, and
# asserts the validator exits 3 with the matching ``schema.insecure_*``
# check id. The skip-silently test deletes the four #51 core artifacts
# in lockstep and asserts exit 0 (back-compat for pre-#51 checkouts that
# vendor an older v3.5 tree).
# --------------------------------------------------------------------------


def _strip_yaml_block_for_key(text: str, top_level_key_line: str) -> str:
    """Remove a YAML block whose top-level key line matches ``top_level_key_line``.

    Strips that line and every subsequent indented line (lines that begin with
    whitespace), stopping when a non-indented non-blank line is reached. Used
    by the diagnostic-promotion-row removal helpers below.
    """
    lines = text.splitlines()
    out: list[str] = []
    skip = False
    for line in lines:
        if line.rstrip() == top_level_key_line.rstrip():
            skip = True
            continue
        if skip:
            stripped = line.strip()
            if (
                line.startswith("  ")
                and not line.startswith("    ")
                and stripped.endswith(":")
                and not stripped.startswith("#")
            ):
                skip = False
                out.append(line)
            elif not stripped:
                skip = False
                out.append(line)
            continue
        out.append(line)
    return "\n".join(out) + "\n"


def test_fixture_insecure_flag_detection_extra_key_exits_three(
    tmp_path: Path,
) -> None:
    """Append a key to insecure-flag-detection-patterns.yaml that is NOT in
    enums/insecure-diagnostic-flags.txt. The detection-table-vs-enum
    set-bijection check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    table_path = (
        v35_dir / "tables" / "insecure-flag-detection-patterns.yaml"
    )
    text = table_path.read_text(encoding="utf-8").rstrip() + "\n"
    text += (
        "\n  fixture-bogus-flag:\n"
        "    code_regex: '\\bFIXTURE_BOGUS_FLAG\\b'\n"
        "    cli_regex: '--fixture-bogus-flag\\b'\n"
        "    config_keys: ['fixture_bogus_flag: true']\n"
    )
    table_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.insecure_flag_detection.keys" in result.stdout
    assert "fixture-bogus-flag" in result.stdout


def test_fixture_insecure_flag_detection_missing_key_exits_three(
    tmp_path: Path,
) -> None:
    """Append a flag identifier to enums/insecure-diagnostic-flags.txt that
    has no corresponding entry under detection: in the YAML table. The
    set-bijection check fires (the enum has an extra value the table
    lacks)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "insecure-diagnostic-flags.txt"
    text = enum_path.read_text(encoding="utf-8").rstrip() + "\n"
    text += "fixture-orphan-flag\n"
    enum_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.insecure_flag_detection.keys" in result.stdout
    assert "fixture-orphan-flag" in result.stdout


def test_fixture_insecure_flag_detection_empty_entry_exits_three(
    tmp_path: Path,
) -> None:
    """Add a detection entry with all three mechanisms blank. The
    silent-bypass-flags check (every entry MUST have at least one of
    code_regex / cli_regex / config_keys) fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    # Add a paired enum + table entry so the set-bijection check passes
    # but the empty-mechanism check still trips.
    enum_path = v35_dir / "enums" / "insecure-diagnostic-flags.txt"
    enum_text = enum_path.read_text(encoding="utf-8").rstrip() + "\n"
    enum_text += "fixture-empty-mech\n"
    enum_path.write_text(enum_text, encoding="utf-8")

    table_path = (
        v35_dir / "tables" / "insecure-flag-detection-patterns.yaml"
    )
    table_text = table_path.read_text(encoding="utf-8").rstrip() + "\n"
    table_text += (
        "\n  fixture-empty-mech:\n"
        "    code_regex: ''\n"
        "    cli_regex: ''\n"
        "    config_keys: []\n"
    )
    table_path.write_text(table_text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.insecure_flag_detection.empty_entry" in result.stdout
    assert "fixture-empty-mech" in result.stdout


def test_fixture_insecure_flags_schema_required_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop `acknowledged` from schemas/insecure-flags.schema.json's
    `required` list. The schema-required set-equality check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "insecure-flags.schema.json"
    schema = load_json(schema_path)
    required = schema.get("required", [])
    if isinstance(required, list) and "acknowledged" in required:
        required.remove("acknowledged")
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.insecure_flags.required" in result.stdout
    assert "acknowledged" in result.stdout


def test_fixture_insecure_flags_items_pattern_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Mutate the `detected[].items.pattern` regex in
    insecure-flags.schema.json so it no longer equals the canonical
    kebab-case shape. The items-pattern check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "insecure-flags.schema.json"
    schema = load_json(schema_path)
    schema["properties"]["detected"]["items"]["pattern"] = "^.*$"
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.insecure_flags.detected.items_pattern" in result.stdout


def test_fixture_promotion_requirements_missing_token_exits_three(
    tmp_path: Path,
) -> None:
    """Drop `flag_removal_hunk_in_diff` from
    enums/promotion-requirements.txt. The promotion-requirements-tokens
    check fires (R38d would silently no-op without this token in the
    enum)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    promo_req_path = v35_dir / "enums" / "promotion-requirements.txt"
    text = promo_req_path.read_text(encoding="utf-8")
    new_lines = []
    for line in text.splitlines():
        if line.strip() == "flag_removal_hunk_in_diff":
            continue
        new_lines.append(line)
    promo_req_path.write_text(
        "\n".join(new_lines) + "\n", encoding="utf-8"
    )

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.insecure_flags.promotion_requirements.tokens"
        in result.stdout
    )
    assert "flag_removal_hunk_in_diff" in result.stdout


def test_fixture_promotion_paths_no_diagnostic_only_row_exits_three(
    tmp_path: Path,
) -> None:
    """Remove BOTH diagnostic-only_to_* rows from promotion-paths.yaml.
    The diagnostic-only-promotion existence check fires (without these
    rows EVIDENCE_TIER=diagnostic-only is a dead-end tier with no
    promotion path out)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    paths_path = v35_dir / "tables" / "promotion-paths.yaml"
    text = paths_path.read_text(encoding="utf-8")
    text = _strip_yaml_block_for_key(
        text, "  diagnostic-only_to_local-dev-smoke:"
    )
    text = _strip_yaml_block_for_key(
        text, "  diagnostic-only_to_runtime-local-deployed-stack:"
    )
    paths_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.insecure_flags.diagnostic_only_promotion.exists"
        in result.stdout
    )


def test_fixture_diagnostic_only_promotion_missing_flag_removal_exits_three(
    tmp_path: Path,
) -> None:
    """Remove `flag_removal_hunk_in_diff` from the
    diagnostic-only_to_local-dev-smoke promotion's `requires:` list. The
    diagnostic-only-promotion-requires check fires (without this token
    R38d cannot enforce the flag-removal proof for that row)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    paths_path = v35_dir / "tables" / "promotion-paths.yaml"
    text = paths_path.read_text(encoding="utf-8")
    # Strip just the flag_removal_hunk_in_diff line under
    # diagnostic-only_to_local-dev-smoke.
    text = text.replace(
        "  diagnostic-only_to_local-dev-smoke:\n"
        "    from: diagnostic-only\n"
        "    to:   local-dev-smoke\n"
        "    requires:\n"
        "      - flag_removal_hunk_in_diff\n"
        "      - regression_test_against_flag_reinsertion\n",
        "  diagnostic-only_to_local-dev-smoke:\n"
        "    from: diagnostic-only\n"
        "    to:   local-dev-smoke\n"
        "    requires:\n"
        "      - regression_test_against_flag_reinsertion\n",
        1,
    )
    paths_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.insecure_flags.diagnostic_only_promotion.requires"
        in result.stdout
    )
    assert "diagnostic-only_to_local-dev-smoke" in result.stdout


def test_fixture_insecure_flag_artifacts_missing_skip_silently(
    tmp_path: Path,
) -> None:
    """Pre-#51 v3.5 trees that lack the three core
    insecure-flag-classification artifacts must trigger the parity
    validator's silent-skip path (back-compat). Delete each #51-introduced
    standalone artifact and assert NO ``schema.insecure_*`` check ids
    appear in the report.

    Note: this test does NOT assert exit-0. Other parity validators
    (notably the dead-end check inside validate_promotion_path_parity)
    will surface ``schema.promotion_paths.dead_end_tier`` for
    ``diagnostic-only`` because removing #51 leaves the tier non-terminal
    with no outgoing promotion -- exactly the desired drift signal that
    catches a pre-#51 vendor checkout that needs the missing rows added.
    The assertion here is scoped to the parity validator under test."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)

    # Remove the three core #51 standalone artifacts (back-compat skip
    # condition is "any of these missing").
    for relpath in [
        "enums/insecure-diagnostic-flags.txt",
        "tables/insecure-flag-detection-patterns.yaml",
        "schemas/insecure-flags.schema.json",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    # The parity validator under test must produce zero output of its
    # own. Other validators in the same run may still surface findings
    # (the dead-end check is the documented one here).
    assert "schema.insecure_flag_detection" not in result.stdout
    assert "schema.insecure_flags" not in result.stdout


# ===========================================================================
# Issue #50 -- validate_evidence_retention_parity drift fixtures (8 tests).
#
# Mirrors the insecure-flag pattern (back-compat skip-silently when any of
# the two core #50 artifacts is missing; parity FAILs surface as exit-3
# with a `schema.evidence_retention.*` or `schema.retention_claim.*` check
# id). The two new artifacts are:
#   * tables/evidence-retention.yaml
#   * schemas/retention-claim.schema.json
# ===========================================================================


def test_fixture_evidence_retention_extra_key_exits_three(
    tmp_path: Path,
) -> None:
    """Append a row under retention.<key> in evidence-retention.yaml whose
    key is NOT in enums/evidence-tiers.txt. The set-bijection check
    (schema.evidence_retention.keys) fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    table_path = v35_dir / "tables" / "evidence-retention.yaml"
    text = table_path.read_text(encoding="utf-8").rstrip() + "\n"
    text += (
        "  fixture-bogus-tier:\n"
        "    retention_class: commit\n"
        "    warn_kb: 32\n"
        "    hard_kb: 128\n"
        "    keep_days: 30\n"
        "    publication_safe: true\n"
    )
    table_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.evidence_retention.keys" in result.stdout
    assert "fixture-bogus-tier" in result.stdout


def test_fixture_evidence_retention_missing_key_exits_three(
    tmp_path: Path,
) -> None:
    """Drop a row from retention.<key> in evidence-retention.yaml so the
    enum has a tier the table lacks. The set-bijection check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    table_path = v35_dir / "tables" / "evidence-retention.yaml"
    # Strip the entire `unit-test-with-prod-import:` block (the row plus
    # its five indented attribute lines).
    text = _strip_yaml_block_for_key(
        table_path.read_text(encoding="utf-8"),
        "  unit-test-with-prod-import:",
    )
    table_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.evidence_retention.keys" in result.stdout
    assert "unit-test-with-prod-import" in result.stdout


def test_fixture_evidence_retention_bad_retention_class_exits_three(
    tmp_path: Path,
) -> None:
    """Mutate one row's retention_class to a value outside the canonical
    closed set {commit, local-only, hash-only, redacted-summary,
    external-artifact}. The retention-class closed-set check fires.

    A new retention class would require a coordinated table+schema+R39
    update; the validator catches half-finished migrations by refusing
    unknown class tokens."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    table_path = v35_dir / "tables" / "evidence-retention.yaml"
    text = table_path.read_text(encoding="utf-8")
    text = text.replace(
        "  unit-test-with-prod-import:\n    retention_class: commit\n",
        "  unit-test-with-prod-import:\n    retention_class: fixture-bogus-class\n",
        1,
    )
    table_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.evidence_retention.retention_class.closed_set"
        in result.stdout
    )
    assert "fixture-bogus-class" in result.stdout


def test_fixture_evidence_retention_warn_gt_hard_exits_three(
    tmp_path: Path,
) -> None:
    """Set warn_kb > hard_kb for one row. The size-threshold sanity check
    fires (the soft warn would otherwise fire after the hard FAIL, which
    is a configuration bug)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    table_path = v35_dir / "tables" / "evidence-retention.yaml"
    text = table_path.read_text(encoding="utf-8")
    # Replace just the unit-test-with-prod-import block: warn 32 / hard 128
    # -> warn 9999 / hard 128 so warn > hard for that single row.
    text = text.replace(
        "  unit-test-with-prod-import:\n"
        "    retention_class: commit\n"
        "    warn_kb: 32\n"
        "    hard_kb: 128\n",
        "  unit-test-with-prod-import:\n"
        "    retention_class: commit\n"
        "    warn_kb: 9999\n"
        "    hard_kb: 128\n",
        1,
    )
    table_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.evidence_retention.size_thresholds.sanity"
        in result.stdout
    )
    assert "unit-test-with-prod-import" in result.stdout


def test_fixture_evidence_retention_no_publication_safe_exits_three(
    tmp_path: Path,
) -> None:
    """Flip every publication_safe: true to false in evidence-retention.yaml.
    The kit cannot ship if zero tiers are publishable -- the
    publication-safe-existence check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    table_path = v35_dir / "tables" / "evidence-retention.yaml"
    text = table_path.read_text(encoding="utf-8")
    text = text.replace("publication_safe: true", "publication_safe: false")
    table_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.evidence_retention.publication_safe.exists"
        in result.stdout
    )


def test_fixture_retention_claim_schema_class_enum_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop one of the canonical retention classes from
    retention-claim.schema.json's properties.per_artifact.items.
    properties.retention_class.enum. The schema-vs-canonical-class-set
    check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "retention-claim.schema.json"
    schema = load_json(schema_path)
    rc_enum = (
        schema["properties"]["per_artifact"]["items"]
        ["properties"]["retention_class"]["enum"]
    )
    if "redacted-summary" in rc_enum:
        rc_enum.remove("redacted-summary")
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.retention_claim.retention_class.enum" in result.stdout
    )
    assert "redacted-summary" in result.stdout


def test_fixture_retention_claim_schema_digest_required_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop `redacted_count` from retention-claim.schema.json's
    properties.digest_summary.required list. The digest-required
    set-equality check fires (a missing required key would mean a PR
    body could omit a count and the schema validation would not
    notice -- exactly the silent-loosening the parity check guards
    against)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "retention-claim.schema.json"
    schema = load_json(schema_path)
    digest_required = schema["properties"]["digest_summary"]["required"]
    if "redacted_count" in digest_required:
        digest_required.remove("redacted_count")
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.retention_claim.digest_summary.required" in result.stdout
    )
    assert "redacted_count" in result.stdout


def test_fixture_evidence_retention_artifacts_missing_skip_silently(
    tmp_path: Path,
) -> None:
    """Pre-#50 v3.5 trees that lack the two core retention artifacts must
    trigger the parity validator's silent-skip path (back-compat). Delete
    each #50-introduced standalone artifact and assert NO
    ``schema.evidence_retention`` or ``schema.retention_claim`` check ids
    appear in the report.

    Note: this test does NOT assert exit-0. Other parity validators may
    still surface unrelated drift (the test is scoped to the parity
    validator under test). Mirrors
    ``test_fixture_insecure_flag_artifacts_missing_skip_silently``."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)

    # Remove the two core #50 standalone artifacts (back-compat skip
    # condition is "either of these missing").
    for relpath in [
        "tables/evidence-retention.yaml",
        "schemas/retention-claim.schema.json",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    # The parity validator under test must produce zero output of its
    # own. Other validators in the same run may still surface findings;
    # the assertion here is scoped to the #50 parity check ids.
    assert "schema.evidence_retention" not in result.stdout
    assert "schema.retention_claim" not in result.stdout


# ===========================================================================
# Issue #10 -- platform/model-adapter contract parity tests.
#
# Seven planted-drift fixtures + one skip-on-missing back-compat test
# exercise validate_platform_profile_parity()'s five cross-checks:
#
#   (i)   platform-names.txt vs schema platform_name.enum
#   (ii)  capability-flags.txt vs schema capabilities.required
#   (iii) capability-states.txt vs schema capabilities.patternProperties[*].enum
#   (iv)  review-separation-kinds.txt non-empty + kebab-case pattern
#   (v)   schema allOf if/then clause for degraded_mode requires reason
#
# Mirrors the test_fixture_evidence_retention_*_exits_three pattern.
# ===========================================================================


def test_fixture_platform_names_enum_extra_value_exits_three(
    tmp_path: Path,
) -> None:
    """Append a name to enums/platform-names.txt that is NOT in
    model-adapter-contract.schema.json's platform_name.enum. The
    set-equality check (schema.platform_profile.platform_name.enum)
    fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "platform-names.txt"
    text = enum_path.read_text(encoding="utf-8").rstrip() + "\nnewplatform\n"
    enum_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.platform_profile.platform_name.enum" in result.stdout
    assert "newplatform" in result.stdout


def test_fixture_platform_names_schema_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Drop one of the canonical platform names from
    model-adapter-contract.schema.json's platform_name.enum. The
    set-equality check fires from the schema side."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "model-adapter-contract.schema.json"
    schema = load_json(schema_path)
    platform_enum = schema["properties"]["platform_name"]["enum"]
    if "gemini" in platform_enum:
        platform_enum.remove("gemini")
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert "schema.platform_profile.platform_name.enum" in result.stdout
    assert "gemini" in result.stdout


def test_fixture_capability_flags_enum_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Append a flag to enums/capability-flags.txt that is NOT in the
    schema's capabilities.required list. The capabilities.required
    set-equality check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "capability-flags.txt"
    text = enum_path.read_text(encoding="utf-8").rstrip() + "\nnew_flag\n"
    enum_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.platform_profile.capabilities.required" in result.stdout
    )
    assert "new_flag" in result.stdout


def test_fixture_capability_states_schema_enum_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Add a value to one of model-adapter-contract.schema.json's
    capabilities.properties[<key>].enum lists that is NOT in
    capability-states.txt. The capability-states set-equality check
    fires from the schema side. (Schema migrated from patternProperties
    to explicit per-property enums to keep additionalProperties:false
    enforceable; the enum union is what the drift check now reads.)"""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "model-adapter-contract.schema.json"
    schema = load_json(schema_path)
    sub_props = schema["properties"]["capabilities"]["properties"]
    # Mutate the first capability's enum.
    first_key = next(iter(sub_props))
    sub_props[first_key]["enum"] = list(sub_props[first_key]["enum"]) + ["maybe"]
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.platform_profile.capabilities.states.enum" in result.stdout
    )
    assert "maybe" in result.stdout


def test_fixture_review_separation_kinds_empty_exits_three(
    tmp_path: Path,
) -> None:
    """Empty review-separation-kinds.txt (only a header comment, no
    identifiers). R40 cannot validate any value when the closed set is
    empty; the empty-enum check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "review-separation-kinds.txt"
    enum_path.write_text(
        "# review-separation-kinds.txt\n# (intentionally empty)\n",
        encoding="utf-8",
    )

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.platform_profile.review_separation_kinds.empty"
        in result.stdout
    )


def test_fixture_review_separation_kinds_bad_pattern_exits_three(
    tmp_path: Path,
) -> None:
    """Add an UPPER_CASE_NAME to review-separation-kinds.txt. The values
    appear verbatim in PR-body lines and must be string-stable kebab-
    case; the pattern-mismatch check fires."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "review-separation-kinds.txt"
    text = enum_path.read_text(encoding="utf-8").rstrip() + (
        "\nUPPERCASE_KIND\n"
    )
    enum_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    # The simple-enum parser already enforces kebab-case at the line
    # level (EXIT_MALFORMED_ARTIFACT == 4). That preempts the parity
    # check (EXIT_SCHEMA_ENUM == 3). Both exit codes are acceptable;
    # the user-visible signal is the error string mentioning the bad
    # token.
    assert result.returncode in (3, 4), result.stdout + result.stderr
    assert "UPPERCASE_KIND" in result.stdout


def test_fixture_degraded_reason_clause_dropped_exits_three(
    tmp_path: Path,
) -> None:
    """Drop the `allOf` clause from model-adapter-contract.schema.json
    so degraded_mode=true could ship without a degraded_reason. The
    degraded_mode.requires_reason check fires (the L13 close)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "model-adapter-contract.schema.json"
    schema = load_json(schema_path)
    if "allOf" in schema:
        del schema["allOf"]
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.platform_profile.degraded_mode.requires_reason"
        in result.stdout
    )


def test_fixture_platform_profile_artifacts_missing_skip_silently(
    tmp_path: Path,
) -> None:
    """Pre-#10 v3.5 trees that lack the four #10 enum files + schema must
    trigger the parity validator's silent-skip path (back-compat). Delete
    each #10-introduced standalone artifact and assert NO
    ``schema.platform_profile`` check ids appear in the report.

    Note: this test does NOT assert exit-0. Other parity validators may
    still surface unrelated drift (the test is scoped to the parity
    validator under test). Mirrors
    ``test_fixture_evidence_retention_artifacts_missing_skip_silently``.
    """
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)

    for relpath in [
        "enums/platform-names.txt",
        "enums/capability-flags.txt",
        "enums/capability-states.txt",
        "enums/review-separation-kinds.txt",
        "schemas/model-adapter-contract.schema.json",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert "schema.platform_profile" not in result.stdout


# ---------------------------------------------------------------------------
# Issue #19 -- punchlist-status parity drift coverage.
# validate_punchlist_status_parity() cross-checks
# enums/punchlist-status.txt against the `status.enum` arrays in BOTH
# v3.5 schemas (lane-charter and phase-punchlist). One test per schema
# proves the set-equality fires from each side; a third proves the
# back-compat silent-skip path when the #19 artifacts are absent.
# ---------------------------------------------------------------------------


def test_fixture_lane_charter_punchlist_status_enum_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Append a value to lane-charter.schema.json
    $defs.punchlist_item.properties.status.enum that is NOT in
    enums/punchlist-status.txt. The
    schema.lane_charter.punchlist_status_enum set-equality check fires
    from the schema side."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "lane-charter.schema.json"
    schema = load_json(schema_path)
    status_node = (
        schema["$defs"]["punchlist_item"]["properties"]["status"]
    )
    status_node["enum"] = list(status_node["enum"]) + ["almost_done"]
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.lane_charter.punchlist_status_enum" in result.stdout
    )
    assert "almost_done" in result.stdout


def test_fixture_phase_punchlist_status_enum_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Append a value to phase-punchlist.schema.json
    properties.items.items.properties.status.enum that is NOT in
    enums/punchlist-status.txt. The schema.phase_punchlist.status_enum
    set-equality check fires from the schema side."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    schema_path = v35_dir / "schemas" / "phase-punchlist.schema.json"
    schema = load_json(schema_path)
    status_node = (
        schema["properties"]["items"]["items"]["properties"]["status"]
    )
    status_node["enum"] = list(status_node["enum"]) + ["almost_done"]
    write_json(schema_path, schema)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.phase_punchlist.status_enum" in result.stdout
    )
    assert "almost_done" in result.stdout


def test_fixture_punchlist_status_enum_txt_drift_exits_three(
    tmp_path: Path,
) -> None:
    """Append a value to enums/punchlist-status.txt that is NOT in
    either schema's status enum. Both
    schema.lane_charter.punchlist_status_enum AND
    schema.phase_punchlist.status_enum fire from the .txt side because
    the closed set is the source of truth and both schemas now lag it.
    """
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    enum_path = v35_dir / "enums" / "punchlist-status.txt"
    text = enum_path.read_text(encoding="utf-8").rstrip() + "\ndeferred\n"
    enum_path.write_text(text, encoding="utf-8")

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.lane_charter.punchlist_status_enum" in result.stdout
    )
    assert (
        "schema.phase_punchlist.status_enum" in result.stdout
    )
    assert "deferred" in result.stdout


def test_fixture_punchlist_status_artifacts_missing_skip_silently(
    tmp_path: Path,
) -> None:
    """Pre-#19 v3.5 trees that lack the punchlist-status enum file +
    the two new schemas must trigger
    validate_punchlist_status_parity()'s silent-skip path (back-compat).
    Delete each #19-introduced artifact and assert NO
    `schema.lane_charter.punchlist_status_enum` or
    `schema.phase_punchlist.status_enum` check ids appear in the
    report. Mirrors
    test_fixture_platform_profile_artifacts_missing_skip_silently."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)

    for relpath in [
        "enums/punchlist-status.txt",
        "schemas/lane-charter.schema.json",
        "schemas/phase-punchlist.schema.json",
        "schemas/boot-packet.schema.json",
    ]:
        (v35_dir / relpath).unlink(missing_ok=True)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert (
        "schema.lane_charter.punchlist_status_enum" not in result.stdout
    )
    assert (
        "schema.phase_punchlist.status_enum" not in result.stdout
    )


# ---------------------------------------------------------------------------
# v3.7 final HP-D L-4 -- worker_session_event added to
# _REQUIREMENT_ID_PATTERN_SITES. Pre-v3.7-final the tuple omitted this site
# by docstring-explicit design (v3.6 #107 looser superset pattern). v3.6
# #107 tightened the worker-session pattern to the canonical literal, so
# the parity sweep now MUST cover it.
# ---------------------------------------------------------------------------


def _load_validate_v33_module():
    """Load scripts/validate_v33_schema_drift as a module without touching
    the on-disk script (used for in-process introspection of module-level
    constants like the parity-site tuple)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_bhs_validate_v33_schema_drift_introspection",
        SCRIPT,
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_requirement_id_pattern_sites_includes_worker_session_event() -> None:
    """v3.7 final HP-D L-4 -- regression: keep worker_session_event in the
    parity sweep. A future regression that drops the site is silent
    drift coverage loss; this test pins the inclusion explicitly.
    """
    module = _load_validate_v33_module()
    sites = module._REQUIREMENT_ID_PATTERN_SITES
    schema_keys = {site[0] for site in sites}
    assert "worker_session_event" in schema_keys, (
        "v3.7 final HP-D L-4 expects worker_session_event to be a member "
        f"of _REQUIREMENT_ID_PATTERN_SITES; got {sorted(schema_keys)}"
    )
    # Also pin the structural shape so the entry remains usable by the
    # parity hook (schema_key, rel_path, path_tuple).
    ws_entries = [s for s in sites if s[0] == "worker_session_event"]
    assert len(ws_entries) == 1
    schema_key, rel_path, path_parts = ws_entries[0]
    assert rel_path == "schemas/worker-session-event.schema.json"
    assert path_parts == ("properties", "requirement_id", "pattern")


def test_fixture_worker_session_event_requirement_id_pattern_drift_exits_three(
    tmp_path: Path,
) -> None:
    """v3.7 final HP-D L-4 -- planted-drift coverage for the new site.

    Mutate worker-session-event.schema.json properties.requirement_id.pattern
    to a non-canonical regex and assert the drift validator surfaces the
    new check id (schema.requirement_id_format.worker_session_event.pattern)
    at exit-class 3 (schema_vs_enum). Mirrors the
    test_fixture_*_pattern_drift_exits_three pattern used by the existing
    four parity sites.
    """
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)

    schema_path = v35_dir / "schemas" / "worker-session-event.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    # Plant a non-canonical (looser, lowercase-permitting) regex on the
    # top-level requirement_id pattern.
    schema["properties"]["requirement_id"]["pattern"] = (
        r"^R-[a-zA-Z0-9-]+-\d+(\.\d+)*$"
    )
    schema_path.write_text(
        json.dumps(schema, indent=2) + "\n", encoding="utf-8"
    )

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)

    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.requirement_id_format.worker_session_event.pattern"
        in result.stdout
    )


# ---------------------------------------------------------------------------
# v3.7 final HP-D L-13 -- drift-error-message path-staleness fix. After
# v3.7 Lane 1 file-split, the live R40d parity probe loads from
# scripts/validate_pr_brutal_honesty/_shared.py (with fallback to the
# legacy single-file shim). The error message MUST name the file the
# probe actually loaded from, not a hardcoded legacy path.
# ---------------------------------------------------------------------------


def test_r40_production_tier_error_message_names_loaded_validator_path(
    tmp_path: Path,
) -> None:
    """v3.7 final HP-D L-13 -- verify the parity hook's error messages
    reference the file the probe actually loaded (either the v3.7
    package _shared.py path OR the legacy single-file shim path),
    parameterized on the live validator_path, not the hardcoded legacy
    literal.

    The test plants R40d drift (renames `runtime-production-trace` to
    `production-runtime-trace` in evidence-tiers.txt without updating
    R40_PRODUCTION_TIER_SET) and asserts the error message names the
    package-path string (since v3.7's file-split has shipped on this
    branch) and does NOT name the legacy single-file path in the
    frozenset-vs-enum diagnostic line.
    """
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)

    # Plant the rename on every surface that mirrors the tier so the
    # parity hooks downstream of R40d stay quiet and our assertion
    # isolates the R40 check id. Mirrors the test_r40_production_tier
    # _drift_exits_three plant in test_v33_schema_drift_parity_cluster_f.
    enum_path = v35_dir / "enums" / "evidence-tiers.txt"
    text = enum_path.read_text(encoding="utf-8")
    text = text.replace(
        "runtime-production-trace\n",
        "production-runtime-trace\n",
    )
    enum_path.write_text(text, encoding="utf-8")

    def _rename_in_file(path: Path) -> None:
        if not path.exists():
            return
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "runtime-production-trace",
                "production-runtime-trace",
            ),
            encoding="utf-8",
        )

    for relpath in [
        "tables/evidence-tier-scoring-caps.yaml",
        "tables/tier-to-coverage-state.yaml",
        "tables/evidence-retention.yaml",
        "tables/promotion-paths.yaml",
        "schemas/evidence-claim.schema.json",
        "schemas/gate-output.schema.json",
        "schemas/lane-history.schema.json",
        "schemas/research-source-ledger.schema.json",
    ]:
        _rename_in_file(v35_dir / relpath)

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)
    assert result.returncode == 3, result.stdout + result.stderr

    # Locate the R40 frozenset-vs-enum line in the report and verify it
    # names the live probe target. Since v3.7's file-split lives in
    # this tree, the probe should have loaded
    # scripts/validate_pr_brutal_honesty/_shared.py.
    frozenset_lines = [
        line for line in result.stdout.splitlines()
        if "schema.r40_production_tier.frozenset_vs_enum" in line
    ]
    assert frozenset_lines, (
        "expected at least one r40_production_tier.frozenset_vs_enum "
        f"diagnostic line; got stdout:\n{result.stdout}"
    )
    diagnostic = "\n".join(frozenset_lines)
    # The package-path file is the live probe target on v3.7+.
    assert "validate_pr_brutal_honesty/_shared.py" in diagnostic, (
        "v3.7 final HP-D L-13 expects the error to name the file the "
        "probe loaded (validate_pr_brutal_honesty/_shared.py); got:\n"
        f"{diagnostic}"
    )
    # Cross-check that the legacy hardcoded path is NOT what's reported
    # as the offending file in the diagnostic message body. (The path
    # may appear elsewhere as a related artifact path; we only care
    # about the message-body string.)
    # Extract the message portion (after the leading bracketed check id +
    # artifact-path bracket).
    for line in frozenset_lines:
        # Locate the closing ']' of the artifact-path bracket and inspect
        # what follows -- that is the message body the operator sees.
        artifact_close = line.rfind("]")
        if artifact_close < 0:
            continue
        message_tail = line[artifact_close + 1 :]
        assert "validate_pr_brutal_honesty.py R40_PRODUCTION_TIER" not in (
            message_tail
        ), (
            "v3.7 final HP-D L-13 expects the message body to NOT carry "
            "the stale 'scripts/validate_pr_brutal_honesty.py' literal "
            "when the probe loaded from the package path; got message "
            f"body: {message_tail!r}"
        )


# ---------------------------------------------------------------------------
# v3.7 final HP-D I-7 -- evidence_tier enum list-ordering invariant
# migrated from the worker-session-event interim test into a drift-parity
# hook. The interim test stays as a redundant in-schema guard (see
# tests/test_worker_session_event_schema.py); the new hook below adds the
# system-level guarantee.
# ---------------------------------------------------------------------------


def test_evidence_tier_enum_ordering_clean_path_silent(
    tmp_path: Path,
) -> None:
    """v3.7 final HP-D I-7 -- clean-path assertion: the v3.5 tree
    on-disk already has evidence-tiers.txt and the worker-session-event
    schema's evidence_tier enum in matched order; the parity hook MUST
    stay silent on a fresh untouched copy.
    """
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)
    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)
    assert (
        "schema.evidence_tier_enum_ordering"
        not in result.stdout
    ), result.stdout


def test_fixture_evidence_tier_enum_ordering_drift_exits_three(
    tmp_path: Path,
) -> None:
    """v3.7 final HP-D I-7 -- plant an enum-list-ordering drift in the
    worker-session-event schema (swap two adjacent string entries
    relative to evidence-tiers.txt) and assert the new
    validate_evidence_tier_enum_ordering hook surfaces it as
    exit-class 3 (schema_vs_enum)."""
    arch_doc, artifact_dir = make_known_good_fixture(tmp_path)
    v35_dir = copy_v35_tree(tmp_path)

    schema_path = v35_dir / "schemas" / "worker-session-event.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    enum_list = schema["properties"]["evidence_tier"]["enum"]
    # Find the first two adjacent string entries (the inline schema enum
    # also includes a `null` entry per the worker-session contract).
    string_indices = [
        i for i, v in enumerate(enum_list) if isinstance(v, str)
    ]
    assert len(string_indices) >= 2, "schema must have >=2 string tiers"
    i, j = string_indices[0], string_indices[1]
    enum_list[i], enum_list[j] = enum_list[j], enum_list[i]
    schema["properties"]["evidence_tier"]["enum"] = enum_list
    schema_path.write_text(
        json.dumps(schema, indent=2) + "\n", encoding="utf-8"
    )

    result = run_validator(arch_doc, artifact_dir, v35_artifact_dir=v35_dir)
    assert result.returncode == 3, result.stdout + result.stderr
    assert (
        "schema.evidence_tier_enum_ordering" in result.stdout
    ), result.stdout
