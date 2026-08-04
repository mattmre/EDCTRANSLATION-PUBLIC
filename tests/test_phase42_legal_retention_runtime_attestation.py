from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.legal_retention_runtime_attestation import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase42_legal_retention_runtime_attestation_blockers,
    phase42_legal_retention_runtime_attestation_contract,
    validate_phase42_legal_retention_runtime_attestation,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "legal-retention-runtime-attestation.template.json"
)
CURRENT_COMMIT = "abcdef1234567890abcdef1234567890abcdef12"
REVIEWED_RANGE = f"main..{CURRENT_COMMIT}"
SHA256_A = "a" * 64
SHA256_B = "b" * 64
SHA256_C = "c" * 64
SHA256_D = "d" * 64
SHA256_E = "e" * 64
SHA256_F = "f" * 64


def test_phase42_runtime_attestation_contract_is_nonclaiming() -> None:
    contract = phase42_legal_retention_runtime_attestation_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["template_only"] is True
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["legal_approval_claimed"] is False
    assert contract["tsa_verification_claimed"] is False
    assert contract["retention_enforcement_claimed"] is False
    assert contract["manual_review_claimed"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "storage_retention_proof" in contract["required_section_fields"]
    assert "current_repository_binding" in contract["required_section_fields"]
    assert "score100" in contract["claiming_statuses_rejected_for_templates"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase42_legal_retention_runtime_attestation_blockers()
    )


def test_phase42_runtime_attestation_template_file_is_valid_non_evidence() -> None:
    result = validate_phase42_legal_retention_runtime_attestation(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["real_artifact_shape_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_tsa_verification"] is False
    assert result["helper_claims_retention_enforcement"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase42_runtime_attestation_template_rejects_missing_sections_and_fields() -> None:
    payload = _template_payload()
    del payload["sections"]["storage_retention_proof"]
    del payload["sections"]["rfc3161_roundtrip_verification"][
        "verification_artifact_sha256"
    ]

    result = validate_phase42_legal_retention_runtime_attestation(payload)

    assert result["template_shape_valid"] is False
    assert "sections.storage_retention_proof" in result["missing"]
    assert (
        "sections.rfc3161_roundtrip_verification.verification_artifact_sha256"
        in result["missing"]
    )
    assert "storage_retention_proof" not in result["validated_sections"]


def test_phase42_runtime_attestation_template_rejects_evidence_claims() -> None:
    payload = _template_payload()
    payload["evidence_status"] = "external_runtime_attestation_shape_only"
    payload["sections"]["approval_evidence"]["status"] = "approved"
    payload["sections"]["approval_evidence"]["legal_approval_ref"] = (
        "fake-legal-approval"
    )
    payload["sections"]["rfc3161_roundtrip_verification"]["artifact_ref"] = (
        "out/phase42/runtime/rfc3161.json"
    )
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["bhs_100_claimed"] = True
    payload["api_key"] = "redacted"

    result = validate_phase42_legal_retention_runtime_attestation(payload)

    assert result["template_shape_valid"] is False
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "sections.approval_evidence.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.approval_evidence.legal_approval_ref must be a placeholder in a template"
        in result["rejected"]
    )
    assert (
        "sections.rfc3161_roundtrip_verification.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "bhs_100_claimed must not be true" in result["rejected"]
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])


def test_phase42_runtime_attestation_accepts_synthetic_real_shape_only() -> None:
    result = validate_phase42_legal_retention_runtime_attestation(
        _synthetic_real_artifact_shape()
    )

    assert result["template_shape_valid"] is False
    assert result["real_artifact_shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_tsa_verification"] is False
    assert result["helper_claims_retention_enforcement"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase42_runtime_attestation_rejects_bad_real_shape() -> None:
    payload = _synthetic_real_artifact_shape()
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    payload["phase42_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["client_secret"] = "redacted"
    payload["sections"]["tsa_endpoint_approval"]["status"] = "approved"
    payload["sections"]["tsa_endpoint_approval"]["tsa_url"] = "http://localhost:3161"
    payload["sections"]["rfc3161_roundtrip_verification"][
        "request_artifact_sha256"
    ] = "not-sha"
    payload["sections"]["rfc3161_roundtrip_verification"][
        "verification_artifact_sha256"
    ] = "fake-verification"
    payload["sections"]["rfc3161_roundtrip_verification"][
        "verification_result"
    ] = "failed"
    payload["sections"]["legal_hold_status"]["legal_hold_status"] = "unknown"
    payload["sections"]["retention_policy_binding"]["keep_days"] = 0
    payload["sections"]["retention_policy_binding"]["cnpg_retention_policy"] = "7d"
    payload["sections"]["storage_retention_proof"]["artifact_ref"] = (
        "<path-to-storage-proof>"
    )
    payload["sections"]["storage_retention_proof"]["retention_lock_enabled"] = False
    payload["sections"]["storage_retention_proof"][
        "storage_retention_proof_sha256"
    ] = "bad"
    payload["sections"]["storage_retention_proof"][
        "retention_until_at"
    ] = "2026-05-01T12:00:00Z"
    payload["sections"]["disposition_process"]["disposition_reviewed"] = False
    payload["sections"]["disposition_process"]["disposition_process_sha256"] = "bad"
    payload["sections"]["approval_evidence"]["legal_approved"] = False
    payload["sections"]["approval_evidence"][
        "legal_approval_ref"
    ] = "fake-legal-approval"
    payload["sections"]["manual_review_linkage"]["reviewed_commit"] = "abcdef0"
    payload["sections"]["manual_review_linkage"]["no_self_review"] = False
    payload["sections"]["current_repository_binding"]["current_commit"] = "1234567"
    payload["sections"]["current_repository_binding"][
        "range_includes_current_commit"
    ] = False
    payload["sections"]["current_repository_binding"]["evidence_bundle_sha256"] = "bad"

    result = validate_phase42_legal_retention_runtime_attestation(payload)

    assert result["real_artifact_shape_valid"] is False
    assert "captured_at is stale for PHASE-42 runtime attestation" in result["rejected"]
    assert "phase42_bhs_score must not be 100" in result["rejected"]
    assert (
        "claimability_guardrails.claimable_bhs_100 must be false"
        in result["rejected"]
    )
    assert any("client_secret must not contain secret-like metadata" in item for item in result["rejected"])
    assert any("status must be one of" in item for item in result["rejected"])
    assert "sections.tsa_endpoint_approval.tsa_url must be an HTTPS URL" in result[
        "rejected"
    ]
    assert "sections.tsa_endpoint_approval.tsa_url must not be localhost" in result[
        "rejected"
    ]
    assert any("request_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("verification_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("verification_result must be verified" in item for item in result["rejected"])
    assert "sections.legal_hold_status.legal_hold_status is not approved" in result[
        "rejected"
    ]
    assert "sections.retention_policy_binding.keep_days must be positive" in result[
        "rejected"
    ]
    assert any("cnpg_retention_policy must match" in item for item in result["rejected"])
    assert any("artifact_ref must reference a reviewed real artifact" in item for item in result["rejected"])
    assert any("artifact_ref must not be a placeholder" in item for item in result["rejected"])
    assert any("retention_lock_enabled must be true" in item for item in result["rejected"])
    assert any("retention_until_at must be after" in item for item in result["rejected"])
    assert any("disposition_reviewed must be true" in item for item in result["rejected"])
    assert any("disposition_process_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "sections.approval_evidence.legal_approved must be true" in result[
        "rejected"
    ]
    assert any("legal_approval_ref must not contain fake" in item for item in result["rejected"])
    assert any("reviewed_commit must match repository_revision" in item for item in result["rejected"])
    assert "sections.manual_review_linkage.no_self_review must be true" in result[
        "rejected"
    ]
    assert any("current_commit must match repository_revision" in item for item in result["rejected"])
    assert any("range_includes_current_commit must be true" in item for item in result["rejected"])
    assert any("evidence_bundle_sha256 must be SHA-256" in item for item in result["rejected"])


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _section(
    *,
    slot_type: str,
    status: str,
    artifact_ref: str,
    review_ref: str,
) -> dict:
    return {
        "slot_type": slot_type,
        "status": status,
        "artifact_ref": artifact_ref,
        "review_ref": review_ref,
        "required_real_artifacts": ["reviewed external PHASE-42 runtime artifact"],
        "acceptance_checks": ["local shape and reviewed artifact refs are present"],
    }


def _synthetic_real_artifact_shape() -> dict:
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "external_runtime_attestation_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "repository_revision": CURRENT_COMMIT,
        "reviewed_range": REVIEWED_RANGE,
        "captured_at": "2026-05-24T12:10:00Z",
        "freshness_checked_at": "2026-05-24T12:15:00Z",
        "sections": {
            "tsa_endpoint_approval": {
                **_section(
                    slot_type="reviewed_tsa_endpoint_runtime_approval",
                    status="reviewed-approved",
                    artifact_ref="out/phase42/runtime/tsa-endpoint-approval.json",
                    review_ref="out/phase42/runtime/tsa-endpoint-review.json",
                ),
                "tsa_url": "https://tsa.example.com/rfc3161",
                "tsa_url_reviewed": True,
                "tsa_endpoint_approval_ref": (
                    "out/phase42/runtime/tsa-endpoint-approval.json"
                ),
                "tsa_policy_ref": "legal-policy:TSA-2026-05",
                "rfc3161_profile": "RFC3161 SHA-256 timestamp token",
                "tsa_certificate_chain_ref": (
                    "out/phase42/runtime/tsa-certificate-chain.pem.sha256"
                ),
                "network_destination_ref": "https://tsa.example.com/rfc3161",
                "approved_at": "2026-05-24T12:00:00Z",
                "approved_by": "legal-security-operator-review-board",
                "legal_review_ref": "out/phase42/runtime/tsa-legal-review.json",
                "security_review_ref": "out/phase42/runtime/tsa-security-review.json",
            },
            "rfc3161_roundtrip_verification": {
                **_section(
                    slot_type="reviewed_rfc3161_runtime_roundtrip_verification",
                    status="verified",
                    artifact_ref="out/phase42/runtime/rfc3161-roundtrip.json",
                    review_ref="out/phase42/runtime/rfc3161-review.json",
                ),
                "roundtrip_started_at": "2026-05-24T12:01:00Z",
                "roundtrip_completed_at": "2026-05-24T12:02:00Z",
                "request_artifact_sha256": f"sha256:{SHA256_A}",
                "response_artifact_sha256": SHA256_B,
                "message_digest_sha256": SHA256_C,
                "timestamp_token_sha256": SHA256_D,
                "verification_artifact_sha256": SHA256_E,
                "verification_result": "verified",
                "verification_command_ref": (
                    "out/phase42/runtime/rfc3161-verify-command.txt"
                ),
                "tsa_certificate_chain_ref": (
                    "out/phase42/runtime/tsa-certificate-chain.pem.sha256"
                ),
                "nonce_ref": "out/phase42/runtime/rfc3161-nonce.txt.sha256",
                "verified_at": "2026-05-24T12:03:00Z",
                "verified_by": "tsa-verification-reviewer",
            },
            "legal_hold_status": {
                **_section(
                    slot_type="reviewed_legal_hold_runtime_status",
                    status="reviewed-none-active",
                    artifact_ref="out/phase42/runtime/legal-hold-status.json",
                    review_ref="out/phase42/runtime/legal-hold-review.json",
                ),
                "legal_hold_status": "reviewed-none-active",
                "legal_hold_reviewed": True,
                "policy_ref": "legal-policy:hold-2026-05",
                "matter_ref": "none-active-reviewed",
                "custodian_scope_ref": "tenant:standalone:evidence-bundles",
                "hold_start_at": "none-active-reviewed",
                "release_authority_ref": "legal:release-authority",
                "reviewed_at": "2026-05-24T12:04:00Z",
                "reviewed_by": "legal-hold-reviewer",
            },
            "retention_policy_binding": {
                **_section(
                    slot_type="approved_runtime_retention_policy_binding",
                    status="reviewed-approved",
                    artifact_ref="out/phase42/runtime/retention-policy-binding.json",
                    review_ref="out/phase42/runtime/retention-policy-review.json",
                ),
                "policy_ref": "legal-policy:retention-30d",
                "retention_policy": "30d",
                "retention_period": "30 days",
                "retention_class": "hash-only",
                "keep_days": 30,
                "cnpg_retention_policy": "30d",
                "evidence_retention_table_ref": (
                    "docs/conventions/brutal-honesty-kit/v3.5/tables/"
                    "evidence-retention.yaml"
                ),
                "storage_backend_ref": "object-store:evidence-retained",
                "policy_approval_ref": "out/phase42/runtime/retention-approval.json",
                "policy_reviewed": True,
                "reviewed_at": "2026-05-24T12:05:00Z",
                "reviewed_by": "retention-policy-reviewer",
            },
            "storage_retention_proof": {
                **_section(
                    slot_type="reviewed_storage_retention_runtime_proof",
                    status="retention-enforced-reviewed",
                    artifact_ref="out/phase42/runtime/storage-retention-proof.json",
                    review_ref="out/phase42/runtime/storage-retention-review.json",
                ),
                "storage_backend_ref": "object-store:evidence-retained",
                "storage_retention_policy_ref": "object-lock-policy:retention-30d",
                "storage_retention_proof_ref": (
                    "out/phase42/runtime/storage-retention-proof.json"
                ),
                "storage_retention_proof_sha256": SHA256_F,
                "retention_policy": "30d",
                "retention_lock_enabled": True,
                "retention_mode": "governance",
                "retention_until_at": "2026-06-23T12:00:00Z",
                "object_versioning_enabled": True,
                "immutability_review_ref": "out/phase42/runtime/immutability-review.json",
                "proof_reviewed_at": "2026-05-24T12:06:00Z",
            },
            "disposition_process": {
                **_section(
                    slot_type="reviewed_disposition_process_binding",
                    status="reviewed-approved",
                    artifact_ref="out/phase42/runtime/disposition-process.json",
                    review_ref="out/phase42/runtime/disposition-review.json",
                ),
                "disposition_process_ref": (
                    "runbook:evidence-disposition-with-hold-checks"
                ),
                "disposition_runbook_ref": "out/phase42/runtime/disposition-runbook.md",
                "disposition_approval_ref": (
                    "out/phase42/runtime/disposition-approval.json"
                ),
                "disposition_process_sha256": SHA256_A,
                "disposition_reviewed": True,
                "deletion_sla": "after approved retention period and hold-release check",
                "hold_release_check_ref": (
                    "out/phase42/runtime/hold-release-check.json"
                ),
                "last_test_or_dry_run_ref": (
                    "out/phase42/runtime/disposition-dry-run.json"
                ),
                "reviewed_at": "2026-05-24T12:07:00Z",
            },
            "approval_evidence": {
                **_section(
                    slot_type="legal_security_operator_runtime_approval",
                    status="reviewed-approved",
                    artifact_ref="out/phase42/runtime/approval-package.json",
                    review_ref="out/phase42/runtime/approval-review.json",
                ),
                "approval_status": "reviewed-approved",
                "legal_approved": True,
                "security_reviewed": True,
                "operator_approved": True,
                "legal_approval_ref": "out/phase42/runtime/legal-approval.json",
                "security_approval_ref": "out/phase42/runtime/security-review.json",
                "operator_approval_ref": "out/phase42/runtime/operator-approval.json",
                "approved_by": "legal-security-operator-review-board",
                "approved_at": "2026-05-24T12:08:00Z",
                "scope": (
                    "TSA timestamp legal hold retention storage and commit evidence"
                ),
            },
            "manual_review_linkage": {
                **_section(
                    slot_type="independent_manual_runtime_review_linkage",
                    status="manual-reviewed",
                    artifact_ref="out/phase42/runtime/manual-review-linkage.json",
                    review_ref="out/phase42/runtime/manual-review.json",
                ),
                "reviewer_id": "tier-b-independent-reviewer",
                "reviewed_commit": CURRENT_COMMIT,
                "reviewed_range": REVIEWED_RANGE,
                "manual_review_ref": "out/phase42/runtime/manual-review.json",
                "score_artifact_ref": "out/phase42/runtime/manual-score.json",
                "blockers_acknowledged": True,
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove TSA, RFC3161, legal hold, "
                    "retention, storage, disposition, approval, and commit claims."
                ),
                "no_self_review": True,
                "reviewed_at": "2026-05-24T12:09:00Z",
            },
            "current_repository_binding": {
                **_section(
                    slot_type="current_commit_and_range_binding",
                    status="reviewed-approved",
                    artifact_ref="out/phase42/runtime/repository-binding.json",
                    review_ref="out/phase42/runtime/repository-binding-review.json",
                ),
                "current_commit": CURRENT_COMMIT,
                "reviewed_range": REVIEWED_RANGE,
                "repository_remote_ref": "https://github.com/example/edc-translation",
                "evidence_bundle_ref": "out/phase42/runtime/evidence-bundle.json",
                "evidence_bundle_sha256": SHA256_B,
                "binding_review_ref": "out/phase42/runtime/repository-binding-review.json",
                "range_includes_current_commit": True,
                "git_status_ref": "out/phase42/runtime/git-status.txt",
            },
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "phase42_claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "phase42_score_claimed": None,
            "production_or_live_evidence_claimed": False,
            "legal_approval_claimed": False,
            "tsa_verification_claimed": False,
            "retention_enforcement_claimed": False,
            "manual_review_claimed": False,
            "contains_secret_values": False,
            "requires_real_reviewed_external_artifacts": True,
            "reject_template_as_evidence": True,
            "shape_only_validation": True,
        },
        "required_before_phase42_close": [
            "attach reviewed production TSA endpoint approval",
            "attach reviewed RFC3161 request response token and verification digests",
            "attach reviewed legal hold status artifact",
            "attach approved retention policy binding",
            "attach reviewed storage retention proof",
            "attach reviewed disposition process",
            "attach legal security and operator approval evidence",
            "attach manual review tied to current commit and reviewed range",
        ],
    }
