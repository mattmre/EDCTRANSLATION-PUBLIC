from __future__ import annotations

from pathlib import Path

from edc_translation.cnpg_evidence import (
    BHS_100_BLOCKERS,
    cnpg_postgres_evidence_contract,
    describe_phase34_bhs_100_blockers,
    inspect_cnpg_postgres_sources,
    phase34_cnpg_postgres_evidence_summary,
    phase34_typed_production_evidence_requirements,
    validate_cnpg_postgres_evidence_artifact,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase34_contract_is_dependency_free_and_nonclaiming():
    contract = cnpg_postgres_evidence_contract()

    assert contract["phase"] == "PHASE-34"
    assert contract["scope"] == "local_cnpg_postgres_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["forbidden_runtime_commands"] == ["helm", "kubectl", "psql"]
    assert "helm/edc-translation/templates/cnpg.yaml" in contract["source_files"].values()
    assert "edc_schema_migrations" in contract["postgres_durable_tables"]
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase34_typed_requirements_cover_all_production_sections():
    requirements = phase34_typed_production_evidence_requirements()

    assert set(requirements) == {
        "cluster",
        "migrations",
        "pooler",
        "retention",
        "backup",
        "restore",
    }
    assert "ready_instances" in requirements["cluster"]["required_fields"]
    assert "migration_table" in requirements["migrations"]["required_fields"]
    assert "connection_test_ref" in requirements["pooler"]["required_fields"]
    assert "legal_hold_status" in requirements["retention"]["required_fields"]
    assert "last_successful_backup" in requirements["backup"]["required_fields"]
    assert "post_restore_smoke_ref" in requirements["restore"]["required_fields"]


def test_phase34_source_inspection_finds_cnpg_template_and_profiles():
    inspection = inspect_cnpg_postgres_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["cnpg_template"].values())
    assert all(inspection["values_profiles"]["base"].values())
    assert all(inspection["values_profiles"]["production"].values())
    assert all(inspection["values_profiles"]["staging"].values())
    assert all(inspection["values_profiles"]["kind_overnight"].values())
    assert inspection["values_profiles"]["production"]["enables_immediate_backup"] is True
    assert inspection["values_profiles"]["production"]["enables_pooler"] is True
    assert inspection["values_profiles"]["production"]["enables_keda_postgres_trigger"] is True


def test_phase34_source_inspection_finds_controls_and_postgres_backend_contract():
    inspection = inspect_cnpg_postgres_sources(root=ROOT)

    assert all(inspection["control_templates"].values())
    backend = inspection["postgres_backend"]
    assert all(backend["source_contract"].values())
    assert all(backend["durable_tables"].values())
    assert backend["all_durable_tables_declared"] is True
    assert backend["source_contract"]["has_migration_runner"] is True
    assert backend["source_contract"]["has_skip_locked_queue_claim"] is True
    assert inspection["source_blockers"] == []


def test_phase34_source_inspection_is_fail_closed_for_missing_root(tmp_path):
    inspection = inspect_cnpg_postgres_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["cnpg_template"].values())
    assert not any(inspection["values_profiles"]["production"].values())
    assert not any(inspection["postgres_backend"]["source_contract"].values())
    assert inspection["postgres_backend"]["all_durable_tables_declared"] is False
    assert any("missing required source file" in item for item in inspection["source_blockers"])
    assert any(
        "cnpg_template.declares_cluster_kind did not pass source inspection" in item
        for item in inspection["source_blockers"]
    )


