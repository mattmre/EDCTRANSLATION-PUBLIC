from __future__ import annotations

from pathlib import Path

from edc_translation.rollout_evidence import (
    BHS_100_BLOCKERS,
    PHASE40_BHS_REQUIREMENTS,
    describe_phase40_bhs_100_blockers,
    inspect_rollout_platform_sources,
    phase40_rollout_evidence_summary,
    phase40_typed_production_evidence_requirements,
    rollout_platform_evidence_contract,
    validate_phase40_platform_evidence_artifacts,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase40_contract_is_dependency_free_and_nonclaiming() -> None:
    contract = rollout_platform_evidence_contract()

    assert contract["phase"] == "PHASE-40"
    assert contract["scope"] == "local_rollout_smoke_rollback_backup_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["forbidden_runtime_commands"] == [
        "helm",
        "kubectl",
        "kind",
        "psql",
    ]
    assert "scripts/capture-platform-evidence.ps1" in (
        contract["required_source_files"].values()
    )
    assert "scripts/capture-local-kind-evidence.ps1" in (
        contract["required_source_files"].values()
    )
    assert set(contract["bhs_requirements"]) == set(PHASE40_BHS_REQUIREMENTS)
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase40_typed_requirements_cover_all_required_artifacts() -> None:
    requirements = phase40_typed_production_evidence_requirements()

    assert set(requirements) == {
        "kubeconfig_cluster_identity",
        "rollout",
        "smoke",
        "rollback",
        "backup",
        "restore",
    }
    assert requirements["kubeconfig_cluster_identity"]["env"] == "KUBECONFIG"
    assert "cluster_identity_recorded" in (
        requirements["kubeconfig_cluster_identity"]["required_controls"]
    )
    assert requirements["rollout"]["required_controls"] == ["rollout_completed"]
    assert requirements["smoke"]["required_controls"] == ["production_smoke_passed"]
    assert requirements["rollback"]["required_controls"] == [
        "rollback_test_recorded"
    ]
    assert requirements["backup"]["required_controls"] == [
        "backup_completed",
        "recovery_point_recorded",
    ]
    assert requirements["restore"]["required_controls"] == ["restore_drill_passed"]
    assert "post_restore_smoke_ref" in requirements["restore"]["required_fields"]


def test_phase40_source_inspection_finds_scripts_templates_and_values() -> None:
    inspection = inspect_rollout_platform_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["platform_script"].values())
    assert all(inspection["local_kind_script"].values())

    for template_checks in inspection["helm_templates"].values():
        assert all(template_checks.values())

    for profile_checks in inspection["values_profiles"].values():
        assert all(profile_checks.values())

    assert inspection["platform_script"]["writes_kubeconfig_artifact"] is True
    assert (
        inspection["platform_script"]["writes_rollout_smoke_rollback_artifact"]
        is True
    )
    assert inspection["platform_script"]["writes_backup_restore_artifact"] is True
    assert (
        inspection["local_kind_script"]["does_not_write_backup_restore_artifact"]
        is True
    )
    assert inspection["values_profiles"]["production"]["immediate_backup_enabled"]
    assert inspection["values_profiles"]["kind_overnight"]["documents_no_production_claim"]
    assert inspection["source_blockers"] == []
    assert inspection["claimable_bhs_100"] is False


def test_platform_evidence_keeps_offline_snapshot_bypass_out_of_artifacts() -> None:
    script = (ROOT / "scripts/capture-platform-evidence.ps1").read_text(
        encoding="utf-8"
    )

    assert "offlineRenderValidation" not in script
    assert "--show-only templates/externalsecret.yaml" in script
    assert 'r.output -match "kind: ExternalSecret"' in script
    assert 'r.output -match "Source: edc-translation/templates/externalsecret.yaml"' in script
    assert 'r.output -notmatch "(?m)^kind: Secret$"' in script
    assert 'r.output -notmatch "stringData:"' in script
    assert 'artifact_type = "edc_translation_local_source_inspection"' in script
    assert 'production_or_live_evidence_claimed = $false' in script
    assert 'eligible_for_live_platform_promotion = $false' in script
    secret_manager_block = script.split(
        'TRANSLATION_SECRET_MANAGER_EVIDENCE = Write-Evidence "secret-manager"', 1
    )[1].split("TRANSLATION_BACKUP_RESTORE_EVIDENCE", 1)[0]
    assert "no_plaintext_secret_values" not in secret_manager_block


