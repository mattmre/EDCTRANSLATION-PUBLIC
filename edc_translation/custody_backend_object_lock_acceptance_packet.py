"""PHASE-41 custody backend object-lock acceptance packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-41 custody object-lock acceptance packets. It does not contact object
storage, verify KMS, authenticate legal holds, inspect audit stores, check PRs,
authenticate reviewers, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-41"
TEMPLATE_ARTIFACT_TYPE = (
    "phase41_custody_backend_object_lock_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase41_custody_backend_object_lock_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase41.custody_backend_object_lock_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase41.custody_backend_object_lock_acceptance_packet.v1"
)
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_custody_object_lock_acceptance_shape_only",
        "synthetic_custody_object_lock_acceptance_shape_only",
    }
)
MAX_PACKET_AGE_DAYS = 30

REQUIRED_CUSTODY_FAMILIES = (
    "production_object_storage",
    "versioning_object_lock",
    "kms_private_access",
    "checksum_lifecycle_policy",
    "immutable_audit",
    "legal_hold",
    "authorized_download",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "current_commit_range",
    "manual_review_artifact",
)
REQUIRED_SECTIONS = (
    *REQUIRED_CUSTODY_FAMILIES,
    "nonclaimable_boundaries",
)
REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "environment",
    "current_commit_sha",
    "current_commit_range",
    "captured_at",
    "freshness_checked_at",
    "custody_families",
    "sections",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_COMMON_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "review_ref",
    "required_real_artifacts",
    "acceptance_checks",
)
SECTION_REQUIRED_FIELDS = {
    "production_object_storage": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "provider",
        "bucket_or_container_ref",
        "storage_account_ref",
        "region_or_residency",
        "production_account_ref",
        "object_storage_proof_ref",
        "object_storage_proof_sha256",
        "production_storage_reviewed",
        "object_storage_private",
        "approved_storage_backend",
    ),
    "versioning_object_lock": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "object_versioning_enabled",
        "object_lock_enabled",
        "object_lock_mode",
        "retention_mode",
        "retention_until",
        "retention_days",
        "object_lock_config_ref",
        "object_lock_config_sha256",
        "versioning_proof_ref",
        "lock_reviewed",
    ),
    "kms_private_access": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "kms_key_ref",
        "kms_key_policy_ref",
        "kms_key_policy_sha256",
        "encryption_algorithm",
        "bucket_public_access_blocked",
        "private_network_access_only",
        "iam_policy_ref",
        "iam_policy_sha256",
        "kms_reviewed",
        "access_reviewed",
    ),
    "checksum_lifecycle_policy": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "checksum_algorithm",
        "checksum_manifest_ref",
        "checksum_manifest_sha256",
        "lifecycle_policy_ref",
        "lifecycle_policy_sha256",
        "lifecycle_retention_days",
        "lifecycle_delete_blocked_under_hold",
        "lifecycle_reviewed",
        "checksum_reviewed",
    ),
    "immutable_audit": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "audit_store_ref",
        "audit_chain_head_sha256",
        "append_only",
        "tamper_evident_chain",
        "timestamp_source_ref",
        "required_event_types",
        "event_types_recorded",
        "denied_event_ref",
        "audit_retention_ref",
        "audit_reviewed",
    ),
    "legal_hold": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "legal_hold_policy_ref",
        "hold_status",
        "active_hold_count",
        "legal_hold_proof_ref",
        "legal_hold_proof_sha256",
        "retention_override_verified",
        "release_requires_legal_approval",
        "legal_approval_ref",
        "legal_reviewed",
    ),
    "authorized_download": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "download_surface_ref",
        "auth_provider_ref",
        "required_scope",
        "tenant_isolation_verified",
        "public_downloads_disabled",
        "signed_url_ttl_seconds",
        "authorized_download_proof_ref",
        "denied_download_proof_ref",
        "download_audit_event_recorded",
        "legal_hold_download_policy_ref",
        "download_reviewed",
    ),
    "aggregate_ledger_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "bhs_ledger_ref",
        "bhs_ledger_sha256",
        "ledger_entry_ref",
        "refs_bind_current_commit",
        "aggregate_reviewed",
        "ledger_reviewed",
    ),
    "pr_check_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "pr_ref",
        "pr_head_sha",
        "required_checks_ref",
        "checks_sha256",
        "checks_passed",
        "checks_reviewed",
        "pr_review_ref",
    ),
    "current_commit_range": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "current_commit_sha",
        "current_commit_range",
        "binding_ref",
        "binding_sha256",
        "range_includes_current_commit",
        "git_status_ref",
        "repository_remote_ref",
    ),
    "manual_review_artifact": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "reviewer_id",
        "independent_reviewer",
        "no_self_review",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "manual_review_ref",
        "manual_review_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
        "blockers_acknowledged",
        "disproof_attempt_summary",
    ),
    "nonclaimable_boundaries": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "official_bhs_score",
        "claimable_100",
        "claimable_bhs_100",
        "phase41_claimable_100",
        "production_or_live_evidence_claimed",
        "object_lock_acceptance_claimed",
        "manual_review_claimed",
        "shape_only_validation",
        "remaining_blockers_acknowledged",
        "statement",
    ),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)
REVIEWED_STATUSES = frozenset(
    {
        "audit-reviewed",
        "checks-reviewed",
        "current-reviewed",
        "download-reviewed",
        "hold-reviewed",
        "kms-reviewed",
        "ledger-reviewed",
        "lifecycle-reviewed",
        "locked-reviewed",
        "manual-reviewed",
        "nonclaimable-reviewed",
        "storage-reviewed",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "production_validated",
        "proven",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "valid",
        "validated",
        "verified",
    }
)
OBJECT_LOCK_MODES = frozenset({"compliance", "governance"})
KMS_ENCRYPTION_ALGORITHMS = frozenset(
    {"aws:kms", "azure-key-vault", "gcp-cloud-kms", "kms-managed"}
)
REQUIRED_AUDIT_EVENTS = frozenset(
    {
        "custody.object.created",
        "custody.object.locked",
        "custody.legal_hold.updated",
        "custody.download.allowed",
        "custody.download.denied",
    }
)
FORBIDDEN_REF_SCHEMES = frozenset({"dev", "file", "local", "mock"})
LOCAL_PLACEHOLDER_MARKERS = (
    "127.0.0.1",
    "::1",
    "dev-only",
    "fixture",
    "localhost",
    "mock://",
    "placeholder",
    "sample",
    "template://",
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "authorization",
        "client_secret",
        "credential",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_values",
        "secret_scan_ref",
        "secret_scan_sha256",
    }
)

OBJECT_LOCK_ACCEPTANCE_BLOCKERS = (
    "Template and synthetic packet shapes are local-only non-evidence.",
    "Real production object storage, storage account, and residency proof are required.",
    "Real production versioning and object-lock configuration proof is required.",
    "Real KMS encryption, private access, and blocked public access proof is required.",
    "Real checksum manifest and lifecycle policy proof is required.",
    "Immutable append-only audit trail proof is required.",
    "Legal hold proof with retention override and release approval is required.",
    "Authorized download proof with scoped identity and denied-path audit is required.",
    "Aggregate, ledger, PR, required-check, current commit, and range refs are required.",
    "Independent manual review and score artifacts are required before PHASE-41 closure.",
    "Local shape validation cannot raise official BHS score or make BHS 100 claimable.",
)


@dataclass(frozen=True)
class CustodyObjectLockAcceptanceResult:
    """Structured result for PHASE-41 object-lock packet validation."""

    template_shape_valid: bool
    packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    custody_families_seen: list[str]
    missing_custody_families: list[str]
    missing: list[str]
    rejected: list[str]

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.update(
            {
                "phase": PHASE_ID,
                "scope": "phase41_custody_backend_object_lock_acceptance_packet",
                "official_bhs_score": 0,
                "claimable_100": False,
                "claimable_bhs_100": False,
                "phase41_claimable_100": False,
                "local_shape_only": True,
                "helper_contacts_object_storage": False,
                "helper_verifies_kms": False,
                "helper_authenticates_legal_hold": False,
                "helper_verifies_immutable_audit": False,
                "helper_verifies_authorized_downloads": False,
                "helper_authenticates_reviewers": False,
                "remaining_blockers_for_bhs_100": (
                    phase41_custody_backend_object_lock_acceptance_packet_blockers()
                ),
            }
        )
        return payload


def phase41_custody_backend_object_lock_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-41 object-lock acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "custody_backend_object_lock_acceptance_shape_validation",
        "local_shape_only": True,
        "shells_out": False,
        "contacts_object_storage": False,
        "verifies_kms": False,
        "authenticates_legal_hold": False,
        "verifies_immutable_audit": False,
        "verifies_authorized_downloads": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase41_claimable_100": False,
        "max_packet_age_days": MAX_PACKET_AGE_DAYS,
        "required_custody_families": list(REQUIRED_CUSTODY_FAMILIES),
        "required_sections": list(REQUIRED_SECTIONS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "rejects_stale_commit_or_range": True,
        "rejects_placeholders_local_or_mock_proof": True,
        "rejects_score_100_overclaims": True,
        "remaining_blockers_for_bhs_100": (
            phase41_custody_backend_object_lock_acceptance_packet_blockers()
        ),
    }


def phase41_custody_backend_object_lock_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed PHASE-41 evidence exists."""

    return list(OBJECT_LOCK_ACCEPTANCE_BLOCKERS)