def test_phase34_typed_artifact_shape_validation_accepts_complete_shape_only():
    artifact = _complete_artifact()

    result = validate_cnpg_postgres_evidence_artifact(artifact)

    assert result["shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["artifact_declares_production_evidence"] is True
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert set(result["validated_sections"]) == {
        "cluster",
        "migrations",
        "pooler",
        "retention",
        "backup",
        "restore",
    }


def test_phase34_typed_artifact_shape_validation_rejects_gaps_and_mismatches():
    artifact = _complete_artifact()
    artifact["environment"] = "approved_staging"
    artifact["manual_reviewed"] = False
    del artifact["sections"]["restore"]["post_restore_smoke_ref"]
    artifact["sections"]["cluster"]["ready_instances"] = 2
    artifact["sections"]["migrations"]["migration_table"] = "schema_history"
    artifact["sections"]["restore"]["recovered_schema_version"] = "older"

    result = validate_cnpg_postgres_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert "sections.restore.post_restore_smoke_ref" in result["missing"]
    assert "environment must be production for PHASE-34 closure" in result["rejected"]
    assert "manual_reviewed must be true" in result["rejected"]
    assert any("ready_instances must be >=" in item for item in result["rejected"])
    assert any("migration_table must be edc_schema_migrations" in item for item in result["rejected"])
    assert any("recovered_schema_version must match" in item for item in result["rejected"])


def test_phase34_shape_validation_rejects_inverted_restore_window():
    artifact = _complete_artifact()
    artifact["sections"]["restore"]["restore_started_at"] = "2026-05-24T13:15:00Z"
    artifact["sections"]["restore"]["restore_completed_at"] = "2026-05-24T13:00:00Z"

    result = validate_cnpg_postgres_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert any(
        "restore_completed_at must be at or after restore_started_at" in item
        for item in result["rejected"]
    )
    assert result["claimable_bhs_100"] is False


def test_phase34_shape_validation_allows_equal_restore_window():
    artifact = _complete_artifact()
    same = "2026-05-24T13:00:00Z"
    artifact["sections"]["restore"]["restore_started_at"] = same
    artifact["sections"]["restore"]["restore_completed_at"] = same

    result = validate_cnpg_postgres_evidence_artifact(artifact)

    assert result["shape_valid"] is True
    assert not any(
        "restore_completed_at" in item for item in result["rejected"]
    )


def test_phase34_shape_validation_is_permissive_for_unparseable_restore_window():
    artifact = _complete_artifact()
    artifact["sections"]["restore"]["restore_started_at"] = "not-a-timestamp"
    artifact["sections"]["restore"]["restore_completed_at"] = "also-not"

    result = validate_cnpg_postgres_evidence_artifact(artifact)

    assert result["shape_valid"] is True
    assert not any(
        "restore_completed_at" in item for item in result["rejected"]
    )


def test_phase34_shape_validation_rejects_low_post_migration_table_count():
    artifact = _complete_artifact()
    artifact["sections"]["migrations"]["post_migration_table_count"] = 3

    result = validate_cnpg_postgres_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert any(
        "post_migration_table_count must be >=" in item
        for item in result["rejected"]
    )
    assert result["claimable_bhs_100"] is False


def test_phase34_shape_validation_accepts_table_count_at_or_above_durable_floor():
    artifact = _complete_artifact()
    artifact["sections"]["migrations"]["post_migration_table_count"] = 15

    result = validate_cnpg_postgres_evidence_artifact(artifact)

    assert result["shape_valid"] is True
    assert not any(
        "post_migration_table_count" in item for item in result["rejected"]
    )


def test_phase34_summary_remains_partial_and_nonclaimable():
    summary = phase34_cnpg_postgres_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-34"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["source_blockers"] == []
    assert describe_phase34_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def _complete_artifact() -> dict:
    schema_version = "2026_05_16_001"
    return {
        "artifact_type": "cnpg_postgres_data_plane_evidence",
        "schema_version": "phase34.v1",
        "environment": "production",
        "repository_revision": "abc123",
        "captured_at": "2026-05-24T12:00:00Z",
        "reviewer_id": "tier-b-reviewer",
        "review_ref": "REV-PHASE-34",
        "manual_reviewed": True,
        "sections": {
            "cluster": {
                "cluster_name": "edc-translation-postgres",
                "namespace": "edc-translation",
                "cnpg_operator_version": "1.25.0",
                "postgres_image": "ghcr.io/cloudnative-pg/postgresql:16",
                "instances": 3,
                "ready_instances": 3,
                "primary_pod": "edc-translation-postgres-1",
                "replication_state": "streaming",
                "storage_class": "fast",
                "storage_size": "200Gi",
                "kubectl_get_cluster_sha256": "sha256:cluster",
            },
            "migrations": {
                "schema_version": schema_version,
                "migration_table": "edc_schema_migrations",
                "applied_versions": [schema_version],
                "migration_command_sha256": "sha256:migration",
                "post_migration_table_count": 11,
                "app_revision": "abc123",
            },
            "pooler": {
                "pooler_name": "edc-translation-postgres-pooler-rw",
                "pool_mode": "transaction",
                "instances": 3,
                "ready_instances": 3,
                "service_name": "edc-translation-postgres-pooler-rw",
                "connection_test_ref": "out/pooler-smoke.sha256",
            },
            "retention": {
                "policy_name": "edc-postgres-retention",
                "retention_policy": "30d",
                "snapshot_storage_lifecycle_ref": "snapshot-policy:reviewed-30d",
                "legal_hold_status": "reviewed-none-active",
                "review_ref": "RET-PHASE-34",
            },
            "backup": {
                "scheduled_backup_name": "edc-translation-postgres-daily",
                "schedule": "0 0 3 * * *",
                "last_successful_backup": "backup-20260524",
                "backup_snapshot_ref": "snapshot://redacted/ref",
                "backup_status_ref": "out/backup-status.sha256",
            },
            "restore": {
                "restore_drill_id": "restore-20260524",
                "source_backup_name": "backup-20260524",
                "target_cluster_name": "edc-translation-postgres-restore",
                "restore_started_at": "2026-05-24T13:00:00Z",
                "restore_completed_at": "2026-05-24T13:15:00Z",
                "recovered_schema_version": schema_version,
                "post_restore_smoke_ref": "out/restore-smoke.sha256",
            },
        },
    }
