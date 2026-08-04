from __future__ import annotations

import shutil
from pathlib import Path

from edc_translation.network_rbac_evidence import (
    BHS_100_BLOCKERS,
    inspect_network_rbac_sources,
    network_rbac_evidence_contract,
    phase37_network_rbac_evidence_summary,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase37_contract_is_dependency_free_and_non_claiming():
    contract = network_rbac_evidence_contract()

    assert contract["phase"] == "PHASE-37"
    assert contract["scope"] == "local_offline_network_rbac_pod_security_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert "network_policy_template" in contract["required_files"]
    assert "kubectl_auth_can_i" in {
        item["type"] for item in contract["typed_production_evidence_requirements"]
    }


def test_phase37_contract_records_typed_runtime_evidence_and_blockers():
    contract = network_rbac_evidence_contract()
    requirements = contract["typed_production_evidence_requirements"]
    blockers = contract["remaining_blockers_for_bhs_100"]

    assert any(item["type"] == "cni_allow_probe" for item in requirements)
    assert any(item["type"] == "cni_deny_probe" for item in requirements)
    assert any(item["type"] == "pod_security_runtime" for item in requirements)
    assert any(
        "Postgres TCP 5432" in proof
        for item in requirements
        for proof in item["must_prove"]
    )
    assert blockers == list(BHS_100_BLOCKERS)
    assert any("kubectl auth can-i" in blocker for blocker in blockers)
    assert any("cannot raise production/live BHS to 100" in blocker for blocker in blockers)


def test_phase37_source_inspection_finds_network_policy_boundaries():
    inspection = inspect_network_rbac_sources(root=ROOT)
    network_policy = inspection["network_policy"]
    profiles = inspection["profile_values"]

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert network_policy["enabled_gate"] is True
    assert network_policy["has_default_denyish_policy_shape"] is True
    assert network_policy["has_namespace_or_pod_scoped_boundaries"] is True
    assert network_policy["has_required_egress_paths"] is True
    assert network_policy["dns_udp_53"] is True
    assert network_policy["dns_tcp_53"] is True
    assert network_policy["postgres_port_5432"] is True
    assert network_policy["kafka_port_9092"] is True
    assert network_policy["api_service_port"] is True
    assert network_policy["mcp_service_port"] is True
    assert profiles["production"]["network_policy_enabled"] is True
    assert profiles["production"]["does_not_enable_egress_allow_all"] is True


def test_phase37_source_inspection_finds_rbac_and_service_account_controls():
    inspection = inspect_network_rbac_sources(root=ROOT)
    rbac = inspection["rbac"]
    service_account = inspection["service_account"]
    profiles = inspection["profile_values"]

    assert rbac["minimal_namespace_role_shape"] is True
    assert rbac["role_kind"] is True
    assert rbac["role_binding_kind"] is True
    assert rbac["configmap_get_only_resource"] is True
    assert rbac["configmap_get_only_verb"] is True
    assert rbac["does_not_declare_cluster_role"] is True
    assert rbac["avoids_secret_access"] is True
    assert service_account["service_account_kind"] is True
    assert service_account["has_automount_token_boundary"] is True
    assert profiles["default"]["service_account_automount_false_by_default"] is True
    assert profiles["production"]["does_not_override_automount_to_true"] is True


def test_phase37_source_inspection_finds_pod_security_contexts():
    inspection = inspect_network_rbac_sources(root=ROOT)
    pod_security = inspection["pod_security_values"]
    deployments = inspection["deployment_templates"]

    assert pod_security["pod_security_defaults_hardened"] is True
    assert pod_security["run_as_non_root"] is True
    assert pod_security["seccomp_runtime_default"] is True
    assert pod_security["allow_privilege_escalation_false"] is True
    assert pod_security["read_only_root_filesystem"] is True
    assert pod_security["drop_all_capabilities"] is True
    assert deployments["api"]["security_contexts_applied"] is True
    assert deployments["worker"]["security_contexts_applied"] is True
    assert deployments["mcp"]["security_contexts_applied"] is True


def test_phase37_missing_sources_report_source_blockers(tmp_path: Path):
    result = inspect_network_rbac_sources(root=tmp_path)

    assert result["claimable_bhs_100"] is False
    assert result["file_existence"]["network_policy_template"] is False
    assert any("missing required Helm file" in item for item in result["source_blockers"])
    assert any(
        "network_policy.has_default_denyish_policy_shape did not pass" in item
        for item in result["source_blockers"]
    )
    assert any(
        "rbac.minimal_namespace_role_shape did not pass" in item
        for item in result["source_blockers"]
    )


def test_phase37_flags_production_egress_allow_all_override(tmp_path: Path):
    shutil.copytree(ROOT / "helm", tmp_path / "helm")
    production_values = tmp_path / "helm/edc-translation/values-production.yaml"
    production_values.write_text(
        production_values.read_text(encoding="utf-8") + "\negressAllowAll: true\n",
        encoding="utf-8",
    )

    result = inspect_network_rbac_sources(root=tmp_path)

    assert result["profile_values"]["production"]["does_not_enable_egress_allow_all"] is False
    assert any(
        "profile_values.production.does_not_enable_egress_allow_all" in item
        for item in result["source_blockers"]
    )


def test_phase37_summary_remains_partial_and_nonclaimable():
    summary = phase37_network_rbac_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-37"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["network_rbac_source_inspection"]["source_blockers"] == []
