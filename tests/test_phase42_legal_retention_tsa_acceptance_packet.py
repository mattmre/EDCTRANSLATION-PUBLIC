from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pytest

from edc_translation.legal_retention_tsa_acceptance_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase42_legal_retention_tsa_acceptance_packet_template,
    phase42_legal_retention_tsa_acceptance_packet_blockers,
    phase42_legal_retention_tsa_acceptance_packet_contract,
    validate_phase42_legal_retention_tsa_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "legal-retention-tsa-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase42"
REVIEWER_ID = "reviewer:phase42-tsa-retention-acceptance-20260524"
NOW = datetime(2026, 5, 24, 13, 0, tzinfo=timezone.utc)
SHA256_A = "a" * 64
SHA256_B = "b" * 64
SHA256_C = "c" * 64
SHA256_D = "d" * 64
SHA256_E = "e" * 64
SHA256_F = "f" * 64


def test_contract_and_template_are_nonclaiming() -> None:
    contract = phase42_legal_retention_tsa_acceptance_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["authenticates_real_legal_tsa_retention_evidence"] is False
    assert contract["official_bhs_score_without_real_evidence"] == 0
    assert contract["claimable_100_without_real_evidence"] is False
    assert "rfc3161_evidence_refs" in contract["required_sections"]
    assert "redaction_scan_refs" in contract["required_sections"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase42_legal_retention_tsa_acceptance_packet_blockers()
    )

    template = load_phase42_legal_retention_tsa_acceptance_packet_template(
        TEMPLATE_PATH
    )
    assert template["template_shape_valid"] is True
    assert template["validated_sections"] == list(REQUIRED_SECTIONS)
    assert template["official_bhs_score"] == 0
    assert template["claimable_100"] is False
    assert template["missing"] == []
    assert template["rejected"] == []


def test_accepts_valid_local_packet_but_never_claims_official_bhs_100() -> None:
    result = _validate(_valid_packet())

    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["authenticated_real_legal_tsa_retention_evidence"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["manual_reviewed_score"] == 72
    assert result["tsa_url"] == "https://tsa.example.com/rfc3161"
    assert result["strict_bhs_run_manifest_ref"] == (
        "out/phase42/acceptance/strict-bhs-run.json"
    )
    assert result["aggregate_breakdown_ref"] == "out/bhs-aggregate-breakdown.json"
    assert result["bhs_ledger_ref"] == "out/bhs-ledger.jsonl"
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("tsa_approval_refs", "tsa_approval_ref"),
        ("rfc3161_evidence_refs", "request_ref"),
        ("legal_hold_refs", "legal_hold_status_ref"),
        ("retention_policy_binding_refs", "retention_policy_ref"),
        ("storage_retention_proof_refs", "storage_retention_proof_ref"),
        ("disposition_process_refs", "disposition_process_ref"),
        ("approval_refs", "security_approval_ref"),
        ("manual_reviewed_score_refs", "manual_score_review_ref"),
    ],
)
def test_rejects_missing_required_acceptance_refs(section: str, field: str) -> None:
    packet = _valid_packet()
    packet["sections"][section][field] = ""

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert f"sections.{section}.{field}" in result["missing"]


def test_rejects_template_as_evidence() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))

    result = _validate(template_payload)

    assert result["packet_shape_valid"] is False
    assert "template files must not be used as acceptance evidence" in (
        result["rejected"]
    )
    assert "template_notice is not allowed in acceptance evidence" in (
        result["rejected"]
    )

    packet = _valid_packet()
    packet["sections"]["manual_reviewed_score_refs"]["manual_score_ref"] = str(
        TEMPLATE_PATH
    )

    ref_result = _validate(packet)

    assert ref_result["packet_shape_valid"] is False
    assert any(
        "manual_score_ref must not reference template evidence" in item
        for item in ref_result["rejected"]
    )


