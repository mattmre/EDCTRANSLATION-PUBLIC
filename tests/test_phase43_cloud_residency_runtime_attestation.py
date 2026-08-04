from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.cloud_residency_runtime_attestation import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_DIGEST_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase43_cloud_residency_runtime_attestation_blockers,
    phase43_cloud_residency_runtime_attestation_contract,
    validate_phase43_cloud_residency_runtime_attestation,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "cloud-residency-runtime-attestation.template.json"
)
CURRENT_COMMIT = "b" * 40
BASE_COMMIT = "a" * 40
CURRENT_RANGE = f"{BASE_COMMIT}..{CURRENT_COMMIT}"
SHA256_A = "1" * 64
SHA256_B = "2" * 64
SHA256_C = "3" * 64
SHA256_D = "4" * 64
SHA256_E = "5" * 64
SHA256_F = "6" * 64
SHA256_G = "7" * 64
SHA256_H = "8" * 64
SHA256_I = "9" * 64
SHA256_J = "a" * 64


def test_phase43_runtime_attestation_contract_is_nonclaiming() -> None:
    contract = phase43_cloud_residency_runtime_attestation_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["calls_cloud_provider"] is False
    assert contract["authenticates_legal_artifacts"] is False
    assert contract["verifies_production_smoke"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["required_digest_names"] == sorted(REQUIRED_DIGEST_NAMES)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase43_cloud_residency_runtime_attestation_blockers()
    )