def phase41_custody_backend_object_lock_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-41 object-lock acceptance template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase41_custody_backend_object_lock_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-41 object-lock non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase41_custody_backend_object_lock_acceptance_packet(payload)


def load_phase41_custody_backend_object_lock_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-41 object-lock packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase41_custody_backend_object_lock_acceptance_packet(
        payload,
        **kwargs,
    )


def phase41_custody_backend_object_lock_acceptance_packet_summary(
    payload: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Return a nonclaiming summary for PHASE-41 object-lock packet checks."""

    result = (
        validate_phase41_custody_backend_object_lock_acceptance_packet(
            payload,
            **kwargs,
        )
        if payload is not None
        else None
    )
    return {
        "phase": PHASE_ID,
        "scope": "phase41_custody_backend_object_lock_acceptance_summary",
        "status": (
            "object_lock_packet_shape_supplied"
            if result and result["packet_shape_valid"]
            else "blocked"
        ),
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase41_claimable_100": False,
        "local_shape_only": True,
        "remaining_blockers_for_bhs_100": (
            phase41_custody_backend_object_lock_acceptance_packet_blockers()
        ),
    }


def validate_phase41_custody_backend_object_lock_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    current_time: datetime | None = None,
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-41 template or supplied object-lock packet shape.

    A valid supplied packet proves only local structure and consistency. It does
    not prove references are real, current, immutable, reviewed, or sufficient
    for BHS closure.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            validated_sections=[],
            custody_families_seen=[],
            missing_custody_families=[],
            missing=[],
            rejected=["PHASE-41 object-lock acceptance packet must be a JSON object"],
        )

    missing: list[str] = []
    rejected: list[str] = []
    template_only = payload.get("template_only") is True
    packet_mode = payload.get("template_only") is False

    _validate_top_level(
        payload,
        expected_bhk_version=expected_bhk_version,
        template_only=template_only,
        packet_mode=packet_mode,
        missing=missing,
        rejected=rejected,
    )

    sections = _mapping(payload.get("sections"))
    validated_sections: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = _mapping(sections.get(section_name))
        if not section:
            missing.append(f"sections.{section_name}")
            continue
        _validate_required_fields(
            f"sections.{section_name}",
            section,
            SECTION_REQUIRED_FIELDS[section_name],
            missing,
        )
        if not any(
            item.startswith(f"sections.{section_name}.") for item in missing
        ):
            validated_sections.append(section_name)
        if packet_mode:
            _validate_packet_section(
                section_name,
                section,
                current_commit_sha=current_commit_sha,
                current_commit_range=current_commit_range,
                current_time=current_time,
                rejected=rejected,
            )

    custody_families_seen = _string_list(payload.get("custody_families"))
    missing_custody_families = [
        family
        for family in REQUIRED_CUSTODY_FAMILIES
        if family not in custody_families_seen
    ]
    if packet_mode:
        for family in missing_custody_families:
            missing.append(f"custody_families.{family}")

    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if template_only:
        _validate_template_payload(payload, rejected)
    if packet_mode:
        _validate_packet_freshness(payload, current_time=current_time, rejected=rejected)
        _validate_commit_pair(
            "top_level",
            payload.get("current_commit_sha"),
            payload.get("current_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _reject_local_placeholder_values(payload, rejected=rejected)
        _validate_real_refs_and_digests(payload, rejected=rejected)

    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        packet_shape_valid=packet_mode and not missing and not rejected,
        validated_sections=validated_sections,
        custody_families_seen=custody_families_seen,
        missing_custody_families=missing_custody_families,
        missing=missing,
        rejected=rejected,
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    expected_bhk_version: str,
    template_only: bool,
    packet_mode: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    bhk = _mapping(payload.get("brutal_honesty_kit"))
    if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name is not the Brutal Honesty Kit")
    if bhk.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")

    if template_only:
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        if _is_blank(payload.get("template_notice")):
            missing.append("template_notice")
    elif packet_mode:
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("evidence_status") not in PACKET_EVIDENCE_STATUSES:
            rejected.append("evidence_status must be object-lock shape-only")
        if payload.get("environment") != "production":
            rejected.append("environment must be production")
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied packets")
    else:
        rejected.append("template_only must be true for templates or false for packets")


def _validate_packet_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime | None,
    rejected: list[str],
) -> None:
    _validate_real_status(f"sections.{section_name}", section, rejected)
    if section_name == "production_object_storage":
        _validate_production_object_storage(section, rejected=rejected)
    elif section_name == "versioning_object_lock":
        _validate_versioning_object_lock(
            section,
            current_time=current_time,
            rejected=rejected,
        )
    elif section_name == "kms_private_access":
        _validate_kms_private_access(section, rejected=rejected)
    elif section_name == "checksum_lifecycle_policy":
        _validate_checksum_lifecycle_policy(section, rejected=rejected)
    elif section_name == "immutable_audit":
        _validate_immutable_audit(section, rejected=rejected)
    elif section_name == "legal_hold":
        _validate_legal_hold(section, rejected=rejected)
    elif section_name == "authorized_download":
        _validate_authorized_download(section, rejected=rejected)
    elif section_name == "aggregate_ledger_refs":
        _require_true_fields(
            "sections.aggregate_ledger_refs",
            section,
            ("refs_bind_current_commit", "aggregate_reviewed", "ledger_reviewed"),
            rejected,
        )
    elif section_name == "pr_check_refs":
        _validate_pr_check_refs(
            section,
            current_commit_sha=current_commit_sha,
            rejected=rejected,
        )
    elif section_name == "current_commit_range":
        _validate_current_commit_binding(
            section,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    elif section_name == "manual_review_artifact":
        _validate_manual_review_artifact(
            section,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    elif section_name == "nonclaimable_boundaries":
        _validate_nonclaimable_boundaries(section, rejected=rejected)


def _validate_production_object_storage(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true_fields(
        "sections.production_object_storage",
        section,
        (
            "production_storage_reviewed",
            "object_storage_private",
            "approved_storage_backend",
        ),
        rejected,
    )
    if str(section.get("provider", "")).strip().casefold() in {
        "",
        "local",
        "mock",
        "filesystem",
        "in_memory",
    }:
        rejected.append(
            "sections.production_object_storage.provider must be production object storage"
        )


def _validate_versioning_object_lock(
    section: Mapping[str, Any],
    *,
    current_time: datetime | None,
    rejected: list[str],
) -> None:
    _require_true_fields(
        "sections.versioning_object_lock",
        section,
        ("object_versioning_enabled", "object_lock_enabled", "lock_reviewed"),
        rejected,
    )
    for field in ("object_lock_mode", "retention_mode"):
        if str(section.get(field, "")).strip().casefold() not in OBJECT_LOCK_MODES:
            rejected.append(f"sections.versioning_object_lock.{field} is invalid")
    retention_days = _int_or_none(section.get("retention_days"))
    if retention_days is None or retention_days < 1:
        rejected.append("sections.versioning_object_lock.retention_days must be >= 1")
    retention_until = _parse_timestamp(str(section.get("retention_until", "")))
    if retention_until is None:
        rejected.append(
            "sections.versioning_object_lock.retention_until must be ISO-8601"
        )
    else:
        now = current_time or datetime.now(timezone.utc)
        retention_until, now = _normalize_for_compare(retention_until, now)
        if retention_until <= now:
            rejected.append(
                "sections.versioning_object_lock.retention_until must be in the future"
            )


def _validate_kms_private_access(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true_fields(
        "sections.kms_private_access",
        section,
        (
            "bucket_public_access_blocked",
            "private_network_access_only",
            "kms_reviewed",
            "access_reviewed",
        ),
        rejected,
    )
    if (
        str(section.get("encryption_algorithm", "")).strip().casefold()
        not in KMS_ENCRYPTION_ALGORITHMS
    ):
        rejected.append(
            "sections.kms_private_access.encryption_algorithm must be KMS-managed"
        )


def _validate_checksum_lifecycle_policy(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if str(section.get("checksum_algorithm", "")).strip().casefold() not in {
        "sha-256",
        "sha256",
    }:
        rejected.append(
            "sections.checksum_lifecycle_policy.checksum_algorithm must be SHA-256"
        )
    retention_days = _int_or_none(section.get("lifecycle_retention_days"))
    if retention_days is None or retention_days < 1:
        rejected.append(
            "sections.checksum_lifecycle_policy.lifecycle_retention_days must be >= 1"
        )
    _require_true_fields(
        "sections.checksum_lifecycle_policy",
        section,
        (
            "lifecycle_delete_blocked_under_hold",
            "lifecycle_reviewed",
            "checksum_reviewed",
        ),
        rejected,
    )


def _validate_immutable_audit(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true_fields(
        "sections.immutable_audit",
        section,
        ("append_only", "tamper_evident_chain", "audit_reviewed"),
        rejected,
    )
    required = set(_string_list(section.get("required_event_types")))
    recorded = set(_string_list(section.get("event_types_recorded")))
    if not REQUIRED_AUDIT_EVENTS.issubset(required):
        missing = sorted(REQUIRED_AUDIT_EVENTS - required)
        rejected.append(
            "sections.immutable_audit.required_event_types missing: "
            + ", ".join(missing)
        )
    if not REQUIRED_AUDIT_EVENTS.issubset(recorded):
        missing = sorted(REQUIRED_AUDIT_EVENTS - recorded)
        rejected.append(
            "sections.immutable_audit.event_types_recorded missing: "
            + ", ".join(missing)
        )


def _validate_legal_hold(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if str(section.get("hold_status", "")).strip().casefold() not in {
        "active-reviewed",
        "held-reviewed",
        "reviewed-none-active",
    }:
        rejected.append("sections.legal_hold.hold_status must be reviewed")
    active_count = _int_or_none(section.get("active_hold_count"))
    if active_count is None or active_count < 0:
        rejected.append("sections.legal_hold.active_hold_count must be >= 0")
    _require_true_fields(
        "sections.legal_hold",
        section,
        (
            "retention_override_verified",
            "release_requires_legal_approval",
            "legal_reviewed",
        ),
        rejected,
    )


def _validate_authorized_download(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if "evidence:read" not in str(section.get("required_scope", "")):
        rejected.append(
            "sections.authorized_download.required_scope must include evidence:read"
        )
    ttl = _int_or_none(section.get("signed_url_ttl_seconds"))
    if ttl is None or ttl <= 0 or ttl > 900:
        rejected.append(
            "sections.authorized_download.signed_url_ttl_seconds must be 1..900"
        )
    _require_true_fields(
        "sections.authorized_download",
        section,
        (
            "tenant_isolation_verified",
            "download_audit_event_recorded",
            "download_reviewed",
        ),
        rejected,
    )
    if section.get("public_downloads_disabled") is not True:
        rejected.append("sections.authorized_download.public_downloads_disabled must be true")


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    if current_commit_sha and section.get("pr_head_sha") != current_commit_sha:
        rejected.append("sections.pr_check_refs.pr_head_sha does not match current HEAD")
    _require_true_fields(
        "sections.pr_check_refs",
        section,
        ("checks_passed", "checks_reviewed"),
        rejected,
    )


def _validate_current_commit_binding(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_commit_pair(
        "sections.current_commit_range",
        section.get("current_commit_sha"),
        section.get("current_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_commit_range.range_includes_current_commit must be true"
        )


def _validate_manual_review_artifact(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    reviewer_id = str(section.get("reviewer_id", "")).strip().casefold()
    if reviewer_id in {"", "author", "self", "tbd", "todo", "unknown"}:
        rejected.append(
            "sections.manual_review_artifact.reviewer_id must identify an independent reviewer"
        )
    _require_true_fields(
        "sections.manual_review_artifact",
        section,
        ("independent_reviewer", "no_self_review", "blockers_acknowledged"),
        rejected,
    )
    _validate_commit_pair(
        "sections.manual_review_artifact",
        section.get("reviewed_commit_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 40:
        rejected.append(
            "sections.manual_review_artifact.disproof_attempt_summary is too short"
        )


def _validate_nonclaimable_boundaries(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append("sections.nonclaimable_boundaries.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "phase41_claimable_100",
        "production_or_live_evidence_claimed",
        "object_lock_acceptance_claimed",
        "manual_review_claimed",
    ):
        if section.get(field) is not False:
            rejected.append(f"sections.nonclaimable_boundaries.{field} must be false")
    for field in ("shape_only_validation", "remaining_blockers_acknowledged"):
        if section.get(field) is not True:
            rejected.append(f"sections.nonclaimable_boundaries.{field} must be true")


def _validate_template_payload(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    sections = _mapping(payload.get("sections"))
    for section_name, section in sections.items():
        status = str(_mapping(section).get("status", "")).strip()
        if status not in TEMPLATE_STATUSES:
            rejected.append(f"sections.{section_name}.status must be non-evidence")
        _validate_template_placeholders(f"sections.{section_name}", section, rejected)


def _validate_packet_freshness(
    payload: Mapping[str, Any],
    *,
    current_time: datetime | None,
    rejected: list[str],
) -> None:
    captured_at = _parse_timestamp(str(payload.get("captured_at", "")))
    checked_at = _parse_timestamp(str(payload.get("freshness_checked_at", "")))
    if captured_at is None:
        rejected.append("captured_at must be ISO-8601")
        return
    if checked_at is None:
        rejected.append("freshness_checked_at must be ISO-8601")
        return
    now = current_time or datetime.now(timezone.utc)
    captured_at, checked_at = _normalize_for_compare(captured_at, checked_at)
    captured_at, now = _normalize_for_compare(captured_at, now)
    if checked_at - captured_at > timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append("captured_at is stale for PHASE-41 object-lock packet")
    if captured_at > now + timedelta(minutes=5):
        rejected.append("captured_at is in the future")


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "phase41_claimable_100",
        "production_or_live_evidence_claimed",
        "object_lock_acceptance_claimed",
        "helper_contacts_object_storage",
        "helper_verifies_kms",
        "helper_authenticates_legal_hold",
        "helper_verifies_immutable_audit",
        "helper_verifies_authorized_downloads",
        "manual_review_claimed",
    )
    true_fields = (
        "local_shape_only",
        "requires_real_object_storage_proof",
        "requires_manual_review_artifact",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
    )
    for field in ("official_bhs_score", *false_fields, *true_fields):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in false_fields:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in true_fields:
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_real_status(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    status = str(section.get("status", "")).strip().casefold()
    if status in CLAIMING_STATUSES:
        rejected.append(f"{prefix}.status must not use claiming language")
    elif status not in REVIEWED_STATUSES:
        rejected.append(f"{prefix}.status must be a reviewed shape-only status")


def _validate_required_fields(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    missing: list[str],
) -> None:
    for field in required_fields:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")


def _require_true_fields(
    prefix: str,
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    rejected: list[str],
) -> None:
    for field in fields:
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")


def _validate_commit_pair(
    prefix: str,
    commit_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit = str(commit_sha or "").strip()
    commit_range_text = str(commit_range or "").strip()
    if not _is_full_sha(commit):
        rejected.append(f"{prefix}.current_commit_sha must be a 40-character hex SHA")
    elif current_commit_sha and commit != current_commit_sha:
        rejected.append(f"{prefix}.current_commit_sha does not match current revision")
    if ".." not in commit_range_text:
        rejected.append(f"{prefix}.current_commit_range must contain '..'")
    elif current_commit_range and commit_range_text != current_commit_range:
        rejected.append(f"{prefix}.current_commit_range does not match reviewed range")
    if commit and commit_range_text and commit not in commit_range_text:
        rejected.append(f"{prefix}.current_commit_range must include current_commit_sha")


def _validate_real_refs_and_digests(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if _is_ref_key(lowered):
                _validate_ref_value(nested_path, nested, rejected=rejected)
            if lowered.endswith("_sha256") or lowered == "sha256":
                _validate_sha256(nested_path, nested, rejected)
            _validate_real_refs_and_digests(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_real_refs_and_digests(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _validate_ref_value(path: str, value: Any, *, rejected: list[str]) -> None:
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_ref_value(f"{path}[{index}]", item, rejected=rejected)
        return
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder_or_local(text):
        rejected.append(f"{path} must reference a real reviewed non-local artifact")
    parsed = urlparse(text)
    if parsed.scheme in FORBIDDEN_REF_SCHEMES:
        rejected.append(f"{path} must not use local/mock/dev/file refs")
    if parsed.scheme in {"http", "https"} and _is_local_host(parsed.hostname or ""):
        rejected.append(f"{path} must not reference localhost")


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    normalized = text.removeprefix("sha256:")
    if len(normalized) != 64 or not all(
        char in "0123456789abcdefABCDEF" for char in normalized
    ):
        rejected.append(f"{path} must be SHA-256")


def _validate_template_placeholders(
    prefix: str,
    value: Any,
    rejected: list[str],
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{prefix}.{key_text}"
            lowered = key_text.casefold()
            if (
                lowered.endswith("_ref")
                or lowered.endswith("_sha256")
                or lowered in {"artifact_ref", "review_ref"}
            ):
                text = str(nested or "").strip()
                if text and not _is_placeholder(text):
                    rejected.append(f"{nested_path} must be a placeholder in template")
            _validate_template_placeholders(nested_path, nested, rejected)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(f"{prefix}[{index}]", nested, rejected)


def _reject_local_placeholder_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_local_placeholder_values(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_local_placeholder_values(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder_or_local(value):
        rejected.append(f"{path} must not be placeholder, local, mock, fixture, or dev")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if _is_claimable_key(lowered) and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if _is_score_key(lowered) and _int_or_none(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                (lowered.endswith("status") or lowered.endswith("result"))
                and str(nested).strip().casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not use claiming language")
            if isinstance(nested, str):
                lowered_value = nested.casefold()
                is_negative = any(
                    token in lowered_value
                    for token in ("cannot", "not ", "required", "non-evidence")
                )
                if not is_negative and any(
                    token in lowered_value
                    for token in ("bhs 100", "bhs100", "score100")
                ):
                    rejected.append(f"{nested_path} must not claim BHS 100")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_like_keys(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
                rejected.append(f"{nested_path} must not contain secret-like metadata")
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    validated_sections: list[str],
    custody_families_seen: list[str],
    missing_custody_families: list[str],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    return CustodyObjectLockAcceptanceResult(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        shape_only_valid=packet_shape_valid,
        validated_sections=validated_sections,
        custody_families_seen=custody_families_seen,
        missing_custody_families=missing_custody_families,
        missing=missing,
        rejected=rejected,
    ).as_dict()




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, Mapping):
        return not value
    if isinstance(value, list | tuple | set):
        return not value
    return False


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _is_ref_key(key: str) -> bool:
    return key.endswith("_ref") or key.endswith("_refs") or key == "artifact_ref"


def _is_claimable_key(key: str) -> bool:
    return key in {
        "claimable_100",
        "claimable_bhs_100",
        "phase41_claimable_100",
        "production_or_live_evidence_claimed",
        "object_lock_acceptance_claimed",
        "manual_review_claimed",
    }


def _is_score_key(key: str) -> bool:
    return key in {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase41_bhs_score",
        "phase41_score_claimed",
    } or key.endswith("_score")


def _is_placeholder(value: str) -> bool:
    text = value.strip()
    return text.startswith("<") and text.endswith(">")


def _is_placeholder_or_local(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    return (
        _is_placeholder(text)
        or lowered in {"", "dev", "local", "mock", "placeholder", "sample", "tbd"}
        or any(marker in lowered for marker in LOCAL_PLACEHOLDER_MARKERS)
    )


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) != 40:
        return False
    try:
        int(stripped, 16)
    except ValueError:
        return False
    return True


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _parse_timestamp(value: str) -> datetime | None:
    if not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _normalize_for_compare(
    left: datetime,
    right: datetime,
) -> tuple[datetime, datetime]:
    if left.tzinfo is None and right.tzinfo is not None:
        left = left.replace(tzinfo=right.tzinfo)
    if left.tzinfo is not None and right.tzinfo is None:
        right = right.replace(tzinfo=left.tzinfo)
    return left, right


def _template_section(section_name: str, status: str = "template_required") -> dict[str, Any]:
    section: dict[str, Any] = {
        "slot_type": section_name,
        "status": status,
        "artifact_ref": "<path-to-reviewed-artifact>",
        "review_ref": "<path-to-independent-review>",
        "required_real_artifacts": [
            f"reviewed external PHASE-41 {section_name} artifact"
        ],
        "acceptance_checks": [
            "reviewed external artifact exists",
            "artifact is bound to current commit and range",
            "artifact is independently reviewed",
        ],
    }
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        if field in section:
            continue
        section[field] = _template_value_for_field(field)
    return section


def _template_value_for_field(field: str) -> Any:
    if field.endswith("_sha256") or field == "audit_chain_head_sha256":
        return "<sha256>"
    if field.endswith("_ref") or field.endswith("_refs"):
        return f"<{field}>"
    if field in {"required_event_types", "event_types_recorded"}:
        return ["<reviewed-audit-event-type>"]
    if field in {
        "official_bhs_score",
        "active_hold_count",
        "retention_days",
        "lifecycle_retention_days",
        "signed_url_ttl_seconds",
    }:
        return 0
    if field in {
        "claimable_100",
        "claimable_bhs_100",
        "phase41_claimable_100",
        "production_or_live_evidence_claimed",
        "object_lock_acceptance_claimed",
        "manual_review_claimed",
        "object_versioning_enabled",
        "object_lock_enabled",
        "production_storage_reviewed",
        "object_storage_private",
        "approved_storage_backend",
        "lock_reviewed",
        "bucket_public_access_blocked",
        "private_network_access_only",
        "kms_reviewed",
        "access_reviewed",
        "lifecycle_delete_blocked_under_hold",
        "lifecycle_reviewed",
        "checksum_reviewed",
        "append_only",
        "tamper_evident_chain",
        "audit_reviewed",
        "retention_override_verified",
        "release_requires_legal_approval",
        "legal_reviewed",
        "tenant_isolation_verified",
        "public_downloads_disabled",
        "download_audit_event_recorded",
        "download_reviewed",
        "refs_bind_current_commit",
        "aggregate_reviewed",
        "ledger_reviewed",
        "checks_passed",
        "checks_reviewed",
        "range_includes_current_commit",
        "independent_reviewer",
        "no_self_review",
        "blockers_acknowledged",
    }:
        return False
    if field in {"shape_only_validation", "remaining_blockers_acknowledged"}:
        return True
    return f"<{field}>"


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This template is not production object storage, object-lock, KMS, "
        "audit, legal hold, download, ledger, PR/check, or manual review "
        "evidence and cannot make BHS 100 claimable."
    ),
    "brutal_honesty_kit": {
        "name": BRUTAL_HONESTY_KIT_NAME,
        "version": BRUTAL_HONESTY_KIT_VERSION,
    },
    "environment": "<production>",
    "current_commit_sha": "<current-40-character-commit-sha>",
    "current_commit_range": "<base-sha>..<current-sha>",
    "captured_at": "<ISO-8601-captured-at>",
    "freshness_checked_at": "<ISO-8601-freshness-checked-at>",
    "custody_families": list(REQUIRED_CUSTODY_FAMILIES),
    "sections": {
        section: _template_section(section) for section in REQUIRED_SECTIONS
    },
    "claimability_guardrails": {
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
    },
    "remaining_blockers": phase41_custody_backend_object_lock_acceptance_packet_blockers(),
}
