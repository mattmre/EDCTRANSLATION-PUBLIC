"""Offline PHASE-33 ArgoCD/GitOps topology evidence helpers.

These helpers inspect checked-in GitOps source files only. They intentionally
do not shell out to argocd, kubectl, kustomize, or cluster runtimes, and they
do not claim production/live BHS closure.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


GITOPS_ROOT = "gitops/argocd"

REQUIRED_GITOPS_FILES = {
    "root_kustomization": "gitops/argocd/kustomization.yaml",
    "project": "gitops/argocd/project.yaml",
    "root_application": "gitops/argocd/root-app.yaml",
    "applications_kustomization": "gitops/argocd/applications/kustomization.yaml",
    "operators_application": "gitops/argocd/applications/operators.yaml",
    "staging_application": (
        "gitops/argocd/applications/edc-translation-staging.yaml"
    ),
    "production_application": (
        "gitops/argocd/applications/edc-translation-prod.yaml"
    ),
    "operators_kustomization": "gitops/operators/kustomization.yaml",
}

PROJECT_DESTINATION_NAMESPACES = (
    "edc-translation",
    "edc-translation-staging",
    "cnpg-system",
    "kafka",
    "keda",
    "argocd",
)

APPLICATION_EXPECTATIONS: dict[str, dict[str, Any]] = {
    "root_application": {
        "name": "edc-translation-platform",
        "path": "gitops/argocd/applications",
        "namespace": "argocd",
        "value_files": (),
        "sync_wave": None,
    },
    "operators_application": {
        "name": "edc-translation-operators",
        "path": "gitops/operators",
        "namespace": "argocd",
        "value_files": (),
        "sync_wave": "0",
    },
    "staging_application": {
        "name": "edc-translation-staging",
        "path": "helm/edc-translation",
        "namespace": "edc-translation-staging",
        "value_files": ("values.yaml", "values-staging.yaml"),
        "sync_wave": "10",
    },
    "production_application": {
        "name": "edc-translation-prod",
        "path": "helm/edc-translation",
        "namespace": "edc-translation",
        "value_files": ("values.yaml", "values-production.yaml"),
        "sync_wave": "10",
    },
}

ARGOCD_RUNTIME_EVIDENCE_FIELDS = {
    "identity": (
        "artifact_schema",
        "phase",
        "repository",
        "git_revision",
        "argocd_namespace",
        "cluster_context_redacted",
        "captured_at",
        "reviewer",
    ),
    "application_state": (
        "application_name",
        "project",
        "source_repo_url",
        "source_target_revision",
        "source_path",
        "destination_server",
        "destination_namespace",
        "sync_status",
        "health_status",
        "observed_revision",
    ),
    "sync": (
        "operation_phase",
        "operation_started_at",
        "operation_finished_at",
        "automated_prune",
        "automated_self_heal",
        "sync_options",
    ),
    "diff": (
        "diff_command_or_api",
        "diff_status",
        "compared_revision",
        "diff_artifact_sha256",
        "drift_detected",
    ),
    "history": (
        "history_id",
        "history_revision",
        "history_deployed_at",
        "history_deployed_by",
    ),
    "rollback": (
        "rollback_revision",
        "rollback_history_id",
        "rollback_command_or_api",
        "rollback_plan_reviewed",
    ),
}

BHS_100_BLOCKERS = (
    "No reviewed ArgoCD Application CRD status artifact is captured here.",
    "No reviewed argocd app diff or equivalent API diff artifact is captured here.",
    "No reviewed ArgoCD operation history artifact is captured here.",
    "No rollback revision or rollback procedure proof from an approved ArgoCD instance is captured here.",
    "No approved cluster context, ArgoCD namespace, or target revision binding evidence is captured here.",
    "Local GitOps source inspection cannot raise production/live BHS to 100.",
)


def gitops_topology_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-33 local GitOps source evidence contract."""

    return {
        "phase": "PHASE-33",
        "scope": "local_offline_gitops_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "required_files": dict(REQUIRED_GITOPS_FILES),
        "required_project_destinations": list(PROJECT_DESTINATION_NAMESPACES),
        "required_applications": {
            name: dict(expectations)
            for name, expectations in APPLICATION_EXPECTATIONS.items()
        },
        "typed_runtime_evidence_contract": argocd_runtime_evidence_contract(),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def argocd_runtime_evidence_contract() -> dict[str, Any]:
    """Describe production ArgoCD evidence that must be captured externally."""

    return {
        "artifact_schema": "phase33.argocd_gitops_evidence.v1",
        "phase": "PHASE-33",
        "required_application_artifacts": [
            "edc-translation-platform",
            "edc-translation-operators",
            "edc-translation-staging",
            "edc-translation-prod",
        ],
        "required_sections": {
            section: list(fields)
            for section, fields in ARGOCD_RUNTIME_EVIDENCE_FIELDS.items()
        },
        "required_status_values": {
            "sync_status": "Synced",
            "health_status": "Healthy",
            "operation_phase": "Succeeded",
            "diff_status": "clean",
            "drift_detected": False,
        },
        "requires_rollback_revision": True,
        "requires_current_git_revision_binding": True,
        "requires_independent_manual_review": True,
        "accepted_capture_methods": [
            "argocd API export with immutable artifact hash",
            "argocd CLI output captured by an approved reviewer",
            "kubectl get application.argoproj.io JSON captured from an approved cluster",
        ],
        "capture_methods_executed_by_this_helper": [],
    }


def inspect_gitops_topology_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in ArgoCD/GitOps source text without invoking tools."""

    root_path = Path(root)
    paths = {
        key: root_path / relative_path
        for key, relative_path in REQUIRED_GITOPS_FILES.items()
    }
    texts = {key: _read_text(path) for key, path in paths.items()}

    file_existence = {key: path.is_file() for key, path in paths.items()}
    applications = {
        name: _inspect_application(texts[name], APPLICATION_EXPECTATIONS[name])
        for name in APPLICATION_EXPECTATIONS
    }
    inspections = {
        "root_kustomization": _inspect_root_kustomization(
            texts["root_kustomization"]
        ),
        "project": _inspect_project(texts["project"]),
        "applications_kustomization": _inspect_applications_kustomization(
            texts["applications_kustomization"]
        ),
        "operators_kustomization": _inspect_operators_kustomization(
            texts["operators_kustomization"]
        ),
        "applications": applications,
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": "PHASE-33",
        "scope": "gitops_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "paths": {key: str(path) for key, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "runtime_evidence_contract": argocd_runtime_evidence_contract(),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def phase33_gitops_evidence_summary(*, root: str | Path = ".") -> dict[str, Any]:
    """Combine the PHASE-33 contract and local source inspection."""

    contract = gitops_topology_evidence_contract()
    inspection = inspect_gitops_topology_sources(root=root)
    return {
        "phase": "PHASE-33",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": contract,
        "gitops_source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": contract["remaining_blockers_for_bhs_100"],
    }


def describe_phase33_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local GitOps source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_root_kustomization(text: str) -> dict[str, bool]:
    return {
        "is_kustomization": "kind: Kustomization" in text,
        "includes_project": "- project.yaml" in text,
        "includes_root_app": "- root-app.yaml" in text,
    }


def _inspect_project(text: str) -> dict[str, Any]:
    return {
        "is_argocd_project": "kind: AppProject" in text
        and "apiVersion: argoproj.io/v1alpha1" in text,
        "metadata_name": "name: edc-translation" in text,
        "metadata_namespace": "namespace: argocd" in text,
        "allows_source_repos": "sourceRepos:" in text and '- "*"' in text,
        "destination_namespaces": {
            namespace: f"namespace: {namespace}" in text
            for namespace in PROJECT_DESTINATION_NAMESPACES
        },
        "uses_in_cluster_server": (
            text.count("server: https://kubernetes.default.svc")
            >= len(PROJECT_DESTINATION_NAMESPACES)
        ),
        "declares_cluster_resource_whitelist": (
            "clusterResourceWhitelist:" in text
            and "namespaceResourceWhitelist:" in text
        ),
    }


def _inspect_applications_kustomization(text: str) -> dict[str, bool]:
    return {
        "is_kustomization": "kind: Kustomization" in text,
        "includes_operators": "- operators.yaml" in text,
        "includes_staging": "- edc-translation-staging.yaml" in text,
        "includes_production": "- edc-translation-prod.yaml" in text,
    }


def _inspect_operators_kustomization(text: str) -> dict[str, bool]:
    return {
        "is_kustomization": "kind: Kustomization" in text,
        "includes_namespaces": "- namespaces.yaml" in text,
    }


def _inspect_application(text: str, expectations: dict[str, Any]) -> dict[str, Any]:
    sync_wave = expectations["sync_wave"]
    value_files = expectations["value_files"]
    return {
        "is_argocd_application": "kind: Application" in text
        and "apiVersion: argoproj.io/v1alpha1" in text,
        "metadata_name": f"name: {expectations['name']}" in text,
        "metadata_namespace": "namespace: argocd" in text,
        "project": "project: edc-translation" in text,
        "repo_url_declared": "repoURL:" in text,
        "target_revision_main": "targetRevision: main" in text,
        "source_path": f"path: {expectations['path']}" in text,
        "destination_server": "server: https://kubernetes.default.svc" in text,
        "destination_namespace": (
            f"namespace: {expectations['namespace']}" in text
        ),
        "value_files": {
            value_file: f"- {value_file}" in text for value_file in value_files
        },
        "sync_wave": True
        if sync_wave is None
        else f'argocd.argoproj.io/sync-wave: "{sync_wave}"' in text,
        "automated_sync_policy": "syncPolicy:" in text and "automated:" in text,
        "prune_enabled": "prune: true" in text,
        "self_heal_enabled": "selfHeal: true" in text,
        "create_namespace_enabled": "- CreateNamespace=true" in text,
    }


def _source_blockers(
    file_existence: dict[str, bool],
    inspections: dict[str, Any],
) -> list[str]:
    blockers = [
        f"missing required GitOps file: {REQUIRED_GITOPS_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    blockers.extend(_flatten_failed_checks(inspections))
    return blockers


def _flatten_failed_checks(value: Any, prefix: str = "") -> list[str]:
    blockers: list[str] = []
    if isinstance(value, bool):
        if not value:
            blockers.append(f"{prefix} did not pass source inspection")
        return blockers
    if isinstance(value, dict):
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            blockers.extend(_flatten_failed_checks(child, child_prefix))
    return blockers


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
