"""Canonical compiler-side tests for scripts/compile_phase_criteria.py
(issue #38, Cluster F 3/5).

This is the dedicated LOCAL fidelity harness for the phase-criteria
compiler. It is referenced by name from:
  - tests/test_validate_pr_brutal_honesty.py (R55/R56 defence-in-depth
    canaries point here for the compiler-side coverage), and
  - tests/fixtures/phase-criteria/_regen_expected.py (the golden
    regenerator notes that the byte-equality test lives here).

What is covered here (and ONLY here):
  1. Golden byte-equality -- compile example-input.md and compare the
     emitted artifact byte-for-byte against the committed golden fixture
     tests/fixtures/phase-criteria/example-expected.yaml. Byte-equality
     is the load-bearing audit guarantee of the compiler (see its module
     docstring): the same input must never silently drift the committed
     artifact.
  2. Determinism -- re-running the compiler many times yields a single
     md5 (the emitter is order-stable: LF endings, sorted keys, single
     trailing newline).
  3. Per-fixture compiler-refusal -- each shipped negative fixture
     (bad-requirement-id / unknown-bullet-key / missing-evidence /
     missing-status) MUST be refused with a non-zero exit, no artifact
     written, and a stderr message that names the offending token/field.

All assertions drive the REAL compiler via its CLI surface (subprocess),
mirroring tests/fixtures/phase-criteria/_regen_expected.py and the
_compile_phase_criteria helper in test_validate_pr_brutal_honesty.py.
This keeps the test decoupled from parser internals and exercises the
same exit-code contract the orchestrator relies on.

The committed golden fixture is normalised to LF before comparison: git
may check it out with CRLF on Windows, but the compiler always emits LF
(the determinism property is defined on LF). Normalising only the
committed file -- never the fresh compiler output -- preserves the
byte-equality assertion while staying cross-platform.

Run with:
    python -m pytest tests/test_issue_38_compile_phase_criteria.py -q
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
_COMPILER = _REPO_ROOT / "scripts" / "compile_phase_criteria.py"
_FIXTURE_DIR = _TESTS_DIR / "fixtures" / "phase-criteria"
_EXAMPLE_INPUT = _FIXTURE_DIR / "example-input.md"
_EXAMPLE_GOLDEN = _FIXTURE_DIR / "example-expected.yaml"


def _require(*paths: Path) -> None:
    """Skip the calling test when a prerequisite artifact is not shipped
    in this tree. The compiler and fixtures live under v3.5 in the
    release layout; a worktree missing them should skip, not error
    (consistent with the fixture-not-shipped skips elsewhere)."""
    for path in paths:
        if not path.exists():
            pytest.skip(f"prerequisite not shipped: {path}")


def _run_compiler(
    src_md: Path, out_path: Path, emit: str = "yaml"
) -> subprocess.CompletedProcess[str]:
    """Invoke scripts/compile_phase_criteria.py as a subprocess and
    return the completed process (so callers can assert on returncode and
    stderr). cwd is the repo root so the compiler resolves its v3.5 enum
    and schema artifacts the same way it does in production (matches the
    _compile_phase_criteria helper in test_validate_pr_brutal_honesty.py
    and _regen_expected.py)."""
    return subprocess.run(
        [
            sys.executable,
            str(_COMPILER),
            "--doc",
            str(src_md),
            "--out",
            str(out_path),
            "--emit",
            emit,
        ],
        cwd=str(_REPO_ROOT),
        capture_output=True,
        text=True,
    )


def _golden_bytes() -> bytes:
    """Committed golden bytes, normalised to LF. The compiler emits LF
    only; git may materialise the fixture with CRLF on checkout, so we
    normalise the COMMITTED file (never the fresh compiler output) before
    the byte-equality comparison."""
    return _EXAMPLE_GOLDEN.read_bytes().replace(b"\r\n", b"\n")


# ---------------------------------------------------------------------------
# 1. Golden byte-equality.
# ---------------------------------------------------------------------------


class TestCompileGoldenByteEquality:
    """The example input compiles byte-for-byte to the committed golden
    fixture. This is the A/B/C/D/E acceptance test named in issue #38."""

    def test_compile_example_matches_golden_byte_for_byte(
        self, tmp_path
    ) -> None:
        _require(_COMPILER, _EXAMPLE_INPUT, _EXAMPLE_GOLDEN)
        out = tmp_path / "example-actual.yaml"
        result = _run_compiler(_EXAMPLE_INPUT, out, emit="yaml")
        assert result.returncode == 0, (
            f"compiling example-input.md must succeed; "
            f"rc={result.returncode} stderr={result.stderr!r}"
        )
        assert out.exists(), "compiler did not write the artifact"
        actual = out.read_bytes()
        expected = _golden_bytes()
        assert actual == expected, (
            "compiled artifact is not byte-equal to the committed golden "
            "fixture tests/fixtures/phase-criteria/example-expected.yaml. "
            "If example-input.md changed intentionally, regenerate via "
            "tests/fixtures/phase-criteria/_regen_expected.py.\n"
            f"actual_md5={hashlib.md5(actual).hexdigest()} "
            f"golden_md5={hashlib.md5(expected).hexdigest()}"
        )

    def test_compiled_output_uses_lf_and_single_trailing_newline(
        self, tmp_path
    ) -> None:
        # The byte-equality guarantee rests on a normalised emitter: LF
        # endings and exactly one trailing newline. Assert those shape
        # properties directly so a future emitter regression is caught
        # even if the golden fixture were regenerated alongside it.
        _require(_COMPILER, _EXAMPLE_INPUT)
        out = tmp_path / "shape.yaml"
        result = _run_compiler(_EXAMPLE_INPUT, out, emit="yaml")
        assert result.returncode == 0, result.stderr
        raw = out.read_bytes()
        assert b"\r\n" not in raw, "emitter must use LF line endings only"
        assert raw.endswith(b"\n"), "emitter must end with a newline"
        assert not raw.endswith(b"\n\n"), (
            "emitter must end with exactly one trailing newline"
        )


