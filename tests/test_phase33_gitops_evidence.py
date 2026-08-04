from __future__ import annotations

from pathlib import Path

from edc_translation.gitops_evidence import (
    BHS_100_BLOCKERS,
    argocd_runtime_evidence_contract,
    describe_phase33_bhs_100_blockers,
    gitops_topology_evidence_contract,
    inspect_gitops_topology_sources,
    phase33_gitops_evidence_summary,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase33_contract_is_dependency_free_and_non_claiming():
    contract = gitops_topology_evidence_contract()

    assert contract["phase"] == "PHASE-33"
    assert contract["scope"] == "local_offline_gitops_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert "gitops/argocd/root-app.yaml" in contract["required_files"].values()
    assert "edc-translation" in contract["required_project_destinations"]
    assert "edc-translation-prod" in (
        contract["required_applications"]["production_application"]["name"]
    )


def test_phase33_runtime_contract_requires_sync_diff_history_and_rollback():
    runtime_contract = argocd_runtime_evidence_contract()

    assert runtime_contract["artifact_schema"] == (
        "phase33.argocd_gitops_evidence.v1"
    )
    assert runtime_contract["required_status_values"] == {
        "sync_status": "Synced",
        "health_status": "Healthy",
        "operation_phase": "Succeeded",
        "diff_status": "clean",
        "drift_detected": False,
    }
    assert runtime_contract["requires_rollback_revision"] is True
    assert runtime_contract["requires_current_git_revision_binding"] is True
    assert runtime_contract["requires_independent_manual_review"] is True
    assert runtime_contract["capture_methods_executed_by_this_helper"] == []
    assert "sync" in runtime_contract["required_sections"]
    assert "diff" in runtime_contract["required_sections"]
    assert "history" in runtime_contract["required_sections"]
    assert "rollback" in runtime_contract["required_sections"]
    assert "rollback_revision" in runtime_contract["required_sections"]["rollback"]


def test_phase33_source_inspection_finds_current_gitops_topology():
    inspection = inspect_gitops_topology_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["root_kustomization"].values())
    assert inspection["project"]["is_argocd_project"] is True
    assert inspection["project"]["metadata_name"] is True
    assert inspection["project"]["metadata_namespace"] is True
    assert all(inspection["project"]["destination_namespaces"].values())
    assert inspection["project"]["uses_in_cluster_server"] is True
    assert all(inspection["applications_kustomization"].values())
    assert all(inspection["operators_kustomization"].values())


def test_phase33_source_inspection_validates_root_and_operator_apps():
    inspection = inspect_gitops_topology_sources(root=ROOT)
    applications = inspection["applications"]
    root_app = applications["root_application"]
    operators_app = applications["operators_application"]

    assert root_app["is_argocd_application"] is True
    assert root_app["metadata_name"] is True
    assert root_app["source_path"] is True
    assert root_app["destination_namespace"] is True
    assert root_app["automated_sync_policy"] is True
    assert root_app["prune_enabled"] is True
    assert root_app["self_heal_enabled"] is True
    assert root_app["create_namespace_enabled"] is True
    assert operators_app["source_path"] is True
    assert operators_app["destination_namespace"] is True
    assert operators_app["sync_wave"] is True


def test_phase33_source_inspection_validates_stage_and_prod_apps():
    inspection = inspect_gitops_topology_sources(root=ROOT)
    applications = inspection["applications"]
    staging = applications["staging_application"]
    production = applications["production_application"]

    assert staging["metadata_name"] is True
    assert staging["project"] is True
    assert staging["source_path"] is True
    assert staging["destination_namespace"] is True
    assert all(staging["value_files"].values())
    assert staging["sync_wave"] is True
    assert staging["automated_sync_policy"] is True
    assert staging["prune_enabled"] is True
    assert staging["self_heal_enabled"] is True
    assert production["metadata_name"] is True
    assert production["source_path"] is True
    assert production["destination_namespace"] is True
    assert all(production["value_files"].values())
    assert production["sync_wave"] is True
    assert production["create_namespace_enabled"] is True


def test_phase33_missing_sources_report_blockers(tmp_path: Path):
    inspection = inspect_gitops_topology_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert inspection["file_existence"]["root_application"] is False
    assert any(
        "missing required GitOps file" in blocker
        for blocker in inspection["source_blockers"]
    )
    assert any(
        "applications.production_application.metadata_name" in blocker
        for blocker in inspection["source_blockers"]
    )


def test_phase33_summary_remains_partial_and_nonclaimable():
    summary = phase33_gitops_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-33"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["gitops_source_inspection"]["source_blockers"] == []
    assert describe_phase33_bhs_100_blockers() == list(BHS_100_BLOCKERS)
    assert any("ArgoCD Application CRD status" in item for item in BHS_100_BLOCKERS)
    assert any("production/live BHS" in item for item in BHS_100_BLOCKERS)
