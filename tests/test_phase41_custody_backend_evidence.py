from __future__ import annotations

from pathlib import Path

from edc_translation.custody_backend_evidence import (
    BHS_100_BLOCKERS,
    custody_backend_evidence_contract,
    describe_phase41_bhs_100_blockers,
    inspect_custody_backend_sources,
    phase41_custody_backend_evidence_summary,
    phase41_typed_production_evidence_requirements,
    validate_custody_backend_evidence_artifact,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase41_contract_is_dependency_free_and_nonclaiming():
    contract = custody_backend_evidence_contract()

    assert contract["phase"] == "PHASE-41"
    assert contract["scope"] == "local_custody_backend_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["forbidden_runtime_commands"] == [
        "kubectl",
        "psql",
        "aws",
        "az",
        "gsutil",
        "curl",
    ]
    assert "edc_translation/custody.py" in contract["required_source_files"].values()
    assert (
        "edc_translation/postgres_backend.py"
        in contract["required_source_files"].values()
    )
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase41_typed_requirements_cover_bhs_100_production_sections():
    requirements = phase41_typed_production_evidence_requirements()

    assert set(requirements) == {
        "evidence_backend",
        "object_storage",
        "immutable_audit",
        "legal_hold",
        "authorized_downloads",
        "custody_integrity",
    }
    assert "evidence_bundle_table" in requirements["evidence_backend"]["required_fields"]
    assert "object_lock_enabled" in requirements["object_storage"]["required_fields"]
    assert "tamper_evident_chain" in requirements["immutable_audit"]["required_fields"]
    assert "retention_override_verified" in requirements["legal_hold"]["required_fields"]
    assert (
        "signed_url_ttl_seconds"
        in requirements["authorized_downloads"]["required_fields"]
    )
    assert "model_provenance_ref" in requirements["custody_integrity"]["required_fields"]
    assert all(
        item["provided_by_local_helper"] is False for item in requirements.values()
    )


def test_phase41_source_inspection_finds_local_custody_backend_surfaces():
    inspection = inspect_custody_backend_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["custody_helper"].values())
    assert all(inspection["provenance_helper"].values())
    assert all(inspection["provenance_tests"].values())
    assert all(inspection["service"].values())
    assert all(inspection["api"].values())
    assert all(inspection["cli"].values())
    assert all(inspection["stores"].values())
    assert inspection["source_blockers"] == []


def test_phase41_validate_custody_parser_selects_command_and_path():
    """Parser-level regression: validate-custody remains a real CLI subcommand."""

    from edc_translation.cli import build_parser

    args = build_parser().parse_args(["validate-custody", "bundle.json"])
    assert args.command == "validate-custody"
    assert args.bundle == "bundle.json"


def test_phase41_source_inspection_finds_postgres_and_bhs_guardrails():
    inspection = inspect_custody_backend_sources(root=ROOT)
    postgres = inspection["postgres_backend"]
    gaps = inspection["production_gap_indicators"]

    assert all(postgres["source_contract"].values())
    assert all(postgres["durable_custody_tables"].values())
    assert postgres["has_durable_custody_tables"] is True
    assert postgres["has_evidence_and_audit_adapters"] is True
    assert all(inspection["bhs_evidence_guardrails"].values())
    assert gaps["append_only_audit_declared"] is True
    assert gaps["object_storage_backend_declared"] is False
    assert gaps["legal_hold_surface_declared"] is False
    assert gaps["download_route_declared"] is False


def test_phase41_source_inspection_is_fail_closed_for_missing_root(tmp_path: Path):
    inspection = inspect_custody_backend_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["custody_helper"].values())
    assert not any(inspection["api"].values())
    assert not any(inspection["postgres_backend"]["source_contract"].values())
    assert inspection["postgres_backend"]["has_durable_custody_tables"] is False
    assert any(
        "missing required source file" in item for item in inspection["source_blockers"]
    )
    assert any(
        "custody_helper.evidence_bundle_function did not pass source inspection"
        in item
        for item in inspection["source_blockers"]
    )


