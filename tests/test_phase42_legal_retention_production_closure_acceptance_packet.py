from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pytest

from edc_translation.legal_retention_production_closure_acceptance_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase42_legal_retention_production_closure_acceptance_packet_template,
    phase42_legal_retention_production_closure_acceptance_packet_blockers,
    phase42_legal_retention_production_closure_acceptance_packet_contract,
    phase42_legal_retention_production_closure_acceptance_packet_template,
    validate_phase42_legal_retention_production_closure_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "legal-retention-production-closure-acceptance-packet.template.json"
)
NOW = datetime(2026, 5, 24, 15, 0, tzinfo=timezone.utc)
HEAD_SHA = "d" * 40
BASE_SHA = "c" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase42"
REVIEWER_ID = "reviewer:phase42-production-closure-20260524"
SHA256_A = "1" * 64
SHA256_B = "2" * 64
SHA256_C = "3" * 64
SHA256_D = "4" * 64
SHA256_E = "5" * 64
SHA256_F = "6" * 64
SHA256_G = "7" * 64
SHA256_H = "8" * 64
SHA256_I = "9" * 64


def test_contract_and_template_are_nonclaiming() -> None:
    contract = (
        phase42_legal_retention_production_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["calls_tsa"] is False
    assert contract["verifies_rfc3161_tokens"] is False
    assert contract["updates_scorecard_or_ledger"] is False
    assert contract["official_bhs_score_without_real_evidence"] == 0
    assert contract["claimable_100_without_real_evidence"] is False
    assert contract["accepted_packet_evidence_statuses"] == [
        "external_production_closure_packet_shape_only",
        "local_production_closure_packet_shape_only",
    ]
    assert "current_ledger_aggregate_binding" in contract["required_sections"]
    assert "pr_check_refs" in contract["required_sections"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase42_legal_retention_production_closure_acceptance_packet_blockers()
    )

    file_template = (
        load_phase42_legal_retention_production_closure_acceptance_packet_template(
            TEMPLATE_PATH
        )
    )
    helper_template = validate_phase42_legal_retention_production_closure_acceptance_packet(
        phase42_legal_retention_production_closure_acceptance_packet_template(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        current_time=NOW,
    )

    assert file_template["template_shape_valid"] is True
    assert file_template["packet_shape_valid"] is False
    assert file_template["official_bhs_score"] == 0
    assert file_template["claimable_100"] is False
    assert file_template["validated_sections"] == list(REQUIRED_SECTIONS)
    assert file_template["missing"] == []
    assert file_template["rejected"] == []

    assert helper_template["packet_shape_valid"] is False
    assert "template files must not be used as acceptance evidence" in (
        helper_template["rejected"]
    )


def test_accepts_valid_local_shape_but_never_claims_production_completion() -> None:
    result = _validate(_valid_packet())

    assert result["packet_shape_valid"] is True
    assert result["production_closure_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["authenticated_real_legal_tsa_retention_evidence"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["tsa_url"] == "https://tsa.edc-retention.invalid/rfc3161"
    assert result["aggregate_breakdown_ref"] == "out/bhs-aggregate-breakdown.json"
    assert result["bhs_ledger_ref"] == "out/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/mattmre/EDC_TRANSLATION/pull/4242"
    assert result["manual_reviewed_score"] == 78
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_completion"] is False
    assert result["helper_claims_legal_approval"] is False


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("tsa_rfc3161_artifacts", "timestamp_token_ref"),
        ("legal_hold_authority_refs", "legal_hold_status_ref"),
        ("retention_policy_binding", "retention_policy_ref"),
        ("storage_retention_enforcement", "storage_retention_proof_ref"),
        ("disposition_release_controls", "disposition_proof_ref"),
        ("legal_security_operator_approvals", "operator_approval_ref"),
        ("current_ledger_aggregate_binding", "bhs_ledger_ref"),
        ("pr_check_refs", "required_checks_ref"),
        ("manual_review_independence", "manual_score_review_ref"),
    ],
)
def test_rejects_missing_required_production_closure_refs(
    section: str,
    field: str,
) -> None:
    packet = _valid_packet()
    packet["sections"][section][field] = ""

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert f"sections.{section}.{field}" in result["missing"]


def test_rejects_template_file_and_template_refs_as_evidence() -> None:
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
    packet["sections"]["manual_review_independence"]["manual_score_ref"] = str(
        TEMPLATE_PATH
    )

    ref_result = _validate(packet)

    assert ref_result["packet_shape_valid"] is False
    assert any(
        "manual_score_ref must not reference template evidence" in item
        for item in ref_result["rejected"]
    )


def test_rejects_bhs_100_and_production_completion_overclaims() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "claimable_100"
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    manual = packet["sections"]["manual_review_independence"]
    manual["reviewed_local_score"] = 100
    manual["score_ceiling"] = 100
    manual["official_bhs_score"] = 100
    manual["claimable_100"] = True
    boundaries = packet["sections"]["closure_nonclaiming_boundaries"]
    boundaries["production_completion_claimed"] = True
    boundaries["phase42_closed"] = True
    boundaries["official_bhs_100_claimed"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "evidence_status must not claim PHASE-42 completion" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "sections.manual_review_independence.reviewed_local_score must be 0-99"
        in result["rejected"]
    )
    assert (
        "sections.manual_review_independence.score_ceiling must be 0-99"
        in result["rejected"]
    )
    assert (
        "sections.manual_review_independence.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "sections.closure_nonclaiming_boundaries.production_completion_claimed "
        "must be false"
    ) in result["rejected"]
    assert "sections.closure_nonclaiming_boundaries.phase42_closed must be false" in (
        result["rejected"]
    )


def test_rejects_bad_tsa_url_self_signed_and_unverified_rfc3161_proof() -> None:
    packet = _valid_packet()
    tsa = packet["sections"]["tsa_rfc3161_artifacts"]
    tsa["tsa_url"] = "http://localhost:3161"
    tsa["uses_public_or_enterprise_ca"] = False
    tsa["self_signed_tsa_chain"] = True
    tsa["synthetic_tsa_proof"] = True
    tsa["verification_result"] = "fake-verified"
    tsa["rfc3161_profile"] = "timestamp-profile"
    tsa["rfc3161_profile_ref"] = "legal-policy:timestamp-profile"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "sections.tsa_rfc3161_artifacts.tsa_url must be HTTPS" in (
        result["rejected"]
    )
    assert "sections.tsa_rfc3161_artifacts.tsa_url must not be localhost" in (
        result["rejected"]
    )
    assert "sections.tsa_rfc3161_artifacts.uses_public_or_enterprise_ca must be true" in (
        result["rejected"]
    )
    assert "sections.tsa_rfc3161_artifacts.self_signed_tsa_chain must be false" in (
        result["rejected"]
    )
    assert "sections.tsa_rfc3161_artifacts.synthetic_tsa_proof must be false" in (
        result["rejected"]
    )
    assert (
        "sections.tsa_rfc3161_artifacts.verification_result must be verified"
        in result["rejected"]
    )
    assert (
        "sections.tsa_rfc3161_artifacts.rfc3161_profile must name RFC3161"
        in result["rejected"]
    )


def test_rejects_stale_data_and_mismatched_current_refs() -> None:
    packet = _valid_packet()
    stale_head = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_head}"
    packet["captured_at"] = "2026-03-01T12:00:00Z"
    packet["acceptance_subject"]["current_commit"] = stale_head
    packet["acceptance_subject"]["reviewed_range"] = stale_range
    current = packet["sections"]["current_ledger_aggregate_binding"]
    current["current_commit_sha"] = stale_head
    current["current_commit_range"] = stale_range
    packet["sections"]["pr_check_refs"]["pr_head_sha"] = stale_head
    packet["sections"]["manual_review_independence"][
        "reviewed_commit_sha"
    ] = stale_head

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "captured_at is stale for PHASE-42 closure packets" in result["rejected"]
    assert "acceptance_subject.current_commit does not match current HEAD" in (
        result["rejected"]
    )
    assert "acceptance_subject.reviewed_range does not match current reviewed range" in (
        result["rejected"]
    )
    assert (
        "sections.current_ledger_aggregate_binding.current_commit_sha "
        "does not match current HEAD"
    ) in result["rejected"]
    assert "sections.pr_check_refs.pr_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "sections.manual_review_independence.reviewed_commit_sha "
        "does not match current HEAD"
    ) in result["rejected"]


