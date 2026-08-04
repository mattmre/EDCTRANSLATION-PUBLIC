"""Offline PHASE-40 rollout/smoke/rollback/backup evidence helpers.

These helpers inspect checked-in scripts and Helm chart source only. They do
not run helm, kubectl, kind, psql, or any cluster runtime, and they do not
claim production/live BHS closure.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence


HELM_CHART_DIR = "helm/edc-translation"

PHASE40_BHS_REQUIREMENTS = {
    "kubeconfig": {
        "env": "KUBECONFIG",
        "description": "kubeconfig and cluster identity evidence",
        "controls": (
            "cluster_identity_recorded",
            "kubectl_context_verified",
            "operator_access_reviewed",
        ),
        "sections": ("kubeconfig_cluster_identity",),
    },
    "rollout-smoke-rollback": {
        "env": "TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE",
        "description": "rollout, smoke, and rollback evidence",
        "controls": (
            "rollout_completed",
            "production_smoke_passed",
            "rollback_test_recorded",
        ),
        "sections": ("rollout", "smoke", "rollback"),
    },
    "backup-restore": {
        "env": "TRANSLATION_BACKUP_RESTORE_EVIDENCE",
        "description": "backup, restore, and recovery-point evidence",
        "controls": (
            "backup_completed",
            "restore_drill_passed",
            "recovery_point_recorded",
        ),
        "sections": ("backup", "restore"),
    },
}

REQUIRED_SOURCE_FILES = {
    "platform_capture_script": "scripts/capture-platform-evidence.ps1",
    "local_kind_capture_script": "scripts/capture-local-kind-evidence.ps1",
    "base_values": f"{HELM_CHART_DIR}/values.yaml",
    "production_values": f"{HELM_CHART_DIR}/values-production.yaml",
    "staging_values": f"{HELM_CHART_DIR}/values-staging.yaml",
    "kind_local_values": f"{HELM_CHART_DIR}/values-kind-local.yaml",
    "kind_overnight_values": f"{HELM_CHART_DIR}/values-kind-overnight.yaml",
    "api_deployment_template": f"{HELM_CHART_DIR}/templates/deployment.yaml",
    "mcp_deployment_template": f"{HELM_CHART_DIR}/templates/mcp-deployment.yaml",
    "worker_deployment_template": f"{HELM_CHART_DIR}/templates/worker-deployment.yaml",
    "cnpg_template": f"{HELM_CHART_DIR}/templates/cnpg.yaml",
    "prod_required_template": f"{HELM_CHART_DIR}/templates/prod-required.yaml",
}

PLATFORM_SCRIPT_TOKENS = {
    "writes_typed_bhs_artifacts": (
        'artifact_type = "edc_translation_production_evidence"'
    ),
    "records_approved_staging_scope": 'environment = "approved_staging"',
    "captures_cluster_info": "kubectl --context $Context cluster-info",
    "verifies_kube_context": "kubectl config get-contexts $Context",
    "reviews_operator_access": (
        "kubectl --context $Context auth can-i --list -n $Namespace"
    ),
    "writes_kubeconfig_artifact": 'KUBECONFIG = Write-Evidence "kubeconfig"',
    "writes_backup_restore_artifact": (
        'TRANSLATION_BACKUP_RESTORE_EVIDENCE = Write-Evidence "backup-restore"'
    ),
    "writes_rollout_smoke_rollback_artifact": (
        "TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE = "
        'Write-Evidence "rollout-smoke-rollback"'
    ),
    "checks_api_rollout": (
        "rollout status deployment/$Release-edc-translation --timeout=120s"
    ),
    "checks_mcp_rollout": (
        "rollout status deployment/$Release-edc-translation-mcp --timeout=120s"
    ),
    "runs_in_pod_api_smoke": "/api/v1/translation/jobs/text",
    "records_helm_history": (
        "helm history $Release --namespace $Namespace --kube-context $Context -o json"
    ),
    "executes_helm_rollback": (
        "helm rollback $Release $currentRevision --namespace $Namespace "
        "--kube-context $Context --wait --timeout 180s"
    ),
    "checks_cnpg_backup": (
        "get backup.postgresql.cnpg.io edc-translation-postgres-manual -o json"
    ),
    "checks_cnpg_restore": (
        "get cluster.postgresql.cnpg.io edc-translation-postgres-restore -o json"
    ),
    "records_recovery_point": "jsonpath='{.status.startedAt}'",
    "control_cluster_identity_recorded": (
        'New-Control "cluster_identity_recorded"'
    ),
    "control_kubectl_context_verified": (
        'New-Control "kubectl_context_verified"'
    ),
    "control_operator_access_reviewed": (
        'New-Control "operator_access_reviewed"'
    ),
    "control_rollout_completed": 'New-Control "rollout_completed"',
    "control_production_smoke_passed": (
        'New-Control "production_smoke_passed"'
    ),
    "control_rollback_test_recorded": (
        'New-Control "rollback_test_recorded"'
    ),
    "control_backup_completed": 'New-Control "backup_completed"',
    "control_restore_drill_passed": 'New-Control "restore_drill_passed"',
    "control_recovery_point_recorded": (
        'New-Control "recovery_point_recorded"'
    ),
}

LOCAL_KIND_SCRIPT_TOKENS = {
    "declares_local_kind_scope": (
        "local kind cluster evidence; requires operator acceptance before "
        "production-live BHS claim"
    ),
    "writes_kubeconfig_artifact": 'Write-Evidence "kubeconfig.kind-local.json"',
    "writes_rollout_smoke_rollback_artifact": (
        'Write-Evidence "rollout-smoke-rollback.kind-local.json"'
    ),
    "checks_api_rollout": (
        "rollout status deployment/$Release-edc-translation --timeout=120s"
    ),
    "checks_mcp_rollout": (
        "rollout status deployment/$Release-edc-translation-mcp --timeout=120s"
    ),
    "runs_api_smoke": "/api/v1/translation/jobs/text",
    "runs_mcp_readyz_smoke": "http://127.0.0.1:8081/readyz",
    "rollout_rollback_control_is_exercise_gated": (
        "passed = [bool]$ExerciseRollback"
    ),
}

API_TEMPLATE_TOKENS = {
    "defines_deployment": "kind: Deployment",
    "uses_configured_replica_count": "replicas: {{ .Values.replicaCount }}",
    "declares_auto_route_smoke_init_container": "name: auto-route-smoke",
    "runs_smoke_auto_route_cli": "smoke-auto-route",
    "has_readyz_probe": "path: /readyz",
    "has_healthz_probe": "path: /healthz",
}

MCP_TEMPLATE_TOKENS = {
    "guarded_by_mcp_enabled": "{{- if .Values.mcp.enabled }}",
    "defines_deployment": "kind: Deployment",
    "uses_configured_replica_count": "replicas: {{ .Values.mcp.replicaCount }}",
    "has_readyz_probe": "path: /readyz",
    "has_healthz_probe": "path: /healthz",
}

WORKER_TEMPLATE_TOKENS = {
    "guarded_by_worker_enabled": "{{- if .Values.worker.enabled }}",
    "uses_configured_replica_count": "replicas: {{ .Values.worker.replicaCount }}",
    "passes_queue_backend": '"--queue-backend"',
    "passes_model_profile": '"--model-profile"',
}

CNPG_TEMPLATE_TOKENS = {
    "guarded_by_cnpg_enabled": "{{- if .Values.cnpg.enabled }}",
    "declares_cluster": "kind: Cluster",
    "declares_scheduled_backup": "kind: ScheduledBackup",
    "ties_backup_to_cluster": "backupOwnerReference: self",
    "declares_immediate_backup": "kind: Backup",
    "uses_configured_immediate_backup_name": (
        "name: {{ .Values.cnpg.backups.immediateName }}"
    ),
    "records_external_snapshot_retention": (
        "edc-translation.io/snapshot-retention-management"
    ),
}

PROD_REQUIRED_TOKENS = {
    "requires_worker": "production profile requires worker.enabled=true",
    "requires_mcp": "production profile requires mcp.enabled=true",
    "requires_cnpg": "production profile requires cnpg.enabled=true",
    "requires_keda": "production profile requires keda.enabled=true",
    "requires_strimzi": "production profile requires strimzi.enabled=true",
}

VALUES_PROFILE_TOKENS = {
    "base": {
        "declares_local_environment": "environment: local",
        "declares_non_production_default": "production: false",
        "default_replica_count": "replicaCount: 1",
        "defines_smoke_auto_route": "smoke:\n    autoRoute:",
        "defaults_cnpg_off": "cnpg:\n  enabled: false",
        "defines_manual_backup_name": (
            "immediateName: edc-translation-postgres-manual"
        ),
        "defines_backup_schedule": 'schedule: "0 0 3 * * *"',
        "defines_snapshot_method": "method: volumeSnapshot",
        "defines_snapshot_class": "className: edc-translation-postgres-snapshots",
    },
    "production": {
        "declares_production_environment": "environment: production",
        "declares_production_flag": "production: true",
        "api_replicas_three": "replicaCount: 3",
        "worker_enabled": "worker:\n  enabled: true",
        "mcp_enabled": "mcp:\n  enabled: true",
        "cnpg_enabled": "cnpg:\n  enabled: true",
        "cnpg_instances_three": "instances: 3",
        "backups_enabled": "backups:\n    enabled: true",
        "immediate_backup_enabled": "immediate: true",
        "manual_backup_name": "immediateName: edc-translation-postgres-manual",
        "backup_schedule": 'schedule: "0 0 3 * * *"',
        "snapshot_method": "method: volumeSnapshot",
        "snapshot_class": "className: edc-translation-postgres-snapshots",
    },
    "staging": {
        "declares_approved_staging": "environment: approved_staging",
        "worker_enabled": "worker:\n  enabled: true",
        "mcp_enabled": "mcp:\n  enabled: true",
        "cnpg_enabled": "cnpg:\n  enabled: true",
        "documents_backups_disabled": "backups:\n    enabled: false",
    },
    "kind_local": {
        "declares_local_kind": "environment: local-kind",
        "documents_local_scope": "*local* Kubernetes cluster",
        "mcp_enabled": "mcp:\n  enabled: true",
        "uses_local_queue_backend": "queueBackend: local",
        "cnpg_disabled": "cnpg:\n  enabled: false",
    },
    "kind_overnight": {
        "declares_local_staging_candidate": (
            "environment: local-staging-candidate"
        ),
        "documents_typed_local_only": (
            'Produces "local-staging-candidate" typed evidence artifacts only.'
        ),
        "documents_no_production_claim": "Never used for production claims.",
        "worker_enabled": "worker:\n  enabled: true",
        "mcp_enabled": "mcp:\n  enabled: true",
        "cnpg_enabled": "cnpg:\n  enabled: true",
        "backups_enabled": "backups:\n    enabled: true",
        "backup_schedule": 'schedule: "0 0 3 * * *"',
        "inherits_external_snapshot_retention": "backups:\n    enabled: true",
    },
}

TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS = {
    "kubeconfig_cluster_identity": {
        "bhs_requirement": "kubeconfig",
        "env": "KUBECONFIG",
        "required_controls": (
            "cluster_identity_recorded",
            "kubectl_context_verified",
            "operator_access_reviewed",
        ),
        "required_fields": (
            "artifact_type",
            "requirement",
            "status",
            "environment",
            "reviewed_by",
            "timestamp",
            "namespace",
            "context",
            "controls",
        ),
        "minimum_expectations": (
            "Cluster identity is recorded from the approved context.",
            "The kubectl context is explicitly verified.",
            "Operator access is reviewed for the target namespace.",
        ),
    },
    "rollout": {
        "bhs_requirement": "rollout-smoke-rollback",
        "env": "TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE",
        "required_controls": ("rollout_completed",),
        "required_fields": (
            "deployment_names",
            "namespace",
            "rollout_command_ref",
            "available_replicas",
            "observed_generation",
        ),
        "minimum_expectations": (
            "API and MCP Deployment rollout status is captured.",
            "Available replicas satisfy the configured Helm values.",
            "Evidence is tied to namespace, release, and repository revision.",
        ),
    },
    "smoke": {
        "bhs_requirement": "rollout-smoke-rollback",
        "env": "TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE",
        "required_controls": ("production_smoke_passed",),
        "required_fields": (
            "smoke_command_ref",
            "request_payload_ref",
            "provider_id",
            "job_id",
            "job_status",
            "response_digest",
        ),
        "minimum_expectations": (
            "In-cluster API smoke completes through the deployed service path.",
            "Smoke output records a job id, status, and retained digest.",
            "Mock-only or local-only proof is clearly labeled and bounded.",
        ),
    },
    "rollback": {
        "bhs_requirement": "rollout-smoke-rollback",
        "env": "TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE",
        "required_controls": ("rollback_test_recorded",),
        "required_fields": (
            "helm_history_before_ref",
            "rollback_revision",
            "rollback_command_ref",
            "helm_history_after_ref",
            "post_rollback_rollout_ref",
        ),
        "minimum_expectations": (
            "Rollback revision is selected from reviewed Helm history.",
            "Rollback command completes and post-rollback rollout is reviewed.",
            "The artifact distinguishes an exercised rollback from a plan only.",
        ),
    },
    "backup": {
        "bhs_requirement": "backup-restore",
        "env": "TRANSLATION_BACKUP_RESTORE_EVIDENCE",
        "required_controls": (
            "backup_completed",
            "recovery_point_recorded",
        ),
        "required_fields": (
            "backup_name",
            "backup_status_ref",
            "started_at",
            "completed_at",
            "recovery_point_ref",
            "object_store_or_retention_ref",
        ),
        "minimum_expectations": (
            "CNPG Backup status proves a successful backup exists.",
            "Recovery point time is recorded from the target cluster.",
            "Backup storage and retention evidence is externally reviewed.",
        ),
    },
    "restore": {
        "bhs_requirement": "backup-restore",
        "env": "TRANSLATION_BACKUP_RESTORE_EVIDENCE",
        "required_controls": ("restore_drill_passed",),
        "required_fields": (
            "restore_drill_id",
            "source_backup_name",
            "restore_cluster_name",
            "restore_status_ref",
            "post_restore_smoke_ref",
        ),
        "minimum_expectations": (
            "Restore drill targets an isolated cluster or namespace.",
            "Restore status is captured from an approved runtime.",
            "Post-restore smoke proves the recovered service/data path works.",
        ),
    },
}

BHS_100_BLOCKERS = (
    "No reviewed production or approved-staging kubeconfig/cluster identity "
    "artifact tied to the current commit is captured here.",
    "No reviewed rollout status transcript for API and MCP deployments is "
    "captured here.",
    "No reviewed in-cluster smoke artifact proving the deployed request path is "
    "captured here.",
    "No reviewed rollback exercise artifact with pre/post Helm history is "
    "captured here.",
    "No reviewed successful backup artifact and recovery point from the target "
    "cluster is captured here.",
    "No reviewed restore drill artifact with post-restore smoke is captured "
    "here.",
    "Local script/template/source inspection cannot raise production/live BHS "
    "to 100.",
)

_REQUIREMENT_ALIASES = {
    "KUBECONFIG": "kubeconfig",
    "kubeconfig": "kubeconfig",
    "TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE": "rollout-smoke-rollback",
    "rollout-smoke-rollback": "rollout-smoke-rollback",
    "TRANSLATION_BACKUP_RESTORE_EVIDENCE": "backup-restore",
    "backup-restore": "backup-restore",
}


def rollout_platform_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-40 local rollout evidence contract."""

    return {
        "phase": "PHASE-40",
        "scope": "local_rollout_smoke_rollback_backup_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "forbidden_runtime_commands": ["helm", "kubectl", "kind", "psql"],
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "bhs_requirements": {
            requirement: {
                "env": spec["env"],
                "description": spec["description"],
                "controls": list(spec["controls"]),
                "sections": list(spec["sections"]),
            }
            for requirement, spec in PHASE40_BHS_REQUIREMENTS.items()
        },
        "typed_production_evidence_requirements": (
            phase40_typed_production_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase40_typed_production_evidence_requirements() -> dict[str, Any]:
    """Return typed external evidence requirements for PHASE-40 closure."""

    return {
        section: {
            "bhs_requirement": requirement["bhs_requirement"],
            "env": requirement["env"],
            "required_controls": list(requirement["required_controls"]),
            "required_fields": list(requirement["required_fields"]),
            "minimum_expectations": list(requirement["minimum_expectations"]),
        }
        for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items()
    }


def inspect_rollout_platform_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in PHASE-40 scripts and Helm sources only."""

    root_path = Path(root)
    paths = {
        key: root_path / relative_path
        for key, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {key: _read_text(path) for key, path in paths.items()}
    file_existence = {key: path.is_file() for key, path in paths.items()}

    platform_script = _token_results(
        texts["platform_capture_script"],
        PLATFORM_SCRIPT_TOKENS,
    )
    local_kind_script = _inspect_local_kind_script(
        texts["local_kind_capture_script"],
    )
    helm_templates = {
        "api_deployment": _token_results(
            texts["api_deployment_template"],
            API_TEMPLATE_TOKENS,
        ),
        "mcp_deployment": _token_results(
            texts["mcp_deployment_template"],
            MCP_TEMPLATE_TOKENS,
        ),
        "worker_deployment": _token_results(
            texts["worker_deployment_template"],
            WORKER_TEMPLATE_TOKENS,
        ),
        "cnpg": _token_results(texts["cnpg_template"], CNPG_TEMPLATE_TOKENS),
        "production_guards": _token_results(
            texts["prod_required_template"],
            PROD_REQUIRED_TOKENS,
        ),
    }
    values_profiles = {
        "base": _token_results(texts["base_values"], VALUES_PROFILE_TOKENS["base"]),
        "production": _token_results(
            texts["production_values"],
            VALUES_PROFILE_TOKENS["production"],
        ),
        "staging": _token_results(
            texts["staging_values"],
            VALUES_PROFILE_TOKENS["staging"],
        ),
        "kind_local": _token_results(
            texts["kind_local_values"],
            VALUES_PROFILE_TOKENS["kind_local"],
        ),
        "kind_overnight": _token_results(
            texts["kind_overnight_values"],
            VALUES_PROFILE_TOKENS["kind_overnight"],
        ),
    }
    source_blockers = _source_blockers(
        file_existence=file_existence,
        platform_script=platform_script,
        local_kind_script=local_kind_script,
        helm_templates=helm_templates,
        values_profiles=values_profiles,
    )

    return {
        "phase": "PHASE-40",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "paths": {key: str(path) for key, path in paths.items()},
        "file_existence": file_existence,
        "platform_script": platform_script,
        "local_kind_script": local_kind_script,
        "helm_templates": helm_templates,
        "values_profiles": values_profiles,
        "typed_production_evidence_requirements": (
            phase40_typed_production_evidence_requirements()
        ),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def validate_phase40_platform_evidence_artifacts(
    artifacts: Mapping[str, Any] | Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Validate PHASE-40 external artifact shape without claiming proof.

    This validates the same top-level control shape consumed by
    ``edc_translation.bhs_evidence`` for the three PHASE-40 BHS requirements.
    It does not authenticate cluster output, verify command digests, or convert
    the artifact into production/live proof.
    """

    normalized = _normalize_artifacts(artifacts)
    missing: list[str] = []
    rejected: list[str] = []
    requirement_results: dict[str, Any] = {}

    for requirement, spec in PHASE40_BHS_REQUIREMENTS.items():
        artifact = normalized.get(requirement)
        if not isinstance(artifact, Mapping):
            missing.append(f"artifacts.{requirement}")
            requirement_results[requirement] = {
                "valid": False,
                "missing_controls": list(spec["controls"]),
                "observed_controls": [],
            }
            continue

        result = _validate_bhs_artifact(requirement, spec, artifact)
        missing.extend(result["missing"])
        rejected.extend(result["rejected"])
        requirement_results[requirement] = {
            "valid": not result["missing"] and not result["rejected"],
            "missing_controls": result["missing_controls"],
            "observed_controls": result["observed_controls"],
        }

    valid = not missing and not rejected
    environments = {
        str(artifact.get("environment"))
        for artifact in normalized.values()
        if isinstance(artifact, Mapping) and artifact.get("environment")
    }
    return {
        "phase": "PHASE-40",
        "scope": "typed_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "artifact_declares_production_or_approved_staging_evidence": (
            bool(environments)
            and environments <= {"production", "approved_staging"}
        ),
        "shape_valid": valid,
        "bhs_100_artifact_requirements_valid": valid,
        "missing": missing,
        "rejected": rejected,
        "requirements": requirement_results,
        "validated_requirements": [
            requirement
            for requirement, result in requirement_results.items()
            if result["valid"]
        ],
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase40_rollout_evidence_summary(*, root: str | Path = ".") -> dict[str, Any]:
    """Combine the PHASE-40 contract and source inspection."""

    contract = rollout_platform_evidence_contract()
    inspection = inspect_rollout_platform_sources(root=root)
    return {
        "phase": "PHASE-40",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": contract,
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase40_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-40 source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_local_kind_script(text: str) -> dict[str, bool]:
    results = _token_results(text, LOCAL_KIND_SCRIPT_TOKENS)
    results["does_not_write_backup_restore_artifact"] = (
        bool(text) and "backup-restore" not in text
    )
    return results


def _validate_bhs_artifact(
    requirement: str,
    spec: Mapping[str, Any],
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    for field in (
        "artifact_type",
        "requirement",
        "status",
        "environment",
        "reviewed_by",
        "timestamp",
        "controls",
    ):
        if _is_blank(artifact.get(field)):
            missing.append(f"artifacts.{requirement}.{field}")

    if artifact.get("artifact_type") != "edc_translation_production_evidence":
        rejected.append(
            f"artifacts.{requirement}.artifact_type must be "
            "edc_translation_production_evidence"
        )
    if artifact.get("requirement") != requirement:
        rejected.append(f"artifacts.{requirement}.requirement must be {requirement}")
    if artifact.get("status") not in {"passed", "approved"}:
        rejected.append(f"artifacts.{requirement}.status must be passed or approved")
    if artifact.get("environment") not in {"production", "approved_staging"}:
        rejected.append(
            f"artifacts.{requirement}.environment must be production or "
            "approved_staging"
        )

    controls = artifact.get("controls")
    if not isinstance(controls, list):
        rejected.append(f"artifacts.{requirement}.controls must be a list")
        controls = []

    observed_controls: set[str] = set()
    for index, control in enumerate(controls):
        if not isinstance(control, Mapping):
            rejected.append(
                f"artifacts.{requirement}.controls[{index}] must be an object"
            )
            continue
        control_id = str(control.get("id", "")).strip()
        if control_id:
            observed_controls.add(control_id)
        if control.get("passed") is not True:
            rejected.append(
                f"artifacts.{requirement}.controls.{control_id or index} "
                "must have passed=true"
            )
        for field in ("id", "evidence_ref", "command"):
            if _is_blank(control.get(field)):
                missing.append(
                    f"artifacts.{requirement}.controls.{control_id or index}.{field}"
                )

    required_controls = {str(control) for control in spec["controls"]}
    missing_controls = sorted(required_controls - observed_controls)
    for control_id in missing_controls:
        missing.append(f"artifacts.{requirement}.controls.{control_id}")

    return {
        "missing": missing,
        "rejected": rejected,
        "missing_controls": missing_controls,
        "observed_controls": sorted(observed_controls),
    }


def _normalize_artifacts(
    artifacts: Mapping[str, Any] | Sequence[Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    normalized: dict[str, Mapping[str, Any]] = {}

    if isinstance(artifacts, Mapping):
        if artifacts.get("artifact_type") == "edc_translation_production_evidence":
            requirement = _requirement_from_artifact("", artifacts)
            if requirement:
                normalized[requirement] = artifacts
            return normalized

        for key, value in artifacts.items():
            if not isinstance(value, Mapping):
                continue
            requirement = _requirement_from_artifact(str(key), value)
            if requirement:
                normalized[requirement] = value
        return normalized

    if isinstance(artifacts, Sequence) and not isinstance(artifacts, (str, bytes)):
        for value in artifacts:
            if not isinstance(value, Mapping):
                continue
            requirement = _requirement_from_artifact("", value)
            if requirement:
                normalized[requirement] = value

    return normalized


def _requirement_from_artifact(key: str, artifact: Mapping[str, Any]) -> str:
    requirement = str(artifact.get("requirement") or "").strip()
    if requirement in PHASE40_BHS_REQUIREMENTS:
        return requirement
    return _REQUIREMENT_ALIASES.get(key, "")


def _source_blockers(
    *,
    file_existence: Mapping[str, bool],
    platform_script: Mapping[str, bool],
    local_kind_script: Mapping[str, bool],
    helm_templates: Mapping[str, Mapping[str, bool]],
    values_profiles: Mapping[str, Mapping[str, bool]],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    blockers.extend(_false_checks("platform_script", platform_script))
    blockers.extend(_false_checks("local_kind_script", local_kind_script))
    for template, checks in helm_templates.items():
        blockers.extend(_false_checks(f"helm_templates.{template}", checks))
    for profile, checks in values_profiles.items():
        blockers.extend(_false_checks(f"values_profiles.{profile}", checks))
    return blockers


def _false_checks(prefix: str, checks: Mapping[str, bool]) -> list[str]:
    return [
        f"{prefix}.{name} did not pass source inspection"
        for name, passed in checks.items()
        if not passed
    ]


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