def test_rejects_fake_claimable_approved_score100_language() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "approved"
    packet["sections"]["tsa_approval_refs"]["status"] = "approved"
    packet["sections"]["rfc3161_evidence_refs"]["verification_result"] = (
        "fake-verified"
    )
    packet["sections"]["manual_reviewed_score_refs"]["reviewed_local_score"] = 100
    packet["sections"]["manual_reviewed_score_refs"]["score_ceiling"] = 100
    packet["sections"]["strict_bhs_run_refs"]["claimable_100"] = True
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "evidence_status must not claim current evidence" in result["rejected"]
    assert any(
        "sections.tsa_approval_refs.status must be one of" in item
        for item in result["rejected"]
    )
    assert (
        "sections.rfc3161_evidence_refs.verification_result must be verified"
        in result["rejected"]
    )
    assert any("verification_result must not contain fake" in item for item in result["rejected"])
    assert (
        "sections.manual_reviewed_score_refs.reviewed_local_score must be 0-99"
        in result["rejected"]
    )
    assert (
        "sections.manual_reviewed_score_refs.reviewed_local_score must not be 100"
        in result["rejected"]
    )
    assert "sections.strict_bhs_run_refs.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )


def test_rejects_localhost_tsa_url() -> None:
    packet = _valid_packet()
    packet["sections"]["tsa_approval_refs"]["tsa_url"] = "http://localhost:3161"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "sections.tsa_approval_refs.tsa_url must be an HTTPS URL" in (
        result["rejected"]
    )
    assert "sections.tsa_approval_refs.tsa_url must not be localhost" in (
        result["rejected"]
    )


def test_rejects_self_signed_or_synthetic_tsa_final_proof() -> None:
    packet = _valid_packet()
    tsa = packet["sections"]["tsa_approval_refs"]
    tsa["self_signed_tsa_chain"] = True
    tsa["synthetic_tsa_proof"] = True
    tsa["uses_public_or_enterprise_ca"] = False
    tsa["tsa_certificate_chain_ref"] = "out/phase42/self-signed-tsa-chain.pem"
    tsa["certificate_chain_trust_store_ref"] = "out/phase42/synthetic-trust.json"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "sections.tsa_approval_refs.self_signed_tsa_chain must be false" in (
        result["rejected"]
    )
    assert "sections.tsa_approval_refs.synthetic_tsa_proof must be false" in (
        result["rejected"]
    )
    assert "sections.tsa_approval_refs.uses_public_or_enterprise_ca must be true" in (
        result["rejected"]
    )
    assert any("must not be self-signed" in item for item in result["rejected"])
    assert any("must not be synthetic final proof" in item for item in result["rejected"])


def test_rejects_stale_timestamp() -> None:
    packet = _valid_packet()
    packet["captured_at"] = "2026-03-01T12:00:00Z"
    packet["sections"]["legal_hold_refs"]["reviewed_at"] = "2026-03-01T12:00:00Z"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "captured_at is stale for PHASE-42 acceptance packets" in (
        result["rejected"]
    )
    assert (
        "sections.legal_hold_refs.reviewed_at is stale for PHASE-42 acceptance packets"
        in result["rejected"]
    )


def test_rejects_bad_digest() -> None:
    packet = _valid_packet()
    packet["sections"]["rfc3161_evidence_refs"]["request_digest"] = "sha256:not-hex"
    packet["sections"]["command_transcript_digest_refs"]["commands"][0][
        "digest"
    ] = "not-a-digest"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "sections.rfc3161_evidence_refs.request_digest must be SHA-256 digest"
        in result["rejected"]
    )
    assert (
        "sections.command_transcript_digest_refs.commands[0].digest must be SHA-256 digest"
        in result["rejected"]
    )


def test_rejects_stale_commit_and_range() -> None:
    packet = _valid_packet()
    stale = "e" * 40
    stale_range = f"{BASE_SHA}..{stale}"
    packet["acceptance_subject"]["current_commit"] = stale
    packet["acceptance_subject"]["reviewed_range"] = stale_range
    packet["sections"]["current_commit_range_refs"]["current_commit"] = stale
    packet["sections"]["current_commit_range_refs"]["reviewed_range"] = stale_range
    packet["sections"]["strict_bhs_run_refs"]["current_commit"] = stale
    packet["sections"]["manual_reviewed_score_refs"]["reviewed_range"] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "acceptance_subject.current_commit does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "acceptance_subject.reviewed_range does not match current reviewed range"
        in result["rejected"]
    )
    assert (
        "sections.current_commit_range_refs.current_commit does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "sections.strict_bhs_run_refs.current_commit does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "sections.manual_reviewed_score_refs.reviewed_range does not match current reviewed range"
        in result["rejected"]
    )


