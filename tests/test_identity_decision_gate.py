from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "helm" / "edc-translation"
PRODUCTION_VALUES = CHART / "values-production.yaml"


def _helm(*extra: str) -> subprocess.CompletedProcess[str]:
    helm = shutil.which("helm")
    if helm is None:
        pytest.skip("helm is not installed")
    return subprocess.run(
        [
            helm,
            "template",
            "identity-gate",
            str(CHART),
            "-f",
            str(PRODUCTION_VALUES),
            "--set",
            "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
            *extra,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_production_values_do_not_select_or_bypass_external_identity() -> None:
    values = PRODUCTION_VALUES.read_text(encoding="utf-8")

    assert "mode: external_identity_required" in values
    assert "decisionStatus: pending" in values
    assert "option: \"\"" in values
    assert "offlineRenderNonProof: true" not in values
    assert "ldapUrl:" not in values

    result = _helm()
    assert result.returncode != 0
    assert (
        "auth.externalIdentity.decisionStatus=accepted" in result.stderr
    )


def test_accepted_metadata_cannot_select_an_unimplemented_mode() -> None:
    result = _helm(
        "--set",
        "auth.externalIdentity.decisionStatus=accepted",
        "--set",
        "auth.externalIdentity.option=A_oidc",
        "--set",
        "auth.externalIdentity.decisionRecordRef=evidence://identity/decision",
        "--set",
        f"auth.externalIdentity.decisionRecordSha256={'1' * 64}",
        "--set",
        "auth.externalIdentity.mappingRef=secret-config://identity/mapping",
        "--set",
        f"auth.externalIdentity.mappingSha256={'2' * 64}",
        "--set",
        (
            "auth.externalIdentity.dependencyLicenseApprovalRef="
            "evidence://identity/dependency-license"
        ),
        "--set",
        f"auth.externalIdentity.dependencyLicenseApprovalSha256={'3' * 64}",
        "--set",
        "auth.externalIdentity.dependencyLicenseApprovalStatus=approved",
        "--set",
        "auth.externalIdentity.dependencyLicenseApprovedBy=security-reviewer",
        "--set",
        "auth.externalIdentity.dependencyLicenseApprovalAuthority=security-governance",
        "--set",
        "auth.mode=oidc",
    )

    assert result.returncode != 0
    assert "supported implemented external identity auth.mode" in result.stderr


def test_offline_render_escape_requires_nonproof_environment() -> None:
    result = _helm(
        "--set",
        "auth.offlineRenderNonProof=true",
        "--set",
        "auth.mode=standalone_jwt",
    )

    assert result.returncode != 0
    assert "platform.environment=offline-render-nonproof" in result.stderr


def test_offline_render_is_labeled_nonproof_and_contains_no_ldap_material() -> None:
    result = _helm(
        "--set",
        "auth.offlineRenderNonProof=true",
        "--set",
        "platform.environment=offline-render-nonproof",
        "--set",
        "auth.mode=standalone_jwt",
    )

    assert result.returncode == 0, result.stderr
    assert 'value: "offline-render-nonproof"' in result.stdout
    assert 'value: "standalone_jwt"' in result.stdout
    assert "EDC_LDAP_" not in result.stdout
    # Production values supply browserTrustedOrigins; MCP falls back to them.
    assert "name: EDC_MCP_ALLOWED_ORIGINS" in result.stdout
    assert "https://edc-translation.example.com" in result.stdout


def test_production_topology_fails_closed_when_browser_trusted_origins_empty() -> None:
    result = _helm(
        "--set",
        "auth.offlineRenderNonProof=true",
        "--set",
        "platform.environment=offline-render-nonproof",
        "--set",
        "auth.mode=standalone_jwt",
        "--set",
        "auth.browserTrustedOrigins=",
    )

    assert result.returncode != 0
    assert "auth.browserTrustedOrigins non-empty" in result.stderr


def test_production_topology_fails_closed_when_mcp_origins_source_empty() -> None:
    # Clear both MCP-specific list and browser fallback so no origins source remains.
    result = _helm(
        "--set",
        "auth.offlineRenderNonProof=true",
        "--set",
        "platform.environment=offline-render-nonproof",
        "--set",
        "auth.mode=standalone_jwt",
        "--set",
        "auth.browserTrustedOrigins=",
        "--set",
        "mcp.allowedOrigins=null",
    )

    assert result.returncode != 0
    # browserTrustedOrigins is checked first on production topology.
    assert (
        "auth.browserTrustedOrigins non-empty" in result.stderr
        or "mcp.allowedOrigins or auth.browserTrustedOrigins" in result.stderr
    )


def test_mcp_allowed_origins_prefer_explicit_list_over_browser_fallback() -> None:
    result = _helm(
        "--set",
        "auth.offlineRenderNonProof=true",
        "--set",
        "platform.environment=offline-render-nonproof",
        "--set",
        "auth.mode=standalone_jwt",
        "--set",
        "mcp.allowedOrigins[0]=https://mcp.example.com",
        "--set",
        "mcp.allowedOrigins[1]=https://mcp-alt.example.com",
    )

    assert result.returncode == 0, result.stderr
    assert "name: EDC_MCP_ALLOWED_ORIGINS" in result.stdout
    assert (
        "https://mcp.example.com,https://mcp-alt.example.com" in result.stdout
    )
    # Explicit list wins; browser origin alone must not be the MCP env value.
    mcp_section = result.stdout.split("name: EDC_MCP_ALLOWED_ORIGINS", 1)[1]
    mcp_value_line = next(
        line for line in mcp_section.splitlines() if "value:" in line
    )
    assert "https://mcp.example.com,https://mcp-alt.example.com" in mcp_value_line
    assert "edc-translation.example.com" not in mcp_value_line


@pytest.mark.parametrize("family", ["oidc", "ldap"])
def test_auth_capture_refuses_provider_connectivity_without_runtime_implementation(
    tmp_path: Path,
    family: str,
) -> None:
    output = tmp_path / f"{family}.json"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/evidence-capture/capture_auth_provider.py",
            "--family",
            family,
            "--reviewed-by",
            "security-reviewer",
            "--out",
            str(output),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "is not implemented" in result.stderr
    assert not output.exists()


def test_auth_capture_dry_run_is_pending_non_evidence_with_strict_shape(
    tmp_path: Path,
) -> None:
    output = tmp_path / "auth-provider.json"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/evidence-capture/capture_auth_provider.py",
            "--family",
            "oidc",
            "--dry-run",
            "--out",
            str(output),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    sample = json.loads(Path(f"{output}.sample.json").read_text(encoding="utf-8"))
    assert result.returncode == 0
    assert sample["mock"] is True
    assert sample["identity_decision"]["status"] == "pending"
    assert sample["implementation"]["dependency_license_approval_status"] == (
        "pending"
    )
    assert "dependency_license_approved_by" in sample["implementation"]
    assert "dependency_license_approval_authority" in sample["implementation"]
    assert sample["jwt_validation"]["algorithm"].startswith("<")
    assert sample["jwt_validation"]["configured_algorithm_allowlist"][0].startswith(
        "<"
    )
    assert {"exp", "nbf", "observed_at"} <= sample["jwt_validation"].keys()
