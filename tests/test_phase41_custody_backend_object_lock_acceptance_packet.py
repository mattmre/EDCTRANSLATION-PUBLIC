from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from edc_translation.custody_backend_object_lock_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    PHASE_ID,
    REQUIRED_CUSTODY_FAMILIES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase41_custody_backend_object_lock_acceptance_packet,
    load_phase41_custody_backend_object_lock_acceptance_packet_template,
    phase41_custody_backend_object_lock_acceptance_packet_blockers,
    phase41_custody_backend_object_lock_acceptance_packet_contract,
    phase41_custody_backend_object_lock_acceptance_packet_summary,
    phase41_custody_backend_object_lock_acceptance_packet_template,
    validate_phase41_custody_backend_object_lock_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "custody-backend-object-lock-acceptance-packet.template.json"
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


def test_phase41_object_lock_contract_metadata_is_nonclaiming() -> None:
    contract = phase41_custody_backend_object_lock_acceptance_packet_contract()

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
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["required_custody_families"] == list(REQUIRED_CUSTODY_FAMILIES)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase41_custody_backend_object_lock_acceptance_packet_blockers()
    )


def test_phase41_object_lock_template_file_and_helper_are_valid() -> None:
    file_result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        _template_payload()
    )
    helper_result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        phase41_custody_backend_object_lock_acceptance_packet_template()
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


