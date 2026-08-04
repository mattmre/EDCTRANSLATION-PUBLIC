from __future__ import annotations

from pathlib import Path
import re

from scripts.scan_evidence_secrets import scan_paths

ROOT = Path(__file__).resolve().parents[1]


def test_external_identity_adr_remains_proposed_and_non_secret():
    adr_path = ROOT / "docs" / "adr" / "0001-external-identity-integration.md"
    index_path = ROOT / "docs" / "adr" / "README.md"
    packet_path = ROOT / "docs" / "operator-unblock-packets.md"
    adr = adr_path.read_text(encoding="utf-8")
    index = index_path.read_text(encoding="utf-8")

    status = re.search(r"^## Status\s+([^\n]+)$", adr, re.MULTILINE)
    assert status is not None
    assert status.group(1).strip() == "Proposed — operator decision required."
    row = next(line for line in index.splitlines() if "0001-external" in line)
    assert "| Proposed |" in row
    assert "| Accepted |" not in row
    assert "This recommendation is not an accepted decision" in adr
    assert "IDENTITY_OPTION: A_oidc | B_ldap | C_signed_proxy" in adr
    for required_field in (
        "DECISION_RECORD_REF:",
        "DECISION_RECORD_SHA256:",
        "IDENTITY_MAPPING_REF:",
        "IDENTITY_MAPPING_SHA256:",
        "DEPENDENCY_LICENSE_APPROVAL_REF:",
        "DEPENDENCY_LICENSE_APPROVAL_SHA256:",
        "DEPENDENCY_LICENSE_APPROVAL_STATUS:",
        "DEPENDENCY_LICENSE_APPROVED_BY:",
        "DEPENDENCY_LICENSE_APPROVAL_AUTHORITY:",
        "OIDC_SUBJECT_CLAIM:",
        "OIDC_CLIENT_AUTH_METHOD:",
        "LDAP_GROUP_BASE_DN:",
        "LDAP_USER_FILTER_TEMPLATE:",
        "LDAP_USER_BIND_IDENTITY_TEMPLATE:",
        "LDAP_TRUST_SOURCE:",
        "PROXY_TOKEN_HEADER:",
        "PROXY_JWKS_OR_DISCOVERY_URL:",
        "TRUSTED_PROXY_HOPS:",
    ):
        assert required_field in adr
    assert "ROLE_GROUP_ALLOWLIST:" not in adr
    assert "TENANT_VALUE_ALLOWLIST_OR_MAPPING:" not in adr
    assert "UNKNOWN_TENANT_POLICY: reject" in adr
    assert "UNKNOWN_ROLE_POLICY: no_scopes" in adr
    for option_heading in ("Option A gates:", "Option B gates:", "Option C gates:"):
        assert option_heading in adr

    findings, unreadable, _ = scan_paths([adr_path, index_path, packet_path])
    assert unreadable == []
    assert [finding for finding in findings if finding.severity == "high"] == []


def test_operator_packet_preserves_external_evidence_boundaries():
    packet = (ROOT / "docs" / "operator-unblock-packets.md").read_text(
        encoding="utf-8"
    )
    normalized = " ".join(packet.split())

    assert "GitHub Actions are intentionally not used" in packet
    assert "authoritative automated merge and release gate" in normalized
    assert 'python scripts/validate_pr_brutal_honesty.py --pr "$PR_NUMBER"' in packet
    assert "clean-checkout local CI/CD-parity matrix" in normalized
    assert "local production-profile image inspection" in normalized
    assert "This strict validator is a local gate" in packet
    assert "SOURCE_LICENSE:" in packet
    assert "V1_VERSION_AND_DATE_APPROVAL:" in packet
    assert "Status: no public release authority yet." in packet
    for variable in (
        "RELEASE_REGISTRY",
        "RELEASE_IMAGE_REPOSITORY",
        "RELEASE_REPOSITORY_VISIBILITY",
        "RELEASE_CONTAINER_VISIBILITY",
        "RELEASE_SIGNING_MODE",
        "RELEASE_PACKAGE_MODE",
        "RELEASE_INSTALL_PROFILE",
        "RELEASE_APPROVED_TAG",
        "RELEASE_APPROVED_SOURCE_LICENSE",
    ):
        assert f"`{variable}`" in packet
    assert "does not grant release authority" in normalized
    assert "Unset values and values outside" in normalized
    assert "does not log in, push, sign, attest, promote, or publish" in normalized
    assert "local-artifact-retention" in packet
    assert "sigstore-keyless-oidc" in packet
    assert "Do not relabel local" in packet
    assert "production evidence is absent" in packet
    assert "IDENTITY_MAPPING_REF:" in packet
    assert "IDENTITY_MAPPING_SHA256:" in packet
    assert "DEPENDENCY_LICENSE_APPROVAL_REF:" in packet
    assert "DEPENDENCY_LICENSE_APPROVAL_STATUS:" in packet
    assert "DEPENDENCY_LICENSE_APPROVED_BY:" in packet
    assert "DEPENDENCY_LICENSE_APPROVAL_AUTHORITY:" in packet
    assert "Do not paste tenant values" in packet


def test_auth_roadmap_does_not_claim_unimplemented_external_identity():
    roadmap = (ROOT / "docs" / "auth-security-roadmap.md").read_text(
        encoding="utf-8"
    )

    jwt_row = next(
        line for line in roadmap.splitlines() if "| `standalone_jwt` |" in line
    )
    legacy_row = next(
        line for line in roadmap.splitlines() if "| `jwt_ldap` |" in line
    )
    oidc_row = next(line for line in roadmap.splitlines() if "| `oidc` |" in line)
    assert "not external identity evidence" in jwt_row
    assert "never performed an LDAP bind" in legacy_row
    # OIDC API bearer path is implemented; do not claim HTTP 501.
    assert "501" not in oidc_row
    assert "RS256" in oidc_row or "JWKS" in oidc_row
    assert "Group-claim presence alone cannot satisfy" in roadmap
    assert "`PRODUCTION_AUTH_MODES` is `{oidc}`" in roadmap


def test_capability_inventory_honors_mcp_subset_residual() -> None:
    inventory = (ROOT / "docs" / "v1-input-output-capability-inventory.md").read_text(
        encoding="utf-8"
    )
    decision = (
        ROOT
        / "docs"
        / "evidence"
        / "v1-release-operator-slots"
        / "CD-008"
        / "OPERATOR_DECISION_MCP_SUBSET_RESIDUAL.md"
    ).read_text(encoding="utf-8")

    assert "MCP Streamable HTTP subset" in inventory
    assert "MCP command facade" in inventory
    assert "`--list-tools`" in inventory
    assert "`--call-tool` with `--arguments-json`" in inventory
    assert "not an MCP stdio protocol server" in inventory
    assert "One JSON-RPC 2.0 message per `POST /mcp`" in inventory
    assert "HTTP 202 for accepted notifications" in inventory
    assert "`GET /mcp` returns HTTP 405" in inventory
    assert "the server emits no `MCP-Session-Id`" in inventory
    assert "full SDK/conformance claims are excluded" in inventory
    assert "with session support" not in inventory
    assert "JSON-RPC response or SSE stream" not in inventory
    assert "| MCP stdio |" not in inventory

    assert "api_forward_pid=$!" in inventory
    assert "mcp_forward_pid=$!" in inventory
    assert "trap 'kill" in inventory
    assert "28080/health" in inventory
    assert "28081/health" in inventory

    assert "SSE / SESSION" in decision
    assert "**no claims**" in decision
