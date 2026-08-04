from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from edc_translation.cloud_residency_route_acceptance_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase43_cloud_residency_route_acceptance_packet_blockers,
    phase43_cloud_residency_route_acceptance_packet_contract,
    phase43_cloud_residency_route_acceptance_packet_template,
    validate_phase43_cloud_residency_route_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "cloud-residency-route-acceptance-packet.template.json"
)
CURRENT_TIME = datetime(2026, 5, 24, 12, 0, tzinfo=timezone.utc)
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
SHA256_K = "b" * 64


def test_phase43_route_acceptance_contract_metadata_is_nonclaiming() -> None:
    contract = phase43_cloud_residency_route_acceptance_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["calls_cloud_provider"] is False
    assert contract["authenticates_legal_artifacts"] is False
    assert contract["verifies_production_smoke"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert contract["claimable_100"] is False
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase43_cloud_residency_route_acceptance_packet_blockers()
    )


def test_phase43_route_acceptance_template_file_and_helper_are_valid() -> None:
    file_result = validate_phase43_cloud_residency_route_acceptance_packet(
        _template_payload()
    )
    helper_result = validate_phase43_cloud_residency_route_acceptance_packet(
        phase43_cloud_residency_route_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["route_acceptance_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_bhs_100"] is False
        assert result["helper_summary"]["official_bhs_score"] == 0
        assert result["helper_summary"]["claimable_bhs_100"] is False
        assert result["validated_sections"] == list(REQUIRED_SECTIONS)
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase43_route_acceptance_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase43_cloud_residency_route_acceptance_packet(
        _synthetic_route_acceptance_packet(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["template_shape_valid"] is False
    assert result["route_acceptance_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_route_acceptance_rejects_stale_and_mismatched_commit() -> None:
    payload = _synthetic_route_acceptance_packet()
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    payload["sections"]["current_commit_range"]["current_commit_sha"] = "c" * 40
    payload["sections"]["current_commit_range"]["current_commit_range"] = (
        f"{BASE_COMMIT}..{'c' * 40}"
    )
    payload["sections"]["independent_manual_review"]["reviewed_commit_sha"] = "c" * 40
    payload["sections"]["independent_manual_review"]["reviewed_commit_range"] = (
        f"{BASE_COMMIT}..{'c' * 40}"
    )

    result = validate_phase43_cloud_residency_route_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "captured_at is stale for PHASE-43 route acceptance packet" in result[
        "rejected"
    ]
    assert "sections.current_commit_range.current_commit_sha is stale" in result[
        "rejected"
    ]
    assert "sections.current_commit_range.current_commit_range is stale" in result[
        "rejected"
    ]
    assert "sections.independent_manual_review.reviewed_commit_sha is stale" in result[
        "rejected"
    ]
    assert (
        "sections.independent_manual_review.reviewed_commit_range is stale"
        in result["rejected"]
    )


def test_phase43_route_acceptance_rejects_local_mock_dev_and_placeholders() -> None:
    payload = _synthetic_route_acceptance_packet()
    payload["provider_id"] = "dev-provider"
    payload["provider_service"] = "mock-service"
    payload["sections"]["provider_legal_acceptance"]["provider_id"] = "dev-provider"
    payload["sections"]["provider_legal_acceptance"]["provider_service"] = (
        "mock-service"
    )
    payload["sections"]["provider_legal_acceptance"]["provider_artifact_ref"] = (
        "<reviewed-provider-artifact>"
    )
    payload["sections"]["provider_legal_acceptance"]["legal_artifact_ref"] = (
        "template://legal-placeholder"
    )
    payload["sections"]["production_smoke"]["provider_id"] = "dev-provider"
    payload["sections"]["production_smoke"]["provider_service"] = "mock-service"
    payload["sections"]["production_smoke"]["production_endpoint_ref"] = (
        "http://127.0.0.1:8080/v1"
    )

    result = validate_phase43_cloud_residency_route_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "provider_id must not be local/mock/dev/provider placeholder" in result[
        "rejected"
    ]
    assert "provider_service must not be local/mock/dev/provider placeholder" in result[
        "rejected"
    ]
    assert (
        "sections.provider_legal_acceptance.provider_artifact_ref must be a reviewed "
        "real artifact ref"
    ) in result["rejected"]
    assert (
        "sections.provider_legal_acceptance.legal_artifact_ref must be a reviewed "
        "real artifact ref"
    ) in result["rejected"]
    assert (
        "sections.production_smoke.production_endpoint_ref must not be "
        "localhost/local-url evidence"
    ) in result["rejected"]


def test_phase43_route_acceptance_rejects_region_residency_mismatch() -> None:
    payload = _synthetic_route_acceptance_packet()
    route = payload["sections"]["residency_route_proof"]
    route["requested_region"] = "eu-west-1"
    route["data_processing_region"] = "eu-west-1"
    route["data_storage_region"] = "eu-west-1"
    route["approved_regions"] = ["us-east-1"]
    route["no_cross_border_transfer"] = False

    result = validate_phase43_cloud_residency_route_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "sections.residency_route_proof.requested_region must match" in result[
        "rejected"
    ]
    assert (
        "sections.residency_route_proof.requested_region must be in approved_regions"
        in result["rejected"]
    )
    assert (
        "sections.residency_route_proof.data_processing_region must be in "
        "approved_regions"
    ) in result["rejected"]
    assert (
        "sections.residency_route_proof.data_storage_region must be in "
        "approved_regions"
    ) in result["rejected"]
    assert "sections.residency_route_proof.no_cross_border_transfer must be true" in (
        result["rejected"]
    )


def test_phase43_route_acceptance_rejects_missing_legal_approval_classes() -> None:
    payload = _synthetic_route_acceptance_packet()
    del payload["sections"]["provider_legal_acceptance"]["legal_artifact_ref"]
    payload["sections"]["provider_legal_acceptance"]["legal_approved"] = False
    payload["sections"]["baa_legal_equivalent_proof"]["agreement_type"] = "none"
    payload["sections"]["baa_legal_equivalent_proof"]["legal_reviewed"] = False
    payload["sections"]["zero_retention_no_training_terms"][
        "zero_retention_confirmed"
    ] = False
    payload["sections"]["zero_retention_no_training_terms"][
        "no_training_confirmed"
    ] = False
    payload["sections"]["dpa_subprocessor_terms"]["dpa_reviewed"] = False
    payload["sections"]["dpa_subprocessor_terms"]["subprocessors_reviewed"] = False

    result = validate_phase43_cloud_residency_route_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "sections.provider_legal_acceptance.legal_artifact_ref" in result[
        "missing"
    ]
    assert "sections.provider_legal_acceptance.legal_approved must be true" in result[
        "rejected"
    ]
    assert (
        "sections.baa_legal_equivalent_proof.agreement_type must be BAA "
        "or legal_equivalent"
    ) in result["rejected"]
    assert "sections.baa_legal_equivalent_proof.legal_reviewed must be true" in result[
        "rejected"
    ]
    assert (
        "sections.zero_retention_no_training_terms.zero_retention_confirmed "
        "must be true"
    ) in result["rejected"]
    assert "sections.dpa_subprocessor_terms.dpa_reviewed must be true" in result[
        "rejected"
    ]
    assert (
        "sections.dpa_subprocessor_terms.subprocessors_reviewed must be true"
        in result["rejected"]
    )


def test_phase43_route_acceptance_rejects_score_100_overclaim() -> None:
    payload = _synthetic_route_acceptance_packet()
    payload["evidence_status"] = "score100"
    payload["phase43_bhs_score"] = 100
    payload["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["sections"]["nonclaimable_boundaries"]["official_bhs_score"] = 100
    payload["sections"]["nonclaimable_boundaries"]["claimable_100"] = True
    payload["sections"]["nonclaimable_boundaries"][
        "production_or_live_evidence_claimed"
    ] = True

    result = validate_phase43_cloud_residency_route_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "evidence_status must not claim PHASE-43 completion" in result["rejected"]
    assert "phase43_bhs_score must not be 100" in result["rejected"]
    assert "official_bhs_score must be null or 0" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.claimable_bhs_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "sections.nonclaimable_boundaries.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "sections.nonclaimable_boundaries.production_or_live_evidence_claimed "
        "must be false"
    ) in result["rejected"]


def _template_payload() -> dict:
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def _synthetic_route_acceptance_packet() -> dict:
    packet = {
        "phase": PHASE_ID,
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "evidence_status": "synthetic_route_acceptance_packet_shape_only",
        "environment": "production",
        "provider_family": "llm_cloud",
        "provider_id": "openai-prod-001",
        "provider_service": "gpt-enterprise-us",
        "region": "us-east-1",
        "captured_at": "2026-05-24T12:00:00Z",
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_bhs_100": False,
            "claimable_100": False,
            "phase43_claimable_100": False,
        },
        "sections": {
            "provider_legal_acceptance": _provider_legal_acceptance(),
            "baa_legal_equivalent_proof": _baa_legal_equivalent_proof(),
            "zero_retention_no_training_terms": _zero_retention_terms(),
            "dpa_subprocessor_terms": _dpa_subprocessor_terms(),
            "residency_route_proof": _residency_route_proof(),
            "production_smoke": _production_smoke(),
            "secret_safe_metadata_review": _secret_safe_metadata_review(),
            "current_commit_range": _current_commit_range(),
            "aggregate_ledger_refs": _aggregate_ledger_refs(),
            "pr_check_refs": _pr_check_refs(),
            "independent_manual_review": _independent_manual_review(),
            "nonclaimable_boundaries": _nonclaimable_boundaries(),
        },
    }
    return deepcopy(packet)


def _base_section(slot_type: str, status: str, sha: str) -> dict:
    return {
        "slot_type": slot_type,
        "status": status,
        "artifact_ref": f"evidence://phase43/{slot_type}/artifact.json",
        "review_ref": f"review://phase43/{slot_type}/review.json",
        "required_real_artifacts": [f"reviewed external PHASE-43 {slot_type}"],
        "acceptance_checks": [
            "reviewed external artifact exists",
            "bound to current commit and range",
            f"digest:{sha}",
        ],
    }


def _provider_legal_acceptance() -> dict:
    section = _base_section("provider_legal_acceptance", "reviewed-approved", SHA256_A)
    section.update(
        {
            "provider_id": "openai-prod-001",
            "provider_family": "llm_cloud",
            "provider_service": "gpt-enterprise-us",
            "provider_account_ref": "provider://accounts/prod-001",
            "provider_artifact_ref": "evidence://phase43/provider/artifact.json",
            "legal_artifact_ref": "legal://phase43/provider-acceptance.pdf",
            "provider_approval_ref": "approval://phase43/provider-approval",
            "legal_acceptance_ref": "legal://phase43/legal-acceptance",
            "provider_reviewed": True,
            "legal_reviewed": True,
            "operator_approved": True,
            "security_reviewed": True,
            "provider_approved": True,
            "legal_approved": True,
            "approved_at": "2026-05-24T11:00:00Z",
            "approved_by": "legal-review-board",
        }
    )
    return section


def _baa_legal_equivalent_proof() -> dict:
    section = _base_section(
        "baa_legal_equivalent_proof", "terms-reviewed", SHA256_B
    )
    section.update(
        {
            "agreement_type": "legal_equivalent",
            "agreement_ref": "legal://phase43/baa-equivalent.pdf",
            "covered_entity_or_equivalent_ref": "legal://phase43/covered-scope",
            "effective_at": "2026-05-20T00:00:00Z",
            "signed_by_ref": "legal://phase43/signature-record",
            "baa_or_legal_equivalent_reviewed": True,
            "legal_reviewed": True,
            "legal_reviewed_at": "2026-05-24T10:00:00Z",
        }
    )
    return section


def _zero_retention_terms() -> dict:
    section = _base_section(
        "zero_retention_no_training_terms", "terms-reviewed", SHA256_C
    )
    section.update(
        {
            "provider_policy_ref": "legal://phase43/zero-retention-policy",
            "zero_retention_confirmed": True,
            "no_training_confirmed": True,
            "log_retention_policy": "zero",
            "retention_duration": "zero",
            "deletion_sla": "legal://phase43/deletion-sla",
            "security_reviewed": True,
            "reviewed_at": "2026-05-24T10:05:00Z",
        }
    )
    return section


def _dpa_subprocessor_terms() -> dict:
    section = _base_section("dpa_subprocessor_terms", "terms-reviewed", SHA256_D)
    section.update(
        {
            "dpa_ref": "legal://phase43/dpa.pdf",
            "subprocessor_list_ref": "legal://phase43/subprocessors.pdf",
            "dpa_reviewed": True,
            "subprocessors_reviewed": True,
            "data_transfer_terms_ref": "legal://phase43/data-transfer",
            "breach_notification_terms_ref": "legal://phase43/breach-notice",
            "model_training_opt_out_ref": "legal://phase43/model-opt-out",
            "effective_at": "2026-05-20T00:00:00Z",
            "reviewed_at": "2026-05-24T10:10:00Z",
        }
    )
    return section


def _residency_route_proof() -> dict:
    section = _base_section("residency_route_proof", "route-reviewed", SHA256_E)
    section.update(
        {
            "requested_region": "us-east-1",
            "provider_region": "us-east-1",
            "data_processing_region": "us-east-1",
            "data_storage_region": "us-east-1",
            "approved_regions": ["us-east-1"],
            "routing_policy_ref": "policy://phase43/routing-policy",
            "egress_policy_ref": "policy://phase43/egress-policy",
            "processing_route_ref": "route://phase43/processing",
            "storage_route_ref": "route://phase43/storage",
            "routing_proof_ref": "evidence://phase43/routing-proof.json",
            "routing_proof_sha256": SHA256_E,
            "route_reviewed": True,
            "route_reviewed_at": "2026-05-24T10:20:00Z",
            "route_reviewed_by": "cloud-compliance-reviewer",
            "no_cross_border_transfer": True,
        }
    )
    return section


def _production_smoke() -> dict:
    section = _base_section("production_smoke", "passed-reviewed", SHA256_F)
    section.update(
        {
            "smoke_environment": "production",
            "provider_id": "openai-prod-001",
            "provider_family": "llm_cloud",
            "provider_service": "gpt-enterprise-us",
            "production_endpoint_ref": "provider://phase43/prod-endpoint",
            "request_corpus_ref": "evidence://phase43/smoke-corpus.json",
            "result_artifact_ref": "evidence://phase43/smoke-result.json",
            "result_artifact_sha256": SHA256_F,
            "command_ref": "command://phase43/production-smoke",
            "smoke_passed": True,
            "executed_at": "2026-05-24T10:30:00Z",
            "reviewed_by": "release-operator",
        }
    )
    return section


def _secret_safe_metadata_review() -> dict:
    section = _base_section("secret_safe_metadata_review", "scan-reviewed", SHA256_G)
    section.update(
        {
            "metadata_artifact_ref": "evidence://phase43/metadata.json",
            "metadata_artifact_sha256": SHA256_G,
            "redaction_review_ref": "review://phase43/redaction",
            "contains_secret_values": False,
            "credential_values_recorded": False,
            "allowed_secret_reference_kinds": ["external_secret_manager_ref"],
            "secret_manager_ref": "vault://phase43/provider-credential-handle",
            "no_plaintext_secret_scan_ref": "scan://phase43/no-plaintext",
            "scan_artifact_sha256": SHA256_H,
            "scan_passed": True,
            "reviewed_at": "2026-05-24T10:40:00Z",
            "reviewed_by": "security-reviewer",
        }
    )
    return section


def _current_commit_range() -> dict:
    section = _base_section("current_commit_range", "current-reviewed", SHA256_H)
    section.update(
        {
            "current_commit_sha": CURRENT_COMMIT,
            "current_commit_range": CURRENT_RANGE,
            "binding_ref": "evidence://phase43/commit-binding.json",
            "binding_sha256": SHA256_H,
            "binding_status": "current-reviewed",
            "range_includes_current_commit": True,
            "repository_remote_ref": "git://github.com/mattmre/EDC_TRANSLATION",
            "git_status_ref": "evidence://phase43/git-status.txt",
        }
    )
    return section


def _aggregate_ledger_refs() -> dict:
    section = _base_section("aggregate_ledger_refs", "ledger-reviewed", SHA256_I)
    section.update(
        {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA256_I,
            "ledger_ref": "out/bhs-ledger.jsonl",
            "ledger_sha256": SHA256_J,
            "aggregate_reviewed": True,
            "ledger_reviewed": True,
            "reviewed_at": "2026-05-24T10:50:00Z",
        }
    )
    return section


def _pr_check_refs() -> dict:
    section = _base_section("pr_check_refs", "checks-reviewed", SHA256_J)
    section.update(
        {
            "pr_ref": "https://github.com/mattmre/EDC_TRANSLATION/pull/43",
            "pr_head_sha": CURRENT_COMMIT,
            "required_checks_ref": "ci://phase43/required-checks",
            "checks_sha256": SHA256_J,
            "ci_run_ref": "ci://phase43/run/1000",
            "check_suite_conclusion": "success",
            "checks_passed": True,
            "pr_review_ref": "review://phase43/pr-review",
            "reviewed_at": "2026-05-24T11:00:00Z",
        }
    )
    return section


def _independent_manual_review() -> dict:
    section = _base_section("independent_manual_review", "manual-reviewed", SHA256_K)
    section.update(
        {
            "reviewer_id": "independent-reviewer-43",
            "independent_reviewer": True,
            "reviewed_commit_sha": CURRENT_COMMIT,
            "reviewed_commit_range": CURRENT_RANGE,
            "manual_review_ref": "review://phase43/manual-review",
            "manual_review_sha256": SHA256_K,
            "score_artifact_ref": "review://phase43/manual-score",
            "score_artifact_sha256": SHA256_A,
            "disproof_attempt_summary": "review attempted to disprove route closure",
            "blockers_acknowledged": True,
            "no_self_review": True,
            "reviewed_at": "2026-05-24T11:10:00Z",
        }
    )
    return section


def _nonclaimable_boundaries() -> dict:
    section = _base_section(
        "nonclaimable_boundaries", "nonclaimable-reviewed", SHA256_A
    )
    section.update(
        {
            "official_bhs_score": 0,
            "claimable_bhs_100": False,
            "claimable_100": False,
            "phase43_claimable_100": False,
            "production_or_live_evidence_claimed": False,
            "legal_approval_claimed": False,
            "provider_approval_claimed": False,
            "manual_review_claimed": False,
            "statement": "Local shape validation only; no official BHS credit.",
            "remaining_blockers_acknowledged": True,
            "shape_only_validation": True,
        }
    )
    return section
