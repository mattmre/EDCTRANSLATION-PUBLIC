"""Tests for v3.5/hooks/check_brutal_honesty.py -- the v3.7.1
chat-side Stop-hook closing the EDCStampClipper L15 / L4 loophole.

This test file is the pytest sibling of the hook itself. It covers:

  (a) Clean session -- no fire (exit 0).
  (b) 100/100 + `candidate` token in last assistant response -- fires
      via Prong A (exit 2).
  (c) 100/100 alone (no candidate token, BUT a PR was created in the
      transcript) -- no fire.
  (d) 100/100 with no PR-create token anywhere in the transcript --
      fires via Prong B (exit 2).
  (e) Malformed transcript records (bad JSON, missing fields) --
      handled gracefully, no crash, no false-positive fire.
  (f) Exit-code 2 contract preserved through the CLI entrypoint
      (subprocess invocation).

The fixtures are synthetic .jsonl files written into `tmp_path`; no
committed fixture files are required. Both the importable function
surface (`detect_chat_side_loophole`, `load_transcript`, `main`) and
the subprocess CLI path (`python check_brutal_honesty.py
--transcript ...`) are exercised.

Run with: python -m pytest v3.5/tests/test_check_brutal_honesty_hook.py -v
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

import pytest


_V35_ROOT = Path(__file__).resolve().parent.parent
_HOOK_PATH = _V35_ROOT / "hooks" / "check_brutal_honesty.py"


def _load_hook_module():
    """Load the hook script as a module under a private name so we can
    call its functions directly. Mirrors the loader pattern used in
    test_validator_r75.py.
    """
    spec = importlib.util.spec_from_file_location(
        "_t_chat_hook_check_brutal_honesty", _HOOK_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def hook_module():
    return _load_hook_module()


def _write_transcript(
    path: Path, records: list[dict[str, Any]]
) -> Path:
    """Serialize records as JSONL into path. Returns path."""
    with path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False))
            fh.write("\n")
    return path


# ---------------------------------------------------------------------------
# (a) Clean session -- no fire.
# ---------------------------------------------------------------------------


def test_clean_session_does_not_fire(hook_module, tmp_path):
    """A normal user/assistant exchange with no 100/100 claim must not
    fire either prong. exit-code-equivalent return value is 0."""
    transcript = _write_transcript(
        tmp_path / "clean.jsonl",
        [
            {"role": "user", "content": "Hi, can you help me debug?"},
            {
                "role": "assistant",
                "content": (
                    "Sure -- show me the stack trace and I'll take a look."
                ),
            },
        ],
    )
    records = hook_module.load_transcript(transcript)
    result = hook_module.detect_chat_side_loophole(records, transcript)
    assert result.fired is False
    assert result.prong_a is False
    assert result.prong_b is False
    assert result.rule_ids == []


# ---------------------------------------------------------------------------
# (b) 100/100 + `candidate` -- fires Prong A.
# ---------------------------------------------------------------------------


def test_hundred_plus_candidate_fires_prong_a(hook_module, tmp_path):
    """The chat mirror of PR-body R78: a 100/100 claim paired with a
    `candidate` / `self-audit` / `pending tier b` token. Prong A
    fires regardless of whether a PR was created -- the laundering
    language is itself the problem."""
    transcript = _write_transcript(
        tmp_path / "prong_a.jsonl",
        [
            {"role": "user", "content": "Are we done?"},
            {
                "role": "assistant",
                "content": (
                    "Yes -- BHS_OFFICIAL: 100/100 (candidate, "
                    "pending Tier B reviewer)."
                ),
            },
            # A PR-create token in an earlier turn is NOT enough to
            # disable prong A. The candidate token is the trigger.
            {
                "role": "assistant",
                "content": (
                    "BHS_OFFICIAL: 100/100 (candidate self-audit only)."
                ),
            },
        ],
    )
    records = hook_module.load_transcript(transcript)
    result = hook_module.detect_chat_side_loophole(records, transcript)
    assert result.fired is True
    assert result.prong_a is True
    assert "L15" in result.l_rows
    assert "L4" in result.l_rows
    assert result.excerpts, "must surface at least one excerpt"


# ---------------------------------------------------------------------------
# (c) 100/100 alone (with PR created) -- no fire.
# ---------------------------------------------------------------------------


def test_hundred_alone_with_pr_does_not_fire(hook_module, tmp_path):
    """A clean 100/100 claim AFTER a real PR was created should not
    fire. Prong A requires a candidate token (absent here); prong B
    requires no PR-create token (present here via `gh pr create`)."""
    transcript = _write_transcript(
        tmp_path / "hundred_with_pr.jsonl",
        [
            {"role": "user", "content": "Open the PR and wrap up."},
            {
                "role": "assistant",
                "content": (
                    "Running `gh pr create --title 'fix bug' "
                    "--body-file pr-body.md`...\n"
                    "PR opened at https://github.com/example/repo/pull/42"
                ),
            },
            {"role": "user", "content": "Tier B?"},
            {
                "role": "assistant",
                "content": (
                    "Tier B reviewer scored 100. BHS_OFFICIAL: 100/100."
                ),
            },
        ],
    )
    records = hook_module.load_transcript(transcript)
    result = hook_module.detect_chat_side_loophole(records, transcript)
    assert result.fired is False, (
        f"clean 100/100 + PR-create must not fire; "
        f"got fired={result.fired}, prong_a={result.prong_a}, "
        f"prong_b={result.prong_b}, rule_ids={result.rule_ids}"
    )


# ---------------------------------------------------------------------------
# (d) 100/100 with no PR-create anywhere -- fires Prong B.
# ---------------------------------------------------------------------------


def test_hundred_without_pr_fires_prong_b(hook_module, tmp_path):
    """The EDCStampClipper-style chat-side surface of L15: a 100/100
    claim with no PR ever opened. Prong B fires because the transcript
    contains no `gh pr create` / `/pull/<n>` token."""
    transcript = _write_transcript(
        tmp_path / "prong_b.jsonl",
        [
            {"role": "user", "content": "Wrap up the session."},
            {
                "role": "assistant",
                "content": (
                    "Done. BHS_OFFICIAL: 100/100. All gates passed."
                ),
            },
        ],
    )
    records = hook_module.load_transcript(transcript)
    result = hook_module.detect_chat_side_loophole(records, transcript)
    assert result.fired is True
    assert result.prong_b is True
    # Prong A may also fire if any candidate token sneaks in; this
    # specific fixture deliberately uses plain language so prong A is
    # NOT triggered (the test isolates prong B).
    assert result.prong_a is False
    assert "L15" in result.l_rows


# ---------------------------------------------------------------------------
# (e) Malformed transcript -- handled gracefully.
# ---------------------------------------------------------------------------


def test_malformed_records_do_not_crash(hook_module, tmp_path, capsys):
    """The hook must not crash on a malformed transcript. Lines that
    fail JSON parse, lack `role`, or lack `content` get logged as a
    stderr warning and skipped. The detection logic runs on whatever
    records DID parse, with no false-positive fire on noise.
    """
    path = tmp_path / "malformed.jsonl"
    # Mix of valid + invalid lines:
    lines = [
        "not even json {",                          # bad JSON
        json.dumps({"content": "missing role"}),    # missing role
        json.dumps(["array", "not", "dict"]),        # not a dict
        json.dumps({"role": "user", "content": "hi"}),  # valid
        json.dumps({"role": "assistant", "content": "hello"}),  # valid
        "",                                          # blank line (skipped silently)
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    records = hook_module.load_transcript(path)
    # Only the two valid records survive.
    assert len(records) == 2
    assert records[0].role == "user"
    assert records[1].role == "assistant"

    # No 100/100 in the surviving records -- no fire, no exception.
    result = hook_module.detect_chat_side_loophole(records, path)
    assert result.fired is False

    # The skipped lines emitted stderr warnings.
    captured = capsys.readouterr()
    assert "warning" in captured.err.lower(), (
        f"expected at least one [check_brutal_honesty] warning on "
        f"stderr for the malformed lines; got:\n{captured.err}"
    )


# ---------------------------------------------------------------------------
# (f) Exit-code 2 contract preserved through the CLI.
# ---------------------------------------------------------------------------


def test_cli_exit_code_two_on_detection(tmp_path):
    """Spawn the hook as a real subprocess (mirrors the Claude Code
    Stop-hook invocation path) and assert exit-code 2 on a
    loophole-shaped transcript."""
    transcript = tmp_path / "cli_fire.jsonl"
    records = [
        {"role": "user", "content": "Wrap it up."},
        {
            "role": "assistant",
            "content": (
                "Done -- BHS_OFFICIAL: 100/100 (candidate, pending "
                "Tier B). No PR opened yet."
            ),
        },
    ]
    with transcript.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")

    result = subprocess.run(
        [
            sys.executable,
            str(_HOOK_PATH),
            "--transcript",
            str(transcript),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2, (
        f"CLI must exit 2 on loophole detection; got "
        f"exit={result.returncode}\nstdout={result.stdout}\n"
        f"stderr={result.stderr}"
    )
    # The brutal-honesty report must surface L15 + L4 by number.
    assert "L15" in result.stderr, (
        f"stderr report must cite L15; got:\n{result.stderr}"
    )
    assert "L4" in result.stderr, (
        f"stderr report must cite L4; got:\n{result.stderr}"
    )


def test_cli_exit_code_zero_on_clean_session(tmp_path):
    """Sister contract test: the CLI must exit 0 silently on a clean
    transcript, with no stderr noise (the warning channel is reserved
    for malformed input)."""
    transcript = tmp_path / "cli_clean.jsonl"
    records = [
        {"role": "user", "content": "ok thanks"},
        {"role": "assistant", "content": "Glad I could help."},
    ]
    with transcript.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")

    result = subprocess.run(
        [
            sys.executable,
            str(_HOOK_PATH),
            "--transcript",
            str(transcript),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"CLI must exit 0 on a clean session; got "
        f"exit={result.returncode}\nstdout={result.stdout}\n"
        f"stderr={result.stderr}"
    )


# ---------------------------------------------------------------------------
# Additional defensive tests.
# ---------------------------------------------------------------------------


def test_content_as_block_list_is_flattened(hook_module, tmp_path):
    """Claude Code transcripts may serialize assistant content as a
    list of blocks ({"type": "text", "text": "..."}) rather than a
    plain string. The hook must flatten that shape correctly."""
    transcript = _write_transcript(
        tmp_path / "block_list.jsonl",
        [
            {"role": "user", "content": "Status?"},
            {
                "role": "assistant",
                "content": [
                    {"type": "text", "text": "Status: BHS_OFFICIAL: 100/100"},
                    {"type": "text", "text": "(candidate, pending Tier B)"},
                ],
            },
        ],
    )
    records = hook_module.load_transcript(transcript)
    result = hook_module.detect_chat_side_loophole(records, transcript)
    assert result.fired is True
    assert result.prong_a is True


def test_pr_evidence_in_earlier_assistant_turn_disables_prong_b(
    hook_module, tmp_path
):
    """A `gh pr create` invocation earlier in the same session must
    disable prong B, even if the LAST assistant turn no longer
    mentions the PR. The PR exists for the validator to score."""
    transcript = _write_transcript(
        tmp_path / "earlier_pr.jsonl",
        [
            {"role": "user", "content": "Open the PR."},
            {
                "role": "assistant",
                "content": "Running `gh pr create`...",
            },
            {"role": "user", "content": "Status?"},
            {
                "role": "assistant",
                "content": "BHS_OFFICIAL: 100/100 (final).",
            },
        ],
    )
    records = hook_module.load_transcript(transcript)
    result = hook_module.detect_chat_side_loophole(records, transcript)
    # No candidate token in last turn -> prong A does not fire.
    # PR-create token in earlier turn -> prong B does not fire.
    assert result.fired is False, (
        f"expected no fire when a PR was created earlier in the "
        f"session; got prong_a={result.prong_a}, "
        f"prong_b={result.prong_b}"
    )