def test_phase43_runtime_attestation_template_file_is_valid_non_evidence() -> None:
    result = validate_phase43_cloud_residency_runtime_attestation(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["runtime_attestation_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_runtime_attestation_template_rejects_missing_sections() -> None:
    payload = _template_payload()
    del payload["sections"]["artifact_digests"]
    del payload["sections"]["provider_service_identity"]["secret_manager_ref"]

    result = validate_phase43_cloud_residency_runtime_attestation(payload)

    assert result["template_shape_valid"] is False
    assert "sections.artifact_digests" in result["missing"]
    assert "sections.provider_service_identity.secret_manager_ref" in result["missing"]
    assert "artifact_digests" not in result["validated_sections"]


def test_phase43_runtime_template_rejects_fake_claims_refs_and_secrets() -> None:
    payload = _template_payload()
    payload["sections"]["provider_service_identity"]["status"] = "approved"
    payload["sections"]["provider_service_identity"]["artifact_ref"] = (
        "evidence/phase43/provider-service-identity.json"
    )
    payload["sections"]["baa_legal_equivalent"]["agreement_ref"] = (
        "legal-agreement:approved-cloud-provider-baa"
    )
    payload["sections"]["secret_safe_metadata_scan"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["runtime_attestation_claimed"] = True

    result = validate_phase43_cloud_residency_runtime_attestation(payload)

    assert result["template_shape_valid"] is False
    assert "sections.provider_service_identity.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.provider_service_identity.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert (
        "sections.baa_legal_equivalent.agreement_ref must be a placeholder in a template"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "runtime_attestation_claimed must not be true" in result["rejected"]
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])


def test_phase43_runtime_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase43_cloud_residency_runtime_attestation(
        _synthetic_runtime_attestation(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["runtime_attestation_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_runtime_rejects_bad_supplied_shape() -> None:
    payload = _synthetic_runtime_attestation()
    payload["artifact_type"] = TEMPLATE_ARTIFACT_TYPE
    payload["evidence_status"] = "score100"
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    payload["current_commit_sha"] = "c" * 40
    payload["provider_id"] = "dev-provider"
    payload["provider_service"] = "mock-service"
    payload["phase43_bhs_score"] = 100
    payload["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["phase43_score_claimed"] = 100

    payload["sections"]["reviewed_cloud_region"]["requested_region"] = "eu-west-1"
    payload["sections"]["reviewed_cloud_region"]["residency_approved"] = False
    payload["sections"]["provider_service_identity"]["provider_id"] = "dev-provider"
    payload["sections"]["provider_service_identity"]["provider_service"] = "mock-service"
    payload["sections"]["provider_service_identity"]["network_destination_ref"] = (
        "http://localhost:8080"
    )
    payload["sections"]["provider_service_identity"]["legal_approved"] = False
    payload["sections"]["residency_boundary_proof"]["data_storage_region"] = "eu-west-1"
    payload["sections"]["residency_boundary_proof"]["no_cross_border_transfer"] = False
    payload["sections"]["residency_boundary_proof"]["boundary_artifact_sha256"] = "bad"
    payload["sections"]["baa_legal_equivalent"]["agreement_type"] = "none"
    payload["sections"]["baa_legal_equivalent"]["legal_reviewed"] = False
    payload["sections"]["zero_retention_no_training"]["retention_duration"] = "30d"
    payload["sections"]["zero_retention_no_training"]["zero_retention_confirmed"] = False
    payload["sections"]["dpa_subprocessor_terms"]["dpa_reviewed"] = False
    payload["sections"]["production_smoke_artifact"]["artifact_ref"] = (
        "<path-to-reviewed-smoke>"
    )
    payload["sections"]["production_smoke_artifact"]["smoke_environment"] = "local"
    payload["sections"]["production_smoke_artifact"]["provider_id"] = "dev-provider"
    payload["sections"]["production_smoke_artifact"]["provider_service"] = "mock-service"
    payload["sections"]["production_smoke_artifact"]["production_endpoint_ref"] = (
        "http://127.0.0.1:8000/v1"
    )
    payload["sections"]["production_smoke_artifact"]["result_artifact_sha256"] = "bad"
    payload["sections"]["production_smoke_artifact"]["smoke_passed"] = False
    payload["sections"]["secret_safe_metadata_scan"]["contains_secret_values"] = True
    payload["sections"]["secret_safe_metadata_scan"]["credential_values_recorded"] = True
    payload["sections"]["secret_safe_metadata_scan"]["allowed_secret_reference_kinds"] = [
        "plaintext"
    ]
    payload["sections"]["secret_safe_metadata_scan"]["scan_artifact_sha256"] = "bad"
    payload["sections"]["command_transcripts"]["items"][0]["command"] = (
        "curl http://localhost:1/smoke"
    )
    payload["sections"]["command_transcripts"]["items"][0]["transcript_sha256"] = "bad"
    payload["sections"]["command_transcripts"]["items"][0]["actual_exit_code"] = 1
    payload["sections"]["command_transcripts"]["items"][0]["redacted"] = False
    payload["sections"]["artifact_digests"]["items"][0]["artifact_ref"] = (
        "docs/evidence-templates/cloud-residency-runtime-attestation.template.json"
    )
    payload["sections"]["artifact_digests"]["items"][0]["sha256"] = "bad"
    payload["sections"]["artifact_digests"]["items"][0]["digest_algorithm"] = "md5"
    payload["sections"]["artifact_digests"]["items"][0]["reviewed"] = False
    payload["sections"]["current_commit_binding"]["current_commit_sha"] = "c" * 40
    payload["sections"]["current_commit_binding"]["binding_sha256"] = "bad"
    payload["sections"]["current_commit_binding"]["binding_status"] = "placeholder"
    payload["sections"]["current_commit_binding"]["range_includes_current_commit"] = False
    payload["sections"]["manual_review_linkage"]["reviewer_id"] = "fake-reviewer"
    payload["sections"]["manual_review_linkage"]["independent_reviewer"] = False
    payload["sections"]["manual_review_linkage"]["no_self_review"] = False
    payload["sections"]["manual_review_linkage"]["blockers_acknowledged"] = False
    payload["sections"]["manual_review_linkage"]["score_artifact_sha256"] = "bad"
    payload["sections"]["manual_review_linkage"]["disproof_attempt_summary"] = "short"

    result = validate_phase43_cloud_residency_runtime_attestation(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["runtime_attestation_shape_valid"] is False
    assert f"artifact_type must be {REAL_ARTIFACT_TYPE}" in result["rejected"]
    assert any("evidence_status must be one of" in item for item in result["rejected"])
    assert "top-level.current_commit_sha does not match current HEAD" in result[
        "rejected"
    ]
    assert "captured_at is stale for PHASE-43 runtime attestation" in result["rejected"]
    assert any("provider_id must not identify" in item for item in result["rejected"])
    assert "provider_service must not identify localhost, mock, or dev" in result[
        "rejected"
    ]
    assert "phase43_bhs_score must not be 100" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in result[
        "rejected"
    ]
    assert (
        "claimability_guardrails.phase43_score_claimed must be null or 0"
        in result["rejected"]
    )
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert any("requested_region must be in approved_regions" in item for item in result["rejected"])
    assert "sections.reviewed_cloud_region.residency_approved must be true" in result[
        "rejected"
    ]
    assert any("network_destination_ref must not reference localhost" in item for item in result["rejected"])
    assert "sections.provider_service_identity.legal_approved must be true" in result[
        "rejected"
    ]
    assert any("data_storage_region must be in approved_regions" in item for item in result["rejected"])
    assert (
        "sections.residency_boundary_proof.no_cross_border_transfer must be true"
        in result["rejected"]
    )
    assert any("boundary_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "sections.baa_legal_equivalent.agreement_type is not approved" in result[
        "rejected"
    ]
    assert "sections.baa_legal_equivalent.legal_reviewed must be true" in result[
        "rejected"
    ]
    assert any("retention_duration must indicate zero retention" in item for item in result["rejected"])
    assert (
        "sections.zero_retention_no_training.zero_retention_confirmed must be true"
        in result["rejected"]
    )
    assert "sections.dpa_subprocessor_terms.dpa_reviewed must be true" in result[
        "rejected"
    ]
    assert any("artifact_ref must reference a reviewed real artifact" in item for item in result["rejected"])
    assert any("artifact_ref must not be a placeholder" in item for item in result["rejected"])
    assert (
        "sections.production_smoke_artifact.smoke_environment must be production"
        in result["rejected"]
    )
    assert any("production_endpoint_ref must not reference localhost" in item for item in result["rejected"])
    assert any("result_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "sections.production_smoke_artifact.smoke_passed must be true" in result[
        "rejected"
    ]
    assert (
        "sections.secret_safe_metadata_scan.contains_secret_values must be false"
        in result["rejected"]
    )
    assert any("must not allow plaintext secrets" in item for item in result["rejected"])
    assert any("scan_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("command must not reference localhost" in item for item in result["rejected"])
    assert any("transcript_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("actual_exit_code must equal" in item for item in result["rejected"])
    assert any("redacted must be true" in item for item in result["rejected"])
    assert any("digest_algorithm must be sha256" in item for item in result["rejected"])
    assert any("reviewed must be true" in item for item in result["rejected"])
    assert any("current_commit_sha must match" in item for item in result["rejected"])
    assert any("binding_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("binding_status is not approved" in item for item in result["rejected"])
    assert any("range_includes_current_commit must be true" in item for item in result["rejected"])
    assert any("reviewer_id is not independent" in item for item in result["rejected"])
    assert any("independent_reviewer must be true" in item for item in result["rejected"])
    assert any("no_self_review must be true" in item for item in result["rejected"])
    assert any("blockers_acknowledged must be true" in item for item in result["rejected"])
    assert any("score_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("disproof_attempt_summary" in item for item in result["rejected"])
    assert any("must not contain fake/sample/template markers" in item for item in result["rejected"])


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _common_section(slot_type: str, artifact_name: str, status: str = "reviewed-approved") -> dict:
    return {
        "slot_type": slot_type,
        "status": status,
        "artifact_ref": f"evidence/phase43/runtime/{artifact_name}.json",
        "review_ref": f"evidence/phase43/runtime/{artifact_name}-review.json",
        "required_real_artifacts": ["reviewed external PHASE-43 runtime artifact"],
        "acceptance_checks": ["local shape and reviewed artifact refs are present"],
    }


def _command_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "command": f"phase43 {name} --provider approved-cloud-llm",
        "transcript_ref": f"evidence/phase43/runtime/{name}-command.txt",
        "transcript_sha256": f"sha256:{digest}",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T12:20:00Z",
    }


def _digest_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "artifact_ref": f"evidence/phase43/runtime/{name}.json",
        "sha256": f"sha256:{digest}",
        "digest_algorithm": "sha256",
        "reviewed": True,
    }


def _synthetic_runtime_attestation() -> dict:
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "synthetic_runtime_attestation_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "repository_revision": CURRENT_COMMIT,
        "current_commit_sha": CURRENT_COMMIT,
        "current_commit_range": CURRENT_RANGE,
        "captured_at": "2026-05-24T12:10:00Z",
        "freshness_checked_at": "2026-05-24T12:30:00Z",
        "provider_id": "approved-cloud-llm",
        "provider_family": "llm_cloud",
        "provider_service": "managed-translation-llm",
        "region": "us-east-1",
        "sections": {
            "reviewed_cloud_region": {
                **_common_section(
                    "reviewed_cloud_region_runtime_evidence",
                    "cloud-region",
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
                "reviewed_at": "2026-05-24T12:11:00Z",
                "reviewed_by": "cloud-region-reviewer",
            },
            "provider_service_identity": {
                **_common_section(
                    "reviewed_provider_service_identity",
                    "provider-service-identity",
                ),
                "provider_id": "approved-cloud-llm",
                "provider_family": "llm_cloud",
                "provider_service": "managed-translation-llm",
                "provider_account_ref": "cloud-account:approved-provider-tenant",
                "tenant_id": "standalone",
                "tenant_policy_ref": "tenant-policy:standalone-cloud-provider",
                "service_endpoint_ref": "https://provider.example.com/v1",
                "network_destination_ref": "https://provider.example.com/v1",
                "secret_manager_ref": "external-secret:approved-cloud-llm",
                "provider_identity_reviewed": True,
                "tenant_policy_allows_provider": True,
                "provider_approved": True,
                "legal_approved": True,
                "security_reviewed": True,
                "operator_approved": True,
                "approved_at": "2026-05-24T12:12:00Z",
                "approved_by": "legal-security-operator-review-board",
                "scope": "tenant standalone provider service managed-translation-llm region us-east-1",
            },
            "residency_boundary_proof": {
                **_common_section(
                    "reviewed_residency_boundary_runtime_proof",
                    "residency-boundary-proof",
                    status="verified-reviewed",
                ),
                "boundary_policy_ref": "legal-policy:residency-boundary-2026-05",
                "processing_boundary_ref": "provider-boundary:processing-us-east-1",
                "storage_boundary_ref": "provider-boundary:storage-us-east-1",
                "approved_regions": ["us-east-1"],
                "data_processing_region": "us-east-1",
                "data_storage_region": "us-east-1",
                "no_cross_border_transfer": True,
                "boundary_test_artifact_ref": (
                    "evidence/phase43/runtime/residency-boundary-proof.json"
                ),
                "boundary_artifact_sha256": f"sha256:{SHA256_A}",
                "residency_boundary_reviewed": True,
                "boundary_verified_at": "2026-05-24T12:13:00Z",
                "boundary_verified_by": "boundary-verifier",
            },
            "baa_legal_equivalent": {
                **_common_section(
                    "reviewed_baa_or_legal_equivalent",
                    "baa-legal-equivalent",
                ),
                "agreement_type": "baa",
                "agreement_ref": "legal-agreement:baa-approved-cloud-llm",
                "covered_entity_or_equivalent_ref": "tenant:standalone",
                "effective_at": "2026-05-24T12:00:00Z",
                "signed_by_ref": "legal-signature:approved-cloud-llm",
                "baa_or_legal_equivalent_reviewed": True,
                "legal_reviewed": True,
                "legal_reviewed_at": "2026-05-24T12:14:00Z",
                "phi_or_sensitive_data_scope": "translation payloads and evidence metadata",
            },
            "zero_retention_no_training": {
                **_common_section(
                    "reviewed_zero_retention_no_training_proof",
                    "zero-retention-no-training",
                ),
                "provider_policy_ref": "provider-policy:zero-retention-2026-05",
                "zero_retention_confirmed": True,
                "no_training_confirmed": True,
                "log_retention_policy": "metadata-only logs disabled for payloads",
                "retention_duration": "0d",
                "deletion_sla": "request lifecycle only",
                "security_reviewed": True,
                "reviewed_at": "2026-05-24T12:15:00Z",
            },
            "dpa_subprocessor_terms": {
                **_common_section(
                    "reviewed_dpa_and_subprocessor_terms",
                    "dpa-subprocessor-terms",
                ),
                "dpa_ref": "legal-dpa:approved-cloud-llm",
                "subprocessor_list_ref": "legal-subprocessors:approved-cloud-llm",
                "dpa_reviewed": True,
                "subprocessors_reviewed": True,
                "data_transfer_terms_ref": "legal-policy:no-transfer",
                "breach_notification_terms_ref": "legal-policy:breach-notification",
                "model_training_opt_out_ref": "provider-policy:no-training",
                "effective_at": "2026-05-24T12:00:00Z",
                "reviewed_at": "2026-05-24T12:16:00Z",
            },
            "production_smoke_artifact": {
                **_common_section(
                    "reviewed_production_cloud_provider_smoke",
                    "production-smoke-artifact",
                    status="passed-reviewed",
                ),
                "smoke_artifact_ref": "evidence/phase43/runtime/production-smoke.json",
                "smoke_environment": "production",
                "provider_id": "approved-cloud-llm",
                "provider_family": "llm_cloud",
                "provider_service": "managed-translation-llm",
                "production_endpoint_ref": "https://provider.example.com/v1",
                "request_corpus_ref": "corpus:no-phi-smoke-2026-05",
                "result_artifact_sha256": f"sha256:{SHA256_B}",
                "smoke_command_name": "production_smoke",
                "smoke_passed": True,
                "executed_at": "2026-05-24T12:17:00Z",
                "reviewed_by": "production-smoke-reviewer",
            },
            "secret_safe_metadata_scan": {
                **_common_section(
                    "reviewed_secret_safe_metadata_scan",
                    "secret-safe-metadata-scan",
                    status="scan-reviewed",
                ),
                "metadata_artifact_ref": (
                    "evidence/phase43/runtime/secret-safe-metadata.json"
                ),
                "metadata_artifact_sha256": f"sha256:{SHA256_C}",
                "redaction_review_ref": "evidence/phase43/runtime/redaction-review.json",
                "contains_secret_values": False,
                "credential_values_recorded": False,
                "allowed_secret_reference_kinds": [
                    "external_secret_ref",
                    "secret_manager_ref",
                ],
                "secret_manager_ref": "external-secret:approved-cloud-llm",
                "no_plaintext_secret_scan_ref": (
                    "evidence/phase43/runtime/no-plaintext-secret-scan.json"
                ),
                "scan_artifact_sha256": f"sha256:{SHA256_D}",
                "scan_passed": True,
                "reviewed_at": "2026-05-24T12:18:00Z",
                "reviewed_by": "security-reviewer",
            },
            "command_transcripts": {
                **_common_section(
                    "redacted_command_transcript_index",
                    "command-transcripts-index",
                    status="verified",
                ),
                "items": [
                    _command_item("cloud_region_review", SHA256_A),
                    _command_item("provider_service_identity_review", SHA256_B),
                    _command_item("residency_boundary_verification", SHA256_C),
                    _command_item("legal_terms_review", SHA256_D),
                    _command_item("production_smoke", SHA256_E),
                    _command_item("secret_safe_metadata_scan", SHA256_F),
                    _command_item("artifact_digest_review", SHA256_G),
                    _command_item("manual_review_linkage_validation", SHA256_H),
                ],
            },
            "artifact_digests": {
                **_common_section(
                    "reviewed_artifact_digest_index",
                    "artifact-digests-index",
                    status="verified",
                ),
                "items": [
                    _digest_item("cloud_region_review_artifact", SHA256_A),
                    _digest_item("provider_service_identity_artifact", SHA256_B),
                    _digest_item("residency_boundary_proof_artifact", SHA256_C),
                    _digest_item("baa_legal_equivalent_artifact", SHA256_D),
                    _digest_item("zero_retention_no_training_artifact", SHA256_E),
                    _digest_item("dpa_subprocessor_terms_artifact", SHA256_F),
                    _digest_item("production_smoke_artifact", SHA256_G),
                    _digest_item("secret_safe_metadata_scan_artifact", SHA256_H),
                    _digest_item("command_transcripts_index", SHA256_I),
                    _digest_item("manual_review_artifact", SHA256_J),
                ],
            },
            "current_commit_binding": {
                **_common_section(
                    "current_commit_range_binding",
                    "current-commit-binding",
                    status="current-reviewed",
                ),
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
                "binding_ref": "evidence/phase43/runtime/current-commit-binding.json",
                "binding_sha256": f"sha256:{SHA256_E}",
                "binding_status": "current-reviewed",
                "range_includes_current_commit": True,
                "repository_remote_ref": "https://github.com/example/edc-translation",
                "git_status_ref": "evidence/phase43/runtime/git-status.txt",
            },
            "manual_review_linkage": {
                **_common_section(
                    "independent_manual_review_linkage",
                    "manual-review-linkage",
                    status="manual-reviewed",
                ),
                "reviewer_id": "tier-b-independent-reviewer",
                "independent_reviewer": True,
                "reviewed_commit_sha": CURRENT_COMMIT,
                "reviewed_commit_range": CURRENT_RANGE,
                "manual_review_ref": "evidence/phase43/runtime/manual-review.json",
                "manual_review_sha256": f"sha256:{SHA256_F}",
                "score_artifact_ref": "evidence/phase43/runtime/manual-score.json",
                "score_artifact_sha256": f"sha256:{SHA256_G}",
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove cloud region, provider service, "
                    "residency boundary, legal terms, smoke, digest, and commit claims."
                ),
                "blockers_acknowledged": True,
                "no_self_review": True,
                "reviewed_at": "2026-05-24T12:19:00Z",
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
            "runtime_attestation_claimed": False,
            "manual_review_claimed": False,
            "contains_secret_values": False,
            "requires_real_reviewed_external_artifacts": True,
            "reject_template_as_evidence": True,
            "reject_placeholders_as_evidence": True,
            "shape_only_validation": True,
        },
        "required_before_phase43_close": [
            "attach reviewed cloud residency region approval",
            "attach reviewed provider service identity approval",
            "attach reviewed residency boundary proof",
            "attach reviewed BAA or legal equivalent",
            "attach reviewed zero retention and no training proof",
            "attach reviewed DPA and subprocessor terms",
            "attach reviewed production cloud smoke artifact",
            "attach reviewed secret safe metadata scan and digests",
            "attach independent manual review tied to the current commit",
        ],
    }
