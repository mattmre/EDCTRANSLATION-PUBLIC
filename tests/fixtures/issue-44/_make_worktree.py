"""tests/fixtures/issue-44/_make_worktree.py -- build a tiny fixture worktree.

Used by tests/test_issue_44_ingest_worker_session.py to reconcile
clean-session.jsonl against a real git repo. The repo is created in a
caller-supplied tmp dir (NOT committed to the kit) so each test gets a
fresh, hermetic worktree.

Usage (from a test):

    from tests.fixtures.issue_44._make_worktree import (
        build_fixture_worktree,
    )

    wt = build_fixture_worktree(tmp_path)
    # wt is a pathlib.Path to the new worktree; the SHA of the latest
    # commit is wt_sha = wt.joinpath('.last-sha').read_text().strip().

The build creates two commits with deterministic content (so the SHAs
are stable across runs of this script in the same machine; they will
differ across machines because git's SHA depends on the committer
identity and timestamps embedded in the commit object). For tests that
need to reference a SHA, the helper writes the SHA(s) of the created
commit(s) to `<wt>/.last-sha` and `<wt>/.first-sha` so the test can
read them back without recomputing.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


def _git(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    """Run git with deterministic-ish env (committer identity)."""
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "BHS Issue 44 Fixture")
    env.setdefault("GIT_AUTHOR_EMAIL", "fixture@brutal-honesty-kit.test")
    env.setdefault("GIT_COMMITTER_NAME", "BHS Issue 44 Fixture")
    env.setdefault(
        "GIT_COMMITTER_EMAIL", "fixture@brutal-honesty-kit.test"
    )
    env.setdefault("GIT_AUTHOR_DATE", "2026-05-13T12:00:00+00:00")
    env.setdefault("GIT_COMMITTER_DATE", "2026-05-13T12:00:00+00:00")
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )


def build_fixture_worktree(parent: Path) -> Path:
    """Build a fresh fixture worktree under parent and return its path.

    The worktree contains two commits:
      * commit 1 ("first"): adds tests/fixtures/issue-44/seed.txt.
      * commit 2 ("second"): modifies tests/fixtures/issue-44/seed.txt
        AND adds out/worker-session-results.jsonl.

    The SHAs are written to <wt>/.first-sha and <wt>/.last-sha so tests
    can reference them deterministically without having to parse `git
    log`. Both files are git-untracked (the worktree itself is dirty in
    that sense; tests that exercise cleanliness_check get a known
    untracked-file list)."""
    wt = parent / "worktree"
    wt.mkdir(parents=True, exist_ok=True)
    _git("init", "-q", cwd=wt)
    _git("config", "user.email", "fixture@brutal-honesty-kit.test", cwd=wt)
    _git("config", "user.name", "BHS Issue 44 Fixture", cwd=wt)

    # Commit 1.
    seed = wt / "tests" / "fixtures" / "issue-44" / "seed.txt"
    seed.parent.mkdir(parents=True, exist_ok=True)
    seed.write_text("first commit seed\n", encoding="utf-8")
    _git("add", "tests/fixtures/issue-44/seed.txt", cwd=wt)
    _git("commit", "-m", "first commit", cwd=wt)
    first_sha = _git(
        "rev-parse", "HEAD", cwd=wt
    ).stdout.strip()

    # Commit 2.
    seed.write_text(
        "first commit seed\nsecond commit edit\n", encoding="utf-8"
    )
    out_dir = wt / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_jsonl = out_dir / "worker-session-results.jsonl"
    out_jsonl.write_text(
        '{"schema_version":"1.0","session_id":"ws-fixture",'
        '"event_id":"evt-0001","ts":"2026-05-13T12:00:00Z",'
        '"kind":"worker_started",'
        '"payload":{"task":"fixture","plan_ref":"plans/issue-44.md"}}\n',
        encoding="utf-8",
    )
    _git(
        "add",
        "tests/fixtures/issue-44/seed.txt",
        "out/worker-session-results.jsonl",
        cwd=wt,
    )
    _git("commit", "-m", "second commit", cwd=wt)
    last_sha = _git(
        "rev-parse", "HEAD", cwd=wt
    ).stdout.strip()

    (wt / ".first-sha").write_text(first_sha + "\n", encoding="utf-8")
    (wt / ".last-sha").write_text(last_sha + "\n", encoding="utf-8")
    return wt


if __name__ == "__main__":
    import sys

    target = (
        Path(sys.argv[1]).resolve() if len(sys.argv) > 1
        else Path.cwd() / "_fixture_wt"
    )
    target.mkdir(parents=True, exist_ok=True)
    wt = build_fixture_worktree(target)
    print(f"Built fixture worktree at {wt}")
    print(f"  first-sha: {(wt / '.first-sha').read_text().strip()}")
    print(f"  last-sha:  {(wt / '.last-sha').read_text().strip()}")