def test_rejects_secret_like_keys() -> None:
    packet = _valid_packet()
    packet["sections"]["independent_reviewer_refs"]["api_key"] = "redacted"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "sections.independent_reviewer_refs.api_key must not contain secret-like metadata"
        in result["rejected"]
    )


def _validate(packet: dict) -> dict:
    return validate_phase42_legal_retention_tsa_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        now=NOW,
    )


def _common_section(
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
        "required_real_artifacts": ["reviewed external PHASE-42 acceptance evidence"],
        "acceptance_checks": ["local shape and ref consistency checks pass"],
    }


def _valid_packet() -> dict:
    packet = {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "local_acceptance_packet_shape_only",
        "acceptance_subject": {
            "phase_id": PHASE_ID,
            "current_commit": HEAD_SHA,
            "reviewed_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "captured_at": "2026-05-24T12:00:00Z",
        "freshness_checked_at": "2026-05-24T12:01:00Z",
        "sections": {},
        "claimability_guardrails": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "score_claimed": False,
            "bhs_100_claimed": False,
            "production_tsa_approval_claimed": False,
            "legal_retention_approval_claimed": False,
            "retention_enforcement_claimed": False,
            "reject_template_as_evidence": True,
            "reject_score_100": True,
            "requires_real_legal_tsa_retention_approval": True,
            "requires_current_commit_range": True,
            "requires_independent_reviewer": True,
        },
        "required_before_phase42_close": [
            "Attach real reviewed legal, TSA, retention, storage, disposition, manual score, source-tier, command, aggregate, ledger, and strict bhs-run evidence."
        ],
    }
    sections = packet["sections"]
    sections["tsa_approval_refs"] = _common_section(
        slot_type="reviewed_production_tsa_approval_refs",
        status="reviewed-approved",
        artifact_ref="out/phase42/acceptance/tsa-approval.json",
        review_ref="out/phase42/acceptance/tsa-approval-review.json",
    ) | {
        "tsa_url": "https://tsa.example.com/rfc3161",
        "tsa_url_reviewed": True,
        "production_tsa_approved": True,
        "tsa_approval_ref": "out/phase42/acceptance/tsa-approval.json",
        "tsa_approval_review_ref": "out/phase42/acceptance/tsa-review.json",
        "tsa_policy_ref": "legal-policy:TSA-2026-05",
        "rfc3161_profile_ref": "legal-policy:RFC3161-SHA256-2026-05",
        "tsa_certificate_chain_ref": "out/phase42/acceptance/tsa-chain.pem",
        "tsa_certificate_chain_digest": "sha256:" + SHA256_A,
        "tsa_chain_review_ref": "out/phase42/acceptance/tsa-chain-review.json",
        "certificate_chain_trust_store_ref": "trust-store://enterprise-tsa-roots",
        "network_destination_ref": "egress://prod/tsa.example.com",
        "uses_public_or_enterprise_ca": True,
        "self_signed_tsa_chain": False,
        "synthetic_tsa_proof": False,
        "approved_at": "2026-05-24T12:02:00Z",
        "approved_by": "legal-security-tsa-review-board",
        "legal_review_ref": "out/phase42/acceptance/tsa-legal-review.json",
        "security_review_ref": "out/phase42/acceptance/tsa-security-review.json",
    }
    sections["rfc3161_evidence_refs"] = _common_section(
        slot_type="reviewed_rfc3161_refs",
        status="verified",
        artifact_ref="out/phase42/acceptance/rfc3161-evidence.json",
        review_ref="out/phase42/acceptance/rfc3161-review.json",
    ) | {
        "request_ref": "out/phase42/acceptance/rfc3161-request.tsq",
        "request_digest": "sha256:" + SHA256_B,
        "response_ref": "out/phase42/acceptance/rfc3161-response.tsr",
        "response_digest": "sha256:" + SHA256_C,
        "timestamp_token_ref": "out/phase42/acceptance/rfc3161-token.tsr",
        "timestamp_token_digest": "sha256:" + SHA256_D,
        "message_digest": "sha256:" + SHA256_E,
        "verification_ref": "out/phase42/acceptance/rfc3161-verification.json",
        "verification_digest": "sha256:" + SHA256_F,
        "verification_result": "verified",
        "verification_command_ref": "out/phase42/acceptance/rfc3161-command.txt",
        "verification_transcript_ref": (
            "out/phase42/acceptance/rfc3161-transcript.txt"
        ),
        "tsa_certificate_chain_ref": "out/phase42/acceptance/tsa-chain.pem",
        "nonce_ref": "out/phase42/acceptance/rfc3161-nonce.txt",
        "requested_at": "2026-05-24T12:03:00Z",
        "responded_at": "2026-05-24T12:04:00Z",
        "verified_at": "2026-05-24T12:05:00Z",
        "verified_by": "tsa-verification-reviewer",
    }
    sections["legal_hold_refs"] = _common_section(
        slot_type="reviewed_legal_hold_refs",
        status="reviewed-none-active",
        artifact_ref="out/phase42/acceptance/legal-hold-status.json",
        review_ref="out/phase42/acceptance/legal-hold-review.json",
    ) | {
        "legal_hold_status_ref": "out/phase42/acceptance/legal-hold-status.json",
        "legal_hold_review_ref": "out/phase42/acceptance/legal-hold-review.json",
        "legal_hold_status": "reviewed-none-active",
        "legal_hold_reviewed": True,
        "policy_ref": "legal-policy:hold-2026-05",
        "matter_ref": "legal-matter:none-active-reviewed-20260524",
        "custodian_scope_ref": "tenant:standalone:evidence-bundles",
        "release_authority_ref": "legal:release-authority",
        "reviewed_at": "2026-05-24T12:06:00Z",
        "reviewed_by": "legal-hold-reviewer",
    }
    sections["retention_policy_binding_refs"] = _common_section(
        slot_type="approved_retention_policy_binding_refs",
        status="retention-enforced-reviewed",
        artifact_ref="out/phase42/acceptance/retention-policy-binding.json",
        review_ref="out/phase42/acceptance/retention-policy-review.json",
    ) | {
        "retention_policy_ref": "legal-policy:retention-30d",
        "retention_policy_review_ref": "out/phase42/acceptance/retention-review.json",
        "retention_policy_digest": "sha256:" + SHA256_A,
        "retention_policy": "30d",
        "retention_period": "30 days",
        "retention_class": "hash-only",
        "keep_days": 30,
        "cnpg_retention_policy": "30d",
        "evidence_retention_table_ref": (
            "docs/conventions/brutal-honesty-kit/v3.5/tables/evidence-retention.yaml"
        ),
        "storage_policy_binding_ref": "object-lock-policy:retention-30d",
        "policy_approved": True,
        "reviewed_at": "2026-05-24T12:07:00Z",
        "reviewed_by": "retention-policy-reviewer",
    }
    sections["storage_retention_proof_refs"] = _common_section(
        slot_type="reviewed_storage_retention_proof_refs",
        status="retention-enforced-reviewed",
        artifact_ref="out/phase42/acceptance/storage-retention-proof.json",
        review_ref="out/phase42/acceptance/storage-retention-review.json",
    ) | {
        "storage_backend_ref": "object-store:evidence-retained",
        "storage_retention_policy_ref": "object-lock-policy:retention-30d",
        "storage_retention_proof_ref": (
            "out/phase42/acceptance/storage-retention-proof.json"
        ),
        "storage_retention_proof_digest": "sha256:" + SHA256_B,
        "retention_lock_enabled": True,
        "retention_mode": "governance",
        "retention_until_at": "2026-06-24T12:00:00Z",
        "object_versioning_enabled": True,
        "immutability_review_ref": "out/phase42/acceptance/immutability-review.json",
        "proof_review_ref": "out/phase42/acceptance/storage-proof-review.json",
        "proof_reviewed_at": "2026-05-24T12:08:00Z",
    }
    sections["disposition_process_refs"] = _common_section(
        slot_type="reviewed_disposition_refs",
        status="reviewed-approved",
        artifact_ref="out/phase42/acceptance/disposition-process.json",
        review_ref="out/phase42/acceptance/disposition-review.json",
    ) | {
        "disposition_process_ref": "runbook:evidence-disposition-with-hold-checks",
        "disposition_process_digest": "sha256:" + SHA256_C,
        "disposition_runbook_ref": "out/phase42/acceptance/disposition-runbook.md",
        "disposition_approval_ref": "out/phase42/acceptance/disposition-approval.json",
        "hold_release_check_ref": "out/phase42/acceptance/hold-release-check.json",
        "last_test_or_dry_run_ref": "out/phase42/acceptance/disposition-dry-run.json",
        "disposition_reviewed": True,
        "reviewed_at": "2026-05-24T12:09:00Z",
        "reviewed_by": "disposition-reviewer",
    }
    sections["approval_refs"] = _common_section(
        slot_type="legal_security_operator_approval_refs",
        status="reviewed-approved",
        artifact_ref="out/phase42/acceptance/approval-package.json",
        review_ref="out/phase42/acceptance/approval-review.json",
    ) | {
        "approval_status": "reviewed-approved",
        "legal_approved": True,
        "security_approved": True,
        "operator_approved": True,
        "legal_approval_ref": "out/phase42/acceptance/legal-approval.json",
        "security_approval_ref": "out/phase42/acceptance/security-approval.json",
        "operator_approval_ref": "out/phase42/acceptance/operator-approval.json",
        "approved_at": "2026-05-24T12:10:00Z",
        "approved_by": "legal-security-operator-review-board",
        "scope": "TSA legal hold retention storage disposition current commit and ledger refs",
    }
    sections["current_commit_range_refs"] = _common_section(
        slot_type="current_commit_and_range_refs",
        status="reviewed-approved",
        artifact_ref="out/phase42/acceptance/current-commit-range.json",
        review_ref="out/phase42/acceptance/current-commit-range-review.json",
    ) | {
        "current_commit": HEAD_SHA,
        "reviewed_range": COMMIT_RANGE,
        "current_commit_ref": f"git://HEAD/{HEAD_SHA}",
        "reviewed_range_ref": f"git://range/{COMMIT_RANGE}",
        "repository_remote_ref": "https://github.com/acme/edc-translation",
        "git_status_ref": "out/phase42/acceptance/git-status.txt",
        "evidence_bundle_ref": "out/phase42/acceptance/evidence-bundle.json",
        "evidence_bundle_digest": "sha256:" + SHA256_D,
        "range_includes_current_commit": True,
    }
    sections["aggregate_ledger_refs"] = _common_section(
        slot_type="aggregate_and_ledger_refs",
        status="reviewed-approved",
        artifact_ref="out/phase42/acceptance/aggregate-ledger-refs.json",
        review_ref="out/phase42/acceptance/aggregate-ledger-review.json",
    ) | {
        "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
        "aggregate_breakdown_digest": "sha256:" + SHA256_E,
        "aggregate_review_ref": "out/phase42/acceptance/aggregate-review.json",
        "bhs_ledger_ref": "out/bhs-ledger.jsonl",
        "bhs_ledger_digest": "sha256:" + SHA256_F,
        "ledger_delta_ref": "out/phase42/acceptance/ledger-delta.json",
        "ledger_review_ref": "out/phase42/acceptance/ledger-review.json",
        "scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-42",
        "refs_bind_current_commit": True,
        "reviewed_at": "2026-05-24T12:11:00Z",
    }
    sections["strict_bhs_run_refs"] = _common_section(
        slot_type="strict_bhs_run_refs",
        status="expected-fail-reviewed",
        artifact_ref="out/phase42/acceptance/strict-bhs-run.json",
        review_ref="out/phase42/acceptance/strict-bhs-run-review.json",
    ) | {
        "manifest_ref": "out/phase42/acceptance/strict-bhs-run.json",
        "transcript_ref": "out/phase42/acceptance/strict-bhs-run-transcript.txt",
        "digest": "sha256:" + SHA256_A,
        "command_ref": "out/phase42/acceptance/strict-bhs-run-command.txt",
        "expected_exit_code": 1,
        "actual_exit_code": 1,
        "claimable_100": False,
        "official_bhs_score": 0,
        "current_commit": HEAD_SHA,
        "reviewed_range": COMMIT_RANGE,
        "reviewed_at": "2026-05-24T12:12:00Z",
    }
    sections["manual_reviewed_score_refs"] = _common_section(
        slot_type="manual_reviewed_score_refs",
        status="manual-reviewed",
        artifact_ref="out/phase42/acceptance/manual-score.json",
        review_ref="out/phase42/acceptance/manual-score-review.json",
    ) | {
        "manual_score_ref": "out/phase42/acceptance/manual-score.json",
        "manual_score_digest": "sha256:" + SHA256_B,
        "manual_score_review_ref": "out/phase42/acceptance/manual-score-review.json",
        "manual_score_review_digest": "sha256:" + SHA256_C,
        "reviewed_local_score": 72,
        "score_ceiling": 72,
        "official_bhs_score": 0,
        "claimable_100": False,
        "current_commit": HEAD_SHA,
        "reviewed_range": COMMIT_RANGE,
        "reviewed_at": "2026-05-24T12:13:00Z",
        "reviewed_by": REVIEWER_ID,
    }
    sections["source_tier_retention_refs"] = _common_section(
        slot_type="source_tier_and_retention_refs",
        status="reviewed-approved",
        artifact_ref="out/phase42/acceptance/source-tier-retention.json",
        review_ref="out/phase42/acceptance/source-tier-retention-review.json",
    ) | {
        "source_tier_ref": "source-tier://legal-retention-tsa-evidence",
        "source_tier_digest": "sha256:" + SHA256_D,
        "source_tier_review_ref": "out/phase42/acceptance/source-tier-review.json",
        "source_tier_reviewed": True,
        "retention_policy_ref": "legal-policy:retention-30d",
        "artifact_retention_ref": "out/phase42/acceptance/artifact-retention.json",
        "evidence_retention_table_ref": (
            "docs/conventions/brutal-honesty-kit/v3.5/tables/evidence-retention.yaml"
        ),
        "retention_review_ref": "out/phase42/acceptance/retention-review.json",
        "retention_reviewed": True,
        "reviewed_at": "2026-05-24T12:14:00Z",
    }
    sections["command_transcript_digest_refs"] = _common_section(
        slot_type="command_transcript_digest_refs",
        status="reviewed-redacted",
        artifact_ref="out/phase42/acceptance/command-transcripts.json",
        review_ref="out/phase42/acceptance/command-transcripts-review.json",
    ) | {
        "commands": [
            _command("phase42_legal_retention_tsa_acceptance_packet_tests", 0, SHA256_A),
            _command("strict_bhs_run_expected_fail", 1, SHA256_B),
            _command("aggregate_ledger_validation", 0, SHA256_C),
            _command("redaction_scan", 0, SHA256_D),
        ],
        "transcript_bundle_ref": "out/phase42/acceptance/command-transcript-bundle.zip",
        "transcript_bundle_digest": "sha256:" + SHA256_E,
        "reviewed_at": "2026-05-24T12:15:00Z",
        "reviewed_by": "command-reviewer",
    }
    sections["redaction_scan_refs"] = _common_section(
        slot_type="redaction_scan_refs",
        status="passed-reviewed",
        artifact_ref="out/phase42/acceptance/redaction-scan.json",
        review_ref="out/phase42/acceptance/redaction-scan-review.json",
    ) | {
        "scan_ref": "out/phase42/acceptance/redaction-scan.json",
        "scan_digest": "sha256:" + SHA256_F,
        "transcript_bundle_ref": "out/phase42/acceptance/command-transcript-bundle.zip",
        "result": "passed",
        "scan_passed": True,
        "reviewed_at": "2026-05-24T12:16:00Z",
        "reviewed_by": "redaction-reviewer",
    }
    sections["independent_reviewer_refs"] = _common_section(
        slot_type="independent_reviewer_refs",
        status="manual-reviewed",
        artifact_ref="out/phase42/acceptance/independent-reviewer.json",
        review_ref="out/phase42/acceptance/independent-reviewer-review.json",
    ) | {
        "reviewer_id": REVIEWER_ID,
        "reviewer_identity_ref": "review-log://phase42/reviewer-identity",
        "reviewer_authority_ref": "review-log://phase42/reviewer-authority",
        "reviewer_separation_ref": "review-log://phase42/reviewer-separation",
        "reviewer_independent": True,
        "reviewer_separation": "different-model",
        "no_self_review": True,
        "reviewed_at": "2026-05-24T12:17:00Z",
    }
    return deepcopy(packet)


def _command(name: str, exit_code: int, digest: str) -> dict:
    return {
        "name": name,
        "command": f"redacted command for {name}",
        "transcript_ref": f"out/phase42/acceptance/{name}.txt",
        "digest": "sha256:" + digest,
        "expected_exit_code": exit_code,
        "actual_exit_code": exit_code,
        "redacted": True,
        "reviewed_by": "command-reviewer",
    }
