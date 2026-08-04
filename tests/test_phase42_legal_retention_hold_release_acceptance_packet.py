from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pytest

from edc_translation.legal_retention_hold_release_acceptance_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase42_legal_retention_hold_release_acceptance_packet_template,
    phase42_legal_retention_hold_release_acceptance_packet_blockers,
    phase42_legal_retention_hold_release_acceptance_packet_contract,
    phase42_legal_retention_hold_release_acceptance_packet_template,
    validate_phase42_legal_retention_hold_release_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "legal-retention-hold-release-acceptance-packet.template.json"
)
NOW = datetime(2026, 5, 24, 14, 0, tzinfo=timezone.utc)
HEAD_SHA = "b" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase42"
REVIEWER_ID = "reviewer:phase42-hold-release-20260524"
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
    contract = phase42_legal_retention_hold_release_acceptance_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["calls_tsa"] is False
    assert contract["verifies_rfc3161_tokens"] is False
    assert contract["updates_scorecard_or_ledger"] is False
    assert contract["official_bhs_score_without_real_evidence"] == 0
    assert contract["claimable_100_without_real_evidence"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "claimable_100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase42_legal_retention_hold_release_acceptance_packet_blockers()
    )

    file_template = load_phase42_legal_retention_hold_release_acceptance_packet_template(
        TEMPLATE_PATH
    )
    helper_template = validate_phase42_legal_retention_hold_release_acceptance_packet(
        phase42_legal_retention_hold_release_acceptance_packet_template(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        current_time=NOW,
    )

    assert file_template["template_shape_valid"] is True
    assert file_template["packet_shape_valid"] is False
    assert file_template["shape_only_valid"] is False
    assert file_template["official_bhs_score"] == 0
    assert file_template["claimable_100"] is False
    assert file_template["validated_sections"] == list(REQUIRED_SECTIONS)
    assert file_template["missing"] == []
    assert file_template["rejected"] == []

    assert helper_template["packet_shape_valid"] is False
    assert "template files must not be used as acceptance evidence" in (
        helper_template["rejected"]
    )


def test_accepts_valid_local_shape_but_never_claims_official_bhs_100() -> None:
    result = _validate(_valid_packet())

    assert result["packet_shape_valid"] is True
    assert result["hold_release_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["authenticated_real_legal_tsa_retention_evidence"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["aggregate_breakdown_ref"] == "out/bhs-aggregate-breakdown.json"
    assert result["bhs_ledger_ref"] == "out/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/mattmre/EDC_TRANSLATION/pull/42"
    assert result["manual_reviewed_score"] == 76
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("production_tsa_rfc3161_artifacts", "timestamp_token_ref"),
        ("legal_hold_release_refs", "hold_release_ref"),
        ("retention_policy_binding_refs", "retention_policy_ref"),
        ("storage_disposition_proof_refs", "disposition_proof_ref"),
        ("approval_refs", "operator_approval_ref"),
        ("current_head_range_refs", "current_commit_ref"),
        ("aggregate_ledger_refs", "bhs_ledger_ref"),
        ("pr_check_refs", "required_checks_ref"),
        ("manual_reviewed_score_linkage", "manual_score_review_ref"),
    ],
)
def test_rejects_missing_required_hold_release_refs(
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
    packet["sections"]["manual_reviewed_score_linkage"]["manual_score_ref"] = str(
        TEMPLATE_PATH
    )

    ref_result = _validate(packet)

    assert ref_result["packet_shape_valid"] is False
    assert any(
        "manual_score_ref must not reference template evidence" in item
        for item in ref_result["rejected"]
    )


def test_rejects_production_legal_and_bhs_100_overclaims() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "claimable_100"
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    manual = packet["sections"]["manual_reviewed_score_linkage"]
    manual["reviewed_local_score"] = 100
    manual["score_ceiling"] = 100
    manual["official_bhs_score"] = 100
    manual["claimable_100"] = True
    boundaries = packet["sections"]["nonclaiming_boundaries"]
    boundaries["production_evidence_claimed"] = True
    boundaries["legal_approval_claimed"] = True
    boundaries["official_bhs_100_claimed"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "evidence_status must not claim PHASE-42 completion" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert any("reviewed_local_score must be 0-99" in item for item in result["rejected"])
    assert "sections.manual_reviewed_score_linkage.score_ceiling must be 0-99" in (
        result["rejected"]
    )
    assert (
        "sections.manual_reviewed_score_linkage.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "sections.nonclaiming_boundaries.production_evidence_claimed must be false"
        in result["rejected"]
    )
    assert (
        "sections.nonclaiming_boundaries.legal_approval_claimed must be false"
        in result["rejected"]
    )
    assert (
        "sections.nonclaiming_boundaries.official_bhs_100_claimed must be false"
        in result["rejected"]
    )


def test_rejects_bad_tsa_url_self_signed_and_synthetic_rfc3161_proof() -> None:
    packet = _valid_packet()
    tsa = packet["sections"]["production_tsa_rfc3161_artifacts"]
    tsa["tsa_url"] = "http://localhost:3161"
    tsa["uses_public_or_enterprise_ca"] = False
    tsa["self_signed_tsa_chain"] = True
    tsa["synthetic_tsa_proof"] = True
    tsa["verification_result"] = "fake-verified"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "sections.production_tsa_rfc3161_artifacts.tsa_url must be HTTPS" in (
        result["rejected"]
    )
    assert "sections.production_tsa_rfc3161_artifacts.tsa_url must not be localhost" in (
        result["rejected"]
    )
    assert (
        "sections.production_tsa_rfc3161_artifacts."
        "uses_public_or_enterprise_ca must be true"
    ) in result["rejected"]
    assert (
        "sections.production_tsa_rfc3161_artifacts.self_signed_tsa_chain "
        "must be false"
    ) in result["rejected"]
    assert (
        "sections.production_tsa_rfc3161_artifacts.synthetic_tsa_proof must be false"
        in result["rejected"]
    )
    assert any("verification_result must be verified" in item for item in result["rejected"])


def test_rejects_stale_timestamp_and_mismatched_head_range_and_pr_head() -> None:
    packet = _valid_packet()
    stale_head = "c" * 40
    stale_range = f"{BASE_SHA}..{stale_head}"
    packet["captured_at"] = "2026-03-01T12:00:00Z"
    packet["acceptance_subject"]["current_commit"] = stale_head
    packet["acceptance_subject"]["reviewed_range"] = stale_range
    packet["sections"]["current_head_range_refs"]["current_commit_sha"] = stale_head
    packet["sections"]["current_head_range_refs"]["current_commit_range"] = stale_range
    packet["sections"]["pr_check_refs"]["pr_head_sha"] = stale_head
    packet["sections"]["manual_reviewed_score_linkage"][
        "reviewed_commit_sha"
    ] = stale_head
    packet["sections"]["manual_reviewed_score_linkage"][
        "reviewed_commit_range"
    ] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "captured_at is stale for PHASE-42 hold-release packets" in (
        result["rejected"]
    )
    assert "acceptance_subject.current_commit does not match current HEAD" in (
        result["rejected"]
    )
    assert "sections.current_head_range_refs.current_commit_sha is stale" in (
        result["rejected"]
    )
    assert "sections.pr_check_refs.pr_head_sha must match current HEAD" in (
        result["rejected"]
    )
    assert (
        "sections.manual_reviewed_score_linkage.reviewed_commit_range is stale"
        in result["rejected"]
    )


def test_rejects_invalid_hold_release_retention_and_disposition_shape() -> None:
    packet = _valid_packet()
    hold = packet["sections"]["legal_hold_release_refs"]
    hold["legal_hold_status"] = "active"
    hold["hold_release_status"] = "released"
    hold["no_unreviewed_hold_release"] = False
    retention = packet["sections"]["retention_policy_binding_refs"]
    retention["retention_class"] = "uncontrolled"
    retention["retention_period_days"] = 0
    retention["policy_approved"] = False
    storage = packet["sections"]["storage_disposition_proof_refs"]
    storage["retention_lock_enabled"] = False
    storage["disposition_execution_mode"] = "delete-now"
    storage["disposition_blocked_when_hold_active"] = False

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "sections.legal_hold_release_refs.legal_hold_status must be reviewed" in (
        result["rejected"]
    )
    assert "sections.legal_hold_release_refs.hold_release_status must be reviewed" in (
        result["rejected"]
    )
    assert "sections.legal_hold_release_refs.no_unreviewed_hold_release must be true" in (
        result["rejected"]
    )
    assert (
        "sections.retention_policy_binding_refs.retention_period_days must be positive"
        in result["rejected"]
    )
    assert "sections.retention_policy_binding_refs.policy_approved must be true" in (
        result["rejected"]
    )
    assert (
        "sections.storage_disposition_proof_refs.disposition_execution_mode "
        "must be reviewed"
    ) in result["rejected"]


def test_rejects_bad_digest_secret_like_key_and_self_review() -> None:
    packet = _valid_packet()
    packet["sections"]["production_tsa_rfc3161_artifacts"][
        "timestamp_token_digest"
    ] = "sha256:not-hex"
    packet["sections"]["manual_reviewed_score_linkage"]["reviewer_id"] = IMPLEMENTER_ID
    packet["sections"]["manual_reviewed_score_linkage"]["api_key"] = "redacted"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "sections.production_tsa_rfc3161_artifacts.timestamp_token_digest "
        "must be SHA-256 digest"
    ) in result["rejected"]
    assert (
        "sections.manual_reviewed_score_linkage.reviewer_id must differ "
        "from implementer_id"
    ) in result["rejected"]
    assert (
        "sections.manual_reviewed_score_linkage.api_key must not contain "
        "secret-like metadata"
    ) in result["rejected"]


def _validate(packet: dict) -> dict:
    return validate_phase42_legal_retention_hold_release_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        current_time=NOW,
    )


