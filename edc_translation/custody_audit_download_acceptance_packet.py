"""PHASE-41 custody audit/download acceptance packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-41 custody audit/download acceptance packets. It does not contact object
storage, verify KMS, authenticate legal holds, inspect audit stores, check PRs,
authenticate reviewers, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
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
    "phase41_custody_audit_download_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase41_custody_audit_download_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase41.custody_audit_download_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase41.custody_audit_download_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_custody_audit_download_acceptance_shape_only",
        "synthetic_custody_audit_download_acceptance_shape_only",
    }
)
MAX_PACKET_AGE_DAYS = 30
MAX_SIGNED_URL_TTL_SECONDS = 900

REQUIRED_CUSTODY_FAMILIES = (
    "immutable_audit_events",
    "legal_hold_refs",
    "authorized_download_proof",
    "denied_access_proof",
    "object_checksum_version_refs",
    "kms_private_storage_refs",
    "retention_lifecycle_refs",
    "custody_chain_refs",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "current_head_range",
    "independent_reviewer_approval",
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
    "immutable_audit_events": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "audit_store_ref",
        "audit_chain_head_sha256",
        "audit_event_log_ref",
        "audit_event_log_sha256",
        "immutable_audit_event_refs",
        "event_types_required",
        "event_types_observed",
        "append_only",
        "tamper_evident_chain",
        "timestamp_authority_ref",
        "audit_retention_ref",
        "audit_reviewed",
    ),
    "legal_hold_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "legal_hold_policy_ref",
        "legal_hold_state_ref",
        "legal_hold_state_sha256",
        "legal_matter_ref",
        "active_hold_count",
        "retention_override_verified",
        "release_requires_legal_approval",
        "legal_approval_ref",
        "legal_reviewed",
    ),
    "authorized_download_proof": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "download_surface_ref",
        "auth_provider_ref",
        "authorized_principal_ref",
        "required_scope",
        "authorized_download_proof_ref",
        "authorized_download_proof_sha256",
        "tenant_isolation_verified",
        "public_downloads_disabled",
        "signed_url_ttl_seconds",
        "download_audit_event_ref",
        "download_reviewed",
    ),
    "denied_access_proof": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "denied_principal_ref",
        "denied_access_proof_ref",
        "denied_access_proof_sha256",
        "denied_audit_event_ref",
        "denied_reason_ref",
        "public_anonymous_denied",
        "wrong_tenant_denied",
        "denied_reviewed",
    ),
    "object_checksum_version_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "object_storage_ref",
        "object_version_ref",
        "object_version_id_ref",
        "checksum_algorithm",
        "checksum_manifest_ref",
        "checksum_manifest_sha256",
        "object_manifest_ref",
        "object_manifest_sha256",
        "object_versioning_enabled",
        "object_lock_ref",
        "checksum_reviewed",
    ),
    "kms_private_storage_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "provider",
        "bucket_or_container_ref",
        "storage_account_ref",
        "kms_key_ref",
        "kms_policy_ref",
        "kms_policy_sha256",
        "encryption_algorithm",
        "private_network_ref",
        "public_access_blocked",
        "bucket_public",
        "storage_reviewed",
    ),
    "retention_lifecycle_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "retention_policy_ref",
        "retention_policy_sha256",
        "lifecycle_policy_ref",
        "lifecycle_policy_sha256",
        "retention_days",
        "legal_hold_overrides_lifecycle",
        "deletion_blocked_under_hold",
        "lifecycle_reviewed",
    ),
    "custody_chain_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "custody_chain_head_ref",
        "custody_chain_head_sha256",
        "source_bundle_sha256_ref",
        "translation_bundle_sha256_ref",
        "artifact_manifest_ref",
        "artifact_manifest_sha256",
        "model_provenance_ref",
        "canonical_hash_verification_ref",
        "chain_reviewed",
    ),
    "command_transcripts_digests": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "commands_ref",
        "commands_sha256",
        "transcript_ref",
        "transcript_sha256",
        "command_digest_manifest_ref",
        "command_digest_manifest_sha256",
        "command_exit_codes_ref",
        "commands_read_only",
        "transcript_reviewed",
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
    "current_head_range": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "current_commit_sha",
        "current_commit_range",
        "binding_ref",
        "binding_sha256",
        "range_includes_current_commit",
        "git_status_ref",
        "repository_remote_ref",
    ),
    "independent_reviewer_approval": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "reviewer_id",
        "submitter_id",
        "independent_reviewer",
        "no_self_review",
        "reviewer_approval",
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
        "custody_audit_download_acceptance_claimed",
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
        "chain-reviewed",
        "checks-reviewed",
        "commands-reviewed",
        "current-reviewed",
        "denied-reviewed",
        "download-reviewed",
        "hold-reviewed",
        "kms-reviewed",
        "ledger-reviewed",
        "lifecycle-reviewed",
        "manual-reviewed",
        "nonclaimable-reviewed",
        "object-reviewed",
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
REQUIRED_AUDIT_EVENTS = frozenset(
    {
        "custody.evidence.created",
        "custody.legal_hold.updated",
        "custody.download.allowed",
        "custody.download.denied",
    }
)
ALLOWED_STORAGE_PROVIDERS = frozenset(
    {
        "aws-s3-object-lock",
        "azure-blob-immutable-storage",
        "gcp-cloud-storage-retention-lock",
        "private-s3-compatible-object-lock",
    }
)
KMS_ENCRYPTION_ALGORITHMS = frozenset(
    {"aws:kms", "azure-key-vault", "gcp-cloud-kms", "kms-managed"}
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
PUBLIC_BUCKET_MARKERS = (
    "public-read",
    "public/",
    "public_",
    "-public",
    "public-",
    "anonymous",
    "world-readable",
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
SECRET_VALUE_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\bpassword\s*[:=]"),
    re.compile(r"(?i)\bapi[_-]?key\s*[:=]"),
    re.compile(r"(?i)\bsecret\s*[:=]"),
    re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]{16,}"),
    re.compile(r"REDACTED_TEST_MARKER"),
)

AUDIT_DOWNLOAD_ACCEPTANCE_BLOCKERS = (
    "Template and synthetic packet shapes are local-only non-evidence.",
    "Real immutable audit event artifacts are required for custody create, hold, "
    "allowed download, and denied download events.",
    "Real legal hold policy, state, matter, and approval artifacts are required.",
    "Real authorized download proof and denied access proof are required.",
    "Real object checksum, object version, KMS, private storage, retention, and "
    "lifecycle artifacts are required.",
    "Real custody chain, command transcript, and command digest artifacts are "
    "required.",
    "Aggregate, ledger, PR, required-check, current HEAD, and range refs are "
    "required.",
    "Independent manual review and score artifacts are required before PHASE-41 "
    "closure.",
    "Local shape validation cannot raise official BHS score or make BHS 100 "
    "claimable.",
)


@dataclass(frozen=True)
class CustodyAuditDownloadAcceptanceResult:
    """Structured result for PHASE-41 audit/download packet validation."""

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
                "scope": "phase41_custody_audit_download_acceptance_packet",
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
                    phase41_custody_audit_download_acceptance_packet_blockers()
                ),
            }
        )
        return payload


def phase41_custody_audit_download_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-41 audit/download acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "custody_audit_download_acceptance_shape_validation",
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
        "required_audit_events": sorted(REQUIRED_AUDIT_EVENTS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "rejects_templates_as_evidence": True,
        "rejects_stale_commit_or_range": True,
        "rejects_placeholders_local_or_mock_proof": True,
        "rejects_public_buckets": True,
        "rejects_raw_credentials": True,
        "rejects_score_100_overclaims": True,
        "remaining_blockers_for_bhs_100": (
            phase41_custody_audit_download_acceptance_packet_blockers()
        ),
    }


def phase41_custody_audit_download_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed PHASE-41 evidence exists."""

    return list(AUDIT_DOWNLOAD_ACCEPTANCE_BLOCKERS)


