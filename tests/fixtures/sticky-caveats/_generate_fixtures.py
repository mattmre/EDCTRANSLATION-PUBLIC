#!/usr/bin/env python3
"""Regenerate the sticky-caveats fixtures used by tests/test_validate_sticky_caveats.py
and tests/test_sticky_caveats.py.

Run from the v3.5 worktree root:
    python tests/fixtures/sticky-caveats/_generate_fixtures.py

The fixtures are committed; regenerate only when intentionally rotating them.
Each fixture exercises one cross-PR progression scenario from issue #11.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from sticky_caveats_append import (  # noqa: E402
    append_record,
    build_record,
    fingerprint_of,
)


def make_two_pr_progression(out_path: Path) -> None:
    """PR1 caveat_open + PR2 caveat_promote_sticky for the same fingerprint."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()
    text = "L8: not a deployed API"
    rec1 = build_record(
        text=text,
        kind="caveat_open",
        pr_ref="branch:pr-1",
        owner=None,
        attempt_ref=None,
        review_ref=None,
        impossibility_ref=None,
        state_after="disclosed",
        occurrence_count=1,
        ts="2026-05-01T10:00:00.000Z",
    )
    append_record(out_path, rec1)
    rec2 = build_record(
        text=text,
        kind="caveat_promote_sticky",
        pr_ref="branch:pr-2",
        owner="carol",
        attempt_ref=None,
        review_ref=None,
        impossibility_ref=None,
        state_after="sticky",
        occurrence_count=2,
        ts="2026-05-02T10:00:00.000Z",
    )
    append_record(out_path, rec2)
    print(f"wrote {out_path}")


def make_four_pr_progression(out_path: Path) -> None:
    """Full progression: open, promote, attempt_required, review_required."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()
    text = "L9: documentation claims feature ships, code does not"
    seq = [
        # (kind, pr_ref, owner, attempt_ref, review_ref,
        #  impossibility_ref, state_after, count, ts)
        ("caveat_open", "branch:pr-1", None, None, None, None,
         "disclosed", 1, "2026-05-01T10:00:00.000Z"),
        ("caveat_promote_sticky", "branch:pr-2", "dana", None, None, None,
         "sticky", 2, "2026-05-02T10:00:00.000Z"),
        ("caveat_recur", "branch:pr-3", "dana", None, None, None,
         "attempt_required", 3, "2026-05-03T10:00:00.000Z"),
        ("caveat_attempt_recorded", "branch:pr-3", "dana",
         "branch:fix-attempt-1", None, None,
         "attempt_required", 3, "2026-05-03T10:30:00.000Z"),
        ("caveat_recur", "branch:pr-4", "dana", None, None, None,
         "review_required", 4, "2026-05-04T10:00:00.000Z"),
        ("caveat_review_recorded", "branch:pr-4", "dana", None,
         "docs/reviews/dana-1.md", None,
         "review_required", 4, "2026-05-04T10:30:00.000Z"),
    ]
    for (kind, pr_ref, owner, attempt_ref, review_ref,
         impossibility_ref, state_after, count, ts) in seq:
        rec = build_record(
            text=text,
            kind=kind,
            pr_ref=pr_ref,
            owner=owner,
            attempt_ref=attempt_ref,
            review_ref=review_ref,
            impossibility_ref=impossibility_ref,
            state_after=state_after,
            occurrence_count=count,
            ts=ts,
        )
        append_record(out_path, rec)
    print(f"wrote {out_path}")


def make_different_wording_same_fingerprint(out_path: Path) -> None:
    """Three caveats with different surface wording collapse to one fingerprint."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()
    # All three variants canonicalize to the single token "not_deployed"
    # via the synonym table (longest-first), so the SHA-256 fingerprint
    # collapses regardless of surface wording or lie-taxonomy lane.
    # NOTE: strip_leading_label requires the `LN (...):` form with parens —
    # the "L8: ..." form leaves "l8" in the canonical text, so all variants
    # use the parenthesized form.
    variants = [
        "L8 (untested production path): not a deployed API",
        "L8 (untested): no deployment yet",
        "L8 (untested production path, integration variant): not deployed",
    ]
    print("  variant fingerprints:")
    fps = [fingerprint_of(v) for v in variants]
    for v, fp in zip(variants, fps):
        print(f"    {fp[:8]}  {v[:60]}")
    if len(set(fps)) != 1:
        raise SystemExit(
            "fixture-builder error: variants do not collapse to one "
            "fingerprint; canonicalizer or synonym table changed."
        )
    seq = [
        ("caveat_open", variants[0], "branch:pr-1", None, None,
         "disclosed", 1, "2026-05-01T10:00:00.000Z"),
        ("caveat_promote_sticky", variants[1], "branch:pr-2", "eve", None,
         "sticky", 2, "2026-05-02T10:00:00.000Z"),
        ("caveat_recur", variants[2], "branch:pr-3", "eve", None,
         "attempt_required", 3, "2026-05-03T10:00:00.000Z"),
        ("caveat_attempt_recorded", variants[2], "branch:pr-3", "eve",
         "branch:fix-eve-1",
         "attempt_required", 3, "2026-05-03T10:30:00.000Z"),
    ]
    for (kind, text, pr_ref, owner, attempt_ref,
         state_after, count, ts) in seq:
        rec = build_record(
            text=text,
            kind=kind,
            pr_ref=pr_ref,
            owner=owner,
            attempt_ref=attempt_ref,
            review_ref=None,
            impossibility_ref=None,
            state_after=state_after,
            occurrence_count=count,
            ts=ts,
        )
        append_record(out_path, rec)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    make_two_pr_progression(here / "two_pr_progression.jsonl")
    make_four_pr_progression(here / "four_pr_progression.jsonl")
    make_different_wording_same_fingerprint(
        here / "different_wording_same_fingerprint.jsonl"
    )
