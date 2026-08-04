from __future__ import annotations

from pathlib import Path

from edc_translation.legal_retention_evidence import (
    BHS_100_BLOCKERS,
    SCHEMA_VERSION,
    describe_phase42_bhs_100_blockers,
    inspect_legal_retention_sources,
    legal_retention_evidence_contract,
    phase42_legal_retention_evidence_summary,
    phase42_typed_production_evidence_requirements,
    validate_legal_retention_evidence_artifact,
)


ROOT = Path(__file__).resolve().parents[1]
SHA256_A = "a" * 64
SHA256_B = "b" * 64
SHA256_C = "c" * 64
SHA256_D = "d" * 64


def test_phase42_contract_is_dependency_free_and_nonclaiming():
    contract = legal_retention_evidence_contract()

    assert contract["phase"] == "PHASE-42"
    assert contract["scope"] == "local_tsa_legal_retention_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["legal_approval_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["forbidden_runtime_commands"] == [
        "openssl",
        "curl",
        "kubectl",
        "helm",
        "psql",
    ]
    assert "bhs_evidence" in contract["required_source_files"]
    assert "evidence_retention_table" in contract["required_source_files"]
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase42_typed_requirements_cover_tsa_roundtrip_legal_retention_approval():
    requirements = phase42_typed_production_evidence_requirements()

    assert set(requirements) == {
        "tsa_url",
        "timestamp_roundtrip",
        "legal_hold",
        "retention_policy",
        "approval_evidence",
    }
    assert "tsa_url" in requirements["tsa_url"]["required_fields"]
    assert "tsa_url_reviewed" in requirements["tsa_url"]["required_fields"]
    assert "verification_result" in requirements["timestamp_roundtrip"]["required_fields"]
    assert "legal_hold_reviewed" in requirements["legal_hold"]["required_fields"]
    assert "retention_class" in requirements["retention_policy"]["required_fields"]
    assert "legal_approved" in requirements["approval_evidence"]["required_fields"]
    assert all(
        requirement["provided_by_local_helper"] is False
        for requirement in requirements.values()
    )


def test_phase42_source_inspection_finds_local_bhs_and_custody_surfaces():
    inspection = inspect_legal_retention_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["legal_approval_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["bhs_evidence"].values())
    assert inspection["bhs_evidence"]["uses_translation_tsa_env"] is True
    assert inspection["bhs_evidence"]["requires_timestamp_roundtrip_verified"] is True
    assert all(inspection["custody"].values())
    assert inspection["known_local_gaps"]["custody_has_no_tsa_anchor"] is True
    assert inspection["known_local_gaps"]["custody_has_no_legal_hold_control"] is True


def test_phase42_source_inspection_finds_retention_and_review_surfaces():
    inspection = inspect_legal_retention_sources(root=ROOT)

    assert all(inspection["cnpg_legal_retention"].values())
    assert inspection["cnpg_legal_retention"]["requires_legal_hold_status"] is True
    assert all(inspection["review_evidence"].values())
    assert inspection["review_evidence"]["durability_requires_retention_policy_ref"] is True
    assert all(inspection["governance"].values())
    assert inspection["governance"]["tenant_policy_declares_local_retention"] is True


def test_phase42_source_inspection_finds_helm_script_and_retention_table():
    inspection = inspect_legal_retention_sources(root=ROOT)

    assert all(inspection["helm_retention"].values())
    assert inspection["helm_retention"]["template_records_external_snapshot_retention"] is True
    assert inspection["helm_retention"]["production_selects_volume_snapshot"] is True
    assert inspection["helm_retention"]["production_defines_snapshot_class"] is True
    assert all(inspection["platform_capture"].values())
    assert inspection["platform_capture"]["captures_cnpg_retention_control"] is True
    assert all(inspection["evidence_retention_table"].values())
    assert inspection["evidence_retention_table"]["declares_local_only_class"] is True
    assert inspection["source_blockers"] == []


def test_phase42_source_inspection_fail_closes_for_missing_root(tmp_path: Path):
    inspection = inspect_legal_retention_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["bhs_evidence"].values())
    assert not any(inspection["helm_retention"].values())
    assert not any(inspection["evidence_retention_table"].values())
    assert any("missing required source file" in item for item in inspection["source_blockers"])
    assert any(
        "bhs_evidence.declares_live_tsa_requirement did not pass source inspection"
        in item
        for item in inspection["source_blockers"]
    )
    assert any(
        "helm_retention.template_records_external_snapshot_retention did not pass"
        in item
        for item in inspection["source_blockers"]
    )