def phase41_custody_audit_download_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-41 audit/download template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase41_custody_audit_download_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-41 audit/download non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase41_custody_audit_download_acceptance_packet(payload)


def load_phase41_custody_audit_download_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-41 audit/download packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase41_custody_audit_download_acceptance_packet(
        payload,
        **kwargs,
    )


def phase41_custody_audit_download_acceptance_packet_summary(
    payload: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Return a nonclaiming summary for PHASE-41 audit/download packet checks."""

    result = (
        validate_phase41_custody_audit_download_acceptance_packet(
            payload,
            **kwargs,
        )
        if payload is not None
        else None
    )
    return {
        "phase": PHASE_ID,
        "scope": "phase41_custody_audit_download_acceptance_summary",
        "status": (
            "audit_download_packet_shape_supplied"
            if result and result["packet_shape_valid"]
            else "blocked"
        ),
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase41_claimable_100": False,
        "local_shape_only": True,
        "remaining_blockers_for_bhs_100": (
            phase41_custody_audit_download_acceptance_packet_blockers()
        ),
    }


def validate_phase41_custody_audit_download_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    current_time: datetime | None = None,
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
    require_packet: bool = False,
) -> dict[str, Any]:
    """Validate a PHASE-41 template or supplied audit/download packet shape.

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
            rejected=["PHASE-41 audit/download acceptance packet must be a JSON object"],
        )

    missing: list[str] = []
    rejected: list[str] = []
    template_only = payload.get("template_only") is True
    packet_mode = payload.get("template_only") is False

    if require_packet and template_only:
        rejected.append("template packets must not be accepted as evidence")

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
        before_missing = len(missing)
        _validate_required_fields(
            f"sections.{section_name}",
            section,
            SECTION_REQUIRED_FIELDS[section_name],
            missing,
        )
        if len(missing) == before_missing:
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
        _validate_no_secret_like_values(payload, rejected=rejected)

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
        rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
    if bhk.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")

    if template_only:
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif packet_mode:
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("evidence_status") not in PACKET_EVIDENCE_STATUSES:
            rejected.append("evidence_status must be audit/download shape-only")
        if str(payload.get("environment", "")).casefold() != "production":
            rejected.append("environment must be production")
    else:
        rejected.append("template_only must be true for template or false for packet")


