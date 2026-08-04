from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.legal_retention_disposition_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase42_legal_retention_disposition_packet_blockers,
    phase42_legal_retention_disposition_packet_contract,
    validate_phase42_legal_retention_disposition_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "legal-retention-disposition-packet.template.json"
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


def test_phase42_disposition_packet_contract_is_nonclaiming() -> None:
    contract = phase42_legal_retention_disposition_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "retention_refs" in contract["required_section_fields"]
    assert "source_tier_refs" in contract["required_section_fields"]
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase42_legal_retention_disposition_packet_blockers()
    )


def test_phase42_disposition_template_file_is_valid_non_evidence() -> None:
    result = validate_phase42_legal_retention_disposition_packet(
        _template_payload()
    )

    assert result["template_shape_valid"] is True
    assert result["disposition_packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_tsa_verification"] is False
    assert result["helper_claims_retention_enforcement"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_claims_ledger_score"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase42_disposition_accepts_valid_local_packet_shape_only() -> None:
    result = _validate(_local_packet())

    assert result["template_shape_valid"] is False
    assert result["disposition_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["reviewed_commit_sha"] == CURRENT_COMMIT
    assert result["reviewed_commit_range"] == REVIEWED_RANGE
    assert result["aggregate_breakdown_ref"] == "out/bhs-aggregate-breakdown.json"
    assert result["bhs_ledger_ref"] == "out/bhs-ledger.jsonl"
    assert result["source_tier"] == "authoritative-spec"
    assert result["retention_policy_ref"] == "legal-policy:retention-30d"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase42_disposition_rejects_missing_tsa_legal_hold_and_approvals() -> None:
    payload = _local_packet()
    del payload["sections"]["tsa_rfc3161_refs"]
    del payload["sections"]["legal_hold_status"]
    del payload["sections"]["approval_evidence"]["operator_approval_ref"]
    payload["sections"]["approval_evidence"]["operator_approved"] = False

    result = _validate(payload)

    assert result["disposition_packet_shape_valid"] is False
    assert "sections.tsa_rfc3161_refs" in result["missing"]
    assert "sections.legal_hold_status" in result["missing"]
    assert "sections.approval_evidence.operator_approval_ref" in result["missing"]
    assert "sections.approval_evidence.operator_approved must be true" in result[
        "rejected"
    ]


def test_phase42_disposition_rejects_template_as_evidence() -> None:
    payload = _template_payload()
    payload["artifact_type"] = REAL_ARTIFACT_TYPE
    payload["schema_version"] = REAL_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_disposition_packet_shape_only"

    result = _validate(payload)

    assert result["disposition_packet_shape_valid"] is False
    assert "template_notice is not allowed in supplied disposition packets" in result[
        "rejected"
    ]
    assert any(
        "must not be a placeholder in supplied packets" in item
        for item in result["rejected"]
    )
    assert any(
        "must not contain fake/template/TBD/claimable markers" in item
        for item in result["rejected"]
    )


def test_phase42_disposition_rejects_fake_claimable_packet() -> None:
    payload = _local_packet()
    payload["summary"]["official_bhs_score"] = 100
    payload["summary"]["claimable_100"] = True
    payload["summary"]["claim_basis"] = "claimable BHS 100 now"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["phase42_bhs_score"] = 100

    result = _validate(payload)

    assert result["disposition_packet_shape_valid"] is False
    assert "summary.official_bhs_score must remain 0" in result["rejected"]
    assert "summary.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result[
        "rejected"
    ]
    assert "claimability_guardrails.official_bhs_score must be 0" in result[
        "rejected"
    ]
    assert "phase42_bhs_score must not be 100" in result["rejected"]
    assert any("claim_basis must not contain" in item for item in result["rejected"])


def test_phase42_disposition_rejects_localhost_tsa_url() -> None:
    payload = _local_packet()
    payload["sections"]["tsa_rfc3161_refs"][
        "tsa_url"
    ] = "https://localhost:3161/rfc3161"

    result = _validate(payload)

    assert result["disposition_packet_shape_valid"] is False
    assert "sections.tsa_rfc3161_refs.tsa_url must not be localhost" in result[
        "rejected"
    ]


def test_phase42_disposition_rejects_stale_timestamp() -> None:
    payload = _local_packet()
    payload["captured_at"] = "2026-03-01T12:00:00Z"

    result = _validate(payload)

    assert result["disposition_packet_shape_valid"] is False
    assert "captured_at is stale for PHASE-42 disposition packets" in result[
        "rejected"
    ]


def test_phase42_disposition_rejects_bad_digest() -> None:
    payload = _local_packet()
    payload["sections"]["tsa_rfc3161_refs"]["timestamp_token_sha256"] = "not-sha"

    result = _validate(payload)

    assert result["disposition_packet_shape_valid"] is False
    assert (
        "sections.tsa_rfc3161_refs.timestamp_token_sha256 must be SHA-256"
        in result["rejected"]
    )


def test_phase42_disposition_rejects_secret_like_keys() -> None:
    payload = _local_packet()
    payload["api_key"] = "redacted"
    payload["sections"]["approval_evidence"]["client_secret"] = "redacted"

    result = _validate(payload)

    assert result["disposition_packet_shape_valid"] is False
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert any(
        "sections.approval_evidence.client_secret must not contain secret-like metadata"
        in item
        for item in result["rejected"]
    )


def _validate(payload: dict) -> dict:
    return validate_phase42_legal_retention_disposition_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=REVIEWED_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _local_packet() -> dict:
    payload = _template_payload()
    payload.update(
        {
            "artifact_type": REAL_ARTIFACT_TYPE,
            "schema_version": REAL_SCHEMA_VERSION,
            "template_only": False,
            "evidence_status": "local_disposition_packet_shape_only",
            "environment": "local-review",
            "repository_revision": CURRENT_COMMIT,
            "reviewed_range": REVIEWED_RANGE,
            "captured_at": "2026-05-24T12:10:00Z",
            "freshness_checked_at": "2026-05-24T12:30:00Z",
        }
    )
    payload.pop("template_notice", None)
    payload["summary"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "claim_basis": (
            "shape-only local validation; real legal, TSA, retention, storage, "
            "disposition, manual review, ledger, and source-tier evidence is still required"
        ),
    }
    for section in payload["sections"].values():
        section["required_real_artifacts"] = [
            "reviewed external PHASE-42 disposition packet artifact"
        ]
        section["acceptance_checks"] = [
            "local shape and reviewed artifact references are present"
        ]

    payload["sections"]["tsa_rfc3161_refs"].update(
        _section(
            status="verified-reviewed",
            artifact_ref="out/phase42/disposition/tsa-rfc3161.json",
            review_ref="out/phase42/disposition/tsa-rfc3161-review.json",
        )
        | {
            "tsa_url": "https://tsa.vendor.invalid/rfc3161",
            "tsa_url_reviewed": True,
            "tsa_endpoint_approval_ref": "out/phase42/disposition/tsa-approval.json",
            "rfc3161_policy_ref": "legal-policy:rfc3161-2026-05",
            "rfc3161_profile": "RFC3161 SHA-256 timestamp token",
            "tsa_certificate_chain_ref": "out/phase42/disposition/tsa-chain.pem.sha256",
            "network_destination_ref": "https://tsa.vendor.invalid/rfc3161",
            "request_artifact_sha256": f"sha256:{SHA256_A}",
            "response_artifact_sha256": SHA256_B,
            "message_digest_sha256": SHA256_C,
            "timestamp_token_sha256": SHA256_D,
            "verification_artifact_sha256": SHA256_E,
            "verification_result": "verified",
            "verification_command_ref": "out/phase42/disposition/rfc3161-verify.txt",
            "nonce_ref": "out/phase42/disposition/rfc3161-nonce.txt.sha256",
            "timestamped_at": "2026-05-24T12:01:00Z",
            "verified_at": "2026-05-24T12:02:00Z",
            "legal_review_ref": "out/phase42/disposition/tsa-legal-review.json",
            "security_review_ref": "out/phase42/disposition/tsa-security-review.json",
        }
    )
    payload["sections"]["legal_hold_status"].update(
        _section(
            status="reviewed-none-active",
            artifact_ref="out/phase42/disposition/legal-hold-status.json",
            review_ref="out/phase42/disposition/legal-hold-review.json",
        )
        | {
            "legal_hold_status": "reviewed-none-active",
            "legal_hold_reviewed": True,
            "policy_ref": "legal-policy:hold-2026-05",
            "matter_ref": "none-active-reviewed",
            "custodian_scope_ref": "tenant:standalone:evidence-bundles",
            "hold_start_at": "none-active-reviewed",
            "release_authority_ref": "legal:release-authority",
            "reviewed_at": "2026-05-24T12:03:00Z",
            "reviewed_by": "legal-hold-reviewer",
        }
    )
    payload["sections"]["retention_policy_proof"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/disposition/retention-policy-proof.json",
            review_ref="out/phase42/disposition/retention-policy-review.json",
        )
        | {
            "policy_ref": "legal-policy:retention-30d",
            "retention_policy": "30d",
            "retention_period": "30 days",
            "retention_class": "hash-only",
            "keep_days": 30,
            "cnpg_retention_policy": "30d",
            "policy_approval_ref": "out/phase42/disposition/retention-approval.json",
            "evidence_retention_table_ref": (
                "docs/conventions/brutal-honesty-kit/v3.5/tables/"
                "evidence-retention.yaml"
            ),
            "retention_policy_proof_ref": (
                "out/phase42/disposition/retention-policy-proof.json"
            ),
            "retention_policy_proof_sha256": SHA256_F,
            "policy_reviewed": True,
            "reviewed_at": "2026-05-24T12:04:00Z",
            "reviewed_by": "retention-policy-reviewer",
        }
    )
    payload["sections"]["storage_proof"].update(
        _section(
            status="retention-enforced-reviewed",
            artifact_ref="out/phase42/disposition/storage-proof.json",
            review_ref="out/phase42/disposition/storage-proof-review.json",
        )
        | {
            "storage_backend_ref": "object-store:evidence-retained",
            "storage_retention_policy_ref": "object-lock-policy:retention-30d",
            "storage_retention_proof_ref": (
                "out/phase42/disposition/storage-proof.json"
            ),
            "storage_retention_proof_sha256": SHA256_A,
            "retention_lock_enabled": True,
            "retention_mode": "governance",
            "retention_until_at": "2026-06-23T12:00:00Z",
            "object_versioning_enabled": True,
            "immutability_review_ref": "out/phase42/disposition/immutability.json",
            "reviewed_at": "2026-05-24T12:05:00Z",
            "reviewed_by": "storage-proof-reviewer",
        }
    )
    payload["sections"]["disposition_process_proof"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/disposition/disposition-process.json",
            review_ref="out/phase42/disposition/disposition-review.json",
        )
        | {
            "disposition_process_ref": "runbook:evidence-disposition-hold-checks",
            "disposition_runbook_ref": "out/phase42/disposition/runbook.md",
            "disposition_approval_ref": (
                "out/phase42/disposition/disposition-approval.json"
            ),
            "disposition_process_sha256": SHA256_B,
            "disposition_reviewed": True,
            "deletion_sla": "after approved retention period and hold-release check",
            "hold_release_check_ref": (
                "out/phase42/disposition/hold-release-check.json"
            ),
            "last_test_or_dry_run_ref": "out/phase42/disposition/dry-run.json",
            "reviewed_at": "2026-05-24T12:06:00Z",
            "reviewed_by": "disposition-reviewer",
        }
    )
    payload["sections"]["approval_evidence"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/disposition/approval-package.json",
            review_ref="out/phase42/disposition/approval-review.json",
        )
        | {
            "approval_status": "reviewed-approved",
            "legal_approved": True,
            "security_reviewed": True,
            "operator_approved": True,
            "legal_approval_ref": "out/phase42/disposition/legal-approval.json",
            "security_approval_ref": "out/phase42/disposition/security-review.json",
            "operator_approval_ref": "out/phase42/disposition/operator-approval.json",
            "approved_by": "legal-security-operator-review-board",
            "approved_at": "2026-05-24T12:07:00Z",
            "scope": (
                "TSA RFC3161 legal hold retention storage disposition commit "
                "ledger and source-tier refs"
            ),
        }
    )
    payload["sections"]["current_commit_range_refs"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/disposition/repository-binding.json",
            review_ref="out/phase42/disposition/repository-binding-review.json",
        )
        | {
            "current_commit": CURRENT_COMMIT,
            "reviewed_range": REVIEWED_RANGE,
            "repository_remote_ref": "https://github.com/acme/edc-translation",
            "evidence_bundle_ref": "out/phase42/disposition/evidence-bundle.json",
            "evidence_bundle_sha256": SHA256_C,
            "binding_review_ref": (
                "out/phase42/disposition/repository-binding-review.json"
            ),
            "range_includes_current_commit": True,
            "git_status_ref": "out/phase42/disposition/git-status.txt",
        }
    )
    payload["sections"]["ledger_aggregate_refs"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/disposition/ledger-aggregate-refs.json",
            review_ref="out/phase42/disposition/ledger-aggregate-review.json",
        )
        | {
            "current_commit": CURRENT_COMMIT,
            "reviewed_range": REVIEWED_RANGE,
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA256_D,
            "aggregate_review_ref": "out/phase42/disposition/aggregate-review.json",
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "bhs_ledger_sha256": SHA256_E,
            "ledger_delta_ref": "out/phase42/disposition/ledger-delta.json",
            "ledger_review_ref": "out/phase42/disposition/ledger-review.json",
            "strict_bhs_run_ref": "out/phase42/disposition/bhs-run.json",
            "refs_bind_current_commit": True,
            "reviewed_at": "2026-05-24T12:08:00Z",
        }
    )
    payload["sections"]["independent_manual_review"].update(
        _section(
            status="manual-reviewed",
            artifact_ref="out/phase42/disposition/manual-review-linkage.json",
            review_ref="out/phase42/disposition/manual-review.json",
        )
        | {
            "reviewer_id": "reviewer:phase42-disposition-20260524",
            "reviewer_independent": True,
            "reviewer_identity_ref": "review-log://phase42/disposition-reviewer",
            "reviewer_separation": "different-model",
            "reviewed_commit": CURRENT_COMMIT,
            "reviewed_range": REVIEWED_RANGE,
            "manual_review_ref": "out/phase42/disposition/manual-review.json",
            "score_artifact_ref": "out/phase42/disposition/manual-score.json",
            "blockers_acknowledged": True,
            "disproof_attempt_summary": (
                "Reviewer attempted to disprove TSA, RFC3161, legal hold, "
                "retention, storage, disposition, approval, commit, ledger, "
                "retention-ref, and source-tier bindings."
            ),
            "no_self_review": True,
            "reviewed_at": "2026-05-24T12:09:00Z",
        }
    )
    payload["sections"]["retention_refs"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/disposition/retention-refs.json",
            review_ref="out/phase42/disposition/retention-refs-review.json",
        )
        | {
            "retention_policy_ref": "legal-policy:retention-30d",
            "retention_mapping_ref": "out/phase42/disposition/retention-map.json",
            "retention_class": "hash-only",
            "retention_table_ref": (
                "docs/conventions/brutal-honesty-kit/v3.5/tables/"
                "evidence-retention.yaml"
            ),
            "retention_register_ref": "out/phase42/disposition/register.json",
            "retained_artifact_index_ref": (
                "out/phase42/disposition/retained-artifact-index.json"
            ),
            "retained_artifact_index_sha256": SHA256_F,
            "reviewed_at": "2026-05-24T12:10:00Z",
            "reviewed_by": "retention-ref-reviewer",
        }
    )
    payload["sections"]["source_tier_refs"].update(
        _section(
            status="reviewed-approved",
            artifact_ref="out/phase42/disposition/source-tier-refs.json",
            review_ref="out/phase42/disposition/source-tier-refs-review.json",
        )
        | {
            "source_tier": "authoritative-spec",
            "source_tier_ref": "source-tier:authoritative-spec",
            "source_tier_policy_ref": "source-tier-backing-rule.yaml",
            "source_tier_review_ref": (
                "out/phase42/disposition/source-tier-review.json"
            ),
            "source_tier_mapping_ref": (
                "out/phase42/disposition/source-tier-map.json"
            ),
            "source_tier_artifact_sha256": SHA256_A,
            "source_tier_reviewed": True,
            "reviewer_id": "reviewer:source-tier-20260524",
            "reviewed_at": "2026-05-24T12:11:00Z",
        }
    )
    return payload


def _section(*, status: str, artifact_ref: str, review_ref: str) -> dict:
    return {
        "status": status,
        "artifact_ref": artifact_ref,
        "review_ref": review_ref,
    }
