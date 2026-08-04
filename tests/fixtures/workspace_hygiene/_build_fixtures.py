#!/usr/bin/env python3
"""tests/fixtures/workspace_hygiene/_build_fixtures.py -- generate the
canonical scenario tree for the issue #8 (cluster G 1/3) workspace
hygiene gate.

The canonical Python records are the source of truth; the trees and
JSON summary under `_generated/` are derived. The gate
(`scripts/check_workspace_hygiene.py`) reads each scenario's tree at
runtime and emits a JSONL report that the tests compare against the
expected counts.

Mirrors the issue #43 / #6 / #7 / #41 fixture-builder pattern. Tests'
conftest.py invokes `build_all_fixtures()` once per session.

The build is idempotent: when the on-disk content already matches the
canonical Python records, nothing is written.

Run standalone to regenerate:

    python tests/fixtures/workspace_hygiene/_build_fixtures.py
"""

from __future__ import annotations

import json
import os
import platform
from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent
_GENERATED_DIR = _FIXTURE_DIR / "_generated"


# Helpers used inline in the SCENARIOS list below.
def _todo_lines(n: int) -> bytes:
    """N lines of `todo-debris` (one per line)."""
    return b"\n".join(
        f"# line {i+1}: TODO: rip this out".encode("utf-8")
        for i in range(n)
    ) + b"\n"


def _fixme_lines(n: int) -> bytes:
    return b"\n".join(
        f"# line {i+1}: FIXME: replace this".encode("utf-8")
        for i in range(n)
    ) + b"\n"


def _high_secret() -> bytes:
    # AKIA + 16 [0-9A-Z] -- matches _SECRET_PATTERNS[0]; high-entropy
    # so it is not silently discarded by the entropy filter.
    return b"AKIAJABCDEFGHIJK0123\n"


def _aws_secret_key_line() -> bytes:
    return b"aws_secret_access_key=AbCdEfGhIjKlMnOpQrStUvWxYz0123456789ABCD\n"


def _broken_symlink_marker() -> bytes:
    """Sentinel content for the symlink fixture's tree.json so the
    builder can later recreate the symlink at scenario realisation
    time. The actual symlink is created by build_all_fixtures() when
    the platform supports it.
    """
    return b"target-does-not-exist\n"


