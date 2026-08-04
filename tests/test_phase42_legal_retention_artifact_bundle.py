from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.legal_retention_artifact_bundle import (
    ARTIFACT_TYPE,
    PHASE_ID,
    REQUIRED_SECTIONS,
    SCHEMA_VERSION,
    phase42_artifact_bundle_bhs_100_blockers,
    phase42_legal_retention_artifact_bundle_contract,
    validate_phase42_legal_retention_artifact_bundle,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "legal-retention-artifact-bundle.template.json"
)
SHA256_A = "a" * 64
SHA256_B = "b" * 64
SHA256_C = "c" * 64
SHA256_D = "d" * 64


def test_phase42_bundle_contract_is_nonclaiming():
    contract = phase42_legal_retention_artifact_bundle_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["legal_approval_claimed"] is False
    assert contract["retention_enforcement_claimed"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "tsa_approval" in contract["required_section_fields"]
    assert "passed" in contract["claiming_statuses_rejected_for_templates"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase42_artifact_bundle_bhs_100_blockers()
    )


def test_phase42_bundle_template_file_has_valid_non_evidence_shape():
    result = validate_phase42_legal_retention_artifact_bundle(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["real_artifact_shape_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_retention_enforcement"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase42_bundle_template_rejects_missing_required_sections_and_fields():
    payload = _template_payload()
    del payload["sections"]["legal_hold_status"]
    del payload["sections"]["tsa_approval"]["review_ref"]

    result = validate_phase42_legal_retention_artifact_bundle(payload)

    assert result["template_shape_valid"] is False
    assert "sections.legal_hold_status" in result["missing"]
    assert "sections.tsa_approval.review_ref" in result["missing"]
    assert "legal_hold_status" not in result["validated_sections"]


def test_phase42_bundle_template_rejects_fake_current_approvals_and_proofs():
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "current"
    payload["sections"]["tsa_approval"]["status"] = "approved"
    payload["sections"]["tsa_approval"]["artifact_ref"] = "out/phase42/tsa.json"
    payload["sections"]["tsa_approval"]["review_ref"] = "legal-approved-now"
    payload["sections"]["rfc3161_timestamp_roundtrip"]["status"] = "passed"
    payload["sections"]["approval_evidence"]["status"] = "approved"
    payload["sections"]["approval_evidence"]["credentials"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["legal_approval_claimed_by_template"] = True
    payload["bhs_100_claimed"] = True
    payload["phase42_bhs_score"] = 100

    result = validate_phase42_legal_retention_artifact_bundle(payload)

    assert result["template_shape_valid"] is False
    assert result["real_artifact_shape_valid"] is False
    assert "evidence_status must be external_artifact_shape_only" in result["rejected"]
    assert (
        "sections.rfc3161_timestamp_roundtrip.status must be one of "
        "['active-reviewed', 'approved-with-conditions', 'manual-reviewed', "
        "'reviewed-approved', 'reviewed-none-active', 'verified']"
    ) in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.legal_approval_claimed_by_template must be false"
        in result["rejected"]
    )
    assert "bhs_100_claimed must not be true" in result["rejected"]
    assert "phase42_bhs_score must not be 100" in result["rejected"]
    assert any("credentials must not appear" in item for item in result["rejected"])


def test_phase42_bundle_accepts_synthetic_real_artifact_shape_without_claiming_bhs100():
    result = validate_phase42_legal_retention_artifact_bundle(
        _synthetic_real_artifact_shape()
    )

    assert result["template_shape_valid"] is False
    assert result["real_artifact_shape_valid"] is True
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_retention_enforcement"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase42_bundle_rejects_bad_real_artifact_shape():
    payload = _synthetic_real_artifact_shape()
    payload["sections"]["tsa_approval"]["tsa_url"] = "http://localhost:3161"
    payload["sections"]["rfc3161_timestamp_roundtrip"]["roundtrip_completed_at"] = (
        "2026-05-24T11:59:00Z"
    )
    payload["sections"]["rfc3161_timestamp_roundtrip"]["verification_result"] = "failed"
    payload["sections"]["legal_hold_status"]["legal_hold_status"] = "unknown"
    payload["sections"]["retention_policy_binding"]["keep_days"] = 0
    payload["sections"]["retention_policy_binding"]["cnpg_retention_policy"] = "7d"
    payload["sections"]["manual_review_linkage"]["blockers_acknowledged"] = False

    result = validate_phase42_legal_retention_artifact_bundle(payload)

    assert result["real_artifact_shape_valid"] is False
    assert "sections.tsa_approval.tsa_url must be an HTTPS URL" in result["rejected"]
    assert "sections.tsa_approval.tsa_url must not be localhost" in result["rejected"]
    assert any("roundtrip_completed_at must be >=" in item for item in result["rejected"])
    assert any("verification_result must be verified" in item for item in result["rejected"])
    assert (
        "sections.legal_hold_status.legal_hold_status is not approved"
        in result["rejected"]
    )
    assert "sections.retention_policy_binding.keep_days must be positive" in result["rejected"]
    assert (
        "sections.retention_policy_binding.cnpg_retention_policy must match retention_policy"
        in result["rejected"]
    )
    assert (
        "sections.manual_review_linkage.blockers_acknowledged must be true"
        in result["rejected"]
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _synthetic_real_artifact_shape() -> dict:
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "external_artifact_shape_only"
    payload["sections"]["tsa_approval"].update(
        {
            "status": "reviewed-approved",
            "artifact_ref": "out/phase42/tsa-approval.json",
            "tsa_url": "https://tsa.example.com/rfc3161",
            "tsa_policy_ref": "legal-policy:TSA-2026-05",
            "tsa_certificate_chain_ref": "out/phase42/tsa-chain.sha256",
            "network_destination_ref": "egress-allowlist:tsa.example.com:443",
            "review_ref": "REV-TSA-PHASE-42",
        }
    )
    payload["sections"]["rfc3161_timestamp_roundtrip"].update(
        {
            "status": "verified",
            "artifact_ref": "out/phase42/rfc3161-roundtrip.json",
            "roundtrip_started_at": "2026-05-24T12:00:00Z",
            "roundtrip_completed_at": "2026-05-24T12:01:00Z",
            "request_artifact_sha256": f"sha256:{SHA256_A}",
            "response_artifact_sha256": SHA256_B,
            "message_digest_sha256": SHA256_C,
            "timestamp_token_sha256": SHA256_D,
            "verification_result": "verified",
            "verification_artifact_ref": "out/phase42/tsa-verify.sha256",
        }
    )
    payload["sections"]["legal_hold_status"].update(
        {
            "status": "reviewed-none-active",
            "artifact_ref": "out/phase42/legal-hold.json",
            "legal_hold_status": "reviewed-none-active",
            "matter_ref": "none-active-reviewed",
            "custodian_scope_ref": "tenant:standalone:evidence-bundles",
            "release_authority_ref": "legal:release-authority",
            "review_ref": "REV-HOLD-PHASE-42",
        }
    )
    payload["sections"]["retention_policy_binding"].update(
        {
            "status": "reviewed-approved",
            "artifact_ref": "out/phase42/retention-policy.json",
            "policy_ref": "legal-policy:retention-30d",
            "retention_policy": "30d",
            "retention_period": "30 days",
            "retention_class": "hash-only",
            "keep_days": 30,
            "storage_backend_ref": "object-store:evidence-retained",
            "cnpg_retention_policy": "30d",
            "evidence_retention_table_ref": (
                "docs/conventions/brutal-honesty-kit/v3.5/tables/"
                "evidence-retention.yaml"
            ),
            "disposition_process_ref": "runbook:evidence-gc-approved",
            "review_ref": "REV-RET-PHASE-42",
        }
    )
    payload["sections"]["approval_evidence"].update(
        {
            "status": "reviewed-approved",
            "artifact_ref": "out/phase42/approval-package.json",
            "legal_approval_ref": "legal-approval:PHASE-42",
            "security_approval_ref": "security-approval:PHASE-42",
            "operator_approval_ref": "operator-approval:PHASE-42",
            "approved_by": "legal-security-operator-review-board",
            "approved_at": "2026-05-24T12:04:00Z",
            "scope": "TSA URL, timestamp roundtrip, legal hold, retention, tenant, commit",
        }
    )
    payload["sections"]["manual_review_linkage"].update(
        {
            "status": "manual-reviewed",
            "artifact_ref": "out/phase42/manual-review.json",
            "review_ref": "REV-MANUAL-PHASE-42",
            "reviewed_commit": "abc123",
            "reviewed_range": "base..abc123",
            "reviewer_id": "tier-b-reviewer",
            "score_artifact_ref": "out/phase42/manual-score.json",
            "blockers_acknowledged": True,
        }
    )
    return payload
