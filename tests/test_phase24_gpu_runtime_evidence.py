from __future__ import annotations

from pathlib import Path

from edc_translation.gpu_runtime_evidence import (
    BHS_100_BLOCKERS,
    gpu_runtime_evidence_contract,
    inspect_worker_helm_gpu_sources,
    phase24_gpu_runtime_evidence_summary,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase24_contract_is_dependency_free_and_non_claiming():
    contract = gpu_runtime_evidence_contract()

    assert contract["phase"] == "PHASE-24"
    assert contract["scope"] == "local_offline_evidence_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert "nvidia-smi" in contract["nvidia_smi_probe"]["command"]
    assert "--query-gpu=index,name,memory.total" in (
        contract["nvidia_smi_probe"]["command"]
    )
    assert "kubectl" not in str(contract).lower()
    assert "helm template" not in str(contract).lower()


def test_phase24_contract_covers_vram_profiles_and_runtime_readiness():
    contract = gpu_runtime_evidence_contract()
    profiles = contract["single_gpu_vram_profiles"]
    runtime = contract["runtime_endpoint_readiness"]

    assert profiles["gpu-1x16"]["required_memory_mib"] == 16 * 1024
    assert profiles["gpu-1x24"]["required_memory_mib"] == 24 * 1024
    assert profiles["gpu-1x24"]["ct2_device"] == "cuda"
    assert any("EDC_TRANSLATION_LOCAL_LLM_BASE_URL" in item for item in runtime)
    assert any("/v1/models" in item for item in runtime)
    assert any("/v1/chat/completions" in item for item in runtime)


def test_phase24_contract_lists_operator_evidence_and_bhs_100_blockers():
    contract = gpu_runtime_evidence_contract()
    expectations = contract["gpu_operator_evidence_expectations"]
    blockers = contract["remaining_blockers_for_bhs_100"]

    assert expectations
    assert any("GPU operator" in item for item in expectations)
    assert any("scheduled edc-translation worker pod" in item for item in expectations)
    assert blockers == list(BHS_100_BLOCKERS)
    assert any("No scheduled approved Kubernetes worker pod" in item for item in blockers)
    assert any("No GPU operator" in item for item in blockers)
    assert any("cannot raise production/live BHS to 100" in item for item in blockers)


def test_phase24_helm_source_inspection_finds_worker_scheduling_hooks():
    inspection = inspect_worker_helm_gpu_sources(root=ROOT)
    worker_template = inspection["worker_template"]

    assert inspection["production_or_live_evidence_claimed"] is False
    assert worker_template["exists"] is True
    assert worker_template["uses_gpu_profile_resources"] is True
    assert worker_template["uses_profile_node_selector"] is True
    assert worker_template["uses_profile_tolerations"] is True
    assert worker_template["passes_model_profile_arg"] is True
    assert worker_template["sets_ct2_device_env"] is True
    assert worker_template["sets_max_loaded_models_env"] is True


def test_phase24_helm_source_inspection_records_current_values_limits():
    inspection = inspect_worker_helm_gpu_sources(root=ROOT)

    assert inspection["default_values"]["worker_disabled_by_default"] is True
    assert inspection["default_values"]["default_profile_is_local_cpu"] is True
    assert inspection["default_values"]["declares_gpu_1x16"] is True
    assert inspection["default_values"]["declares_gpu_1x24"] is True
    assert inspection["default_values"]["declares_nvidia_gpu_limit"] is True
    assert inspection["production_values"]["worker_enabled"] is True
    assert inspection["production_values"]["selected_profile_gpu_1x24"] is True
    assert inspection["production_values"]["has_gpu_node_selector"] is True
    assert inspection["production_values"]["has_gpu_toleration"] is True
    assert inspection["production_values"]["has_nvidia_gpu_limit"] is True
    assert inspection["staging_values"]["worker_enabled"] is True
    assert inspection["staging_values"]["selected_profile_local_cpu"] is True
    assert inspection["staging_values"]["ct2_device_cpu"] is True
    assert any("Source inspection proves chart intent only" in item for item in inspection["limits"])


def test_phase24_summary_remains_partial_and_nonclaimable():
    summary = phase24_gpu_runtime_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-24"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