def _base_section(section_name: str, status: str, sha: str) -> dict:
    return {
        "slot_type": section_name,
        "status": status,
        "artifact_ref": f"evidence://phase42/{section_name}/artifact.json",
        "review_ref": f"review://phase42/{section_name}/review.json",
        "required_real_artifacts": [
            f"reviewed external PHASE-42 {section_name} artifact"
        ],
        "acceptance_checks": [
            "reviewed external artifact exists",
            "bound to current HEAD and range",
            f"digest:{sha}",
        ],
    }


def _valid_packet() -> dict:
    packet = {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "local_hold_release_acceptance_packet_shape_only",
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
        "captured_at": "2026-05-24T13:00:00Z",
        "freshness_checked_at": "2026-05-24T13:01:00Z",
        "sections": {
            "production_tsa_rfc3161_artifacts": _tsa_artifacts(),
            "legal_hold_release_refs": _legal_hold_release(),
            "retention_policy_binding_refs": _retention_policy_binding(),
            "storage_disposition_proof_refs": _storage_disposition(),
            "approval_refs": _approval_refs(),
            "current_head_range_refs": _current_head_range(),
            "aggregate_ledger_refs": _aggregate_ledger_refs(),
            "pr_check_refs": _pr_check_refs(),
            "manual_reviewed_score_linkage": _manual_score_linkage(),
            "nonclaiming_boundaries": _nonclaiming_boundaries(),
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "score_claimed": False,
            "production_evidence_claimed": False,
            "legal_approval_claimed": False,
            "official_bhs_100_claimed": False,
            "reject_template_as_evidence": True,
            "reject_score_100": True,
            "requires_current_head_range": True,
            "requires_pr_check_refs": True,
            "requires_manual_reviewed_score_linkage": True,
            "shape_only_validation": True,
        },
        "required_before_phase42_close": [
            "Attach real reviewed production TSA/RFC3161, legal hold release, "
            "retention, disposition, PR/check, ledger, and manual score artifacts."
        ],
    }
    return deepcopy(packet)


