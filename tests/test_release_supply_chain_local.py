from pathlib import Path

import scripts.release_artifacts as release


ROOT = Path(__file__).parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
LOCAL_MATRIX = ROOT / "scripts" / "local_ci_parity_matrix.sh"
LOCAL_IMAGE_INSPECTION = ROOT / "scripts" / "local_release_image_inspection.sh"


def test_github_actions_workflows_are_not_present() -> None:
    assert not WORKFLOWS.exists() or not list(WORKFLOWS.glob("*.y*ml"))


def test_local_matrix_covers_package_and_product_release_gates() -> None:
    matrix = LOCAL_MATRIX.read_text(encoding="utf-8")

    for command in (
        "release_artifacts.py build",
        "release_artifacts.py manifest",
        "release_artifacts.py wheelhouse",
        "release_artifacts.py smoke",
        "run_step ruff",
        "run_step mypy",
        "run_step pytest_full",
        "run_step helm_lint",
        "run_step secret_scan",
        "run_step migrations",
    ):
        assert command in matrix
    assert "GitHub Actions are intentionally not used" in matrix


def test_local_image_inspection_never_publishes_or_claims_provenance() -> None:
    inspection = LOCAL_IMAGE_INSPECTION.read_text(encoding="utf-8")

    for tool in ("syft scan", "grype", "trivy image"):
        assert tool in inspection
    assert "docker push" not in inspection
    assert 'signature_verified=false' in inspection
    assert 'registry_provenance_verified=false' in inspection
    assert 'publication_performed=false' in inspection


def test_release_policy_requires_local_artifact_retention_and_generic_oidc() -> None:
    assert release.SUPPORTED_RELEASE_POLICY["RELEASE_SIGNING_MODE"] == (
        "sigstore-keyless-oidc"
    )
    assert release.SUPPORTED_RELEASE_POLICY["RELEASE_PACKAGE_MODE"] == (
        "local-artifact-retention"
    )
    assert "github" not in release.SUPPORTED_RELEASE_POLICY["RELEASE_SIGNING_MODE"]


def test_release_policy_preflight_remains_fail_closed() -> None:
    script = (ROOT / "scripts" / "release_artifacts.py").read_text(encoding="utf-8")

    assert 'policy.add_argument("--tag", required=True)' in script
    assert 'policy.add_argument("--source-revision", required=True)' in script
    assert 'policy.add_argument("--repository-owner", required=True)' in script
    assert 'policy.add_argument("--repository-visibility", required=True)' in script