def test_phase42_typed_artifact_shape_validation_accepts_complete_shape_only():
    result = validate_legal_retention_evidence_artifact(_complete_artifact())

    assert result["shape_valid"] is True
    assert result["bhs_100_prerequisites_shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["artifact_declares_production_evidence"] is True
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert set(result["validated_sections"]) == {
        "tsa_url",
        "timestamp_roundtrip",
        "legal_hold",
        "retention_policy",
        "approval_evidence",
    }


def test_phase42_typed_artifact_shape_validation_rejects_gaps_and_mismatches():
    artifact = _complete_artifact()
    artifact["environment"] = "approved_staging"
    artifact["manual_reviewed"] = False
    artifact["bhs_100_claimed"] = True
    artifact["sections"]["tsa_url"]["tsa_url"] = "http://localhost:3161"
    artifact["sections"]["timestamp_roundtrip"]["verification_result"] = "failed"
    artifact["sections"]["timestamp_roundtrip"]["roundtrip_completed_at"] = (
        "2026-05-24T11:59:00Z"
    )
    artifact["sections"]["legal_hold"]["status"] = "unknown"
    artifact["sections"]["legal_hold"]["legal_hold_reviewed"] = False
    artifact["sections"]["retention_policy"]["snapshot_storage_retention_policy"] = "7d"
    artifact["sections"]["retention_policy"]["retention_class"] = "kept-local"
    artifact["sections"]["retention_policy"]["keep_days"] = 0
    artifact["sections"]["approval_evidence"]["legal_approved"] = False
    del artifact["sections"]["approval_evidence"]["approval_evidence_ref"]

    result = validate_legal_retention_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert "sections.approval_evidence.approval_evidence_ref" in result["missing"]
    assert "environment must be production for PHASE-42 closure" in result["rejected"]
    assert "manual_reviewed must be true" in result["rejected"]
    assert "BHS 100 cannot be claimed by this local helper" in result["rejected"]
    assert any("tsa_url must be an HTTPS URL" in item for item in result["rejected"])
    assert any("tsa_url must not be localhost" in item for item in result["rejected"])
    assert any("verification_result must be verified" in item for item in result["rejected"])
    assert any("roundtrip_completed_at must be >=" in item for item in result["rejected"])
    assert "sections.legal_hold.status is not approved" in result["rejected"]
    assert "sections.legal_hold.legal_hold_reviewed must be true" in result["rejected"]
    assert (
        "sections.retention_policy.snapshot_storage_retention_policy must match retention_policy"
        in result["rejected"]
    )
    assert "sections.retention_policy.retention_class is not approved" in result["rejected"]
    assert "sections.retention_policy.keep_days must be positive" in result["rejected"]
    assert "sections.approval_evidence.legal_approved must be true" in result["rejected"]


def test_phase42_summary_remains_partial_and_nonclaimable():
    summary = phase42_legal_retention_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-42"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["legal_approval_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["source_blockers"] == []
    assert describe_phase42_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def _complete_artifact() -> dict:
    return {
        "artifact_type": "phase42_tsa_legal_retention_evidence",
        "schema_version": SCHEMA_VERSION,
        "environment": "production",
        "repository_revision": "abc123",
        "captured_at": "2026-05-24T12:05:00Z",
        "tenant_id": "standalone",
        "reviewer_id": "tier-b-reviewer",
        "review_ref": "REV-PHASE-42",
        "manual_reviewed": True,
        "sections": {
            "tsa_url": {
                "tsa_url": "https://tsa.example.com/rfc3161",
                "tsa_url_reviewed": True,
                "tsa_policy_ref": "legal-policy:TSA-2026-05",
                "rfc3161_profile": "RFC3161 SHA-256 timestamp token",
                "tsa_certificate_ref": "sha256:tsa-cert-chain",
                "network_destination_ref": "egress-allowlist:tsa.example.com:443",
                "review_ref": "REV-TSA-PHASE-42",
            },
            "timestamp_roundtrip": {
                "roundtrip_started_at": "2026-05-24T12:00:00Z",
                "roundtrip_completed_at": "2026-05-24T12:01:00Z",
                "request_artifact_sha256": f"sha256:{SHA256_A}",
                "response_artifact_sha256": SHA256_B,
                "message_digest_sha256": SHA256_C,
                "timestamp_token_sha256": SHA256_D,
                "verification_command_ref": "out/phase42/openssl-ts-verify.sha256",
                "verification_result": "verified",
                "nonce_ref": "out/phase42/nonce.txt.sha256",
            },
            "legal_hold": {
                "policy_ref": "legal-policy:hold-2026-05",
                "status": "reviewed-none-active",
                "legal_hold_reviewed": True,
                "matter_ref": "none-active-reviewed",
                "custodian_scope_ref": "tenant:standalone:evidence-bundles",
                "hold_start_at": "not-active-reviewed",
                "release_authority_ref": "legal:release-authority",
                "review_ref": "REV-HOLD-PHASE-42",
            },
            "retention_policy": {
                "policy_name": "edc-translation-evidence-retention",
                "policy_ref": "legal-policy:retention-30d",
                "retention_policy": "30d",
                "retention_period": "30 days",
                "retention_class": "hash-only",
                "keep_days": 30,
                "storage_backend_ref": "object-store:evidence-retained",
                "snapshot_storage_retention_policy": "30d",
                "evidence_retention_table_ref": (
                    "docs/conventions/brutal-honesty-kit/v3.5/tables/"
                    "evidence-retention.yaml"
                ),
                "disposition_process_ref": "runbook:evidence-gc-approved",
                "policy_reviewed": True,
                "review_ref": "REV-RET-PHASE-42",
            },
            "approval_evidence": {
                "approval_status": "reviewed-approved",
                "legal_approved": True,
                "security_reviewed": True,
                "operator_approved": True,
                "approved_by": "legal-security-operator-review-board",
                "approved_at": "2026-05-24T12:04:00Z",
                "legal_approval_ref": "legal-approval:PHASE-42",
                "security_approval_ref": "security-approval:PHASE-42",
                "operator_approval_ref": "operator-approval:PHASE-42",
                "approval_evidence_ref": "out/phase42/approval-package.sha256",
                "scope": "TSA URL, timestamp roundtrip, legal hold, retention",
            },
        },
    }