def _tsa_artifacts() -> dict:
    section = _base_section(
        "production_tsa_rfc3161_artifacts",
        "rfc3161-verified-reviewed",
        SHA256_A,
    )
    section.update(
        {
            "tsa_url": "https://tsa.example.com/rfc3161",
            "tsa_url_reviewed": True,
            "production_tsa_approved": True,
            "tsa_approval_ref": "approval://phase42/tsa",
            "tsa_legal_review_ref": "legal://phase42/tsa-review",
            "tsa_security_review_ref": "security://phase42/tsa-review",
            "rfc3161_profile_ref": "policy://phase42/rfc3161-sha256",
            "request_ref": "evidence://phase42/rfc3161/request.tsq",
            "request_digest": "sha256:" + SHA256_A,
            "response_ref": "evidence://phase42/rfc3161/response.tsr",
            "response_digest": "sha256:" + SHA256_B,
            "timestamp_token_ref": "evidence://phase42/rfc3161/token.tsr",
            "timestamp_token_digest": "sha256:" + SHA256_C,
            "message_digest": "sha256:" + SHA256_D,
            "verification_ref": "evidence://phase42/rfc3161/verification.json",
            "verification_digest": "sha256:" + SHA256_E,
            "verification_result": "verified",
            "verification_transcript_ref": "evidence://phase42/rfc3161/transcript.txt",
            "tsa_certificate_chain_ref": "evidence://phase42/rfc3161/chain.pem",
            "tsa_certificate_chain_digest": "sha256:" + SHA256_F,
            "certificate_chain_trust_store_ref": "trust-store://enterprise-tsa-roots",
            "uses_public_or_enterprise_ca": True,
            "self_signed_tsa_chain": False,
            "synthetic_tsa_proof": False,
            "requested_at": "2026-05-24T13:02:00Z",
            "responded_at": "2026-05-24T13:03:00Z",
            "verified_at": "2026-05-24T13:04:00Z",
        }
    )
    return section


