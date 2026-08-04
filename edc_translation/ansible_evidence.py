"""Offline PHASE-32 Ansible deployment evidence helpers.

These helpers inspect checked-in Ansible source files only. They intentionally
do not shell out to ansible, kubectl, helm, or cluster runtimes, and they do not
claim production/live BHS closure.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

ANSIBLE_CHECK_DIFF_COMMAND = (
    "ansible-playbook -i ansible/inventory/example.ini "
    "ansible/playbooks/deploy.yml --check --diff"
)

REQUIRED_ANSIBLE_FILES = {
    "ansible_config": "ansible/ansible.cfg",
    "inventory": "ansible/inventory/example.ini",
    "group_vars": "ansible/group_vars/all.yml",
    "deploy_playbook": "ansible/playbooks/deploy.yml",
    "role_tasks": "ansible/roles/edc_translation/tasks/main.yml",
    "helm_values_template": (
        "ansible/roles/edc_translation/templates/helm-values.yaml.j2"
    ),
    "readme": "ansible/README.md",
}

EXTERNAL_RUNTIME_EVIDENCE_REQUIREMENTS = (
    "ansible-playbook --version output from the approved control machine",
    "installed collection inventory for kubernetes.core on that control machine",
    "reviewed ansible-playbook --check --diff artifact for deploy.yml",
    "approved inventory or extra-vars artifact with cluster identifiers redacted",
    "approved Kubernetes context proof, redacted KUBECONFIG path, and target namespace",
    "rendered Helm values diff produced by Ansible from the reviewed inputs",
    "operator review tying the dry-run artifact to the current repository revision",
)

BHS_100_BLOCKERS = (
    "No reviewed ansible-playbook --check --diff artifact is captured here.",
    "No approved Ansible control-machine runtime evidence is captured here.",
    "No approved cluster context, KUBECONFIG, or namespace binding evidence is captured here.",
    "No production deployment apply, GitOps sync, or post-deploy smoke artifact is captured here.",
    "Local Ansible source inspection cannot raise production/live BHS to 100.",
)

SECRET_MATERIAL_MARKERS = (
    "BEGIN PRIVATE KEY",
    "aws_secret_access_key",
    "bearer ",
)

SENSITIVE_INLINE_KEYS = (
    "api_key",
    "client_secret",
    "kubeconfig",
    "password",
    "secret",
    "token",
)


def ansible_deployment_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-32 local Ansible evidence contract."""

    return {
        "phase": "PHASE-32",
        "scope": "local_offline_ansible_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "required_files": dict(REQUIRED_ANSIBLE_FILES),
        "check_mode_diff_command": {
            "command": ANSIBLE_CHECK_DIFF_COMMAND,
            "required_flags": ["--check", "--diff"],
            "inventory": "ansible/inventory/example.ini",
            "playbook": "ansible/playbooks/deploy.yml",
            "expected_behavior": (
                "render the deployment task plan and diff without applying "
                "changes when executed by an approved Ansible runtime"
            ),
        },
        "source_surfaces": {
            "deploy_playbook": [
                "edc_control host group",
                "gather_facts disabled",
                "edc_translation role binding",
            ],
            "inventory": [
                "edc_control group",
                "localhost control-plane entry",
                "local connection for source-only examples",
            ],
            "group_vars": [
                "non-secret defaults",
                "namespace and Helm release settings",
                "worker, MCP, queue, model cache, GPU, Strimzi, and Postgres toggles",
            ],
            "role_tasks": [
                "input assertions",
                "namespace and queue resources",
                "model cache PVC",
                "optional Strimzi topic",
                "Helm release deployment",
            ],
            "helm_values_template": [
                "API/auth/network/ingress values",
                "worker and MCP component values",
                "model cache and GPU profile values",
                "CNPG, Strimzi, CT2, and smoke values",
            ],
        },
        "external_runtime_evidence_requirements": list(
            EXTERNAL_RUNTIME_EVIDENCE_REQUIREMENTS
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_ansible_deployment_sources(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Inspect checked-in Ansible source text without invoking Ansible."""

    root_path = Path(root)
    paths = {
        key: root_path / relative_path
        for key, relative_path in REQUIRED_ANSIBLE_FILES.items()
    }
    texts = {key: _read_text(path) for key, path in paths.items()}

    file_existence = {key: path.is_file() for key, path in paths.items()}
    inspections = {
        "deploy_playbook": _inspect_deploy_playbook(texts["deploy_playbook"]),
        "inventory": _inspect_inventory(texts["inventory"]),
        "group_vars": _inspect_group_vars(texts["group_vars"]),
        "role_tasks": _inspect_role_tasks(texts["role_tasks"]),
        "helm_values_template": _inspect_helm_values_template(
            texts["helm_values_template"]
        ),
        "readme": _inspect_readme(texts["readme"]),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": "PHASE-32",
        "scope": "ansible_source_inspection",
        "production_or_live_evidence_claimed": False,
        "paths": {key: str(path) for key, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "check_mode_diff_contract": {
            "command": ANSIBLE_CHECK_DIFF_COMMAND,
            "documents_required_command": (
                ANSIBLE_CHECK_DIFF_COMMAND in texts["readme"]
            ),
            "requires_check_flag": "--check" in texts["readme"],
            "requires_diff_flag": "--diff" in texts["readme"],
            "does_not_execute": True,
        },
        "source_blockers": source_blockers,
        "external_runtime_evidence_requirements": list(
            EXTERNAL_RUNTIME_EVIDENCE_REQUIREMENTS
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def phase32_ansible_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-32 contract and local source inspection."""

    contract = ansible_deployment_evidence_contract()
    inspection = inspect_ansible_deployment_sources(root=root)
    return {
        "phase": "PHASE-32",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": contract,
        "ansible_source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": contract["remaining_blockers_for_bhs_100"],
    }


def _inspect_deploy_playbook(text: str) -> dict[str, bool]:
    return {
        "declares_deploy_play": "Deploy EDC_TRANSLATION Kubernetes surfaces" in text,
        "targets_edc_control": "hosts: edc_control" in text,
        "disables_gather_facts": "gather_facts: false" in text,
        "binds_edc_translation_role": "role: edc_translation" in text,
    }


def _inspect_inventory(text: str) -> dict[str, bool]:
    return {
        "declares_edc_control_group": "[edc_control]" in text,
        "uses_localhost_control_plane": "localhost" in text,
        "uses_local_connection": "ansible_connection=local" in text,
        "omits_cluster_specific_hosts": "kubeconfig" not in text.casefold()
        and "https://" not in text.casefold(),
    }


def _inspect_group_vars(text: str) -> dict[str, bool]:
    lower_text = text.casefold()
    return {
        "declares_non_secret_defaults": "non-secret defaults only" in lower_text,
        "declares_namespace": "edc_namespace:" in text,
        "declares_release_name": "edc_release_name:" in text,
        "declares_chart_path": "edc_chart_path:" in text,
        "declares_image": "edc_image:" in text,
        "declares_auth_secret_references": "existing_secret:" in text
        and "jwt_secret_key:" in text,
        "declares_worker_settings": "edc_worker:" in text,
        "declares_mcp_settings": "edc_mcp:" in text,
        "declares_queue_settings": "edc_queue:" in text,
        "declares_model_cache": "edc_model_cache:" in text,
        "declares_gpu_profiles": "edc_gpu:" in text
        and "gpu-1x16:" in text
        and "gpu-1x24:" in text,
        "declares_strimzi_settings": "edc_strimzi:" in text,
        "declares_postgres_settings": "edc_postgres:" in text,
        "keeps_worker_disabled_by_default": "enabled: false" in text
        and "replicas: 0" in text,
        "omits_obvious_inline_secret_material": not _contains_secret_material(text),
    }


def _inspect_role_tasks(text: str) -> dict[str, bool]:
    return {
        "validates_gpu_profile": "Validate selected GPU profile" in text
        and "edc_gpu.profile in edc_gpu.profiles" in text,
        "validates_secret_references": "Validate secret references are names only"
        in text
        and "not search('://')" in text,
        "validates_strimzi_when_enabled": "Validate Strimzi cluster label when enabled"
        in text,
        "validates_keda_when_enabled": "Validate KEDA Kafka scale inputs when enabled"
        in text,
        "creates_namespace": "Create namespace" in text
        and "kind: Namespace" in text,
        "creates_queue_config": "Create queue configuration" in text
        and "kind: ConfigMap" in text,
        "creates_model_cache_claim": "Create model cache claim" in text
        and "kind: PersistentVolumeClaim" in text,
        "creates_optional_strimzi_topic": "Create optional Strimzi topic" in text
        and "kind: KafkaTopic" in text,
        "deploys_api_helm_release": "Deploy API Helm release" in text
        and "kubernetes.core.helm" in text,
        "uses_kubernetes_collection": "kubernetes.core.k8s" in text
        and "kubernetes.core.helm" in text,
        "renders_helm_values_template": "lookup('ansible.builtin.template'" in text
        and "helm-values.yaml.j2" in text,
    }


def _inspect_helm_values_template(text: str) -> dict[str, bool]:
    return {
        "maps_api_image_service": "replicaCount:" in text
        and "image:" in text
        and "service:" in text,
        "maps_auth_secret_references": "existingSecret:" in text
        and "jwtSecretKey:" in text,
        "maps_network_policy_and_ingress": "networkPolicy:" in text
        and "ingress:" in text,
        "maps_keda": "keda:" in text and "lagThreshold:" in text,
        "maps_worker": "worker:" in text
        and "runtimeAdapterVerified:" in text,
        "maps_mcp": "mcp:" in text and "runtimeHttpServerVerified:" in text,
        "maps_model_cache": "modelCache:" in text and "existingClaim:" in text,
        "maps_gpu_profile": "gpuProfile:" in text
        and "ct2Device:" in text
        and "maxLoadedModels:" in text,
        "maps_cnpg_and_strimzi": "cnpg:" in text and "strimzi:" in text,
        "maps_ct2_and_smoke": "translation:" in text
        and "ct2:" in text
        and "autoRoute:" in text,
    }


def _inspect_readme(text: str) -> dict[str, bool]:
    return {
        "documents_layout": "## Layout" in text
        and "playbooks/deploy.yml" in text,
        "documents_runtime_requirement": "ansible-playbook` on `PATH` is required"
        in text,
        "documents_version_probe": "ansible-playbook --version" in text,
        "documents_default_check_diff": ANSIBLE_CHECK_DIFF_COMMAND in text,
        "documents_component_check_diff": "edc_worker={enabled: true" in text
        and "edc_mcp={enabled: true" in text,
        "documents_gpu_model_cache_check_diff": "edc_model_cache={enabled: true"
        in text
        and "edc_gpu={profile: gpu-1x16}" in text,
        "documents_external_inventory_for_apply": "-i <inventory>" in text,
        "documents_secrets_out_of_version_control": "Keep environment files" in text
        and "out of\nversion control" in text,
    }


def _source_blockers(
    file_existence: dict[str, bool],
    inspections: dict[str, dict[str, bool]],
) -> list[str]:
    blockers = [
        f"missing required Ansible file: {REQUIRED_ANSIBLE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    for section, checks in inspections.items():
        for check_name, passed in checks.items():
            if not passed:
                blockers.append(f"{section}.{check_name} did not pass source inspection")
    return blockers


def _contains_secret_material(text: str) -> bool:
    if any(marker.casefold() in text.casefold() for marker in SECRET_MATERIAL_MARKERS):
        return True

    empty_values = {"", "''", '""', "{}", "[]"}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        normalized_key = key.strip().casefold()
        normalized_value = value.strip()
        if normalized_key in SENSITIVE_INLINE_KEYS and normalized_value not in empty_values:
            return True
    return False


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