# Canonical scenario catalog. Each entry mirrors one row in the plan's
# 16-fixture table. `expected_findings_count` and
# `expected_severity_total` document what the gate MUST emit when run
# against this scenario's tree (using the default config); the tests
# assert against these values.
#
# `tree` maps relative POSIX paths -> bytes. The builder writes each
# entry verbatim and creates parent directories as needed. Symlinks
# are encoded as "__symlink__" sentinel bytes; the builder converts
# those to actual symlinks at write time when the platform allows it,
# and downgrades to a regular file with the sentinel bytes otherwise
# (the test for that fixture skips itself when the platform is
# Windows-non-admin).
SCENARIOS: list[dict] = [
    {
        "name": "clean",
        "expected_findings_count": 0,
        "expected_severity_total": 0,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "src/clean.py": b"def hello():\n    return 'world'\n",
        },
    },
    {
        "name": "single-todo-info",
        "expected_findings_count": 1,
        "expected_severity_total": 1,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "src/with_todo.py": (
                b"# TODO: rip this out before ship\n"
                b"def hello():\n"
                b"    return 'world'\n"
            ),
        },
    },
    {
        "name": "multi-todo-only",
        "expected_findings_count": 10,
        "expected_severity_total": 10,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "src/many_todos.py": _todo_lines(10),
        },
    },
    {
        "name": "single-fixme",
        "expected_findings_count": 1,
        "expected_severity_total": 5,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "src/with_fixme.py": b"# FIXME: replace this\n",
        },
    },
    {
        "name": "temp-files-mixed",
        "expected_findings_count": 4,
        "expected_severity_total": 20,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "module.py.bak": b"old version\n",
            "edit.swp": b"vim swap\n",
            "merge.orig": b"three way merge backup\n",
            "Thumbs.db": b"\x00\x00thumbnails\x00\x00",
        },
    },
    {
        "name": "debug-prints-py-and-js",
        "expected_findings_count": 4,
        "expected_severity_total": 20,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "src/debug.py": (
                b"def f():\n"
                b"    print('hello')\n"
                b"    print(x)\n"
            ),
            "src/debug.js": (
                b"function f() {\n"
                b"    console.log('hello');\n"
                b"    console.debug(x);\n"
                b"}\n"
            ),
        },
    },
    {
        "name": "broken-symlink-single",
        "expected_findings_count": 1,
        "expected_severity_total": 15,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "broken-link": b"__symlink__->no-such-target",
        },
    },
    {
        "name": "misencoded-utf16-file",
        "expected_findings_count": 1,
        "expected_severity_total": 15,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            # UTF-16 BOM + content -- not valid UTF-8.
            "src/utf16.txt": (
                b"\xff\xfeH\x00e\x00l\x00l\x00o\x00\n\x00"
            ),
        },
    },
    {
        "name": "oversized-binary-single",
        "expected_findings_count": 1,
        "expected_severity_total": 40,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            # 12 MB binary blob -- starts with NUL byte so the
            # binary heuristic fires.
            "blob.bin": b"\x00" + (b"x" * (12 * 1024 * 1024 - 1)),
        },
    },
    {
        "name": "secret-shaped-aws-key",
        "expected_findings_count": 1,
        "expected_severity_total": 40,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "src/leaked.py": _high_secret(),
        },
    },
    {
        "name": "borderline-89",
        # 1 HIGH (40) + 4 LOW (4*5=20) + 9*INFO (9*1=9) +
        # 1 MEDIUM (15) + 1 LOW (5) -- total = 40+20+9+15+5 = 89.
        # We construct: 1 secret HIGH (40), 1 broken symlink MEDIUM
        # (15), 5 FIXMEs LOW (5*5=25), 9 TODOs INFO (9*1=9).
        # 40+15+25+9 = 89.
        "expected_findings_count": 16,
        "expected_severity_total": 89,
        "expected_exit_code": 0,
        "r73c_outcome": "PASS",
        "tree": {
            "src/leaked.py": _high_secret(),
            "broken-link": b"__symlink__->no-such-target",
            "src/fixmes.py": _fixme_lines(5),
            "src/todos.py": _todo_lines(9),
        },
    },
    {
        "name": "at-cap-90",
        # 1 HIGH (40) + 1 MEDIUM (15) + 6 LOW (6*5=30) + 5 INFO
        # (5*1=5). Total = 40+15+30+5 = 90.
        "expected_findings_count": 13,
        "expected_severity_total": 90,
        "expected_exit_code": 0,
        "r73c_outcome": "WARN",
        "tree": {
            "src/leaked.py": _high_secret(),
            "broken-link": b"__symlink__->no-such-target",
            "src/fixmes.py": _fixme_lines(6),
            "src/todos.py": _todo_lines(5),
        },
    },
    {
        "name": "over-cap-three-high",
        # 3 oversized-binary @ 40 each = 120.
        "expected_findings_count": 3,
        "expected_severity_total": 120,
        "expected_exit_code": 0,
        "r73c_outcome": "FAIL",
        "tree": {
            "blob1.bin": b"\x00" + (b"x" * (12 * 1024 * 1024 - 1)),
            "blob2.bin": b"\x00" + (b"y" * (12 * 1024 * 1024 - 1)),
            "blob3.bin": b"\x00" + (b"z" * (12 * 1024 * 1024 - 1)),
        },
    },
    {
        "name": "over-cap-secret-leak",
        # 1 SECRET (40) + 4 MEDIUM. We use 4 broken symlinks @ 15 each
        # = 60. 40+60 = 100.
        "expected_findings_count": 5,
        "expected_severity_total": 100,
        "expected_exit_code": 0,
        "r73c_outcome": "FAIL",
        "tree": {
            "src/leaked.py": _high_secret(),
            "broken1": b"__symlink__->no-such-target-1",
            "broken2": b"__symlink__->no-such-target-2",
            "broken3": b"__symlink__->no-such-target-3",
            "broken4": b"__symlink__->no-such-target-4",
        },
    },
    {
        "name": "over-cap-mixed-realistic",
        # 1 oversized-binary (40) + 1 secret-shaped-string (40) + 1 broken-symlink (15) +
        # 3 FIXMEs (3*5=15). Total = 40+40+15+15 = 110.
        "expected_findings_count": 6,
        "expected_severity_total": 110,
        "expected_exit_code": 0,
        "r73c_outcome": "FAIL",
        "tree": {
            "blob.bin": b"\x00" + (b"x" * (12 * 1024 * 1024 - 1)),
            "src/leaked.py": _high_secret(),
            "broken-link": b"__symlink__->no-such-target",
            "src/fixmes.py": _fixme_lines(3),
        },
    },
    {
        "name": "corrupt-fixture-unparseable-tree",
        # Synthetic broken tree -- we encode an unresolvable symlink
        # cycle by referencing each other. The builder writes both as
        # __symlink__ markers; on platforms without symlink support,
        # the test for this fixture skips itself.
        "expected_findings_count": 2,
        "expected_severity_total": 30,
        "expected_exit_code": 5,
        "r73c_outcome": "n/a",
        "tree": {
            "cycle-a": b"__symlink__->cycle-b",
            "cycle-b": b"__symlink__->cycle-a",
        },
    },
]