def _legal_hold_release() -> dict:
    section = _base_section("legal_hold_release_refs", "hold-release-reviewed", SHA256_B)
    section.update(
        {
            "legal_hold_status_ref": "legal://phase42/hold-status",
            "legal_hold_review_ref": "review://phase42/hold-status-review",
            "legal_hold_status": "reviewed-none-active",
            "legal_hold_reviewed": True,
            "matter_ref": "legal-matter://phase42/none-active",
            "custodian_scope_ref": "tenant://phase42/evidence-bundles",
            "hold_release_ref": "legal://phase42/hold-release-decision",
            "hold_release_status": "no-active-hold",
            "hold_release_review_ref": "review://phase42/hold-release-review",
            "hold_release_reviewed": True,
            "release_authority_ref": "legal://phase42/release-authority",
            "release_authority_reviewed": True,
            "no_unreviewed_hold_release": True,
            "reviewed_at": "2026-05-24T13:05:00Z",
            "reviewed_by": "legal-hold-reviewer",
        }
    )
    return section


def _retention_policy_binding() -> dict:
    section = _base_section(
        "retention_policy_binding_refs",
        "retention-bound-reviewed",
        SHA256_C,
    )
    section.update(
        {
            "retention_policy_ref": "policy://phase42/retention-30d",
            "retention_policy_digest": "sha256:" + SHA256_C,
            "retention_policy_review_ref": "review://phase42/retention-policy",
            "retention_class": "hash-only",
            "retention_period_days": 30,
            "storage_policy_binding_ref": "object-lock://phase42/retention-binding",
            "evidence_retention_table_ref": (
                "docs/conventions/brutal-honesty-kit/v3.5/tables/"
                "evidence-retention.yaml"
            ),
            "policy_approved": True,
            "legal_reviewed": True,
            "security_reviewed": True,
            "reviewed_at": "2026-05-24T13:06:00Z",
            "reviewed_by": "retention-reviewer",
        }
    )
    return section


def _storage_disposition() -> dict:
    section = _base_section(
        "storage_disposition_proof_refs",
        "storage-disposition-reviewed",
        SHA256_D,
    )
    section.update(
        {
            "storage_backend_ref": "object-store://phase42/evidence",
            "storage_retention_proof_ref": "evidence://phase42/storage-retention",
            "storage_retention_proof_digest": "sha256:" + SHA256_D,
            "retention_lock_enabled": True,
            "retention_mode": "governance",
            "retention_until_at": "2026-06-24T13:00:00Z",
            "object_versioning_enabled": True,
            "disposition_runbook_ref": "runbook://phase42/disposition",
            "disposition_proof_ref": "evidence://phase42/disposition-proof",
            "disposition_proof_digest": "sha256:" + SHA256_E,
            "disposition_execution_mode": "dry-run-reviewed",
            "disposition_reviewed": True,
            "disposition_blocked_when_hold_active": True,
            "proof_review_ref": "review://phase42/storage-disposition",
            "proof_reviewed_at": "2026-05-24T13:07:00Z",
        }
    )
    return section


