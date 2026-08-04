from __future__ import annotations

from pathlib import Path

from scripts.validate_bhk_installation import (
    EXPECTED_VERSION,
    RepositoryPaths,
    main,
    validate_installation,
)


def _write_minimal_repo(root: Path, *, version: str = EXPECTED_VERSION) -> RepositoryPaths:
    version_dir = root / "docs/conventions/brutal-honesty-kit"
    version_dir.mkdir(parents=True)
    (version_dir / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    (version_dir / "VERSION.md").write_text(
        f"# Current Version\n\n{version}\n",
        encoding="utf-8",
    )

    package_dir = root / "edc_translation"
    package_dir.mkdir()
    (package_dir / "bhs_evidence.py").write_text(
        f'BRUTAL_HONESTY_KIT_VERSION = "{version}"\n',
        encoding="utf-8",
    )

    scripts_dir = root / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "validate_bhk_installation.py").write_text(
        (
            'EXPECTED_VERSION = "3.7.1"\n'
            'BANNER = "Brutal Honesty Kit 3.7.1 installation validator"\n'
        ),
        encoding="utf-8",
    )

    tests_dir = root / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_bhs_rubric.py").write_text(
        (
            "def test_production_evidence_rejects_local_staging_candidate_artifact():\n"
            "    assert 'local-staging-candidate'\n"
            "    assert 'production or approved_staging'\n"
        ),
        encoding="utf-8",
    )

    docs_dir = root / "docs"
    docs_dir.mkdir(exist_ok=True)
    (docs_dir / "bhs-phase-criteria-2026-05-23.md").write_text(
        (
            "## Phase 02 - BHK 3.7.1 installation and strict gate\n"
            "PHASE-02 strict gates reject false 100 claims\n"
        ),
        encoding="utf-8",
    )

    return RepositoryPaths.from_root(root)


def test_validate_installation_accepts_consistent_371_repo(tmp_path: Path) -> None:
    paths = _write_minimal_repo(tmp_path)

    result = validate_installation(paths)

    assert result.ok is True
    assert any("PASS BHK VERSION file" in message for message in result.messages)
    assert any(
        "PASS strict local-staging-candidate rejection test" in message
        for message in result.messages
    )


def test_validate_installation_rejects_version_mismatch(tmp_path: Path) -> None:
    paths = _write_minimal_repo(tmp_path)
    paths.version_md.write_text("# Current Version\n\n3.7.0\n", encoding="utf-8")

    result = validate_installation(paths)

    assert result.ok is False
    assert any("FAIL BHK VERSION.md" in message for message in result.messages)


def test_validate_installation_rejects_missing_strict_rejection_coverage(
    tmp_path: Path,
) -> None:
    paths = _write_minimal_repo(tmp_path)
    paths.local_staging_test.write_text("def test_unrelated(): pass\n", encoding="utf-8")
    paths.phase_criteria_doc.write_text("## unrelated\n", encoding="utf-8")

    result = validate_installation(paths)

    assert result.ok is False
    assert any(
        "FAIL strict local-staging-candidate rejection is not covered" in message
        for message in result.messages
    )


def test_main_exits_zero_on_current_tree(capsys) -> None:
    exit_code = main([])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Brutal Honesty Kit 3.7.1 installation validator" in output
    assert "PASS local-only BHK installation validation" in output
