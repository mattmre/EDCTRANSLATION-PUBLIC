from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.cloud_residency_approval_bundle import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase43_cloud_residency_approval_bundle_blockers,
    phase43_cloud_residency_approval_bundle_contract,
    validate_phase43_cloud_residency_approval_bundle,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "cloud-residency-approval-bundle.template.json"
)
SHA256_A = "a" * 64


def test_phase43_approval_bundle_contract_is_nonclaiming() -> None:
    contract = phase43_cloud_residency_approval_bundle_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["template_only"] is True
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["legal_approval_claimed"] is False
    assert contract["provider_approval_claimed"] is False
    assert contract["manual_review_claimed"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "dpa_subprocessor_terms" in contract["required_section_fields"]
    assert "secret_safe_metadata" in contract["required_section_fields"]
    assert "passed" in contract["claiming_statuses_rejected_for_templates"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase43_cloud_residency_approval_bundle_blockers()
    )


def test_phase43_approval_bundle_template_file_is_valid_non_evidence() -> None:
    result = validate_phase43_cloud_residency_approval_bundle(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["real_artifact_shape_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_approval_bundle_template_rejects_missing_sections_and_fields() -> None:
    payload = _template_payload()
    del payload["sections"]["dpa_subprocessor_terms"]
    del payload["sections"]["provider_approval"]["secret_manager_ref"]

    result = validate_phase43_cloud_residency_approval_bundle(payload)

    assert result["template_shape_valid"] is False
    assert "sections.dpa_subprocessor_terms" in result["missing"]
    assert "sections.provider_approval.secret_manager_ref" in result["missing"]
    assert "dpa_subprocessor_terms" not in result["validated_sections"]


def test_phase43_approval_bundle_template_rejects_fake_approvals_and_secrets() -> None:
    payload = _template_payload()
    payload["sections"]["provider_approval"]["status"] = "approved"
    payload["sections"]["provider_approval"]["artifact_ref"] = (
        "out/phase43/provider-approval.json"
    )
    payload["sections"]["baa_legal_equivalent"]["review_ref"] = (
        "out/phase43/baa-review.json"
    )
    payload["sections"]["secret_safe_metadata"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["bhs_100_claimed"] = True
    payload["phase43_bhs_score"] = 100

    result = validate_phase43_cloud_residency_approval_bundle(payload)

    assert result["template_shape_valid"] is False
    assert "sections.provider_approval.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.provider_approval.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert (
        "sections.baa_legal_equivalent.review_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "bhs_100_claimed must not be true" in result["rejected"]
    assert "phase43_bhs_score must not be 100" in result["rejected"]
    assert any("api_key must not contain secret-bearing metadata" in item for item in result["rejected"])


def test_phase43_approval_bundle_accepts_synthetic_real_shape_only() -> None:
    result = validate_phase43_cloud_residency_approval_bundle(
        _synthetic_real_artifact_shape()
    )

    assert result["template_shape_valid"] is False
    assert result["real_artifact_shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_approval_bundle_rejects_localhost_dev_provider_and_placeholders() -> None:
    payload = _synthetic_real_artifact_shape()
    payload["provider_id"] = "dev-provider"
    payload["provider_family"] = "llm_local"
    payload["environment"] = "local"
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["phase43_score_claimed"] = 100
    payload["sections"]["residency_region"]["requested_region"] = "eu-west-1"
    payload["sections"]["provider_approval"]["provider_id"] = "dev-provider"
    payload["sections"]["provider_approval"]["provider_family"] = "llm_local"
    payload["sections"]["provider_approval"]["provider_approved"] = False
    payload["sections"]["provider_approval"]["network_destination_ref"] = (
        "http://localhost:8080"
    )
    payload["sections"]["baa_legal_equivalent"]["agreement_type"] = "none"
    payload["sections"]["zero_retention_no_training"]["retention_duration"] = "30d"
    payload["sections"]["dpa_subprocessor_terms"]["dpa_reviewed"] = False
    payload["sections"]["production_smoke_ref"]["artifact_ref"] = (
        "<path-to-smoke-artifact>"
    )
    payload["sections"]["production_smoke_ref"]["smoke_environment"] = "local"
    payload["sections"]["production_smoke_ref"]["provider_id"] = "dev-provider"
    payload["sections"]["production_smoke_ref"]["provider_family"] = "llm_local"
    payload["sections"]["production_smoke_ref"]["production_endpoint_ref"] = (
        "http://127.0.0.1:8000/v1"
    )
    payload["sections"]["production_smoke_ref"]["result_artifact_sha256"] = "bad"
    payload["sections"]["production_smoke_ref"]["smoke_passed"] = False
    payload["sections"]["manual_review_linkage"]["blockers_acknowledged"] = False
    payload["sections"]["secret_safe_metadata"]["contains_secret_values"] = True
    payload["sections"]["secret_safe_metadata"]["credential_values_recorded"] = True
    payload["sections"]["secret_safe_metadata"]["allowed_secret_reference_kinds"] = [
        "plaintext"
    ]

    result = validate_phase43_cloud_residency_approval_bundle(payload)

    assert result["real_artifact_shape_valid"] is False
    assert "provider_family must be llm_cloud for PHASE-43 closure" in result["rejected"]
    assert any("provider_id must not identify" in item for item in result["rejected"])
    assert "environment must be production for PHASE-43 closure" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in result[
        "rejected"
    ]
    assert (
        "claimability_guardrails.phase43_score_claimed must be null or 0"
        in result["rejected"]
    )
    assert any("requested_region must be in approved_regions" in item for item in result["rejected"])
    assert (
        "sections.provider_approval.provider_family must be llm_cloud"
        in result["rejected"]
    )
    assert (
        "sections.provider_approval.provider_approved must be true"
        in result["rejected"]
    )
    assert any("network_destination_ref must not reference localhost" in item for item in result["rejected"])
    assert "sections.baa_legal_equivalent.agreement_type is not approved" in result[
        "rejected"
    ]
    assert any("retention_duration must indicate zero retention" in item for item in result["rejected"])
    assert "sections.dpa_subprocessor_terms.dpa_reviewed must be true" in result[
        "rejected"
    ]
    assert any("artifact_ref must reference a reviewed real artifact" in item for item in result["rejected"])
    assert any("artifact_ref must not be a placeholder" in item for item in result["rejected"])
    assert (
        "sections.production_smoke_ref.smoke_environment must be production"
        in result["rejected"]
    )
    assert "sections.production_smoke_ref.provider_family must be llm_cloud" in result[
        "rejected"
    ]
    assert any("production_endpoint_ref must not reference localhost" in item for item in result["rejected"])
    assert any("result_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "sections.production_smoke_ref.smoke_passed must be true" in result[
        "rejected"
    ]
    assert (
        "sections.manual_review_linkage.blockers_acknowledged must be true"
        in result["rejected"]
    )
    assert (
        "sections.secret_safe_metadata.contains_secret_values must be false"
        in result["rejected"]
    )
    assert (
        "sections.secret_safe_metadata.credential_values_recorded must be false"
        in result["rejected"]
    )
    assert any("must not allow plaintext secrets" in item for item in result["rejected"])


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _section(
    *,
    slot_type: str,
    artifact_ref: str,
    review_ref: str,
    status: str = "reviewed-approved",
) -> dict:
    return {
        "slot_type": slot_type,
        "status": status,
        "artifact_ref": artifact_ref,
        "review_ref": review_ref,
        "required_real_artifacts": ["reviewed external PHASE-43 artifact"],
        "acceptance_checks": ["local shape and reviewed artifact references are present"],
    }


def _synthetic_real_artifact_shape() -> dict:
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "external_artifact_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "repository_revision": "abcdef1234567890",
        "captured_at": "2026-05-24T12:00:00Z",
        "provider_id": "approved-cloud-llm",
        "provider_family": "llm_cloud",
        "region": "us-east-1",
        "sections": {
            "residency_region": {
                **_section(
                    slot_type="reviewed_cloud_residency_region",
                    artifact_ref="out/phase43/residency-region.json",
                    review_ref="out/phase43/residency-review.json",
                ),
                "provider_region": "us-east-1",
                "requested_region": "us-east-1",
                "data_processing_region": "us-east-1",
                "data_storage_region": "us-east-1",
                "approved_regions": ["us-east-1", "us-east-2"],
                "residency_policy_ref": "legal-policy:cloud-residency-2026-05",
                "cross_border_transfer_policy_ref": "legal-policy:no-transfer",
                "residency_reviewed": True,
                "residency_approved": True,
            },
            "provider_approval": {
                **_section(
                    slot_type="reviewed_cloud_provider_approval",
                    artifact_ref="out/phase43/provider-approval.json",
                    review_ref="out/phase43/provider-review.json",
                ),
                "provider_id": "approved-cloud-llm",
                "provider_family": "llm_cloud",
                "provider_service": "managed translation llm",
                "provider_account_ref": "cloud-account:approved-provider-tenant",
                "tenant_policy_ref": "tenant-policy:standalone-cloud-provider",
                "tenant_policy_allows_provider": True,
                "provider_approved": True,
                "legal_approved": True,
                "security_reviewed": True,
                "operator_approved": True,
                "network_destination_ref": "https://provider.example.com/v1",
                "secret_manager_ref": "external-secret:approved-cloud-llm",
                "approval_ref": "out/phase43/provider-approval.json",
                "approved_at": "2026-05-24T12:01:00Z",
                "approved_by": "legal-security-operator-review-board",
                "scope": "tenant standalone, us-east-1, production translation payloads",
            },
            "baa_legal_equivalent": {
                **_section(
                    slot_type="reviewed_baa_or_legal_equivalent",
                    artifact_ref="out/phase43/baa-or-equivalent.json",
                    review_ref="out/phase43/baa-review.json",
                ),
                "agreement_type": "baa",
                "agreement_ref": "legal-agreement:baa-approved-cloud-llm",
                "covered_entity_or_equivalent_ref": "tenant:standalone",
                "effective_at": "2026-05-24T12:02:00Z",
                "signed_by_ref": "legal-signature:approved-cloud-llm",
                "baa_or_legal_equivalent_reviewed": True,
                "legal_reviewed": True,
                "phi_or_sensitive_data_scope": "translation payloads and evidence metadata",
            },
            "zero_retention_no_training": {
                **_section(
                    slot_type="reviewed_zero_retention_no_training_terms",
                    artifact_ref="out/phase43/zero-retention.json",
                    review_ref="out/phase43/zero-retention-review.json",
                ),
                "provider_policy_ref": "provider-policy:zero-retention-2026-05",
                "zero_retention_confirmed": True,
                "no_training_confirmed": True,
                "log_retention_policy": "metadata-only logs disabled for payloads",
                "retention_duration": "0d",
                "deletion_sla": "request lifecycle only",
                "security_reviewed": True,
            },
            "dpa_subprocessor_terms": {
                **_section(
                    slot_type="reviewed_dpa_and_subprocessor_terms",
                    artifact_ref="out/phase43/dpa-subprocessors.json",
                    review_ref="out/phase43/dpa-review.json",
                ),
                "dpa_ref": "legal-dpa:approved-cloud-llm",
                "subprocessor_list_ref": "legal-subprocessors:approved-cloud-llm",
                "dpa_reviewed": True,
                "subprocessors_reviewed": True,
                "data_transfer_terms_ref": "legal-policy:no-transfer",
                "breach_notification_terms_ref": "legal-policy:breach-notification",
                "model_training_opt_out_ref": "provider-policy:no-training",
                "effective_at": "2026-05-24T12:03:00Z",
            },
            "production_smoke_ref": {
                **_section(
                    slot_type="reviewed_production_cloud_provider_smoke",
                    artifact_ref="out/phase43/production-smoke.json",
                    review_ref="out/phase43/smoke-review.json",
                    status="passed-reviewed",
                ),
                "smoke_artifact_ref": "out/phase43/production-smoke.json",
                "smoke_environment": "production",
                "provider_id": "approved-cloud-llm",
                "provider_family": "llm_cloud",
                "production_endpoint_ref": "https://provider.example.com/v1",
                "request_corpus_ref": "corpus:no-phi-smoke-2026-05",
                "result_artifact_sha256": f"sha256:{SHA256_A}",
                "command_ref": "out/phase43/redacted-smoke-command.txt",
                "smoke_passed": True,
                "executed_at": "2026-05-24T12:04:00Z",
                "reviewed_by": "production-smoke-reviewer",
            },
            "manual_review_linkage": {
                **_section(
                    slot_type="independent_manual_review_linkage",
                    artifact_ref="out/phase43/manual-review-linkage.json",
                    review_ref="out/phase43/manual-review.json",
                    status="manual-reviewed",
                ),
                "reviewer_id": "tier-b-independent-reviewer",
                "reviewed_commit": "abcdef1234567890",
                "reviewed_range": "main..abcdef1234567890",
                "manual_review_ref": "out/phase43/manual-review.json",
                "score_artifact_ref": "out/phase43/manual-score.json",
                "blockers_acknowledged": True,
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove residency, legal approval, "
                    "zero-retention, DPA, smoke, and secret-safety claims."
                ),
            },
            "secret_safe_metadata": {
                **_section(
                    slot_type="reviewed_secret_safe_metadata",
                    artifact_ref="out/phase43/secret-safe-metadata.json",
                    review_ref="out/phase43/secret-safe-review.json",
                    status="verified",
                ),
                "metadata_artifact_ref": "out/phase43/secret-safe-metadata.json",
                "redaction_review_ref": "out/phase43/redaction-review.json",
                "contains_secret_values": False,
                "credential_values_recorded": False,
                "allowed_secret_reference_kinds": [
                    "external_secret_ref",
                    "secret_manager_ref",
                ],
                "secret_manager_ref": "external-secret:approved-cloud-llm",
                "no_plaintext_secret_scan_ref": "out/phase43/no-plaintext-secret-scan.json",
                "scan_passed": True,
                "reviewed_by": "security-reviewer",
            },
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "phase43_claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "phase43_score_claimed": None,
            "production_or_live_evidence_claimed": False,
            "legal_approval_claimed": False,
            "provider_approval_claimed": False,
            "manual_review_claimed": False,
            "contains_secret_values": False,
            "requires_real_reviewed_external_artifacts": True,
            "reject_template_as_evidence": True,
        },
        "required_before_phase43_close": [
            "attach reviewed cloud residency region approval",
            "attach reviewed legal and provider approval package",
            "attach reviewed BAA or legal-equivalent agreement",
            "attach reviewed zero-retention and no-training terms",
            "attach reviewed DPA and subprocessor terms",
            "attach reviewed production cloud-provider smoke artifact",
            "attach independent manual score review tied to the current commit",
        ],
    }