def test_phase40_source_inspection_is_fail_closed_for_missing_root(
    tmp_path: Path,
) -> None:
    inspection = inspect_rollout_platform_sources(root=tmp_path)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["platform_script"].values())
    assert not any(inspection["local_kind_script"].values())

    for template_checks in inspection["helm_templates"].values():
        assert not any(template_checks.values())
    for profile_checks in inspection["values_profiles"].values():
        assert not any(profile_checks.values())

    assert any(
        blocker.startswith("missing required source file:")
        for blocker in inspection["source_blockers"]
    )
    assert any(
        "platform_script.writes_kubeconfig_artifact did not pass source inspection"
        in blocker
        for blocker in inspection["source_blockers"]
    )


def test_phase40_artifact_validation_accepts_complete_bhs_shapes_only() -> None:
    result = validate_phase40_platform_evidence_artifacts(_complete_artifacts())

    assert result["shape_valid"] is True
    assert result["bhs_100_artifact_requirements_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["artifact_declares_production_or_approved_staging_evidence"] is True
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert set(result["validated_requirements"]) == {
        "kubeconfig",
        "rollout-smoke-rollback",
        "backup-restore",
    }


def test_phase40_artifact_validation_rejects_missing_and_failed_controls() -> None:
    artifacts = _complete_artifacts()
    del artifacts["TRANSLATION_BACKUP_RESTORE_EVIDENCE"]
    artifacts["KUBECONFIG"]["environment"] = "local-kind"
    artifacts["KUBECONFIG"]["controls"][0]["evidence_ref"] = ""
    artifacts["TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE"]["controls"][2][
        "passed"
    ] = False

    result = validate_phase40_platform_evidence_artifacts(artifacts)

    assert result["shape_valid"] is False
    assert result["bhs_100_artifact_requirements_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert "artifacts.backup-restore" in result["missing"]
    assert (
        "artifacts.kubeconfig.controls.cluster_identity_recorded.evidence_ref"
        in result["missing"]
    )
    assert any(
        "artifacts.kubeconfig.environment must be production or approved_staging"
        in item
        for item in result["rejected"]
    )
    assert any("rollback_test_recorded must have passed=true" in item for item in result["rejected"])
    assert result["requirements"]["backup-restore"]["valid"] is False
    assert result["claimable_bhs_100"] is False


def test_phase40_summary_remains_partial_and_nonclaimable() -> None:
    summary = phase40_rollout_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-40"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["source_blockers"] == []
    assert describe_phase40_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def _complete_artifacts() -> dict[str, dict]:
    return {
        "KUBECONFIG": _artifact(
            "kubeconfig",
            (
                "cluster_identity_recorded",
                "kubectl_context_verified",
                "operator_access_reviewed",
            ),
        ),
        "TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE": _artifact(
            "rollout-smoke-rollback",
            (
                "rollout_completed",
                "production_smoke_passed",
                "rollback_test_recorded",
            ),
        ),
        "TRANSLATION_BACKUP_RESTORE_EVIDENCE": _artifact(
            "backup-restore",
            (
                "backup_completed",
                "restore_drill_passed",
                "recovery_point_recorded",
            ),
        ),
    }


def _artifact(requirement: str, controls: tuple[str, ...]) -> dict:
    return {
        "artifact_type": "edc_translation_production_evidence",
        "requirement": requirement,
        "status": "passed",
        "environment": "approved_staging",
        "reviewed_by": "tier-b-reviewer",
        "timestamp": "2026-05-24T12:00:00Z",
        "namespace": "edc-translation",
        "release": "edc-translation-prod",
        "context": "redacted-prod-context",
        "controls": [_control(control_id) for control_id in controls],
    }


def _control(control_id: str) -> dict:
    return {
        "id": control_id,
        "passed": True,
        "evidence_ref": f"out/{control_id}.sha256",
        "command": f"reviewed command for {control_id}",
    }
