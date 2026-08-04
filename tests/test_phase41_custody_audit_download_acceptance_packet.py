from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from edc_translation.custody_audit_download_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    PHASE_ID,
    REQUIRED_CUSTODY_FAMILIES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase41_custody_audit_download_acceptance_packet_blockers,
    phase41_custody_audit_download_acceptance_packet_contract,
    phase41_custody_audit_download_acceptance_packet_summary,
    phase41_custody_audit_download_acceptance_packet_template,
    validate_phase41_custody_audit_download_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "custody-audit-download-acceptance-packet.template.json"
)
CURRENT_TIME = datetime(2026, 5, 24, 12, 0, tzinfo=timezone.utc)
BASE_COMMIT = "a" * 40
CURRENT_COMMIT = "b" * 40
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
SHA256_L = "c" * 64
SHA256_M = "d" * 64


def test_phase41_audit_download_contract_metadata_is_nonclaiming() -> None:
    contract = phase41_custody_audit_download_acceptance_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["local_shape_only"] is True
    assert contract["shells_out"] is False
    assert contract["contacts_object_storage"] is False
    assert contract["verifies_kms"] is False
    assert contract["authenticates_legal_hold"] is False
    assert contract["verifies_immutable_audit"] is False
    assert contract["verifies_authorized_downloads"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["required_custody_families"] == list(REQUIRED_CUSTODY_FAMILIES)
    assert "custody.download.denied" in contract["required_audit_events"]
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase41_custody_audit_download_acceptance_packet_blockers()
    )