# ---------------------------------------------------------------------------
# 2. Determinism (re-running yields one md5).
# ---------------------------------------------------------------------------


class TestCompileDeterminism:
    """Re-running the compiler on the same input must produce a single
    md5. A non-deterministic emitter would silently drift the committed
    artifact between runs."""

    def test_repeated_compiles_yield_single_md5(self, tmp_path) -> None:
        _require(_COMPILER, _EXAMPLE_INPUT)
        digests: set[str] = set()
        for i in range(5):
            out = tmp_path / f"run-{i}.yaml"
            result = _run_compiler(_EXAMPLE_INPUT, out, emit="yaml")
            assert result.returncode == 0, (
                f"compile run {i} failed: {result.stderr!r}"
            )
            digests.add(hashlib.md5(out.read_bytes()).hexdigest())
        assert len(digests) == 1, (
            f"compiler is non-deterministic across re-runs; got "
            f"{len(digests)} distinct md5s: {sorted(digests)}"
        )


# ---------------------------------------------------------------------------
# 3. Per-fixture compiler-refusal tests.
#
# Each shipped negative fixture must be refused: non-zero exit, no
# artifact written, and a stderr message that names the offending
# token/field. The fixture comment headers name these exact test
# functions, so keep the names stable.
# ---------------------------------------------------------------------------


class TestCompileNegativeFixturesRefused:
    """Every committed negative fixture is refused by the compiler with a
    named diagnostic. These are the compiler-side counterparts to the
    R55b defence-in-depth canaries in test_validate_pr_brutal_honesty.py."""

    def _assert_refused(
        self,
        fixture_name: str,
        out_path: Path,
        needle: str,
    ) -> None:
        fixture = _FIXTURE_DIR / fixture_name
        _require(_COMPILER, fixture)
        result = _run_compiler(fixture, out_path, emit="yaml")
        assert result.returncode != 0, (
            f"compiler must REFUSE {fixture_name} (got rc=0). The "
            f"negative fixtures exist precisely so the compiler is the "
            f"first line of defence."
        )
        assert not out_path.exists(), (
            f"compiler must NOT write an artifact when refusing "
            f"{fixture_name}; found {out_path}"
        )
        assert needle in result.stderr, (
            f"compiler's refusal of {fixture_name} must name the "
            f"offending token/field {needle!r}; got stderr="
            f"{result.stderr!r}"
        )

    def test_compile_bad_requirement_id_fails(self, tmp_path) -> None:
        # H3 token 'req-1' violates the canonical requirement-id regex;
        # the compiler must abort naming the bad token.
        self._assert_refused(
            "bad-requirement-id.md",
            tmp_path / "bad-id.yaml",
            needle="req-1",
        )

    def test_compile_unknown_bullet_key_fails(self, tmp_path) -> None:
        # Bullet key 'statu' (typo for 'status') is outside the closed
        # set; the compiler must abort naming the unknown key.
        self._assert_refused(
            "unknown-bullet-key.md",
            tmp_path / "unknown-key.yaml",
            needle="statu",
        )

    def test_compile_missing_evidence_fails(self, tmp_path) -> None:
        # Row omits acceptance_evidence; the schema self-check must
        # reject it naming the required property.
        self._assert_refused(
            "missing-evidence.md",
            tmp_path / "missing-evidence.yaml",
            needle="acceptance_evidence",
        )

    def test_compile_missing_status_fails(self, tmp_path) -> None:
        # Row omits status; the schema self-check must reject it naming
        # the required property.
        self._assert_refused(
            "missing-status.md",
            tmp_path / "missing-status.yaml",
            needle="status",
        )
