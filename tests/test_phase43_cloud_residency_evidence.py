from __future__ import annotations

from pathlib import Path

from edc_translation.cloud_residency_evidence import (
    BHS_100_BLOCKERS,
    SCHEMA_VERSION,
    cloud_residency_evidence_contract,
    describe_phase43_bhs_100_blockers,
    inspect_cloud_residency_sources,
    phase43_cloud_residency_evidence_summary,
    phase43_typed_production_evidence_requirements,
    validate_cloud_residency_evidence_artifact,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase43_contract_is_dependency_free_and_nonclaiming():
    contract = cloud_residency_evidence_contract()

    assert contract["phase"] == "PHASE-43"
    assert contract["scope"] == "local_cloud_residency_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["legal_approval_claimed"] is False
    assert contract["provider_approval_claimed"] is False
    assert contract["cloud_provider_called"] is False
    assert contract["shells_out"] is False
    assert contract["forbidden_runtime_commands"] == ["curl", "kubectl", "helm", "ssh"]
    assert "external_provider_policy" in contract["required_source_files"]
    assert "live_provider_setup" in contract["required_source_files"]
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase43_typed_requirements_cover_acceptance_criteria():
    requirements = phase43_typed_production_evidence_requirements()

    assert set(requirements) == {
        "cloud_residency",
        "baa_or_equivalent",
        "zero_retention",
        "provider_approval",
    }
    assert "cloud_residency_approved" in requirements["cloud_residency"][
        "required_fields"
    ]
    assert "baa_or_equivalent_reviewed" in requirements["baa_or_equivalent"][
        "required_fields"
    ]
    assert "zero_retention_confirmed" in requirements["zero_retention"][
        "required_fields"
    ]
    assert "provider_approved" in requirements["provider_approval"]["required_fields"]
    assert all(
        requirement["provided_by_local_helper"] is False
        for requirement in requirements.values()
    )


def test_phase43_source_inspection_finds_bhs_and_provider_policy_controls():
    inspection = inspect_cloud_residency_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["legal_approval_claimed"] is False
    assert inspection["provider_approval_claimed"] is False
    assert inspection["cloud_provider_called"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["bhs_evidence"].values())
    assert inspection["bhs_evidence"]["requires_cloud_residency_approved"] is True
    assert all(inspection["external_provider_policy"].values())
    assert inspection["external_provider_policy"]["declares_legal_gate"] is True


def test_phase43_source_inspection_finds_governance_model_and_docs():
    inspection = inspect_cloud_residency_sources(root=ROOT)

    assert all(inspection["governance"].values())
    assert inspection["governance"]["blocks_cloud_provider_family_by_default"] is True
    assert all(inspection["llm_live"].values())
    assert inspection["llm_live"]["discovers_cloud_residency_env_name_only"] is True
    assert all(inspection["models"].values())
    assert inspection["models"]["names_zero_retention_with_baa"] is True
    assert all(inspection["live_provider_setup"].values())
    assert all(inspection["phase26_external_provider_evidence"].values())
    assert all(inspection["roadmap_gap_matrix"].values())
    assert all(inspection["production_live_plan"].values())
    assert inspection["source_blockers"] == []


def test_phase43_source_inspection_records_honest_local_gaps():
    inspection = inspect_cloud_residency_sources(root=ROOT)

    gaps = inspection["known_local_gaps"]
    assert gaps["no_baa_artifact_reference_present"] is True
    assert gaps["no_zero_retention_artifact_reference_present"] is True
    assert gaps["no_provider_approval_package_reference_present"] is True
    assert inspection["claimable_bhs_100"] is False
    assert inspection["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase43_source_inspection_fail_closes_for_missing_root(tmp_path: Path):
    inspection = inspect_cloud_residency_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["bhs_evidence"].values())
    assert not any(inspection["external_provider_policy"].values())
    assert not any(inspection["governance"].values())
    assert any("missing required source file" in item for item in inspection["source_blockers"])
    assert any(
        "bhs_evidence.declares_cloud_residency_requirement did not pass" in item
        for item in inspection["source_blockers"]
    )
    assert any(
        "external_provider_policy.requires_baa_or_equivalent did not pass" in item
        for item in inspection["source_blockers"]
    )


def test_phase43_typed_artifact_shape_validation_accepts_complete_shape_only():
    result = validate_cloud_residency_evidence_artifact(_complete_artifact())

    assert result["shape_valid"] is True
    assert result["bhs_100_prerequisites_shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["artifact_declares_production_evidence"] is True
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert set(result["validated_sections"]) == {
        "cloud_residency",
        "baa_or_equivalent",
        "zero_retention",
        "provider_approval",
    }


def test_phase43_typed_artifact_shape_validation_rejects_gaps_and_mismatches():
    artifact = _complete_artifact()
    artifact["environment"] = "approved_staging"
    artifact["manual_reviewed"] = False
    artifact["provider_family"] = "llm_local"
    artifact["bhs_100_claimed"] = True
    artifact["sections"]["cloud_residency"]["requested_region"] = "eu-west-1"
    artifact["sections"]["cloud_residency"]["cloud_residency_approved"] = False
    artifact["sections"]["baa_or_equivalent"]["agreement_type"] = "none"
    artifact["sections"]["baa_or_equivalent"]["legal_reviewed"] = False
    artifact["sections"]["baa_or_equivalent"]["effective_at"] = "not-a-date"
    artifact["sections"]["zero_retention"]["zero_retention_confirmed"] = False
    artifact["sections"]["zero_retention"]["retention_duration"] = "30d"
    artifact["sections"]["provider_approval"]["provider_id"] = "other-provider"
    artifact["sections"]["provider_approval"]["legal_approved"] = False
    artifact["sections"]["provider_approval"]["approved_at"] = "not-a-date"
    del artifact["sections"]["provider_approval"]["approval_evidence_ref"]

    result = validate_cloud_residency_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert "sections.provider_approval.approval_evidence_ref" in result["missing"]
    assert "environment must be production for PHASE-43 closure" in result["rejected"]
    assert "manual_reviewed must be true" in result["rejected"]
    assert "provider_family must be llm_cloud for PHASE-43 closure" in result["rejected"]
    assert "BHS 100 cannot be claimed by this local helper" in result["rejected"]
    assert any("requested_region must be in approved_regions" in item for item in result["rejected"])
    assert (
        "sections.cloud_residency.cloud_residency_approved must be true"
        in result["rejected"]
    )
    assert "sections.baa_or_equivalent.agreement_type is not approved" in result[
        "rejected"
    ]
    assert "sections.baa_or_equivalent.legal_reviewed must be true" in result[
        "rejected"
    ]
    assert any("effective_at must be ISO-8601" in item for item in result["rejected"])
    assert (
        "sections.zero_retention.zero_retention_confirmed must be true"
        in result["rejected"]
    )
    assert any("retention_duration must indicate zero retention" in item for item in result["rejected"])
    assert any("provider_id must match top-level provider_id" in item for item in result["rejected"])
    assert "sections.provider_approval.legal_approved must be true" in result[
        "rejected"
    ]
    assert any("approved_at must be ISO-8601" in item for item in result["rejected"])


def test_phase43_summary_remains_partial_and_nonclaimable():
    summary = phase43_cloud_residency_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-43"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["legal_approval_claimed"] is False
    assert summary["provider_approval_claimed"] is False
    assert summary["cloud_provider_called"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["source_blockers"] == []
    assert describe_phase43_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def _complete_artifact() -> dict:
    return {
        "artifact_type": "phase43_cloud_residency_legal_approval",
        "schema_version": SCHEMA_VERSION,
        "environment": "production",
        "repository_revision": "abc123",
        "captured_at": "2026-05-24T12:05:00Z",
        "tenant_id": "standalone",
        "provider_id": "approved-cloud-llm",
        "provider_family": "llm_cloud",
        "region": "us-east-1",
        "reviewer_id": "tier-b-reviewer",
        "review_ref": "REV-PHASE-43",
        "manual_reviewed": True,
        "sections": {
            "cloud_residency": {
                "residency_policy_ref": "legal-policy:cloud-residency-2026-05",
                "approved_regions": ["us-east-1", "us-east-2"],
                "requested_region": "us-east-1",
                "data_processing_region": "us-east-1",
                "data_storage_region": "us-east-1",
                "cross_border_transfer_policy_ref": "legal-policy:no-transfer",
                "cloud_residency_approved": True,
                "residency_reviewed": True,
                "review_ref": "REV-RESIDENCY-PHASE-43",
            },
            "baa_or_equivalent": {
                "agreement_type": "baa",
                "agreement_ref": "legal-agreement:baa-approved-cloud-llm",
                "covered_entity_or_equivalent_ref": "tenant:standalone",
                "effective_at": "2026-05-24T12:00:00Z",
                "signed_by_ref": "legal-signature:approved-cloud-llm",
                "baa_or_equivalent_reviewed": True,
                "legal_reviewed": True,
                "phi_or_sensitive_data_scope": "translation payload and evidence metadata",
                "review_ref": "REV-BAA-PHASE-43",
            },
            "zero_retention": {
                "provider_policy_ref": "provider-policy:zero-retention-2026-05",
                "zero_retention_confirmed": True,
                "no_training_confirmed": True,
                "log_retention_policy": "metadata-only request logs disabled",
                "retention_duration": "0d",
                "deletion_sla": "request lifecycle only",
                "security_reviewed": True,
                "review_ref": "REV-ZERO-RETENTION-PHASE-43",
            },
            "provider_approval": {
                "provider_id": "approved-cloud-llm",
                "provider_service": "managed translation llm",
                "provider_account_ref": "cloud-account:approved-provider-tenant",
                "tenant_policy_ref": "tenant-policy:standalone-cloud-provider",
                "tenant_policy_allows_provider": True,
                "provider_approved": True,
                "legal_approved": True,
                "security_reviewed": True,
                "operator_approved": True,
                "network_destination_ref": "egress-allowlist:provider.example.com:443",
                "secret_manager_ref": "external-secret:approved-cloud-llm",
                "live_smoke_artifact_ref": "out/phase43/live-smoke-approved.sha256",
                "approval_evidence_ref": "out/phase43/provider-approval.sha256",
                "approved_at": "2026-05-24T12:04:00Z",
                "approved_by": "legal-security-operator-review-board",
                "scope": "tenant standalone, us-east-1, translation payloads",
            },
        },
    }