def test_phase41_object_lock_template_loader_round_trips_checked_in_file() -> None:
    result = load_phase41_custody_backend_object_lock_acceptance_packet_template(
        TEMPLATE_PATH
    )

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase41_object_lock_packet_loader_round_trips_supplied_packet(tmp_path) -> None:
    packet_path = tmp_path / "phase41-object-lock-packet.json"
    packet_path.write_text(
        json.dumps(_synthetic_packet()),
        encoding="utf-8",
    )

    result = load_phase41_custody_backend_object_lock_acceptance_packet(
        packet_path,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase41_object_lock_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        _synthetic_packet(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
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


def test_phase41_object_lock_rejects_stale_and_mismatched_commit() -> None:
    packet = _synthetic_packet()
    packet["captured_at"] = "2026-03-01T12:00:00Z"
    packet["freshness_checked_at"] = "2026-05-24T12:00:00Z"
    stale_commit = "c" * 40
    stale_range = f"{BASE_COMMIT}..{stale_commit}"
    packet["current_commit_sha"] = stale_commit
    packet["current_commit_range"] = stale_range
    packet["sections"]["current_commit_range"]["current_commit_sha"] = stale_commit
    packet["sections"]["current_commit_range"]["current_commit_range"] = stale_range
    packet["sections"]["manual_review_artifact"]["reviewed_commit_sha"] = stale_commit
    packet["sections"]["manual_review_artifact"]["reviewed_commit_range"] = stale_range
    packet["sections"]["pr_check_refs"]["pr_head_sha"] = stale_commit

    result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "captured_at is stale for PHASE-41 object-lock packet" in result["rejected"]
    assert "top_level.current_commit_sha does not match current revision" in result[
        "rejected"
    ]
    assert "top_level.current_commit_range does not match reviewed range" in result[
        "rejected"
    ]
    assert (
        "sections.current_commit_range.current_commit_sha does not match "
        "current revision"
    ) in result["rejected"]
    assert (
        "sections.manual_review_artifact.current_commit_range does not match "
        "reviewed range"
    ) in result["rejected"]
    assert "sections.pr_check_refs.pr_head_sha does not match current HEAD" in result[
        "rejected"
    ]


def test_phase41_object_lock_rejects_placeholder_local_and_mock_proof() -> None:
    packet = _synthetic_packet()
    packet["sections"]["production_object_storage"]["provider"] = "mock"
    packet["sections"]["production_object_storage"]["bucket_or_container_ref"] = (
        "file://local-custody-bucket"
    )
    packet["sections"]["production_object_storage"]["object_storage_proof_ref"] = (
        "<reviewed-storage-proof>"
    )
    packet["sections"]["versioning_object_lock"]["object_lock_config_ref"] = (
        "template://phase41/object-lock"
    )
    packet["sections"]["authorized_download"]["download_surface_ref"] = (
        "http://127.0.0.1:8080/download"
    )

    result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert any("provider must be production object storage" in item for item in result["rejected"])
    assert any("bucket_or_container_ref must not use local/mock/dev/file refs" in item for item in result["rejected"])
    assert any("object_storage_proof_ref must reference a real reviewed" in item for item in result["rejected"])
    assert any("object_lock_config_ref must reference a real reviewed" in item for item in result["rejected"])
    assert any("download_surface_ref must not reference localhost" in item for item in result["rejected"])


def test_phase41_object_lock_rejects_missing_custody_families() -> None:
    packet = _synthetic_packet()
    packet["custody_families"].remove("legal_hold")
    del packet["sections"]["legal_hold"]

    result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert result["missing_custody_families"] == ["legal_hold"]
    assert "custody_families.legal_hold" in result["missing"]
    assert "sections.legal_hold" in result["missing"]


def test_phase41_object_lock_rejects_invalid_object_lock_retention_checksum() -> None:
    packet = _synthetic_packet()
    lock = packet["sections"]["versioning_object_lock"]
    lock["object_versioning_enabled"] = False
    lock["object_lock_enabled"] = False
    lock["object_lock_mode"] = "none"
    lock["retention_mode"] = "mutable"
    lock["retention_days"] = 0
    lock["retention_until"] = "2026-01-01T00:00:00Z"
    lifecycle = packet["sections"]["checksum_lifecycle_policy"]
    lifecycle["checksum_algorithm"] = "md5"
    lifecycle["lifecycle_retention_days"] = 0
    lifecycle["lifecycle_delete_blocked_under_hold"] = False

    result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert (
        "sections.versioning_object_lock.object_versioning_enabled must be true"
        in result["rejected"]
    )
    assert (
        "sections.versioning_object_lock.object_lock_enabled must be true"
        in result["rejected"]
    )
    assert "sections.versioning_object_lock.object_lock_mode is invalid" in result[
        "rejected"
    ]
    assert "sections.versioning_object_lock.retention_mode is invalid" in result[
        "rejected"
    ]
    assert "sections.versioning_object_lock.retention_days must be >= 1" in result[
        "rejected"
    ]
    assert (
        "sections.versioning_object_lock.retention_until must be in the future"
        in result["rejected"]
    )
    assert (
        "sections.checksum_lifecycle_policy.checksum_algorithm must be SHA-256"
        in result["rejected"]
    )
    assert (
        "sections.checksum_lifecycle_policy.lifecycle_retention_days must be >= 1"
        in result["rejected"]
    )


def test_phase41_object_lock_rejects_missing_audit_download_and_legal_proof() -> None:
    packet = _synthetic_packet()
    packet["sections"]["immutable_audit"]["event_types_recorded"] = [
        "custody.object.created"
    ]
    packet["sections"]["immutable_audit"]["append_only"] = False
    packet["sections"]["legal_hold"]["retention_override_verified"] = False
    packet["sections"]["legal_hold"]["release_requires_legal_approval"] = False
    packet["sections"]["authorized_download"]["required_scope"] = "translation:read"
    packet["sections"]["authorized_download"]["signed_url_ttl_seconds"] = 3600
    packet["sections"]["authorized_download"]["public_downloads_disabled"] = False

    result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "sections.immutable_audit.append_only must be true" in result["rejected"]
    assert any("event_types_recorded missing" in item for item in result["rejected"])
    assert "sections.legal_hold.retention_override_verified must be true" in result[
        "rejected"
    ]
    assert (
        "sections.legal_hold.release_requires_legal_approval must be true"
        in result["rejected"]
    )
    assert (
        "sections.authorized_download.required_scope must include evidence:read"
        in result["rejected"]
    )
    assert (
        "sections.authorized_download.signed_url_ttl_seconds must be 1..900"
        in result["rejected"]
    )
    assert (
        "sections.authorized_download.public_downloads_disabled must be true"
        in result["rejected"]
    )


def test_phase41_object_lock_rejects_score_100_overclaim() -> None:
    packet = _synthetic_packet()
    packet["evidence_status"] = "score100"
    packet["phase41_bhs_score"] = 100
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["production_or_live_evidence_claimed"] = True
    packet["sections"]["nonclaimable_boundaries"]["official_bhs_score"] = 100
    packet["sections"]["nonclaimable_boundaries"]["claimable_bhs_100"] = True
    packet["sections"]["nonclaimable_boundaries"][
        "object_lock_acceptance_claimed"
    ] = True

    result = validate_phase41_custody_backend_object_lock_acceptance_packet(
        packet,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "evidence_status must be object-lock shape-only" in result["rejected"]
    assert "phase41_bhs_score must not be 100" in result["rejected"]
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
        "sections.nonclaimable_boundaries.object_lock_acceptance_claimed must be false"
        in result["rejected"]
    )


def test_phase41_object_lock_summary_remains_nonclaiming() -> None:
    summary = phase41_custody_backend_object_lock_acceptance_packet_summary(
        _synthetic_packet(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "object_lock_packet_shape_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["local_shape_only"] is True
    assert summary["remaining_blockers_for_bhs_100"] == (
        phase41_custody_backend_object_lock_acceptance_packet_blockers()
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
            "evidence_status": "synthetic_custody_object_lock_acceptance_shape_only",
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
                "production_object_storage": _production_object_storage(),
                "versioning_object_lock": _versioning_object_lock(),
                "kms_private_access": _kms_private_access(),
                "checksum_lifecycle_policy": _checksum_lifecycle_policy(),
                "immutable_audit": _immutable_audit(),
                "legal_hold": _legal_hold(),
                "authorized_download": _authorized_download(),
                "aggregate_ledger_refs": _aggregate_ledger_refs(),
                "pr_check_refs": _pr_check_refs(),
                "current_commit_range": _current_commit_range(),
                "manual_review_artifact": _manual_review_artifact(),
                "nonclaimable_boundaries": _nonclaimable_boundaries(),
            },
            "claimability_guardrails": _claimability_guardrails(),
            "remaining_blockers": (
                phase41_custody_backend_object_lock_acceptance_packet_blockers()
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


def _production_object_storage() -> dict:
    section = _base_section("production_object_storage", "storage-reviewed")
    section.update(
        {
            "provider": "aws-s3-object-lock",
            "bucket_or_container_ref": "s3://edc-prod-evidence/custody",
            "storage_account_ref": "aws://accounts/prod-evidence",
            "region_or_residency": "us-east-1 approved",
            "production_account_ref": "aws://accounts/prod",
            "object_storage_proof_ref": "evidence://phase41/storage/proof.json",
            "object_storage_proof_sha256": SHA256_A,
            "production_storage_reviewed": True,
            "object_storage_private": True,
            "approved_storage_backend": True,
        }
    )
    return section


def _versioning_object_lock() -> dict:
    section = _base_section("versioning_object_lock", "locked-reviewed")
    section.update(
        {
            "object_versioning_enabled": True,
            "object_lock_enabled": True,
            "object_lock_mode": "compliance",
            "retention_mode": "compliance",
            "retention_until": "2027-05-24T12:00:00Z",
            "retention_days": 365,
            "object_lock_config_ref": "evidence://phase41/object-lock/config.json",
            "object_lock_config_sha256": SHA256_B,
            "versioning_proof_ref": "evidence://phase41/object-lock/versioning.json",
            "lock_reviewed": True,
        }
    )
    return section


def _kms_private_access() -> dict:
    section = _base_section("kms_private_access", "kms-reviewed")
    section.update(
        {
            "kms_key_ref": "kms://phase41/prod-evidence-key",
            "kms_key_policy_ref": "evidence://phase41/kms/policy.json",
            "kms_key_policy_sha256": SHA256_C,
            "encryption_algorithm": "aws:kms",
            "bucket_public_access_blocked": True,
            "private_network_access_only": True,
            "iam_policy_ref": "evidence://phase41/iam/private-access.json",
            "iam_policy_sha256": SHA256_D,
            "kms_reviewed": True,
            "access_reviewed": True,
        }
    )
    return section


def _checksum_lifecycle_policy() -> dict:
    section = _base_section("checksum_lifecycle_policy", "lifecycle-reviewed")
    section.update(
        {
            "checksum_algorithm": "SHA-256",
            "checksum_manifest_ref": "evidence://phase41/checksum/manifest.json",
            "checksum_manifest_sha256": SHA256_E,
            "lifecycle_policy_ref": "evidence://phase41/lifecycle/policy.json",
            "lifecycle_policy_sha256": SHA256_F,
            "lifecycle_retention_days": 365,
            "lifecycle_delete_blocked_under_hold": True,
            "lifecycle_reviewed": True,
            "checksum_reviewed": True,
        }
    )
    return section


def _immutable_audit() -> dict:
    section = _base_section("immutable_audit", "audit-reviewed")
    events = [
        "custody.object.created",
        "custody.object.locked",
        "custody.legal_hold.updated",
        "custody.download.allowed",
        "custody.download.denied",
    ]
    section.update(
        {
            "audit_store_ref": "audit://phase41/immutable-chain",
            "audit_chain_head_sha256": SHA256_G,
            "append_only": True,
            "tamper_evident_chain": True,
            "timestamp_source_ref": "tsa://phase41/approved-clock",
            "required_event_types": events,
            "event_types_recorded": events,
            "denied_event_ref": "audit://phase41/download-denied",
            "audit_retention_ref": "policy://phase41/audit-retention",
            "audit_reviewed": True,
        }
    )
    return section


def _legal_hold() -> dict:
    section = _base_section("legal_hold", "hold-reviewed")
    section.update(
        {
            "legal_hold_policy_ref": "legal://phase41/hold-policy",
            "hold_status": "reviewed-none-active",
            "active_hold_count": 0,
            "legal_hold_proof_ref": "legal://phase41/hold-proof",
            "legal_hold_proof_sha256": SHA256_H,
            "retention_override_verified": True,
            "release_requires_legal_approval": True,
            "legal_approval_ref": "legal://phase41/release-approval",
            "legal_reviewed": True,
        }
    )
    return section


def _authorized_download() -> dict:
    section = _base_section("authorized_download", "download-reviewed")
    section.update(
        {
            "download_surface_ref": "api://phase41/evidence-download",
            "auth_provider_ref": "oidc://phase41/approved-idp",
            "required_scope": "evidence:read",
            "tenant_isolation_verified": True,
            "public_downloads_disabled": True,
            "signed_url_ttl_seconds": 300,
            "authorized_download_proof_ref": "evidence://phase41/download/allowed",
            "denied_download_proof_ref": "evidence://phase41/download/denied",
            "download_audit_event_recorded": True,
            "legal_hold_download_policy_ref": "legal://phase41/download-policy",
            "download_reviewed": True,
        }
    )
    return section


def _aggregate_ledger_refs() -> dict:
    section = _base_section("aggregate_ledger_refs", "ledger-reviewed")
    section.update(
        {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA256_I,
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "bhs_ledger_sha256": SHA256_J,
            "ledger_entry_ref": "ledger://phase41/object-lock",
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
            "checks_sha256": SHA256_K,
            "checks_passed": True,
            "checks_reviewed": True,
            "pr_review_ref": "review://phase41/pr-review",
        }
    )
    return section


def _current_commit_range() -> dict:
    section = _base_section("current_commit_range", "current-reviewed")
    section.update(
        {
            "current_commit_sha": CURRENT_COMMIT,
            "current_commit_range": CURRENT_RANGE,
            "binding_ref": "evidence://phase41/current-binding.json",
            "binding_sha256": SHA256_L,
            "range_includes_current_commit": True,
            "git_status_ref": "evidence://phase41/git-status.txt",
            "repository_remote_ref": "git://github.com/mattmre/EDC_TRANSLATION",
        }
    )
    return section


def _manual_review_artifact() -> dict:
    section = _base_section("manual_review_artifact", "manual-reviewed")
    section.update(
        {
            "reviewer_id": "independent-phase41-reviewer",
            "independent_reviewer": True,
            "no_self_review": True,
            "reviewed_commit_sha": CURRENT_COMMIT,
            "reviewed_commit_range": CURRENT_RANGE,
            "manual_review_ref": "review://phase41/manual-review",
            "manual_review_sha256": SHA256_M,
            "score_artifact_ref": "review://phase41/manual-score",
            "score_artifact_sha256": SHA256_A,
            "blockers_acknowledged": True,
            "disproof_attempt_summary": (
                "Reviewer attempted to disprove object-lock custody closure "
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
            "object_lock_acceptance_claimed": False,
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
        "object_lock_acceptance_claimed": False,
        "helper_contacts_object_storage": False,
        "helper_verifies_kms": False,
        "helper_authenticates_legal_hold": False,
        "helper_verifies_immutable_audit": False,
        "helper_verifies_authorized_downloads": False,
        "manual_review_claimed": False,
        "local_shape_only": True,
        "requires_real_object_storage_proof": True,
        "requires_manual_review_artifact": True,
        "reject_template_as_evidence": True,
        "reject_placeholders_as_evidence": True,
    }
