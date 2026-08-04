from __future__ import annotations

from pathlib import Path

from edc_translation.ansible_evidence import (
    ANSIBLE_CHECK_DIFF_COMMAND,
    BHS_100_BLOCKERS,
    ansible_deployment_evidence_contract,
    inspect_ansible_deployment_sources,
    phase32_ansible_evidence_summary,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase32_contract_is_dependency_free_and_non_claiming():
    contract = ansible_deployment_evidence_contract()

    assert contract["phase"] == "PHASE-32"
    assert contract["scope"] == "local_offline_ansible_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["check_mode_diff_command"]["command"] == ANSIBLE_CHECK_DIFF_COMMAND
    assert contract["check_mode_diff_command"]["required_flags"] == [
        "--check",
        "--diff",
    ]
    assert "ansible/playbooks/deploy.yml" in contract["required_files"].values()


def test_phase32_contract_records_external_runtime_requirements_and_blockers():
    contract = ansible_deployment_evidence_contract()
    requirements = contract["external_runtime_evidence_requirements"]
    blockers = contract["remaining_blockers_for_bhs_100"]

    assert any("ansible-playbook --version" in item for item in requirements)
    assert any("kubernetes.core" in item for item in requirements)
    assert any("approved Kubernetes context" in item for item in requirements)
    assert any("current repository revision" in item for item in requirements)
    assert blockers == list(BHS_100_BLOCKERS)
    assert any("No reviewed ansible-playbook --check --diff" in item for item in blockers)
    assert any("cannot raise production/live BHS to 100" in item for item in blockers)


def test_phase32_source_inspection_finds_current_ansible_deployment_shape():
    inspection = inspect_ansible_deployment_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert all(inspection["file_existence"].values())
    assert inspection["deploy_playbook"]["declares_deploy_play"] is True
    assert inspection["deploy_playbook"]["targets_edc_control"] is True
    assert inspection["deploy_playbook"]["disables_gather_facts"] is True
    assert inspection["deploy_playbook"]["binds_edc_translation_role"] is True
    assert inspection["inventory"]["declares_edc_control_group"] is True
    assert inspection["inventory"]["uses_local_connection"] is True
    assert inspection["group_vars"]["declares_worker_settings"] is True
    assert inspection["group_vars"]["declares_mcp_settings"] is True
    assert inspection["group_vars"]["declares_gpu_profiles"] is True
    assert inspection["group_vars"]["omits_obvious_inline_secret_material"] is True


def test_phase32_source_inspection_finds_role_tasks_and_template_mappings():
    inspection = inspect_ansible_deployment_sources(root=ROOT)

    assert inspection["role_tasks"]["validates_gpu_profile"] is True
    assert inspection["role_tasks"]["validates_secret_references"] is True
    assert inspection["role_tasks"]["validates_keda_when_enabled"] is True
    assert inspection["role_tasks"]["creates_namespace"] is True
    assert inspection["role_tasks"]["creates_queue_config"] is True
    assert inspection["role_tasks"]["creates_model_cache_claim"] is True
    assert inspection["role_tasks"]["creates_optional_strimzi_topic"] is True
    assert inspection["role_tasks"]["deploys_api_helm_release"] is True
    assert inspection["role_tasks"]["renders_helm_values_template"] is True
    assert inspection["helm_values_template"]["maps_worker"] is True
    assert inspection["helm_values_template"]["maps_mcp"] is True
    assert inspection["helm_values_template"]["maps_model_cache"] is True
    assert inspection["helm_values_template"]["maps_gpu_profile"] is True
    assert inspection["helm_values_template"]["maps_ct2_and_smoke"] is True


def test_phase32_check_diff_contract_is_documented_but_not_executed():
    inspection = inspect_ansible_deployment_sources(root=ROOT)
    command_contract = inspection["check_mode_diff_contract"]

    assert command_contract["command"] == ANSIBLE_CHECK_DIFF_COMMAND
    assert command_contract["documents_required_command"] is True
    assert command_contract["requires_check_flag"] is True
    assert command_contract["requires_diff_flag"] is True
    assert command_contract["does_not_execute"] is True
    assert inspection["readme"]["documents_runtime_requirement"] is True
    assert inspection["readme"]["documents_version_probe"] is True
    assert inspection["readme"]["documents_component_check_diff"] is True
    assert inspection["readme"]["documents_gpu_model_cache_check_diff"] is True
    assert inspection["readme"]["documents_secrets_out_of_version_control"] is True


def test_phase32_missing_sources_report_source_blockers(tmp_path):
    result = inspect_ansible_deployment_sources(root=tmp_path)

    assert result["claimable_bhs_100"] is False
    assert result["file_existence"]["deploy_playbook"] is False
    assert any("missing required Ansible file" in item for item in result["source_blockers"])
    assert any(
        "deploy_playbook.targets_edc_control did not pass source inspection" in item
        for item in result["source_blockers"]
    )


def test_phase32_summary_remains_partial_and_nonclaimable():
    summary = phase32_ansible_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-32"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["ansible_source_inspection"]["source_blockers"] == []

