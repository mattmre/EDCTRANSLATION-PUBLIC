"""Structural + functional checks for the local CI parity matrix (B1)."""

from __future__ import annotations

import importlib.util
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "local_ci_parity_matrix.sh"
CHECK_PATH = ROOT / "scripts" / "check_v1_release_migrations.py"
IMAGE_SCRIPT = ROOT / "scripts" / "local_release_image_inspection.sh"


def _load_check_module():
    spec = importlib.util.spec_from_file_location(
        "check_v1_release_migrations", CHECK_PATH
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_local_ci_parity_matrix_script_exists_and_discloses_local_authority():
    assert SCRIPT.is_file(), "scripts/local_ci_parity_matrix.sh must exist"
    text = SCRIPT.read_text(encoding="utf-8")
    assert "github_actions=not-used" in text
    assert "hosted_ci_claim=not-applicable" in text
    assert "claimable_100=false" in text
    assert "BHS_OFFICIAL=0" in text
    assert "pytest -q" in text
    assert "helm lint" in text
    assert "docs/evidence/v1-release-" in text
    assert "run_step ruff ruff check ." in text
    assert "--no-incremental edc_translation scripts/smoke_pipeline.py" in text


def test_matrix_requires_clean_worktree_before_creating_evidence():
    text = SCRIPT.read_text(encoding="utf-8")
    status_check = "git status --porcelain=v1 --untracked-files=all"

    assert status_check in text
    assert "worktree_clean_at_start=true" in text
    assert "exit 2" in text
    assert text.index(status_check) < text.index('mkdir -p "$OUT_DIR"')
    assert 'matrix evidence path already exists: $OUT_DIR' in text


def test_matrix_script_gates_all_local_release_checks_as_required():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "run_step migrations python scripts/check_v1_release_migrations.py" in text
    for required in (
        "package_artifacts",
        "ruff",
        "mypy",
        "compileall",
        "openapi",
        "pytest_full",
        "product_smoke",
        "phase_foundation",
        "aggregate",
        "helm_lint",
        "helm_template_default",
        "helm_template_staging",
        "helm_template_production",
        "helm_production_boundary",
        "compose",
        "secret_scan",
        "migrations",
    ):
        assert required in text
    assert 'for key in "${REQUIRED_STEPS[@]}"' in text
    # unguarded inline heredoc must not be the sole migrations path
    assert "python - <<'PY'" not in text


def test_matrix_runs_source_bound_package_and_isolated_install_smoke():
    text = SCRIPT.read_text(encoding="utf-8")

    assert 'build "$ARTIFACT_DIR" --revision "$MAIN_SHA"' in text
    assert 'manifest "$ARTIFACT_DIR"' in text
    assert 'wheelhouse "$WHEELHOUSE_DIR"' in text
    assert text.count("scripts/release_artifacts.py smoke") == 2
    assert "--install-profile base" in text
    assert "package_artifact_manifest=release-artifacts.json" in text
    assert "( set -e; package_artifacts )" in text


def test_matrix_covers_compile_openapi_product_smoke_and_all_helm_profiles():
    text = SCRIPT.read_text(encoding="utf-8")

    assert "python -m compileall -q edc_translation tests scripts v3.5" in text
    assert "python scripts/generate_openapi.py --check" in text
    assert "python scripts/smoke_pipeline.py" in text
    assert "values-staging.yaml" in text
    assert "values-production.yaml" in text
    assert "offline-render-only-not-runtime-proof" in text


def test_matrix_script_fails_on_high_severity_secret_scan_findings():
    text = SCRIPT.read_text(encoding="utf-8")

    assert "run_step secret_scan python scripts/scan_evidence_secrets.py" in text
    assert "git ls-files -z -- edc_translation" in text
    assert "--format json || true" not in text


def test_v1_release_latest_pointer_and_readme_exist_after_matrix_seed():
    readme = ROOT / "docs" / "evidence" / "v1-release-README.md"
    assert readme.is_file()
    body = readme.read_text(encoding="utf-8")
    # CD-001 closed via local-matrix authority; GitHub Actions are not used.
    assert "NOT claimed" in body or "not claimed" in body.lower()
    assert "GitHub Actions are not used" in body
    decision = (
        ROOT
        / "docs"
        / "evidence"
        / "v1-release-operator-slots"
        / "CD-001"
        / "OPERATOR_DECISION_LOCAL_MATRIX.md"
    )
    assert decision.is_file(), "CD-001 local authority decision must be present"
    dtext = decision.read_text(encoding="utf-8")
    assert "CLOSED" in dtext
    assert "local" in dtext.lower()


def test_matrix_script_emits_cd001_closed_when_decision_present():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "CLOSED_LOCAL_AUTHORITY" in text
    assert "OPERATOR_DECISION_LOCAL_MATRIX.md" in text
    assert "github_actions=not-used" in text


def test_local_release_image_inspection_is_source_bound_and_fail_closed():
    text = IMAGE_SCRIPT.read_text(encoding="utf-8")

    assert "git status --porcelain=v1 --untracked-files=all" in text
    assert "EDC_TRANSLATION_INSTALL_PROFILE=production" in text
    assert 'org.opencontainers.image.revision=${HEAD_SHA}' in text
    assert "syft scan" in text
    assert "scripts/runtime_remediation_vex.py" in text
    assert 'grype "$IMAGE" --vex "$OUT_DIR/runtime-remediation.openvex.json"' in text
    assert "--scanners vuln,secret" in text
    assert "GRYPE_HIGH" in text
    assert "GRYPE_VEX_FIXED_HIGH" in text
    assert '.vulnerability.id != "CVE-2026-15308"' not in text
    assert '"$GRYPE_HIGH" == "0"' in text
    assert '"$GRYPE_VEX_FIXED_HIGH" == "1"' in text
    assert "TRIVY_SECRETS" in text
    assert "fixed-by-product-and-package-bound-openvex" in text
    assert "runtime-remediation.openvex.json sbom.spdx.json" in text
    assert "signature_verified=false" in text
    assert 'exit "$fail"' in text


def test_verify_migrations_004_007_live_path_ok():
    """Drive the shipped check against real POSTGRES_MIGRATIONS."""
    mod = _load_check_module()
    ok, lines = mod.verify_migrations_004_007()
    assert ok is True, lines
    assert lines[0] == "MIGRATIONS_004_007_OK True"
    assert mod.main([]) == 0


def test_verify_migrations_004_007_fails_on_checksum_mismatch():
    """Would fail the matrix if migrations gate were removed / always-true."""
    mod = _load_check_module()

    class _Bad:
        version = "2026_07_12_007"
        checksum = "0" * 64

    # Present versions with wrong checksums
    bad = {
        v: types.SimpleNamespace(version=v, checksum="deadbeef" * 8)
        for v in mod.EXPECTED_MIGRATION_CHECKSUMS
    }
    ok, lines = mod.verify_migrations_004_007(bad)
    assert ok is False
    assert lines[0] == "MIGRATIONS_004_007_OK False"

    # Empty map also fails
    ok2, _ = mod.verify_migrations_004_007({})
    assert ok2 is False


def test_check_v1_release_migrations_main_exits_nonzero_on_bad_map(monkeypatch):
    """main() must exit 1 when verify fails (matrix run_step reads exit code)."""
    mod = _load_check_module()

    def _fail(**_kwargs):
        return False, ["MIGRATIONS_004_007_OK False"]

    monkeypatch.setattr(mod, "verify_migrations_004_007", _fail)
    assert mod.main([]) == 1