def _validate_packet_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime | None,
    rejected: list[str],
) -> None:
    prefix = f"sections.{section_name}"
    _validate_real_status(prefix, section, rejected)

    if section_name == "immutable_audit_events":
        _validate_immutable_audit_events(prefix, section, rejected)
    elif section_name == "legal_hold_refs":
        _require_true_fields(
            prefix,
            section,
            (
                "retention_override_verified",
                "release_requires_legal_approval",
                "legal_reviewed",
            ),
            rejected,
        )
        if _int_or_none(section.get("active_hold_count")) is None:
            rejected.append(f"{prefix}.active_hold_count must be a non-negative integer")
    elif section_name == "authorized_download_proof":
        _validate_authorized_download(prefix, section, rejected)
    elif section_name == "denied_access_proof":
        _require_true_fields(
            prefix,
            section,
            ("public_anonymous_denied", "wrong_tenant_denied", "denied_reviewed"),
            rejected,
        )
    elif section_name == "object_checksum_version_refs":
        _validate_object_checksum_version(prefix, section, rejected)
    elif section_name == "kms_private_storage_refs":
        _validate_kms_private_storage(prefix, section, rejected)
    elif section_name == "retention_lifecycle_refs":
        _validate_retention_lifecycle(prefix, section, rejected)
    elif section_name == "custody_chain_refs":
        _require_true_fields(prefix, section, ("chain_reviewed",), rejected)
    elif section_name == "command_transcripts_digests":
        _require_true_fields(
            prefix,
            section,
            ("commands_read_only", "transcript_reviewed"),
            rejected,
        )
    elif section_name == "aggregate_ledger_refs":
        _require_true_fields(
            prefix,
            section,
            ("refs_bind_current_commit", "aggregate_reviewed", "ledger_reviewed"),
            rejected,
        )
    elif section_name == "pr_check_refs":
        _require_true_fields(prefix, section, ("checks_passed", "checks_reviewed"), rejected)
        pr_head_sha = str(section.get("pr_head_sha", "")).strip()
        if not _is_full_sha(pr_head_sha):
            rejected.append(f"{prefix}.pr_head_sha must be a 40-character hex SHA")
        elif current_commit_sha and pr_head_sha != current_commit_sha:
            rejected.append(f"{prefix}.pr_head_sha does not match current HEAD")
    elif section_name == "current_head_range":
        _validate_commit_pair(
            prefix,
            section.get("current_commit_sha"),
            section.get("current_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _require_true_fields(prefix, section, ("range_includes_current_commit",), rejected)
    elif section_name == "independent_reviewer_approval":
        _validate_independent_review(
            prefix,
            section,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    elif section_name == "nonclaimable_boundaries":
        _validate_nonclaimable_boundaries(prefix, section, rejected)

    _validate_required_lists(prefix, section, rejected)
    _validate_section_review_ref(prefix, section, rejected)
    _validate_acceptance_checks(prefix, section, rejected)
    _validate_not_future_section_timestamp(prefix, section, current_time, rejected)


def _validate_immutable_audit_events(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true_fields(
        prefix,
        section,
        ("append_only", "tamper_evident_chain", "audit_reviewed"),
        rejected,
    )
    required = set(_string_list(section.get("event_types_required")))
    observed = set(_string_list(section.get("event_types_observed")))
    refs = _mapping(section.get("immutable_audit_event_refs"))
    missing_required = sorted(REQUIRED_AUDIT_EVENTS - required)
    missing_observed = sorted(REQUIRED_AUDIT_EVENTS - observed)
    missing_refs = sorted(event for event in REQUIRED_AUDIT_EVENTS if _is_blank(refs.get(event)))
    if missing_required:
        rejected.append(f"{prefix}.event_types_required missing: {', '.join(missing_required)}")
    if missing_observed:
        rejected.append(f"{prefix}.event_types_observed missing: {', '.join(missing_observed)}")
    if missing_refs:
        rejected.append(f"{prefix}.immutable_audit_event_refs missing: {', '.join(missing_refs)}")


def _validate_authorized_download(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true_fields(
        prefix,
        section,
        ("tenant_isolation_verified", "public_downloads_disabled", "download_reviewed"),
        rejected,
    )
    scope = str(section.get("required_scope", "")).strip()
    if "evidence:read" not in scope:
        rejected.append(f"{prefix}.required_scope must include evidence:read")
    ttl = _int_or_none(section.get("signed_url_ttl_seconds"))
    if ttl is None or ttl <= 0 or ttl > MAX_SIGNED_URL_TTL_SECONDS:
        rejected.append(f"{prefix}.signed_url_ttl_seconds must be 1..900")


def _validate_object_checksum_version(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true_fields(
        prefix,
        section,
        ("object_versioning_enabled", "checksum_reviewed"),
        rejected,
    )
    if str(section.get("checksum_algorithm", "")).casefold() not in {"sha256", "sha-256"}:
        rejected.append(f"{prefix}.checksum_algorithm must be SHA-256")


def _validate_kms_private_storage(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    provider = str(section.get("provider", "")).strip()
    if provider not in ALLOWED_STORAGE_PROVIDERS:
        rejected.append(f"{prefix}.provider must be approved private object storage")
    if str(section.get("encryption_algorithm", "")).strip() not in KMS_ENCRYPTION_ALGORITHMS:
        rejected.append(f"{prefix}.encryption_algorithm is invalid")
    if _looks_public_bucket(section.get("bucket_or_container_ref")):
        rejected.append(f"{prefix}.bucket_or_container_ref must not be public")
    _require_true_fields(
        prefix,
        section,
        ("public_access_blocked", "storage_reviewed"),
        rejected,
    )
    if section.get("bucket_public") is not False:
        rejected.append(f"{prefix}.bucket_public must be false")


def _validate_retention_lifecycle(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    retention_days = _int_or_none(section.get("retention_days"))
    if retention_days is None or retention_days < 1:
        rejected.append(f"{prefix}.retention_days must be >= 1")
    _require_true_fields(
        prefix,
        section,
        (
            "legal_hold_overrides_lifecycle",
            "deletion_blocked_under_hold",
            "lifecycle_reviewed",
        ),
        rejected,
    )


def _validate_independent_review(
    prefix: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _require_true_fields(
        prefix,
        section,
        (
            "independent_reviewer",
            "no_self_review",
            "reviewer_approval",
            "blockers_acknowledged",
        ),
        rejected,
    )
    reviewer_id = str(section.get("reviewer_id", "")).strip().casefold()
    submitter_id = str(section.get("submitter_id", "")).strip().casefold()
    if reviewer_id and submitter_id and reviewer_id == submitter_id:
        rejected.append(f"{prefix}.reviewer_id must not match submitter_id")
    _validate_commit_pair(
        prefix,
        section.get("reviewed_commit_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_nonclaimable_boundaries(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append(f"{prefix}.official_bhs_score must be 0")
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "phase41_claimable_100",
        "production_or_live_evidence_claimed",
        "custody_audit_download_acceptance_claimed",
        "manual_review_claimed",
    )
    true_fields = ("shape_only_validation", "remaining_blockers_acknowledged")
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"{prefix}.{field} must be false")
    for field in true_fields:
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")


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
    if checked_at < captured_at:
        rejected.append("freshness_checked_at must not predate captured_at")
    if checked_at - captured_at > timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append("captured_at is stale for PHASE-41 audit/download packet")
    if now - captured_at > timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append("captured_at is older than max packet age")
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
        "custody_audit_download_acceptance_claimed",
        "helper_contacts_object_storage",
        "helper_verifies_kms",
        "helper_authenticates_legal_hold",
        "helper_verifies_immutable_audit",
        "helper_verifies_authorized_downloads",
        "manual_review_claimed",
    )
    true_fields = (
        "local_shape_only",
        "requires_real_audit_download_proof",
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


def _validate_required_lists(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in ("required_real_artifacts", "acceptance_checks"):
        values = section.get(field)
        if not isinstance(values, list) or not values or any(_is_blank(item) for item in values):
            rejected.append(f"{prefix}.{field} must be a non-empty list")


def _validate_section_review_ref(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if _is_blank(section.get("review_ref")):
        rejected.append(f"{prefix}.review_ref is required")


def _validate_acceptance_checks(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    checks = [str(item).casefold() for item in _string_list(section.get("acceptance_checks"))]
    required_markers = ("review", "commit")
    for marker in required_markers:
        if not any(marker in check for check in checks):
            rejected.append(f"{prefix}.acceptance_checks must mention {marker}")


def _validate_not_future_section_timestamp(
    prefix: str,
    section: Mapping[str, Any],
    current_time: datetime | None,
    rejected: list[str],
) -> None:
    if current_time is None:
        return
    for field, value in section.items():
        if not str(field).endswith("_at"):
            continue
        parsed = _parse_timestamp(str(value))
        if parsed is None:
            rejected.append(f"{prefix}.{field} must be ISO-8601")
            continue
        parsed, now = _normalize_for_compare(parsed, current_time)
        if parsed > now + timedelta(minutes=5):
            rejected.append(f"{prefix}.{field} is in the future")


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


def _validate_real_refs_and_digests(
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
    if isinstance(value, Mapping):
        for key, nested in value.items():
            _validate_ref_value(f"{path}.{key}", nested, rejected=rejected)
        return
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
    if _looks_public_bucket(text):
        rejected.append(f"{path} must not reference public object storage")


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
                or lowered.endswith("_refs")
                or lowered.endswith("_sha256")
                or lowered in {"artifact_ref", "review_ref"}
            ):
                if isinstance(nested, Mapping):
                    _validate_template_placeholder_map(nested_path, nested, rejected)
                else:
                    text = str(nested or "").strip()
                    if text and not _is_placeholder(text):
                        rejected.append(f"{nested_path} must be a placeholder in template")
            _validate_template_placeholders(nested_path, nested, rejected)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(f"{prefix}[{index}]", nested, rejected)


def _validate_template_placeholder_map(
    prefix: str,
    value: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for key, nested in value.items():
        text = str(nested or "").strip()
        if text and not _is_placeholder(text):
            rejected.append(f"{prefix}.{key} must be a placeholder in template")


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
            if _is_score_key(lowered) and _int_or_none(nested) not in (None, 0):
                rejected.append(f"{nested_path} must be 0")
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


def _validate_no_secret_like_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _validate_no_secret_like_values(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_no_secret_like_values(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            if pattern.search(value):
                rejected.append(f"{path} must not contain raw credentials or secrets")
                break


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
    return CustodyAuditDownloadAcceptanceResult(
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
    if isinstance(value, (list, tuple, set)):
        return not value
    return False


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        parsed = int(str(value))
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _is_ref_key(key: str) -> bool:
    return key.endswith("_ref") or key.endswith("_refs") or key == "artifact_ref"


def _is_claimable_key(key: str) -> bool:
    return key in {
        "claimable_100",
        "claimable_bhs_100",
        "phase41_claimable_100",
        "production_or_live_evidence_claimed",
        "custody_audit_download_acceptance_claimed",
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


def _looks_public_bucket(value: Any) -> bool:
    text = str(value or "").strip().casefold()
    return any(marker in text for marker in PUBLIC_BUCKET_MARKERS)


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
    if field == "immutable_audit_event_refs":
        return {event_type: "<immutable-audit-event-ref>" for event_type in REQUIRED_AUDIT_EVENTS}
    if field.endswith("_sha256") or field == "audit_chain_head_sha256":
        return "<sha256>"
    if field.endswith("_ref") or field.endswith("_refs"):
        return f"<{field}>"
    if field in {"event_types_required", "event_types_observed"}:
        return sorted(REQUIRED_AUDIT_EVENTS)
    if field in {
        "official_bhs_score",
        "active_hold_count",
        "retention_days",
        "signed_url_ttl_seconds",
    }:
        return 0
    if field in {
        "claimable_100",
        "claimable_bhs_100",
        "phase41_claimable_100",
        "production_or_live_evidence_claimed",
        "custody_audit_download_acceptance_claimed",
        "manual_review_claimed",
        "append_only",
        "tamper_evident_chain",
        "audit_reviewed",
        "retention_override_verified",
        "release_requires_legal_approval",
        "legal_reviewed",
        "tenant_isolation_verified",
        "public_downloads_disabled",
        "download_reviewed",
        "public_anonymous_denied",
        "wrong_tenant_denied",
        "denied_reviewed",
        "object_versioning_enabled",
        "checksum_reviewed",
        "public_access_blocked",
        "storage_reviewed",
        "legal_hold_overrides_lifecycle",
        "deletion_blocked_under_hold",
        "lifecycle_reviewed",
        "chain_reviewed",
        "commands_read_only",
        "transcript_reviewed",
        "refs_bind_current_commit",
        "aggregate_reviewed",
        "ledger_reviewed",
        "checks_passed",
        "checks_reviewed",
        "range_includes_current_commit",
        "independent_reviewer",
        "no_self_review",
        "reviewer_approval",
        "blockers_acknowledged",
    }:
        return False
    if field in {"shape_only_validation", "remaining_blockers_acknowledged"}:
        return True
    if field == "bucket_public":
        return False
    return f"<{field}>"


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This template is not production audit, legal hold, download, object "
        "storage, KMS, lifecycle, custody chain, command transcript, ledger, "
        "PR/check, or manual review evidence and cannot make BHS 100 claimable."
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
    },
    "remaining_blockers": phase41_custody_audit_download_acceptance_packet_blockers(),
}