def test_phase41_typed_artifact_shape_validation_accepts_complete_shape_only():
    result = validate_custody_backend_evidence_artifact(_complete_artifact())

    assert result["shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["artifact_declares_production_evidence"] is True
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert set(result["validated_sections"]) == {
        "evidence_backend",
        "object_storage",
        "immutable_audit",
        "legal_hold",
        "authorized_downloads",
        "custody_integrity",
    }


def test_phase41_typed_artifact_shape_validation_rejects_gaps_and_mismatches():
    artifact = _complete_artifact()
    artifact["environment"] = "approved_staging"
    artifact["manual_reviewed"] = False
    artifact["sections"]["evidence_backend"]["backend_kind"] = "local_in_memory"
    artifact["sections"]["object_storage"]["object_lock_enabled"] = False
    artifact["sections"]["immutable_audit"]["append_only"] = False
    artifact["sections"]["legal_hold"]["release_requires_legal_approval"] = False
    del artifact["sections"]["authorized_downloads"]["signed_url_ttl_seconds"]
    artifact["sections"]["authorized_downloads"]["scope_enforced"] = "translation:read"

    result = validate_custody_backend_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert "sections.authorized_downloads.signed_url_ttl_seconds" in result["missing"]
    assert "environment must be production for PHASE-41 closure" in result["rejected"]
    assert "manual_reviewed must be true" in result["rejected"]
    assert any("backend_kind must be a durable production backend" in item for item in result["rejected"])
    assert "sections.object_storage.object_lock_enabled must be true" in result["rejected"]
    assert "sections.immutable_audit.append_only must be true" in result["rejected"]
    assert any("release_requires_legal_approval" in item for item in result["rejected"])
    assert any("scope_enforced must include evidence:read" in item for item in result["rejected"])


def test_phase41_summary_remains_partial_and_nonclaimable():
    summary = phase41_custody_backend_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-41"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["source_blockers"] == []
    assert describe_phase41_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def _complete_artifact() -> dict:
    return {
        "artifact_type": "phase41_custody_backend_evidence",
        "schema_version": "phase41.v1",
        "environment": "production",
        "repository_revision": "abc123",
        "captured_at": "2026-05-24T12:00:00Z",
        "reviewer_id": "tier-b-reviewer",
        "review_ref": "REV-PHASE-41",
        "manual_reviewed": True,
        "sections": {
            "evidence_backend": {
                "backend_kind": "postgres_object_storage",
                "database_cluster_ref": "cnpg://edc-translation-postgres",
                "migration_version": "2026_05_16_001",
                "evidence_bundle_table": "evidence_bundles",
                "result_table": "translation_results",
                "tenant_partitioning_ref": "out/tenant-isolation.sha256",
                "retention_policy_ref": "RET-PHASE-41",
                "backup_restore_ref": "RESTORE-PHASE-41",
            },
            "object_storage": {
                "provider": "s3-compatible",
                "bucket_or_container_ref": "s3://redacted/evidence",
                "region_or_residency": "us-east-1 approved",
                "object_versioning_enabled": True,
                "object_lock_enabled": True,
                "kms_key_ref": "kms://redacted/key",
                "public_access_blocked": True,
                "checksum_algorithm": "SHA-256",
                "retention_mode": "governance",
                "lifecycle_policy_ref": "OBJ-LIFE-PHASE-41",
            },
            "immutable_audit": {
                "audit_store_ref": "postgres://audit_events",
                "append_only": True,
                "tamper_evident_chain": True,
                "timestamp_source_ref": "tsa://approved",
                "event_types": [
                    "custody.evidence.created",
                    "custody.legal_hold.updated",
                    "custody.download.allowed",
                    "custody.download.denied",
                ],
                "retention_policy_ref": "AUDIT-RET-PHASE-41",
                "review_artifact_ref": "out/audit-review.sha256",
            },
            "legal_hold": {
                "hold_policy_ref": "LEGAL-HOLD-POLICY-1",
                "hold_status": "reviewed-none-active",
                "active_hold_count": 0,
                "release_requires_legal_approval": True,
                "retention_override_verified": True,
                "case_or_matter_ref": "none-reviewed",
                "review_artifact_ref": "out/legal-hold-review.sha256",
            },
            "authorized_downloads": {
                "download_surface_ref": "api://evidence-download",
                "auth_provider_ref": "oidc://approved",
                "scope_enforced": "evidence:read",
                "tenant_isolation_verified": True,
                "signed_url_ttl_seconds": 300,
                "public_downloads_disabled": True,
                "download_audit_event_recorded": True,
                "denied_download_audit_ref": "out/denied-download.sha256",
                "legal_hold_download_policy_ref": "LEGAL-HOLD-DOWNLOAD-POLICY",
            },
            "custody_integrity": {
                "custody_chain_head_ref": "out/custody-chain.sha256",
                "source_bundle_sha256_ref": "out/source-bundle.sha256",
                "translation_bundle_sha256_ref": "out/translation-bundle.sha256",
                "artifact_manifest_ref": "out/artifact-manifest.sha256",
                "model_provenance_ref": "out/model-provenance.sha256",
                "canonical_hash_verification_ref": "out/canonical-json.sha256",
                "review_artifact_ref": "out/custody-review.sha256",
            },
        },
    }
