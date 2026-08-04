from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.legal_retention_review_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase42_legal_retention_review_packet_blockers,
    phase42_legal_retention_review_packet_contract,
    validate_phase42_legal_retention_review_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "legal-retention-review-packet.template.json"
)
CURRENT_COMMIT = "abcdef1234567890abcdef1234567890abcdef12"
BASE_COMMIT = "1111111111111111111111111111111111111111"
REVIEWED_RANGE = f"{BASE_COMMIT}..{CURRENT_COMMIT}"
IMPLEMENTER_ID = "codex-worker-phase42"
SHA256_A = "a" * 64
SHA256_B = "b" * 64
SHA256_C = "c" * 64
SHA256_D = "d" * 64
SHA256_E = "e" * 64
SHA256_F = "f" * 64


def test_phase42_review_packet_contract_is_nonclaiming() -> None:
    contract = phase42_legal_retention_review_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["legal_approval_claimed"] is False
    assert contract["tsa_verification_claimed"] is False
    assert contract["retention_enforcement_claimed"] is False
    assert contract["manual_review_claimed"] is False
    assert contract["ledger_score_claimed"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "ledger_aggregate_refs" in contract["required_section_fields"]
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase42_legal_retention_review_packet_blockers()
    )


def test_phase42_review_packet_template_file_is_valid_non_evidence() -> None:
    result = validate_phase42_legal_retention_review_packet(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["review_packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_tsa_verification"] is False
    assert result["helper_claims_retention_enforcement"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_claims_ledger_score"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase42_review_packet_rejects_missing_required_sections() -> None:
    payload = _template_payload()
    del payload["sections"]["ledger_aggregate_refs"]
    del payload["sections"]["tsa_approval"]["tsa_url"]

    result = validate_phase42_legal_retention_review_packet(payload)

    assert result["template_shape_valid"] is False
    assert "sections.ledger_aggregate_refs" in result["missing"]
    assert "sections.tsa_approval.tsa_url" in result["missing"]
    assert "ledger_aggregate_refs" not in result["validated_sections"]


def test_phase42_review_packet_rejects_template_used_as_evidence() -> None:
    payload = _template_payload()
    payload["artifact_type"] = REAL_ARTIFACT_TYPE
    payload["schema_version"] = REAL_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "external_review_packet_shape_only"

    result = _validate(payload)

    assert result["template_shape_valid"] is False
    assert result["review_packet_shape_valid"] is False
    assert "template_notice is not allowed in supplied review packets" in (
        result["rejected"]
    )
    assert any("must not be a placeholder in supplied packets" in item for item in result["rejected"])
    assert any("must not contain fake/sample/template markers" in item for item in result["rejected"])


def test_phase42_review_packet_accepts_synthetic_complete_shape_only() -> None:
    result = _validate(_synthetic_review_packet())

    assert result["template_shape_valid"] is False
    assert result["review_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["reviewed_commit_sha"] == CURRENT_COMMIT
    assert result["reviewed_commit_range"] == REVIEWED_RANGE
    assert result["aggregate_breakdown_ref"] == "out/bhs-aggregate-breakdown.json"
    assert result["bhs_ledger_ref"] == "out/bhs-ledger.jsonl"
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_tsa_verification"] is False
    assert result["helper_claims_retention_enforcement"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_claims_ledger_score"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase42_review_packet_rejects_bad_supplied_packet() -> None:
    payload = _synthetic_review_packet()
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    payload["phase42_bhs_score"] = 100
    payload["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["sections"]["tsa_approval"]["status"] = "approved"
    payload["sections"]["tsa_approval"]["tsa_url"] = "http://localhost:3161"
    payload["sections"]["rfc3161_roundtrip_verification"][
        "request_artifact_sha256"
    ] = "not-sha"
    payload["sections"]["rfc3161_roundtrip_verification"][
        "verification_result"
    ] = "fake-verified"
    payload["sections"]["legal_hold_status"]["legal_hold_status"] = "unknown"
    payload["sections"]["retention_policy_storage_proof"]["keep_days"] = 0
    payload["sections"]["retention_policy_storage_proof"][
        "cnpg_retention_policy"
    ] = "7d"
    payload["sections"]["retention_policy_storage_proof"][
        "retention_lock_enabled"
    ] = False
    payload["sections"]["retention_policy_storage_proof"][
        "storage_retention_proof_sha256"
    ] = "bad"
    payload["sections"]["retention_policy_storage_proof"][
        "retention_until_at"
    ] = "2026-05-01T12:00:00Z"
    payload["sections"]["disposition_process"]["disposition_reviewed"] = False
    payload["sections"]["disposition_process"]["disposition_process_sha256"] = "bad"
    payload["sections"]["approval_evidence"]["approval_status"] = "approved"
    payload["sections"]["approval_evidence"]["legal_approved"] = False
    payload["sections"]["approval_evidence"][
        "legal_approval_ref"
    ] = "fake-legal-approval"
    payload["sections"]["manual_review"]["reviewer_id"] = "fake-reviewer"
    payload["sections"]["manual_review"]["no_self_review"] = False
    payload["sections"]["manual_review"]["score_artifact_ref"] = (
        "docs/evidence-templates/legal-retention-review-packet.template.json"
    )
    payload["sections"]["current_repository_binding"]["artifact_ref"] = (
        "<path-to-current-repository-binding-artifact>"
    )
    payload["sections"]["current_repository_binding"][
        "range_includes_current_commit"
    ] = False
    payload["sections"]["ledger_aggregate_refs"]["current_commit"] = "2" * 40
    payload["sections"]["ledger_aggregate_refs"]["bhs_ledger_sha256"] = "bad"
    payload["sections"]["ledger_aggregate_refs"]["refs_bind_current_commit"] = False

    result = _validate(payload)

    assert result["review_packet_shape_valid"] is False
    assert "captured_at is stale for PHASE-42 review packets" in result["rejected"]
    assert "phase42_bhs_score must not be 100" in result["rejected"]
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert (
        "claimability_guardrails.claimable_bhs_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert any("sections.tsa_approval.status must be one of" in item for item in result["rejected"])
    assert "sections.tsa_approval.status must not claim current evidence" in result["rejected"]
    assert "sections.tsa_approval.tsa_url must be an HTTPS URL" in result["rejected"]
    assert "sections.tsa_approval.tsa_url must not be localhost" in result["rejected"]
    assert any("request_artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("verification_result must be verified" in item for item in result["rejected"])
    assert any("verification_result must not contain fake" in item for item in result["rejected"])
    assert "sections.legal_hold_status.legal_hold_status is not approved" in result[
        "rejected"
    ]
    assert any("keep_days must be positive" in item for item in result["rejected"])
    assert any("cnpg_retention_policy must match" in item for item in result["rejected"])
    assert any("retention_lock_enabled must be true" in item for item in result["rejected"])
    assert any("storage_retention_proof_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("retention_until_at must be after" in item for item in result["rejected"])
    assert any("disposition_reviewed must be true" in item for item in result["rejected"])
    assert any("disposition_process_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "sections.approval_evidence.approval_status is not approved" in result[
        "rejected"
    ]
    assert "sections.approval_evidence.legal_approved must be true" in result[
        "rejected"
    ]
    assert any("legal_approval_ref must not contain fake" in item for item in result["rejected"])
    assert "sections.manual_review.reviewer_id must be a real reviewer" in result[
        "rejected"
    ]
    assert "sections.manual_review.no_self_review must be true" in result[
        "rejected"
    ]
    assert any("score_artifact_ref must not reference template evidence" in item for item in result["rejected"])
    assert any("artifact_ref must reference a reviewed real artifact" in item for item in result["rejected"])
    assert any("artifact_ref must not be a placeholder" in item for item in result["rejected"])
    assert any("range_includes_current_commit must be true" in item for item in result["rejected"])
    assert any("ledger_aggregate_refs.current_commit must match" in item for item in result["rejected"])
    assert any("bhs_ledger_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("refs_bind_current_commit must be true" in item for item in result["rejected"])


def _validate(payload: dict) -> dict:
    return validate_phase42_legal_retention_review_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=REVIEWED_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _synthetic_review_packet() -> dict:
    payload = _template_payload()
    payload.update(
        {
            "artifact_type": REAL_ARTIFACT_TYPE,
            "schema_version": REAL_SCHEMA_VERSION,
            "template_only": False,
            "evidence_status": "synthetic_review_packet_shape_only",
            "environment": "production",
            "repository_revision": CURRENT_COMMIT,
            "reviewed_range": REVIEWED_RANGE,
            "captured_at": "2026-05-24T12:10:00Z",
            "freshness_checked_at": "2026-05-24T12:15:00Z",
        }
    )
    payload.pop("template_notice", None)
    for section in payload["sections"].values():
        section["required_real_artifacts"] = [
            "reviewed external PHASE-42 review packet artifact"
        ]
        section["acceptance_checks"] = [
            "local shape and reviewed artifact references are present"
        ]

    payload["sections"]["tsa_approval"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/review-packet/tsa-approval.json",
            review_ref="out/phase42/review-packet/tsa-approval-review.json",
        )
        | {
            "tsa_url": "https://tsa.example.com/rfc3161",
            "tsa_url_reviewed": True,
            "tsa_endpoint_approval_ref": (
                "out/phase42/review-packet/tsa-endpoint-approval.json"
            ),
            "tsa_policy_ref": "legal-policy:TSA-2026-05",
            "rfc3161_profile": "RFC3161 SHA-256 timestamp token",
            "tsa_certificate_chain_ref": (
                "out/phase42/review-packet/"
                "tsa-certificate-chain.pem.sha256"
            ),
            "network_destination_ref": "https://tsa.example.com/rfc3161",
            "approved_at": "2026-05-24T12:00:00Z",
            "approved_by": "legal-security-tsa-review-board",
            "legal_review_ref": "out/phase42/review-packet/tsa-legal-review.json",
            "security_review_ref": "out/phase42/review-packet/tsa-security-review.json",
        }
    )
    payload["sections"]["rfc3161_roundtrip_verification"].update(
        _section(
            status="verified",
            artifact_ref=(
                "out/phase42/review-packet/" "rfc3161-roundtrip.json"
            ),
            review_ref="out/phase42/review-packet/" "rfc3161-review.json",
        )
        | {
            "roundtrip_started_at": "2026-05-24T12:01:00Z",
            "roundtrip_completed_at": "2026-05-24T12:02:00Z",
            "request_artifact_sha256": f"sha256:{SHA256_A}",
            "response_artifact_sha256": SHA256_B,
            "message_digest_sha256": SHA256_C,
            "timestamp_token_sha256": SHA256_D,
            "verification_artifact_sha256": SHA256_E,
            "verification_result": "verified",
            "verification_command_ref": (
                "out/phase42/review-packet/"
                "rfc3161-verify-command.txt"
            ),
            "tsa_certificate_chain_ref": (
                "out/phase42/review-packet/"
                "tsa-certificate-chain.pem.sha256"
            ),
            "nonce_ref": (
                "out/phase42/review-packet/" "rfc3161-nonce.txt.sha256"
            ),
            "verified_at": "2026-05-24T12:03:00Z",
            "verified_by": "tsa-verification-reviewer",
        }
    )
    payload["sections"]["legal_hold_status"].update(
        _section(
            status="reviewed-none-active",
            artifact_ref="out/phase42/review-packet/legal-hold-status.json",
            review_ref="out/phase42/review-packet/legal-hold-review.json",
        )
        | {
            "legal_hold_status": "reviewed-none-active",
            "legal_hold_reviewed": True,
            "policy_ref": "legal-policy:hold-2026-05",
            "matter_ref": "none-active-reviewed",
            "custodian_scope_ref": "tenant:standalone:evidence-bundles",
            "hold_start_at": "none-active-reviewed",
            "release_authority_ref": "legal:release-authority",
            "reviewed_at": "2026-05-24T12:04:00Z",
            "reviewed_by": "legal-hold-reviewer",
        }
    )
    payload["sections"]["retention_policy_storage_proof"].update(
        _section(
            status="retention-enforced-reviewed",
            artifact_ref="out/phase42/review-packet/retention-storage-proof.json",
            review_ref="out/phase42/review-packet/retention-storage-review.json",
        )
        | {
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
            "storage_retention_policy_ref": "object-lock-policy:retention-30d",
            "storage_retention_proof_ref": (
                "out/phase42/review-packet/storage-retention-proof.json"
            ),
            "storage_retention_proof_sha256": SHA256_F,
            "retention_lock_enabled": True,
            "retention_mode": "governance",
            "retention_until_at": "2026-06-23T12:00:00Z",
            "object_versioning_enabled": True,
            "policy_approval_ref": "out/phase42/review-packet/retention-approval.json",
            "immutability_review_ref": (
                "out/phase42/review-packet/immutability-review.json"
            ),
            "policy_reviewed": True,
            "policy_reviewed_at": "2026-05-24T12:05:00Z",
            "proof_reviewed_at": "2026-05-24T12:06:00Z",
        }
    )
    payload["sections"]["disposition_process"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/review-packet/disposition-process.json",
            review_ref="out/phase42/review-packet/disposition-review.json",
        )
        | {
            "disposition_process_ref": (
                "runbook:evidence-disposition-with-hold-checks"
            ),
            "disposition_runbook_ref": (
                "out/phase42/review-packet/disposition-runbook.md"
            ),
            "disposition_approval_ref": (
                "out/phase42/review-packet/disposition-approval.json"
            ),
            "disposition_process_sha256": SHA256_A,
            "disposition_reviewed": True,
            "deletion_sla": "after approved retention period and hold-release check",
            "hold_release_check_ref": (
                "out/phase42/review-packet/hold-release-check.json"
            ),
            "last_test_or_dry_run_ref": (
                "out/phase42/review-packet/disposition-dry-run.json"
            ),
            "reviewed_at": "2026-05-24T12:07:00Z",
            "reviewed_by": "disposition-reviewer",
        }
    )
    payload["sections"]["approval_evidence"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/review-packet/approval-package.json",
            review_ref="out/phase42/review-packet/approval-review.json",
        )
        | {
            "approval_status": "reviewed-approved",
            "legal_approved": True,
            "security_reviewed": True,
            "operator_approved": True,
            "legal_approval_ref": "out/phase42/review-packet/legal-approval.json",
            "security_approval_ref": "out/phase42/review-packet/security-review.json",
            "operator_approval_ref": "out/phase42/review-packet/operator-approval.json",
            "approved_by": "legal-security-operator-review-board",
            "approved_at": "2026-05-24T12:08:00Z",
            "scope": (
                "TSA timestamp legal hold retention storage disposition commit "
                "and ledger refs"
            ),
        }
    )
    payload["sections"]["manual_review"].update(
        _section(
            status="manual-reviewed",
            artifact_ref="out/phase42/review-packet/manual-review-linkage.json",
            review_ref="out/phase42/review-packet/manual-review.json",
        )
        | {
            "reviewer_id": "reviewer:phase42-independent-20260524",
            "reviewer_independent": True,
            "reviewer_identity_ref": "review-log://phase42/reviewer-20260524",
            "reviewer_separation": "different-model",
            "reviewed_commit": CURRENT_COMMIT,
            "reviewed_range": REVIEWED_RANGE,
            "manual_review_ref": "out/phase42/review-packet/manual-review.json",
            "score_artifact_ref": "out/phase42/review-packet/manual-score.json",
            "blockers_acknowledged": True,
            "disproof_attempt_summary": (
                "Reviewer attempted to disprove TSA, RFC3161, legal hold, "
                "retention, storage, disposition, approval, commit, ledger, "
                "and aggregate bindings."
            ),
            "no_self_review": True,
            "reviewed_at": "2026-05-24T12:09:00Z",
        }
    )
    payload["sections"]["current_repository_binding"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/review-packet/repository-binding.json",
            review_ref="out/phase42/review-packet/repository-binding-review.json",
        )
        | {
            "current_commit": CURRENT_COMMIT,
            "reviewed_range": REVIEWED_RANGE,
            "repository_remote_ref": "https://github.com/acme/edc-translation",
            "evidence_bundle_ref": "out/phase42/review-packet/evidence-bundle.json",
            "evidence_bundle_sha256": SHA256_B,
            "binding_review_ref": (
                "out/phase42/review-packet/repository-binding-review.json"
            ),
            "range_includes_current_commit": True,
            "git_status_ref": "out/phase42/review-packet/git-status.txt",
        }
    )
    payload["sections"]["ledger_aggregate_refs"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/review-packet/ledger-aggregate-refs.json",
            review_ref="out/phase42/review-packet/ledger-aggregate-review.json",
        )
        | {
            "current_commit": CURRENT_COMMIT,
            "reviewed_range": REVIEWED_RANGE,
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA256_C,
            "aggregate_review_ref": (
                "out/phase42/review-packet/aggregate-review.json"
            ),
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "bhs_ledger_sha256": SHA256_D,
            "ledger_delta_ref": "out/phase42/review-packet/ledger-delta.json",
            "ledger_review_ref": "out/phase42/review-packet/ledger-review.json",
            "phase42_scorecard_ref": (
                "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-42"
            ),
            "strict_bhs_run_ref": "out/phase42/review-packet/bhs-run.json",
            "refs_bind_current_commit": True,
            "reviewed_at": "2026-05-24T12:10:00Z",
        }
    )
    return payload


def _section(*, status: str, artifact_ref: str, review_ref: str) -> dict:
    return {
        "status": status,
        "artifact_ref": artifact_ref,
        "review_ref": review_ref,
    }