def test_rejects_self_review_and_secret_like_metadata() -> None:
    packet = _valid_packet()
    manual = packet["sections"]["manual_review_independence"]
    manual["reviewer_id"] = IMPLEMENTER_ID
    manual["client_secret_ref"] = "redacted"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "sections.manual_review_independence.reviewer_id must not self-review"
        in result["rejected"]
    )
    assert (
        "sections.manual_review_independence.client_secret_ref "
        "must not contain secret-like metadata"
    ) in result["rejected"]


def _validate(packet: dict) -> dict:
    return validate_phase42_legal_retention_production_closure_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        current_time=NOW,
    )


def _common_section(
    *,
    section_name: str,
    status: str,
    artifact_ref: str,
    review_ref: str,
) -> dict:
    return {
        "slot_type": section_name,
        "status": status,
        "artifact_ref": artifact_ref,
        "review_ref": review_ref,
        "required_real_artifacts": [
            f"reviewed external PHASE-42 {section_name} artifact"
        ],
        "acceptance_checks": [
            "required refs are present",
            "current commit, aggregate, ledger, PR, and review refs are bound",
            "shape-only packet does not claim production completion",
        ],
    }


def _valid_packet() -> dict:
    packet = {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "local_production_closure_packet_shape_only",
        "environment": "production",
        "acceptance_subject": {
            "phase_id": PHASE_ID,
            "current_commit": HEAD_SHA,
            "reviewed_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "captured_at": "2026-05-24T14:00:00Z",
        "freshness_checked_at": "2026-05-24T14:01:00Z",
        "sections": {},
        "claimability_guardrails": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "score_claimed": False,
            "bhs_100_claimed": False,
            "production_completion_claimed": False,
            "phase42_closed": False,
            "reject_template_as_evidence": True,
            "reject_score_100": True,
            "requires_current_ledger_aggregate_binding": True,
            "requires_pr_checks": True,
            "requires_independent_reviewer": True,
            "requires_legal_security_operator_approvals": True,
        },
        "required_before_phase42_close": [
            "Attach reviewed external TSA, legal hold, retention, storage, "
            "disposition, approval, PR/check, aggregate, ledger, and manual "
            "review artifacts before any closure claim."
        ],
    }
    sections = packet["sections"]
    sections["tsa_rfc3161_artifacts"] = _common_section(
        section_name="tsa_rfc3161_artifacts",
        status="reviewed-verified",
        artifact_ref="out/phase42/closure/tsa-rfc3161-artifacts.json",
        review_ref="out/phase42/closure/tsa-rfc3161-review.json",
    ) | {
        "tsa_url": "https://tsa.edc-retention.invalid/rfc3161",
        "tsa_url_reviewed": True,
        "production_tsa_approved": True,
        "tsa_approval_ref": "out/phase42/closure/tsa-approval.json",
        "tsa_legal_review_ref": "out/phase42/closure/tsa-legal-review.json",
        "tsa_security_review_ref": "out/phase42/closure/tsa-security-review.json",
        "rfc3161_profile": "RFC3161 SHA256 timestamp token profile",
        "rfc3161_profile_ref": "legal-policy:RFC3161-SHA256-2026-05",
        "request_ref": "out/phase42/closure/rfc3161-request.tsq",
        "request_digest": "sha256:" + SHA256_A,
        "response_ref": "out/phase42/closure/rfc3161-response.tsr",
        "response_digest": "sha256:" + SHA256_B,
        "timestamp_token_ref": "out/phase42/closure/rfc3161-token.tsr",
        "timestamp_token_digest": "sha256:" + SHA256_C,
        "message_digest": "sha256:" + SHA256_D,
        "verification_ref": "out/phase42/closure/rfc3161-verification.json",
        "verification_digest": "sha256:" + SHA256_E,
        "verification_result": "verified",
        "verification_command_ref": "out/phase42/closure/rfc3161-command.txt",
        "verification_transcript_ref": "out/phase42/closure/rfc3161-transcript.txt",
        "tsa_certificate_chain_ref": "out/phase42/closure/tsa-chain.pem",
        "tsa_certificate_chain_digest": "sha256:" + SHA256_F,
        "certificate_chain_trust_store_ref": "trust-store://enterprise-tsa-roots",
        "uses_public_or_enterprise_ca": True,
        "self_signed_tsa_chain": False,
        "synthetic_tsa_proof": False,
        "requested_at": "2026-05-24T14:02:00Z",
        "responded_at": "2026-05-24T14:03:00Z",
        "verified_at": "2026-05-24T14:04:00Z",
    }
    sections["legal_hold_authority_refs"] = _common_section(
        section_name="legal_hold_authority_refs",
        status="reviewed-none-active",
        artifact_ref="out/phase42/closure/legal-hold-authority.json",
        review_ref="out/phase42/closure/legal-hold-review.json",
    ) | {
        "legal_hold_status_ref": "out/phase42/closure/legal-hold-status.json",
        "legal_hold_review_ref": "out/phase42/closure/legal-hold-review.json",
        "legal_hold_status": "reviewed-none-active",
        "legal_hold_reviewed": True,
        "matter_ref": "legal-matter:none-active-reviewed-20260524",
        "custodian_scope_ref": "tenant:standalone:evidence-bundles",
        "hold_release_ref": "out/phase42/closure/hold-release-decision.json",
        "hold_release_status": "no-active-hold-reviewed",
        "hold_release_review_ref": "out/phase42/closure/hold-release-review.json",
        "hold_release_reviewed": True,
        "release_authority_ref": "legal:phase42-release-authority",
        "release_authority_reviewed": True,
        "no_unreviewed_hold_release": True,
        "reviewed_at": "2026-05-24T14:05:00Z",
        "reviewed_by": "legal-hold-reviewer",
    }
    sections["retention_policy_binding"] = _common_section(
        section_name="retention_policy_binding",
        status="retention-policy-reviewed",
        artifact_ref="out/phase42/closure/retention-policy-binding.json",
        review_ref="out/phase42/closure/retention-policy-review.json",
    ) | {
        "retention_policy_ref": "legal-policy:retention-30d",
        "retention_policy_digest": "sha256:" + SHA256_G,
        "retention_policy_review_ref": "out/phase42/closure/retention-review.json",
        "retention_class": "external-artifact",
        "retention_period_days": 30,
        "storage_policy_binding_ref": "object-lock-policy:retention-30d",
        "evidence_retention_table_ref": (
            "docs/conventions/brutal-honesty-kit/v3.5/tables/evidence-retention.yaml"
        ),
        "policy_approved": True,
        "legal_reviewed": True,
        "security_reviewed": True,
        "reviewed_at": "2026-05-24T14:06:00Z",
        "reviewed_by": "retention-policy-reviewer",
    }
    sections["storage_retention_enforcement"] = _common_section(
        section_name="storage_retention_enforcement",
        status="storage-retention-reviewed",
        artifact_ref="out/phase42/closure/storage-retention-enforcement.json",
        review_ref="out/phase42/closure/storage-retention-review.json",
    ) | {
        "storage_backend_ref": "object-store:evidence-retained",
        "storage_retention_policy_ref": "object-lock-policy:retention-30d",
        "storage_retention_proof_ref": "out/phase42/closure/storage-proof.json",
        "storage_retention_proof_digest": "sha256:" + SHA256_H,
        "retention_lock_enabled": True,
        "retention_mode": "governance",
        "retention_until_at": "2026-06-24T14:00:00Z",
        "object_versioning_enabled": True,
        "immutability_review_ref": "out/phase42/closure/immutability-review.json",
        "proof_review_ref": "out/phase42/closure/storage-proof-review.json",
        "proof_reviewed_at": "2026-05-24T14:07:00Z",
    }
    sections["disposition_release_controls"] = _common_section(
        section_name="disposition_release_controls",
        status="disposition-reviewed",
        artifact_ref="out/phase42/closure/disposition-release-controls.json",
        review_ref="out/phase42/closure/disposition-review.json",
    ) | {
        "disposition_runbook_ref": "out/phase42/closure/disposition-runbook.md",
        "disposition_approval_ref": "out/phase42/closure/disposition-approval.json",
        "disposition_proof_ref": "out/phase42/closure/disposition-proof.json",
        "disposition_proof_digest": "sha256:" + SHA256_I,
        "disposition_execution_mode": "dry-run-reviewed",
        "disposition_reviewed": True,
        "disposition_blocked_when_hold_active": True,
        "hold_release_check_ref": "out/phase42/closure/hold-release-check.json",
        "last_test_or_dry_run_ref": "out/phase42/closure/disposition-dry-run.json",
        "reviewed_at": "2026-05-24T14:08:00Z",
        "reviewed_by": "disposition-reviewer",
    }
    sections["legal_security_operator_approvals"] = _common_section(
        section_name="legal_security_operator_approvals",
        status="reviewed-approved",
        artifact_ref="out/phase42/closure/approval-package.json",
        review_ref="out/phase42/closure/approval-review.json",
    ) | {
        "approval_status": "reviewed-approved",
        "legal_approved": True,
        "security_approved": True,
        "operator_approved": True,
        "legal_approval_ref": "out/phase42/closure/legal-approval.json",
        "security_approval_ref": "out/phase42/closure/security-approval.json",
        "operator_approval_ref": "out/phase42/closure/operator-approval.json",
        "approved_at": "2026-05-24T14:09:00Z",
        "approved_by": "legal-security-operator-review-board",
        "approval_scope": (
            "TSA legal hold retention storage disposition current ledger "
            "aggregate PR checks and manual review refs"
        ),
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    sections["current_ledger_aggregate_binding"] = _common_section(
        section_name="current_ledger_aggregate_binding",
        status="current-binding-reviewed",
        artifact_ref="out/phase42/closure/current-ledger-aggregate-binding.json",
        review_ref="out/phase42/closure/current-ledger-aggregate-review.json",
    ) | {
        "current_commit_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "current_commit_ref": f"git://HEAD/{HEAD_SHA}",
        "current_range_ref": f"git://range/{COMMIT_RANGE}",
        "repository_remote_ref": "https://github.com/mattmre/EDC_TRANSLATION",
        "git_status_ref": "out/phase42/closure/git-status.txt",
        "evidence_bundle_ref": "out/phase42/closure/evidence-bundle.json",
        "evidence_bundle_digest": "sha256:" + SHA256_A,
        "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
        "aggregate_breakdown_digest": "sha256:" + SHA256_B,
        "aggregate_review_ref": "out/phase42/closure/aggregate-review.json",
        "bhs_ledger_ref": "out/bhs-ledger.jsonl",
        "bhs_ledger_digest": "sha256:" + SHA256_C,
        "ledger_delta_ref": "out/phase42/closure/ledger-delta.json",
        "ledger_review_ref": "out/phase42/closure/ledger-review.json",
        "scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-42",
        "aggregate_reviewed": True,
        "ledger_reviewed": True,
        "refs_bind_current_commit": True,
        "reviewed_at": "2026-05-24T14:10:00Z",
    }
    sections["pr_check_refs"] = _common_section(
        section_name="pr_check_refs",
        status="ci-reviewed",
        artifact_ref="out/phase42/closure/pr-checks.json",
        review_ref="out/phase42/closure/pr-check-review.json",
    ) | {
        "pr_ref": "https://github.com/mattmre/EDC_TRANSLATION/pull/4242",
        "pr_head_sha": HEAD_SHA,
        "required_checks_ref": "out/phase42/closure/required-checks.json",
        "checks_digest": "sha256:" + SHA256_D,
        "ci_run_ref": "out/phase42/closure/ci-run-4242.json",
        "check_suite_conclusion": "success",
        "checks_passed": True,
        "pr_review_ref": "out/phase42/closure/pr-review.json",
        "reviewed_at": "2026-05-24T14:11:00Z",
    }
    sections["manual_review_independence"] = _common_section(
        section_name="manual_review_independence",
        status="manual-reviewed",
        artifact_ref="out/phase42/closure/manual-review.json",
        review_ref="out/phase42/closure/manual-review-signoff.json",
    ) | {
        "manual_score_ref": "out/phase42/closure/manual-score.json",
        "manual_score_digest": "sha256:" + SHA256_E,
        "manual_score_review_ref": "out/phase42/closure/manual-score-review.json",
        "manual_score_review_digest": "sha256:" + SHA256_F,
        "reviewed_local_score": 78,
        "score_ceiling": 78,
        "official_bhs_score": 0,
        "claimable_100": False,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "reviewer_id": REVIEWER_ID,
        "reviewer_identity_ref": "review-log://phase42/reviewer-identity",
        "reviewer_authority_ref": "review-log://phase42/reviewer-authority",
        "reviewer_independent": True,
        "reviewer_separation_ref": "review-log://phase42/reviewer-separation",
        "no_self_review": True,
        "reviewed_at": "2026-05-24T14:12:00Z",
    }
    sections["redaction_secret_scan_refs"] = _common_section(
        section_name="redaction_secret_scan_refs",
        status="redaction-reviewed",
        artifact_ref="out/phase42/closure/redaction-scan.json",
        review_ref="out/phase42/closure/redaction-scan-review.json",
    ) | {
        "scan_ref": "out/phase42/closure/redaction-scan.json",
        "scan_digest": "sha256:" + SHA256_G,
        "scan_result": "passed",
        "scan_passed": True,
        "contains_secret_values": False,
        "transcript_bundle_ref": "out/phase42/closure/transcript-bundle.zip",
        "transcript_bundle_digest": "sha256:" + SHA256_H,
        "review_ref": "out/phase42/closure/redaction-review.json",
        "reviewed_at": "2026-05-24T14:13:00Z",
        "reviewed_by": "redaction-reviewer",
    }
    sections["closure_nonclaiming_boundaries"] = _common_section(
        section_name="closure_nonclaiming_boundaries",
        status="nonclaiming-reviewed",
        artifact_ref="out/phase42/closure/nonclaiming-boundaries.json",
        review_ref="out/phase42/closure/nonclaiming-boundaries-review.json",
    ) | {
        "shape_only_validation": True,
        "production_completion_claimed": False,
        "phase42_closed": False,
        "production_evidence_claimed": False,
        "helper_claims_legal_approval": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "official_bhs_100_claimed": False,
        "remaining_blockers_acknowledged": True,
        "required_external_artifacts_ref": "out/phase42/closure/remaining-blockers.json",
    }
    return deepcopy(packet)