def test_phase41_audit_download_template_file_and_helper_are_valid() -> None:
    file_result = validate_phase41_custody_audit_download_acceptance_packet(
        _template_payload()
    )
    helper_result = validate_phase41_custody_audit_download_acceptance_packet(
        phase41_custody_audit_download_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["validated_sections"] == list(REQUIRED_SECTIONS)
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase41_audit_download_rejects_template_when_packet_required() -> None:
    result = validate_phase41_custody_audit_download_acceptance_packet(
        _template_payload(),
        require_packet=True,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is False
    assert "template packets must not be accepted as evidence" in result["rejected"]


def test_phase41_audit_download_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase41_custody_audit_download_acceptance_packet(
        _synthetic_packet(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
        require_packet=True,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["helper_contacts_object_storage"] is False
    assert result["helper_verifies_kms"] is False
    assert result["helper_authenticates_legal_hold"] is False
    assert result["helper_verifies_immutable_audit"] is False
    assert result["helper_verifies_authorized_downloads"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase41_audit_download_rejects_stale_and_mismatched_commit() -> None:
    packet = _synthetic_packet()
    packet["captured_at"] = "2026-03-01T12:00:00Z"
    packet["freshness_checked_at"] = "2026-05-24T12:00:00Z"
    stale_commit = "c" * 40
    stale_range = f"{BASE_COMMIT}..{stale_commit}"
    packet["current_commit_sha"] = stale_commit
    packet["current_commit_range"] = stale_range
    packet["sections"]["current_head_range"]["current_commit_sha"] = stale_commit
    packet["sections"]["current_head_range"]["current_commit_range"] = stale_range
    packet["sections"]["independent_reviewer_approval"][
        "reviewed_commit_sha"
    ] = stale_commit
    packet["sections"]["independent_reviewer_approval"][
        "reviewed_commit_range"
    ] = stale_range
    packet["sections"]["pr_check_refs"]["pr_head_sha"] = stale_commit

    result = validate_phase41_custody_audit_download_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "captured_at is older than max packet age" in result["rejected"]
    assert "top_level.current_commit_sha does not match current revision" in result[
        "rejected"
    ]
    assert "top_level.current_commit_range does not match reviewed range" in result[
        "rejected"
    ]
    assert (
        "sections.current_head_range.current_commit_sha does not match "
        "current revision"
    ) in result["rejected"]
    assert (
        "sections.independent_reviewer_approval.current_commit_range does not match "
        "reviewed range"
    ) in result["rejected"]
    assert "sections.pr_check_refs.pr_head_sha does not match current HEAD" in result[
        "rejected"
    ]


def test_phase41_audit_download_rejects_missing_audit_events() -> None:
    packet = _synthetic_packet()
    packet["sections"]["immutable_audit_events"]["event_types_observed"] = [
        "custody.evidence.created"
    ]
    packet["sections"]["immutable_audit_events"]["immutable_audit_event_refs"].pop(
        "custody.download.denied"
    )
    packet["sections"]["immutable_audit_events"]["append_only"] = False

    result = validate_phase41_custody_audit_download_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "sections.immutable_audit_events.append_only must be true" in result[
        "rejected"
    ]
    assert any("event_types_observed missing" in item for item in result["rejected"])
    assert any(
        "immutable_audit_event_refs missing: custody.download.denied" in item
        for item in result["rejected"]
    )


def test_phase41_audit_download_rejects_download_and_denied_access_gaps() -> None:
    packet = _synthetic_packet()
    packet["sections"]["authorized_download_proof"]["required_scope"] = (
        "translation:read"
    )
    packet["sections"]["authorized_download_proof"]["signed_url_ttl_seconds"] = 3600
    packet["sections"]["authorized_download_proof"][
        "public_downloads_disabled"
    ] = False
    packet["sections"]["denied_access_proof"]["public_anonymous_denied"] = False
    packet["sections"]["denied_access_proof"]["wrong_tenant_denied"] = False

    result = validate_phase41_custody_audit_download_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert (
        "sections.authorized_download_proof.required_scope must include evidence:read"
        in result["rejected"]
    )
    assert (
        "sections.authorized_download_proof.signed_url_ttl_seconds must be 1..900"
        in result["rejected"]
    )
    assert (
        "sections.authorized_download_proof.public_downloads_disabled must be true"
        in result["rejected"]
    )
    assert (
        "sections.denied_access_proof.public_anonymous_denied must be true"
        in result["rejected"]
    )
    assert "sections.denied_access_proof.wrong_tenant_denied must be true" in result[
        "rejected"
    ]


def test_phase41_audit_download_rejects_public_local_and_mock_storage_refs() -> None:
    packet = _synthetic_packet()
    packet["sections"]["kms_private_storage_refs"]["provider"] = "mock"
    packet["sections"]["kms_private_storage_refs"]["bucket_or_container_ref"] = (
        "s3://public-edc-prod-evidence"
    )
    packet["sections"]["kms_private_storage_refs"]["bucket_public"] = True
    packet["sections"]["kms_private_storage_refs"]["kms_key_ref"] = (
        "file://local/key"
    )
    packet["sections"]["authorized_download_proof"]["download_surface_ref"] = (
        "http://127.0.0.1:8080/download"
    )
    packet["sections"]["object_checksum_version_refs"]["object_manifest_ref"] = (
        "<reviewed-object-manifest>"
    )

    result = validate_phase41_custody_audit_download_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert any("provider must be approved private object storage" in item for item in result["rejected"])
    assert any("bucket_or_container_ref must not be public" in item for item in result["rejected"])
    assert any("bucket_public must be false" in item for item in result["rejected"])
    assert any("kms_key_ref must not use local/mock/dev/file refs" in item for item in result["rejected"])
    assert any("download_surface_ref must not reference localhost" in item for item in result["rejected"])
    assert any("object_manifest_ref must reference a real reviewed" in item for item in result["rejected"])


def test_phase41_audit_download_rejects_missing_digests_and_weak_controls() -> None:
    packet = _synthetic_packet()
    packet["sections"]["object_checksum_version_refs"]["checksum_manifest_sha256"] = ""
    packet["sections"]["object_checksum_version_refs"]["checksum_algorithm"] = "md5"
    packet["sections"]["retention_lifecycle_refs"]["retention_days"] = 0
    packet["sections"]["retention_lifecycle_refs"][
        "legal_hold_overrides_lifecycle"
    ] = False
    packet["sections"]["command_transcripts_digests"]["transcript_sha256"] = "1234"
    packet["sections"]["command_transcripts_digests"]["commands_read_only"] = False

    result = validate_phase41_custody_audit_download_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert (
        "sections.object_checksum_version_refs.checksum_manifest_sha256"
        in result["missing"]
    )
    assert (
        "sections.object_checksum_version_refs.checksum_algorithm must be SHA-256"
        in result["rejected"]
    )
    assert (
        "sections.retention_lifecycle_refs.retention_days must be >= 1"
        in result["rejected"]
    )
    assert (
        "sections.retention_lifecycle_refs.legal_hold_overrides_lifecycle must be true"
        in result["rejected"]
    )
    assert any("transcript_sha256 must be SHA-256" in item for item in result["rejected"])
    assert (
        "sections.command_transcripts_digests.commands_read_only must be true"
        in result["rejected"]
    )


def test_phase41_audit_download_rejects_self_review_and_raw_secrets() -> None:
    packet = _synthetic_packet()
    review = packet["sections"]["independent_reviewer_approval"]
    review["reviewer_id"] = "same-person"
    review["submitter_id"] = "same-person"
    review["independent_reviewer"] = False
    review["reviewer_approval"] = False
    packet["sections"]["authorized_download_proof"]["download_audit_event_ref"] = (
        "REDACTED_TEST_MARKER"
    )
    packet["sections"]["kms_private_storage_refs"]["private_key_ref"] = (
        "evidence://phase41/kms/private-key"
    )

    result = validate_phase41_custody_audit_download_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert (
        "sections.independent_reviewer_approval.independent_reviewer must be true"
        in result["rejected"]
    )
    assert (
        "sections.independent_reviewer_approval.reviewer_approval must be true"
        in result["rejected"]
    )
    assert (
        "sections.independent_reviewer_approval.reviewer_id must not match submitter_id"
        in result["rejected"]
    )
    assert any("must not contain raw credentials or secrets" in item for item in result["rejected"])
    assert any("private_key_ref must not contain secret-like metadata" in item for item in result["rejected"])


def test_phase41_audit_download_rejects_score_100_overclaim() -> None:
    packet = _synthetic_packet()
    packet["evidence_status"] = "score100"
    packet["phase41_bhs_score"] = 100
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["production_or_live_evidence_claimed"] = True
    packet["sections"]["nonclaimable_boundaries"]["official_bhs_score"] = 100
    packet["sections"]["nonclaimable_boundaries"]["claimable_bhs_100"] = True
    packet["sections"]["nonclaimable_boundaries"][
        "custody_audit_download_acceptance_claimed"
    ] = True

    result = validate_phase41_custody_audit_download_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "evidence_status must be audit/download shape-only" in result["rejected"]
    assert "phase41_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in result[
        "rejected"
    ]
    assert "claimability_guardrails.claimable_100 must be false" in result[
        "rejected"
    ]
    assert (
        "claimability_guardrails.production_or_live_evidence_claimed must be false"
        in result["rejected"]
    )
    assert "sections.nonclaimable_boundaries.official_bhs_score must be 0" in result[
        "rejected"
    ]
    assert "sections.nonclaimable_boundaries.claimable_bhs_100 must be false" in result[
        "rejected"
    ]
    assert (
        "sections.nonclaimable_boundaries.custody_audit_download_acceptance_claimed "
        "must be false"
    ) in result["rejected"]


def test_phase41_audit_download_summary_remains_nonclaiming() -> None:
    summary = phase41_custody_audit_download_acceptance_packet_summary(
        _synthetic_packet(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "audit_download_packet_shape_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["local_shape_only"] is True
    assert summary["remaining_blockers_for_bhs_100"] == (
        phase41_custody_audit_download_acceptance_packet_blockers()
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def _synthetic_packet() -> dict:
    return deepcopy(
        {
            "artifact_type": PACKET_ARTIFACT_TYPE,
            "schema_version": PACKET_SCHEMA_VERSION,
            "phase_id": PHASE_ID,
            "template_only": False,
            "evidence_status": (
                "synthetic_custody_audit_download_acceptance_shape_only"
            ),
            "brutal_honesty_kit": {
                "name": "Brutal Honesty Kit",
                "version": "3.7.1",
            },
            "environment": "production",
            "current_commit_sha": CURRENT_COMMIT,
            "current_commit_range": CURRENT_RANGE,
            "captured_at": "2026-05-24T12:00:00Z",
            "freshness_checked_at": "2026-05-24T12:00:00Z",
            "custody_families": list(REQUIRED_CUSTODY_FAMILIES),
            "sections": {
                "immutable_audit_events": _immutable_audit_events(),
                "legal_hold_refs": _legal_hold_refs(),
                "authorized_download_proof": _authorized_download_proof(),
                "denied_access_proof": _denied_access_proof(),
                "object_checksum_version_refs": _object_checksum_version_refs(),
                "kms_private_storage_refs": _kms_private_storage_refs(),
                "retention_lifecycle_refs": _retention_lifecycle_refs(),
                "custody_chain_refs": _custody_chain_refs(),
                "command_transcripts_digests": _command_transcripts_digests(),
                "aggregate_ledger_refs": _aggregate_ledger_refs(),
                "pr_check_refs": _pr_check_refs(),
                "current_head_range": _current_head_range(),
                "independent_reviewer_approval": _independent_reviewer_approval(),
                "nonclaimable_boundaries": _nonclaimable_boundaries(),
            },
            "claimability_guardrails": _claimability_guardrails(),
            "remaining_blockers": (
                phase41_custody_audit_download_acceptance_packet_blockers()
            ),
        }
    )


def _base_section(slot_type: str, status: str) -> dict:
    return {
        "slot_type": slot_type,
        "status": status,
        "artifact_ref": f"evidence://phase41/{slot_type}/artifact.json",
        "review_ref": f"review://phase41/{slot_type}/review.json",
        "required_real_artifacts": [f"reviewed PHASE-41 {slot_type} evidence"],
        "acceptance_checks": [
            "external artifact exists",
            "artifact is bound to current commit",
            "artifact is independently reviewed",
        ],
    }


def _immutable_audit_events() -> dict:
    section = _base_section("immutable_audit_events", "audit-reviewed")
    events = [
        "custody.evidence.created",
        "custody.legal_hold.updated",
        "custody.download.allowed",
        "custody.download.denied",
    ]
    section.update(
        {
            "audit_store_ref": "audit://phase41/immutable-chain",
            "audit_chain_head_sha256": SHA256_A,
            "audit_event_log_ref": "audit://phase41/event-log",
            "audit_event_log_sha256": SHA256_B,
            "immutable_audit_event_refs": {
                event: f"audit://phase41/events/{event}" for event in events
            },
            "event_types_required": events,
            "event_types_observed": events,
            "append_only": True,
            "tamper_evident_chain": True,
            "timestamp_authority_ref": "tsa://phase41/approved-clock",
            "audit_retention_ref": "policy://phase41/audit-retention",
            "audit_reviewed": True,
        }
    )
    return section


def _legal_hold_refs() -> dict:
    section = _base_section("legal_hold_refs", "hold-reviewed")
    section.update(
        {
            "legal_hold_policy_ref": "legal://phase41/hold-policy",
            "legal_hold_state_ref": "legal://phase41/hold-state",
            "legal_hold_state_sha256": SHA256_C,
            "legal_matter_ref": "legal://phase41/matter",
            "active_hold_count": 1,
            "retention_override_verified": True,
            "release_requires_legal_approval": True,
            "legal_approval_ref": "legal://phase41/release-approval",
            "legal_reviewed": True,
        }
    )
    return section


def _authorized_download_proof() -> dict:
    section = _base_section("authorized_download_proof", "download-reviewed")
    section.update(
        {
            "download_surface_ref": "api://phase41/evidence-download",
            "auth_provider_ref": "oidc://phase41/approved-idp",
            "authorized_principal_ref": "principal://phase41/evidence-reader",
            "required_scope": "evidence:read",
            "authorized_download_proof_ref": "evidence://phase41/download/allowed",
            "authorized_download_proof_sha256": SHA256_D,
            "tenant_isolation_verified": True,
            "public_downloads_disabled": True,
            "signed_url_ttl_seconds": 300,
            "download_audit_event_ref": "audit://phase41/download-allowed",
            "download_reviewed": True,
        }
    )
    return section


def _denied_access_proof() -> dict:
    section = _base_section("denied_access_proof", "denied-reviewed")
    section.update(
        {
            "denied_principal_ref": "principal://phase41/wrong-tenant",
            "denied_access_proof_ref": "evidence://phase41/download/denied",
            "denied_access_proof_sha256": SHA256_E,
            "denied_audit_event_ref": "audit://phase41/download-denied",
            "denied_reason_ref": "policy://phase41/denied-reason",
            "public_anonymous_denied": True,
            "wrong_tenant_denied": True,
            "denied_reviewed": True,
        }
    )
    return section


def _object_checksum_version_refs() -> dict:
    section = _base_section("object_checksum_version_refs", "object-reviewed")
    section.update(
        {
            "object_storage_ref": "s3://edc-prod-evidence/custody/object.json",
            "object_version_ref": "s3://edc-prod-evidence/custody/object.json?version=2",
            "object_version_id_ref": "s3-version://phase41/object/2",
            "checksum_algorithm": "SHA-256",
            "checksum_manifest_ref": "evidence://phase41/checksum/manifest.json",
            "checksum_manifest_sha256": SHA256_F,
            "object_manifest_ref": "evidence://phase41/object/manifest.json",
            "object_manifest_sha256": SHA256_G,
            "object_versioning_enabled": True,
            "object_lock_ref": "evidence://phase41/object-lock/config.json",
            "checksum_reviewed": True,
        }
    )
    return section


def _kms_private_storage_refs() -> dict:
    section = _base_section("kms_private_storage_refs", "kms-reviewed")
    section.update(
        {
            "provider": "aws-s3-object-lock",
            "bucket_or_container_ref": "s3://edc-prod-evidence/custody",
            "storage_account_ref": "aws://accounts/prod-evidence",
            "kms_key_ref": "kms://phase41/prod-evidence-key",
            "kms_policy_ref": "evidence://phase41/kms/policy.json",
            "kms_policy_sha256": SHA256_H,
            "encryption_algorithm": "aws:kms",
            "private_network_ref": "network://phase41/private-endpoint",
            "public_access_blocked": True,
            "bucket_public": False,
            "storage_reviewed": True,
        }
    )
    return section


def _retention_lifecycle_refs() -> dict:
    section = _base_section("retention_lifecycle_refs", "lifecycle-reviewed")
    section.update(
        {
            "retention_policy_ref": "policy://phase41/retention",
            "retention_policy_sha256": SHA256_I,
            "lifecycle_policy_ref": "policy://phase41/lifecycle",
            "lifecycle_policy_sha256": SHA256_J,
            "retention_days": 365,
            "legal_hold_overrides_lifecycle": True,
            "deletion_blocked_under_hold": True,
            "lifecycle_reviewed": True,
        }
    )
    return section


def _custody_chain_refs() -> dict:
    section = _base_section("custody_chain_refs", "chain-reviewed")
    section.update(
        {
            "custody_chain_head_ref": "custody://phase41/chain-head",
            "custody_chain_head_sha256": SHA256_K,
            "source_bundle_sha256_ref": "evidence://phase41/source-bundle.sha256",
            "translation_bundle_sha256_ref": (
                "evidence://phase41/translation-bundle.sha256"
            ),
            "artifact_manifest_ref": "evidence://phase41/artifact-manifest.json",
            "artifact_manifest_sha256": SHA256_L,
            "model_provenance_ref": "evidence://phase41/model-provenance.json",
            "canonical_hash_verification_ref": "evidence://phase41/canonical-hash",
            "chain_reviewed": True,
        }
    )
    return section


def _command_transcripts_digests() -> dict:
    section = _base_section("command_transcripts_digests", "commands-reviewed")
    section.update(
        {
            "commands_ref": "evidence://phase41/commands.json",
            "commands_sha256": SHA256_M,
            "transcript_ref": "evidence://phase41/transcript.txt",
            "transcript_sha256": SHA256_A,
            "command_digest_manifest_ref": "evidence://phase41/command-digests.json",
            "command_digest_manifest_sha256": SHA256_B,
            "command_exit_codes_ref": "evidence://phase41/exit-codes.json",
            "commands_read_only": True,
            "transcript_reviewed": True,
        }
    )
    return section


def _aggregate_ledger_refs() -> dict:
    section = _base_section("aggregate_ledger_refs", "ledger-reviewed")
    section.update(
        {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA256_C,
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "bhs_ledger_sha256": SHA256_D,
            "ledger_entry_ref": "ledger://phase41/audit-download",
            "refs_bind_current_commit": True,
            "aggregate_reviewed": True,
            "ledger_reviewed": True,
        }
    )
    return section


def _pr_check_refs() -> dict:
    section = _base_section("pr_check_refs", "checks-reviewed")
    section.update(
        {
            "pr_ref": "https://github.com/mattmre/EDC_TRANSLATION/pull/41",
            "pr_head_sha": CURRENT_COMMIT,
            "required_checks_ref": "ci://phase41/required-checks",
            "checks_sha256": SHA256_E,
            "checks_passed": True,
            "checks_reviewed": True,
            "pr_review_ref": "review://phase41/pr-review",
        }
    )
    return section


def _current_head_range() -> dict:
    section = _base_section("current_head_range", "current-reviewed")
    section.update(
        {
            "current_commit_sha": CURRENT_COMMIT,
            "current_commit_range": CURRENT_RANGE,
            "binding_ref": "evidence://phase41/current-binding.json",
            "binding_sha256": SHA256_F,
            "range_includes_current_commit": True,
            "git_status_ref": "evidence://phase41/git-status.txt",
            "repository_remote_ref": "git://github.com/mattmre/EDC_TRANSLATION",
        }
    )
    return section


def _independent_reviewer_approval() -> dict:
    section = _base_section("independent_reviewer_approval", "manual-reviewed")
    section.update(
        {
            "reviewer_id": "independent-phase41-reviewer",
            "submitter_id": "phase41-worker",
            "independent_reviewer": True,
            "no_self_review": True,
            "reviewer_approval": True,
            "reviewed_commit_sha": CURRENT_COMMIT,
            "reviewed_commit_range": CURRENT_RANGE,
            "manual_review_ref": "review://phase41/manual-review",
            "manual_review_sha256": SHA256_G,
            "score_artifact_ref": "review://phase41/manual-score",
            "score_artifact_sha256": SHA256_H,
            "blockers_acknowledged": True,
            "disproof_attempt_summary": (
                "Reviewer attempted to disprove audit/download custody closure "
                "against all required PHASE-41 proof families."
            ),
        }
    )
    return section


def _nonclaimable_boundaries() -> dict:
    section = _base_section("nonclaimable_boundaries", "nonclaimable-reviewed")
    section.update(
        {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "phase41_claimable_100": False,
            "production_or_live_evidence_claimed": False,
            "custody_audit_download_acceptance_claimed": False,
            "manual_review_claimed": False,
            "shape_only_validation": True,
            "remaining_blockers_acknowledged": True,
            "statement": "Local shape validation only; no official BHS credit.",
        }
    )
    return section


def _claimability_guardrails() -> dict:
    return {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase41_claimable_100": False,
        "production_or_live_evidence_claimed": False,
        "custody_audit_download_acceptance_claimed": False,
        "helper_contacts_object_storage": False,
        "helper_verifies_kms": False,
        "helper_authenticates_legal_hold": False,
        "helper_verifies_immutable_audit": False,
        "helper_verifies_authorized_downloads": False,
        "manual_review_claimed": False,
        "local_shape_only": True,
        "requires_real_audit_download_proof": True,
        "requires_real_object_storage_proof": True,
        "requires_manual_review_artifact": True,
        "reject_template_as_evidence": True,
        "reject_placeholders_as_evidence": True,
    }
