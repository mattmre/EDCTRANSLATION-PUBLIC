from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.cloud_residency_contract_terms_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase43_cloud_residency_contract_terms_packet_blockers,
    phase43_cloud_residency_contract_terms_packet_contract,
    phase43_cloud_residency_contract_terms_packet_template,
    validate_phase43_cloud_residency_contract_terms_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "cloud-residency-contract-terms-packet.template.json"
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


def test_phase43_contract_terms_contract_is_nonclaiming() -> None:
    contract = phase43_cloud_residency_contract_terms_packet_contract()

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
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "aggregate_ledger_refs" in contract["required_section_fields"]
    assert "pr_check_refs" in contract["required_section_fields"]
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase43_cloud_residency_contract_terms_packet_blockers()
    )


def test_phase43_contract_terms_template_file_and_helper_are_valid() -> None:
    file_result = validate_phase43_cloud_residency_contract_terms_packet(
        _template_payload()
    )
    helper_result = validate_phase43_cloud_residency_contract_terms_packet(
        phase43_cloud_residency_contract_terms_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["contract_terms_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["helper_claims_production_or_live_evidence"] is False
        assert result["helper_claims_legal_approval"] is False
        assert result["helper_claims_provider_approval"] is False
        assert result["helper_claims_manual_review"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_bhs_100"] is False
        assert result["helper_summary"]["official_bhs_score"] == 0
        assert result["helper_summary"]["claimable_bhs_100"] is False
        assert result["validated_sections"] == list(REQUIRED_SECTIONS)
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase43_contract_terms_template_rejects_missing_required_slots() -> None:
    payload = _template_payload()
    del payload["sections"]["aggregate_ledger_refs"]
    del payload["sections"]["provider_service_identity"]["secret_manager_ref"]

    result = validate_phase43_cloud_residency_contract_terms_packet(payload)

    assert result["template_shape_valid"] is False
    assert "sections.aggregate_ledger_refs" in result["missing"]
    assert "sections.provider_service_identity.secret_manager_ref" in result["missing"]
    assert "aggregate_ledger_refs" not in result["validated_sections"]


def test_phase43_contract_terms_template_rejects_fake_claims_refs_and_secrets() -> None:
    payload = _template_payload()
    payload["sections"]["provider_service_identity"]["status"] = "approved"
    payload["sections"]["provider_service_identity"]["artifact_ref"] = (
        "evidence/phase43/provider-service-identity.json"
    )
    payload["sections"]["baa_legal_equivalent_terms"]["agreement_ref"] = (
        "legal-agreement:approved-cloud-provider-baa"
    )
    payload["sections"]["secret_safe_metadata_refs"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["helper_summary"]["claimable_bhs_100"] = True
    payload["phase43_bhs_score"] = 100

    result = validate_phase43_cloud_residency_contract_terms_packet(payload)

    assert result["template_shape_valid"] is False
    assert "sections.provider_service_identity.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.provider_service_identity.artifact_ref must be a placeholder, "
        "not a real evidence ref"
    ) in result["rejected"]
    assert (
        "sections.baa_legal_equivalent_terms.agreement_ref must be a placeholder "
        "in a template"
    ) in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "helper_summary.claimable_bhs_100 must be false" in result["rejected"]
    assert "phase43_bhs_score must not be 100" in result["rejected"]
    assert any(
        "api_key must not contain secret-like metadata" in item
        for item in result["rejected"]
    )


def test_phase43_contract_terms_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase43_cloud_residency_contract_terms_packet(
        _synthetic_contract_terms_packet(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["contract_terms_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_summary"]["official_bhs_score"] == 0
    assert result["helper_summary"]["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_contract_terms_rejects_bad_supplied_shape() -> None:
    payload = _synthetic_contract_terms_packet()
    payload["artifact_type"] = TEMPLATE_ARTIFACT_TYPE
    payload["evidence_status"] = "score100"
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    payload["current_commit_sha"] = "c" * 40
    payload["provider_id"] = "dev-provider"
    payload["provider_service"] = "mock-service"
    payload["phase43_bhs_score"] = 100
    payload["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["helper_summary"]["claimable_100"] = True

    payload["sections"]["reviewed_region_boundary"]["requested_region"] = "eu-west-1"
    payload["sections"]["reviewed_region_boundary"]["residency_approved"] = False
    payload["sections"]["reviewed_region_boundary"]["boundary_artifact_sha256"] = "bad"
    payload["sections"]["provider_service_identity"]["provider_id"] = "dev-provider"
    payload["sections"]["provider_service_identity"]["provider_service"] = "mock-service"
    payload["sections"]["provider_service_identity"]["network_destination_ref"] = (
        "http://localhost:8080"
    )
    payload["sections"]["provider_service_identity"]["legal_approved"] = False
    payload["sections"]["baa_legal_equivalent_terms"]["agreement_type"] = "none"
    payload["sections"]["baa_legal_equivalent_terms"]["legal_reviewed"] = False
    payload["sections"]["zero_retention_no_training_terms"]["retention_duration"] = "30d"
    payload["sections"]["zero_retention_no_training_terms"][
        "zero_retention_confirmed"
    ] = False
    payload["sections"]["dpa_subprocessor_terms"]["dpa_reviewed"] = False
    payload["sections"]["data_residency_routing_proof"]["data_storage_region"] = (
        "eu-west-1"
    )
    payload["sections"]["data_residency_routing_proof"][
        "no_cross_border_transfer"
    ] = False
    payload["sections"]["data_residency_routing_proof"]["routing_proof_sha256"] = "bad"
    payload["sections"]["data_residency_routing_proof"]["routing_proof_ref"] = (
        "http://127.0.0.1/routing"
    )
    payload["sections"]["production_smoke_refs"]["artifact_ref"] = (
        "<path-to-reviewed-smoke>"
    )
    payload["sections"]["production_smoke_refs"]["smoke_environment"] = "local"
    payload["sections"]["production_smoke_refs"]["provider_id"] = "dev-provider"
    payload["sections"]["production_smoke_refs"]["provider_service"] = "mock-service"
    payload["sections"]["production_smoke_refs"]["production_endpoint_ref"] = (
        "http://127.0.0.1:8000/v1"
    )
    payload["sections"]["production_smoke_refs"]["result_artifact_sha256"] = "bad"
    payload["sections"]["production_smoke_refs"]["smoke_passed"] = False
    payload["sections"]["secret_safe_metadata_refs"]["contains_secret_values"] = True
    payload["sections"]["secret_safe_metadata_refs"][
        "credential_values_recorded"
    ] = True
    payload["sections"]["secret_safe_metadata_refs"][
        "allowed_secret_reference_kinds"
    ] = ["plaintext"]
    payload["sections"]["secret_safe_metadata_refs"]["scan_artifact_sha256"] = "bad"
    payload["sections"]["current_commit_range"]["current_commit_sha"] = "c" * 40
    payload["sections"]["current_commit_range"]["binding_sha256"] = "bad"
    payload["sections"]["current_commit_range"]["binding_status"] = "placeholder"
    payload["sections"]["current_commit_range"][
        "range_includes_current_commit"
    ] = False
    payload["sections"]["manual_review_refs"]["reviewer_id"] = "fake-reviewer"
    payload["sections"]["manual_review_refs"]["independent_reviewer"] = False
    payload["sections"]["manual_review_refs"]["no_self_review"] = False
    payload["sections"]["manual_review_refs"]["blockers_acknowledged"] = False
    payload["sections"]["manual_review_refs"]["score_artifact_sha256"] = "bad"
    payload["sections"]["manual_review_refs"]["disproof_attempt_summary"] = "short"
    payload["sections"]["aggregate_ledger_refs"]["aggregate_breakdown_ref"] = (
        "docs/evidence-templates/cloud-residency-contract-terms-packet.template.json"
    )
    payload["sections"]["aggregate_ledger_refs"]["aggregate_breakdown_sha256"] = "bad"
    payload["sections"]["aggregate_ledger_refs"]["aggregate_reviewed"] = False
    payload["sections"]["aggregate_ledger_refs"]["ledger_reviewed"] = False
    payload["sections"]["pr_check_refs"]["pr_head_sha"] = "d" * 40
    payload["sections"]["pr_check_refs"]["checks_sha256"] = "bad"
    payload["sections"]["pr_check_refs"]["check_suite_conclusion"] = "failure"
    payload["sections"]["pr_check_refs"]["checks_passed"] = False
    payload["sections"]["nonclaimable_boundaries"]["official_bhs_score"] = 100
    payload["sections"]["nonclaimable_boundaries"]["claimable_bhs_100"] = True
    payload["sections"]["nonclaimable_boundaries"]["statement"] = "approved score100"
    payload["sections"]["nonclaimable_boundaries"][
        "remaining_blockers_acknowledged"
    ] = False
    payload["sections"]["nonclaimable_boundaries"]["shape_only_validation"] = False

    result = validate_phase43_cloud_residency_contract_terms_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["contract_terms_packet_shape_valid"] is False
    assert f"artifact_type must be {REAL_ARTIFACT_TYPE}" in result["rejected"]
    assert any("evidence_status must be one of" in item for item in result["rejected"])
    assert "top-level.current_commit_sha does not match current HEAD" in result[
        "rejected"
    ]
    assert "captured_at is stale for PHASE-43 contract terms packet" in result[
        "rejected"
    ]
    assert any("provider_id must not identify" in item for item in result["rejected"])
    assert "provider_service must not identify localhost, mock, or dev" in result[
        "rejected"
    ]
    assert "phase43_bhs_score must not be 100" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in result[
        "rejected"
    ]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in result[
        "rejected"
    ]
    assert "helper_summary.claimable_100 must be false" in result["rejected"]
    assert any(
        "api_key must not contain secret-like metadata" in item
        for item in result["rejected"]
    )
    assert any("requested_region must be in approved_regions" in item for item in result["rejected"])
    assert "sections.reviewed_region_boundary.residency_approved must be true" in result[
        "rejected"
    ]
    assert any("boundary_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("network_destination_ref must not reference localhost" in item for item in result["rejected"])
    assert "sections.provider_service_identity.legal_approved must be true" in result[
        "rejected"
    ]
    assert (
        "sections.baa_legal_equivalent_terms.agreement_type is not approved"
        in result["rejected"]
    )
    assert "sections.baa_legal_equivalent_terms.legal_reviewed must be true" in result[
        "rejected"
    ]
    assert any("retention_duration must indicate zero retention" in item for item in result["rejected"])
    assert (
        "sections.zero_retention_no_training_terms.zero_retention_confirmed must be true"
        in result["rejected"]
    )
    assert "sections.dpa_subprocessor_terms.dpa_reviewed must be true" in result[
        "rejected"
    ]
    assert any("data_storage_region must be in approved_regions" in item for item in result["rejected"])
    assert (
        "sections.data_residency_routing_proof.no_cross_border_transfer must be true"
        in result["rejected"]
    )
    assert any("routing_proof_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("artifact_ref must reference a reviewed real artifact" in item for item in result["rejected"])
    assert any("artifact_ref must not be a placeholder" in item for item in result["rejected"])
    assert "sections.production_smoke_refs.smoke_environment must be production" in result[
        "rejected"
    ]
    assert any("production_endpoint_ref must not reference localhost" in item for item in result["rejected"])
    assert any("result_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "sections.production_smoke_refs.smoke_passed must be true" in result[
        "rejected"
    ]
    assert (
        "sections.secret_safe_metadata_refs.contains_secret_values must be false"
        in result["rejected"]
    )
    assert any("must not allow plaintext secrets" in item for item in result["rejected"])
    assert any("scan_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("current_commit_sha must match" in item for item in result["rejected"])
    assert any("binding_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("binding_status is not approved" in item for item in result["rejected"])
    assert any("range_includes_current_commit must be true" in item for item in result["rejected"])
    assert any("independent_reviewer must be true" in item for item in result["rejected"])
    assert any("no_self_review must be true" in item for item in result["rejected"])
    assert any("blockers_acknowledged must be true" in item for item in result["rejected"])
    assert any("score_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("disproof_attempt_summary" in item for item in result["rejected"])
    assert any("aggregate_breakdown_ref must not reference template evidence" in item for item in result["rejected"])
    assert any("aggregate_breakdown_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "sections.aggregate_ledger_refs.aggregate_reviewed must be true" in result[
        "rejected"
    ]
    assert "sections.aggregate_ledger_refs.ledger_reviewed must be true" in result[
        "rejected"
    ]
    assert "sections.pr_check_refs.pr_head_sha must match current commit" in result[
        "rejected"
    ]
    assert "sections.pr_check_refs.checks_passed must be true" in result["rejected"]
    assert any("checks_sha256 must be SHA-256" in item for item in result["rejected"])
    assert (
        "sections.nonclaimable_boundaries.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "sections.nonclaimable_boundaries.claimable_bhs_100 must be false" in result[
        "rejected"
    ]
    assert any(
        "statement must explicitly state nonclaimable boundaries" in item
        for item in result["rejected"]
    )
    assert any(
        "must not contain fake/sample/template markers" in item
        for item in result["rejected"]
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _common_section(
    slot_type: str,
    artifact_name: str,
    status: str = "reviewed-approved",
) -> dict:
    return {
        "slot_type": slot_type,
        "status": status,
        "artifact_ref": f"evidence/phase43/contract_terms/{artifact_name}.json",
        "review_ref": f"evidence/phase43/contract_terms/{artifact_name}-review.json",
        "required_real_artifacts": ["reviewed external PHASE-43 packet artifact"],
        "acceptance_checks": ["shape and reviewed artifact refs are present"],
    }


def _synthetic_contract_terms_packet() -> dict:
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "synthetic_contract_terms_packet_shape_only",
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
            "reviewed_region_boundary": {
                **_common_section(
                    "reviewed_region_boundary_contract_terms",
                    "region-boundary",
                    status="verified-reviewed",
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
                "boundary_policy_ref": "legal-policy:region-boundary-2026-05",
                "boundary_artifact_ref": (
                    "evidence/phase43/contract_terms/region-boundary.json"
                ),
                "boundary_artifact_sha256": f"sha256:{SHA256_A}",
                "boundary_reviewed_at": "2026-05-24T12:11:00Z",
                "boundary_reviewed_by": "boundary-reviewer",
                "no_cross_border_transfer": True,
            },
            "provider_service_identity": {
                **_common_section(
                    "reviewed_provider_service_identity_contract_terms",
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
            "baa_legal_equivalent_terms": {
                **_common_section(
                    "reviewed_baa_or_legal_equivalent_terms",
                    "baa-legal-equivalent",
                ),
                "agreement_type": "baa",
                "agreement_ref": "legal-agreement:baa-approved-cloud-llm",
                "covered_entity_or_equivalent_ref": "tenant:standalone",
                "effective_at": "2026-05-24T12:00:00Z",
                "signed_by_ref": "legal-signature:approved-cloud-llm",
                "baa_or_legal_equivalent_reviewed": True,
                "legal_reviewed": True,
                "legal_reviewed_at": "2026-05-24T12:13:00Z",
                "phi_or_sensitive_data_scope": "translation payloads and evidence metadata",
            },
            "zero_retention_no_training_terms": {
                **_common_section(
                    "reviewed_zero_retention_no_training_terms",
                    "zero-retention-no-training",
                ),
                "provider_policy_ref": "provider-policy:zero-retention-2026-05",
                "zero_retention_confirmed": True,
                "no_training_confirmed": True,
                "log_retention_policy": "metadata-only logs disabled for payloads",
                "retention_duration": "0d",
                "deletion_sla": "request lifecycle only",
                "security_reviewed": True,
                "reviewed_at": "2026-05-24T12:14:00Z",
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
                "reviewed_at": "2026-05-24T12:15:00Z",
            },
            "data_residency_routing_proof": {
                **_common_section(
                    "reviewed_data_residency_routing_proof",
                    "data-residency-routing",
                    status="route-reviewed",
                ),
                "routing_policy_ref": "network-policy:residency-routing-2026-05",
                "egress_policy_ref": "network-policy:approved-egress",
                "processing_route_ref": "route:processing-us-east-1",
                "storage_route_ref": "route:storage-us-east-1",
                "approved_regions": ["us-east-1"],
                "data_processing_region": "us-east-1",
                "data_storage_region": "us-east-1",
                "no_cross_border_transfer": True,
                "routing_proof_ref": (
                    "evidence/phase43/contract_terms/data-residency-routing.json"
                ),
                "routing_proof_sha256": f"sha256:{SHA256_B}",
                "routing_reviewed": True,
                "routing_reviewed_at": "2026-05-24T12:16:00Z",
                "routing_reviewed_by": "routing-reviewer",
            },
            "production_smoke_refs": {
                **_common_section(
                    "reviewed_production_cloud_provider_smoke_refs",
                    "production-smoke",
                    status="passed-reviewed",
                ),
                "smoke_artifact_ref": (
                    "evidence/phase43/contract_terms/production-smoke.json"
                ),
                "smoke_environment": "production",
                "provider_id": "approved-cloud-llm",
                "provider_family": "llm_cloud",
                "provider_service": "managed-translation-llm",
                "production_endpoint_ref": "https://provider.example.com/v1",
                "request_corpus_ref": "corpus:no-phi-smoke-2026-05",
                "result_artifact_sha256": f"sha256:{SHA256_C}",
                "command_ref": "evidence/phase43/contract_terms/smoke-command.txt",
                "smoke_passed": True,
                "executed_at": "2026-05-24T12:17:00Z",
                "reviewed_by": "production-smoke-reviewer",
            },
            "secret_safe_metadata_refs": {
                **_common_section(
                    "reviewed_secret_safe_metadata_refs",
                    "secret-safe-metadata",
                    status="scan-reviewed",
                ),
                "metadata_artifact_ref": (
                    "evidence/phase43/contract_terms/secret-safe-metadata.json"
                ),
                "metadata_artifact_sha256": f"sha256:{SHA256_D}",
                "redaction_review_ref": (
                    "evidence/phase43/contract_terms/redaction-review.json"
                ),
                "contains_secret_values": False,
                "credential_values_recorded": False,
                "allowed_secret_reference_kinds": [
                    "external_secret_ref",
                    "secret_manager_ref",
                ],
                "secret_manager_ref": "external-secret:approved-cloud-llm",
                "no_plaintext_secret_scan_ref": (
                    "evidence/phase43/contract_terms/no-plaintext-secret-scan.json"
                ),
                "scan_artifact_sha256": f"sha256:{SHA256_E}",
                "scan_passed": True,
                "reviewed_at": "2026-05-24T12:18:00Z",
                "reviewed_by": "security-reviewer",
            },
            "current_commit_range": {
                **_common_section(
                    "current_commit_range_binding",
                    "current-commit-range",
                    status="current-reviewed",
                ),
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
                "binding_ref": "evidence/phase43/contract_terms/current-binding.json",
                "binding_sha256": f"sha256:{SHA256_F}",
                "binding_status": "current-reviewed",
                "range_includes_current_commit": True,
                "repository_remote_ref": "https://github.com/example/edc-translation",
                "git_status_ref": "evidence/phase43/contract_terms/git-status.txt",
            },
            "manual_review_refs": {
                **_common_section(
                    "independent_manual_review_refs",
                    "manual-review",
                    status="manual-reviewed",
                ),
                "reviewer_id": "tier-b-independent-reviewer",
                "independent_reviewer": True,
                "reviewed_commit_sha": CURRENT_COMMIT,
                "reviewed_commit_range": CURRENT_RANGE,
                "manual_review_ref": "evidence/phase43/contract_terms/manual-review.json",
                "manual_review_sha256": f"sha256:{SHA256_G}",
                "score_artifact_ref": "evidence/phase43/contract_terms/manual-score.json",
                "score_artifact_sha256": f"sha256:{SHA256_H}",
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove region, provider, legal terms, "
                    "routing, smoke, metadata, aggregate, PR, and commit claims."
                ),
                "blockers_acknowledged": True,
                "no_self_review": True,
                "reviewed_at": "2026-05-24T12:19:00Z",
            },
            "aggregate_ledger_refs": {
                **_common_section(
                    "reviewed_aggregate_and_ledger_refs",
                    "aggregate-ledger",
                    status="ledger-reviewed",
                ),
                "aggregate_breakdown_ref": (
                    "evidence/phase43/contract_terms/aggregate-breakdown.json"
                ),
                "aggregate_breakdown_sha256": f"sha256:{SHA256_I}",
                "ledger_ref": "evidence/phase43/contract_terms/bhs-ledger.jsonl",
                "ledger_sha256": f"sha256:{SHA256_J}",
                "evidence_ledger_ref": (
                    "evidence/phase43/contract_terms/evidence-ledger.jsonl"
                ),
                "evidence_ledger_sha256": f"sha256:{SHA256_A}",
                "aggregate_reviewed": True,
                "ledger_reviewed": True,
                "reviewed_at": "2026-05-24T12:20:00Z",
            },
            "pr_check_refs": {
                **_common_section(
                    "reviewed_pr_and_required_check_refs",
                    "pr-checks",
                    status="checks-reviewed",
                ),
                "pr_ref": "https://github.com/example/edc-translation/pull/43",
                "pr_head_sha": CURRENT_COMMIT,
                "required_checks_ref": (
                    "evidence/phase43/contract_terms/required-checks.json"
                ),
                "checks_sha256": f"sha256:{SHA256_B}",
                "ci_run_ref": "https://github.com/example/edc-translation/actions/runs/43",
                "check_suite_conclusion": "success",
                "checks_passed": True,
                "pr_review_ref": "evidence/phase43/contract_terms/pr-review.json",
                "reviewed_at": "2026-05-24T12:21:00Z",
            },
            "nonclaimable_boundaries": {
                **_common_section(
                    "explicit_nonclaimable_boundaries",
                    "nonclaimable-boundaries",
                    status="nonclaimable-reviewed",
                ),
                "official_bhs_score": 0,
                "claimable_bhs_100": False,
                "claimable_100": False,
                "phase43_claimable_100": False,
                "production_or_live_evidence_claimed": False,
                "legal_approval_claimed": False,
                "provider_approval_claimed": False,
                "manual_review_claimed": False,
                "statement": (
                    "This packet is not claimable BHS 100 evidence and records "
                    "shape readiness only."
                ),
                "remaining_blockers_acknowledged": True,
                "shape_only_validation": True,
            },
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "phase43_claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "production_or_live_evidence_claimed": False,
            "legal_approval_claimed": False,
            "provider_approval_claimed": False,
            "manual_review_claimed": False,
            "shape_only_validation": True,
        },
        "helper_summary": {
            "phase": PHASE_ID,
            "scope": "phase43_contract_terms_packet_shape_only_summary",
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase43_claimable_100": False,
            "claimable_bhs_100": False,
            "production_or_live_evidence_claimed": False,
            "legal_approval_claimed": False,
            "provider_approval_claimed": False,
            "manual_review_claimed": False,
            "shape_only_validation": True,
            "nonclaimable_boundary": (
                "Shape validation is not official BHS movement or claimable BHS "
                "100 evidence."
            ),
        },
        "required_before_phase43_close": [
            "attach reviewed region boundary artifact",
            "attach reviewed provider and service identity approval",
            "attach reviewed BAA or legal-equivalent terms",
            "attach reviewed zero-retention and no-training terms",
            "attach reviewed DPA and subprocessor terms",
            "attach reviewed data residency routing proof",
            "attach reviewed production cloud smoke references",
            "attach reviewed secret-safe metadata references",
            "attach current commit and range binding",
            "attach independent manual review references",
            "attach aggregate breakdown and ledger references",
            "attach PR and required check references",
        ],
    }