def _can_create_symlinks() -> bool:
    """Test whether the host can create symlinks. On Windows
    non-admin shells, os.symlink raises OSError; we degrade
    gracefully.
    """
    if platform.system() != "Windows":
        return True
    try:
        # Probe with a temp pair under _GENERATED_DIR.
        probe = _GENERATED_DIR / ".symlink-probe"
        probe_target = _GENERATED_DIR / ".symlink-probe-target"
        _GENERATED_DIR.mkdir(parents=True, exist_ok=True)
        probe_target.write_text("x", encoding="utf-8")
        if probe.exists() or probe.is_symlink():
            try:
                probe.unlink()
            except OSError:
                pass
        os.symlink(str(probe_target), str(probe))
        try:
            probe.unlink()
        except OSError:
            pass
        try:
            probe_target.unlink()
        except OSError:
            pass
        return True
    except (OSError, NotImplementedError):
        return False


def _write_if_changed(path: Path, content: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == content:
        return False
    path.write_bytes(content)
    return True


def _materialise_tree(
    scenario_dir: Path,
    tree: dict,
    can_symlink: bool,
) -> list[Path]:
    """Write each (rel_path, bytes) entry under scenario_dir. Returns
    the list of paths actually written.
    """
    written: list[Path] = []
    for rel, content in tree.items():
        target = scenario_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes) and content.startswith(
            b"__symlink__->"
        ):
            link_target = (
                content[len(b"__symlink__->"):]
                .decode("utf-8")
                .strip()
            )
            # Always remove a stale entry first.
            try:
                if target.exists() or target.is_symlink():
                    target.unlink()
            except OSError:
                pass
            if can_symlink:
                try:
                    os.symlink(link_target, str(target))
                    written.append(target)
                    continue
                except (OSError, NotImplementedError):
                    pass
            # Fallback: write the marker as a regular file. The
            # corresponding test should use pytest.skip when it cannot
            # create symlinks.
            target.write_bytes(content)
            written.append(target)
        else:
            if _write_if_changed(target, content):
                written.append(target)
    return written


def build_all_fixtures() -> list[Path]:
    """Render every scenario tree under `_generated/<scenario_name>/`
    AND emit `_generated/scenarios.json` summarising the catalog.

    Returns the list of paths actually written (empty when the on-disk
    content already matches the canonical records).
    """
    written: list[Path] = []
    can_symlink = _can_create_symlinks()
    for scenario in SCENARIOS:
        scenario_dir = _GENERATED_DIR / scenario["name"]
        scenario_dir.mkdir(parents=True, exist_ok=True)
        written.extend(
            _materialise_tree(
                scenario_dir,
                scenario["tree"],
                can_symlink,
            )
        )

    summary = {
        "schema_version": "1.0",
        "source": (
            "tests/fixtures/workspace_hygiene/_build_fixtures.py"
        ),
        "host_supports_symlinks": can_symlink,
        "scenarios": [
            {
                "name": s["name"],
                "expected_findings_count": s["expected_findings_count"],
                "expected_severity_total": s["expected_severity_total"],
                "expected_exit_code": s["expected_exit_code"],
                "r73c_outcome": s["r73c_outcome"],
            }
            for s in SCENARIOS
        ],
    }
    summary_text = (
        json.dumps(
            summary, sort_keys=True, indent=2, ensure_ascii=False
        )
        + "\n"
    )
    summary_path = _GENERATED_DIR / "scenarios.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    if not summary_path.exists() or (
        summary_path.read_text(encoding="utf-8") != summary_text
    ):
        summary_path.write_text(summary_text, encoding="utf-8")
        written.append(summary_path)
    return written


def scenario_names() -> list[str]:
    """Return the closed set of scenario names in canonical order.

    Used by the parity validators in validate_v33_schema_drift.py to
    cross-check against the canonical Python records.
    """
    return [s["name"] for s in SCENARIOS]


def finding_kind_names() -> list[str]:
    """Return the closed set of finding kinds in canonical order.

    Used by the parity validators to cross-check against
    enums/workspace-hygiene-finding-kinds.txt. Tokens are lowercase
    kebab-case to match the v3.5 enum house style (validate_v33_schema_drift.py
    enforces ^[a-z][a-z0-9-]*$).
    """
    return [
        "todo-debris",
        "fixme-debris",
        "stray-temp-file",
        "oversized-binary",
        "secret-shaped-string",
        "debug-print-leftover",
        "broken-symlink",
        "misencoded-file",
    ]


def severity_class_names() -> list[str]:
    """Return the closed set of severity classes in canonical order.

    Used by the parity validators to cross-check against
    enums/workspace-hygiene-severity-classes.txt. Tokens are lowercase
    kebab-case to match the v3.5 enum house style.
    """
    return ["info", "low", "medium", "high"]


def expectation_for(scenario_name: str) -> dict | None:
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
        print("all workspace-hygiene fixtures already up to date")