def _approval_refs() -> dict:
    section = _base_section("approval_refs", "reviewed-approved", SHA256_E)
    section.update(
        {
            "approval_status": "reviewed-approved",
            "legal_approved": True,
            "security_approved": True,
            "operator_approved": True,
            "legal_approval_ref": "legal://phase42/approval",
            "security_approval_ref": "security://phase42/approval",
            "operator_approval_ref": "operator://phase42/approval",
            "approved_at": "2026-05-24T13:08:00Z",
            "approved_by": "legal-security-operator-review-board",
            "approval_scope": (
                "production TSA, legal hold, retention, storage disposition, "
                "HEAD/range, aggregate, ledger, PR checks, and manual score"
            ),
        }
    )
    return section


def _current_head_range() -> dict:
    section = _base_section("current_head_range_refs", "current-reviewed", SHA256_F)
    section.update(
        {
            "current_commit_sha": HEAD_SHA,
            "current_commit_range": COMMIT_RANGE,
            "current_commit_ref": f"git://HEAD/{HEAD_SHA}",
            "current_range_ref": f"git://range/{COMMIT_RANGE}",
            "repository_remote_ref": "git://github.com/mattmre/EDC_TRANSLATION",
            "git_status_ref": "evidence://phase42/git-status.txt",
            "evidence_bundle_ref": "evidence://phase42/evidence-bundle.json",
            "evidence_bundle_digest": "sha256:" + SHA256_F,
            "range_includes_current_commit": True,
        }
    )
    return section


def _aggregate_ledger_refs() -> dict:
    section = _base_section("aggregate_ledger_refs", "ledger-reviewed", SHA256_G)
    section.update(
        {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_breakdown_digest": "sha256:" + SHA256_G,
            "aggregate_review_ref": "review://phase42/aggregate-breakdown",
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "bhs_ledger_digest": "sha256:" + SHA256_H,
            "ledger_delta_ref": "review://phase42/ledger-delta",
            "ledger_review_ref": "review://phase42/ledger-review",
            "scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-42",
            "aggregate_reviewed": True,
            "ledger_reviewed": True,
            "refs_bind_current_commit": True,
            "reviewed_at": "2026-05-24T13:09:00Z",
        }
    )
    return section


def _pr_check_refs() -> dict:
    section = _base_section("pr_check_refs", "checks-reviewed", SHA256_H)
    section.update(
        {
            "pr_ref": "https://github.com/mattmre/EDC_TRANSLATION/pull/42",
            "pr_head_sha": HEAD_SHA,
            "required_checks_ref": "ci://phase42/required-checks",
            "checks_digest": "sha256:" + SHA256_H,
            "ci_run_ref": "ci://phase42/run/1000",
            "check_suite_conclusion": "success",
            "checks_passed": True,
            "pr_review_ref": "review://phase42/pr-review",
            "reviewed_at": "2026-05-24T13:10:00Z",
        }
    )
    return section


def _manual_score_linkage() -> dict:
    section = _base_section("manual_reviewed_score_linkage", "manual-reviewed", SHA256_I)
    section.update(
        {
            "manual_score_ref": "review://phase42/manual-score",
            "manual_score_digest": "sha256:" + SHA256_I,
            "manual_score_review_ref": "review://phase42/manual-score-review",
            "manual_score_review_digest": "sha256:" + SHA256_A,
            "reviewed_local_score": 76,
            "score_ceiling": 76,
            "official_bhs_score": 0,
            "claimable_100": False,
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "reviewer_id": REVIEWER_ID,
            "independent_reviewer": True,
            "no_self_review": True,
            "reviewed_at": "2026-05-24T13:11:00Z",
        }
    )
    return section


def _nonclaiming_boundaries() -> dict:
    section = _base_section("nonclaiming_boundaries", "nonclaimable-reviewed", SHA256_A)
    section.update(
        {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "production_evidence_claimed": False,
            "legal_approval_claimed": False,
            "official_bhs_100_claimed": False,
            "shape_only_validation": True,
            "remaining_blockers_acknowledged": True,
            "statement": (
                "Local shape validation only; reviewed production evidence and "
                "manual scoring remain required."
            ),
        }
    )
    return section
