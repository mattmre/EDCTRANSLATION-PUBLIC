"""PHASE-42 runtime attestation template and shape validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-42 TSA, legal-hold, and retention runtime attestations. It does not call
a TSA, verify RFC3161 tokens, authenticate legal authority, enforce retention,
read credentials, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)
from edc_translation.legal_retention_evidence import BHS_100_BLOCKERS


PHASE_ID = "PHASE-42"
TEMPLATE_ARTIFACT_TYPE = "phase42_legal_retention_runtime_attestation_template"
REAL_ARTIFACT_TYPE = "phase42_legal_retention_runtime_attestation"
TEMPLATE_SCHEMA_VERSION = "phase42.legal_retention_runtime_attestation_template.v1"
REAL_SCHEMA_VERSION = "phase42.legal_retention_runtime_attestation.v1"
MAX_ATTESTATION_AGE_DAYS = 30

REQUIRED_SECTIONS = (
    "tsa_endpoint_approval",
    "rfc3161_roundtrip_verification",
    "legal_hold_status",
    "retention_policy_binding",
    "storage_retention_proof",
    "disposition_process",
    "approval_evidence",
    "manual_review_linkage",
    "current_repository_binding",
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
    "tsa_endpoint_approval": (
        "tsa_url",
        "tsa_url_reviewed",
        "tsa_endpoint_approval_ref",
        "tsa_policy_ref",
        "rfc3161_profile",
        "tsa_certificate_chain_ref",
        "network_destination_ref",
        "approved_at",
        "approved_by",
        "legal_review_ref",
        "security_review_ref",
    ),
    "rfc3161_roundtrip_verification": (
        "roundtrip_started_at",
        "roundtrip_completed_at",
        "request_artifact_sha256",
        "response_artifact_sha256",
        "message_digest_sha256",
        "timestamp_token_sha256",
        "verification_artifact_sha256",
        "verification_result",
        "verification_command_ref",
        "tsa_certificate_chain_ref",
        "nonce_ref",
        "verified_at",
        "verified_by",
    ),
    "legal_hold_status": (
        "legal_hold_status",
        "legal_hold_reviewed",
        "policy_ref",
        "matter_ref",
        "custodian_scope_ref",
        "hold_start_at",
        "release_authority_ref",
        "reviewed_at",
        "reviewed_by",
    ),
    "retention_policy_binding": (
        "policy_ref",
        "retention_policy",
        "retention_period",
        "retention_class",
        "keep_days",
        "cnpg_retention_policy",
        "evidence_retention_table_ref",
        "storage_backend_ref",
        "policy_approval_ref",
        "policy_reviewed",
        "reviewed_at",
        "reviewed_by",
    ),
    "storage_retention_proof": (
        "storage_backend_ref",
        "storage_retention_policy_ref",
        "storage_retention_proof_ref",
        "storage_retention_proof_sha256",
        "retention_policy",
        "retention_lock_enabled",
        "retention_mode",
        "retention_until_at",
        "object_versioning_enabled",
        "immutability_review_ref",
        "proof_reviewed_at",
    ),
    "disposition_process": (
        "disposition_process_ref",
        "disposition_runbook_ref",
        "disposition_approval_ref",
        "disposition_process_sha256",
        "disposition_reviewed",
        "deletion_sla",
        "hold_release_check_ref",
        "last_test_or_dry_run_ref",
        "reviewed_at",
    ),
    "approval_evidence": (
        "approval_status",
        "legal_approved",
        "security_reviewed",
        "operator_approved",
        "legal_approval_ref",
        "security_approval_ref",
        "operator_approval_ref",
        "approved_by",
        "approved_at",
        "scope",
    ),
    "manual_review_linkage": (
        "reviewer_id",
        "reviewed_commit",
        "reviewed_range",
        "manual_review_ref",
        "score_artifact_ref",
        "blockers_acknowledged",
        "disproof_attempt_summary",
        "no_self_review",
        "reviewed_at",
    ),
    "current_repository_binding": (
        "current_commit",
        "reviewed_range",
        "repository_remote_ref",
        "evidence_bundle_ref",
        "evidence_bundle_sha256",
        "binding_review_ref",
        "range_includes_current_commit",
        "git_status_ref",
    ),
}

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder",
    "template_required",
}

REAL_REVIEW_STATUSES = {
    "active-reviewed",
    "approved-with-conditions",
    "manual-reviewed",
    "retention-enforced-reviewed",
    "reviewed-approved",
    "reviewed-none-active",
    "verified",
}

CLAIMING_STATUSES = {
    "approved",
    "bhs100",
    "claimable",
    "complete",
    "current",
    "enforced",
    "passed",
    "proven",
    "ready_for_claim",
    "satisfied",
    "score100",
    "valid",
    "validated",
}

ALLOWED_LEGAL_HOLD_STATUSES = {
    "active",
    "inactive-reviewed",
    "reviewed-none-active",
}

ALLOWED_RETENTION_CLASSES = {
    "commit",
    "external-artifact",
    "hash-only",
    "local-only",
    "redacted-summary",
}

ALLOWED_APPROVAL_STATUSES = {
    "approved-with-conditions",
    "reviewed-approved",
}

ALLOWED_RETENTION_MODES = {
    "compliance",
    "governance",
    "immutable",
    "locked",
    "worm",
}

FORBIDDEN_SECRET_KEYS = {
    "access_token",
    "api_key",
    "auth_token",
    "authorization",
    "bearer_token",
    "client_secret",
    "credential",
    "credentials",
    "id_token",
    "password",
    "private_key",
    "refresh_token",
    "secret",
    "secret_value",
    "secret_values",
    "token",
}

SECRET_KEY_TOKENS = (
    "access_token",
    "api_key",
    "auth_token",
    "authorization",
    "bearer",
    "client_secret",
    "credential",
    "id_token",
    "password",
    "plaintext_secret",
    "private_key",
    "refresh_token",
    "secret_value",
)

SECRET_SAFE_KEYS = {
    "contains_secret_values",
}

FAKE_OR_PLACEHOLDER_MARKERS = (
    "dummy",
    "fake",
    "mock",
    "placeholder",
    "sample",
    "template",
)

RUNTIME_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-42.",
    "Reviewed production TSA endpoint approval artifact must be attached.",
    "Reviewed RFC3161 request, response, token, and verification digests must be attached.",
    "Reviewed legal-hold status artifact must be attached for the evidence scope.",
    "Approved retention policy binding must attach CNPG/object-store/BHK retention refs.",
    "Reviewed storage retention proof must demonstrate enforced retention or immutability.",
    "Reviewed disposition process must bind hold-release checks and deletion workflow.",
    "Legal, security, and operator approval artifacts must be attached.",
    "Independent manual score review must bind the current commit and reviewed range.",
    *BHS_100_BLOCKERS,
)


def phase42_legal_retention_runtime_attestation_contract() -> dict[str, Any]:
    """Return the PHASE-42 runtime attestation template contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "non_evidence_legal_retention_runtime_attestation_template",
        "template_only": True,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "tsa_verification_claimed": False,
        "retention_enforcement_claimed": False,
        "manual_review_claimed": False,
        "claimable_bhs_100": False,
        "max_attestation_age_days": MAX_ATTESTATION_AGE_DAYS,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_artifact_statuses": sorted(REAL_REVIEW_STATUSES),
        "claiming_statuses_rejected_for_templates": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": list(RUNTIME_BLOCKERS),
    }


def load_phase42_legal_retention_runtime_attestation(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-42 runtime attestation JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase42_legal_retention_runtime_attestation(payload)


def validate_phase42_legal_retention_runtime_attestation(
    payload: Any,
) -> dict[str, Any]:
    """Validate a PHASE-42 template or externally supplied attestation shape.

    A valid template result proves only that the placeholder slots and
    fail-closed guardrails exist. A valid real-artifact shape proves only local
    field consistency; external TSA, legal, retention, and manual review
    artifacts remain required before any BHS 100 claim.
    """

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            real_artifact_shape_valid=False,
            missing=[],
            rejected=["PHASE-42 runtime attestation must be a JSON object"],
            validated_sections=[],
        )

    _validate_top_level(payload, missing=missing, rejected=rejected)

    template_only = payload.get("template_only") is True
    real_artifact_mode = payload.get("template_only") is False
    sections = _mapping(payload.get("sections"))
    validated_sections: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        validated_sections.append(section_name)
        _validate_section(
            section_name,
            section,
            template_only=template_only,
            real_artifact_mode=real_artifact_mode,
            missing=missing,
            rejected=rejected,
        )

    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )

    if not _string_list(payload.get("required_before_phase42_close")):
        rejected.append("required_before_phase42_close must be a non-empty list")

    if real_artifact_mode:
        _validate_real_top_level(payload, rejected=rejected)
        _validate_real_section_consistency(
            payload,
            sections,
            missing=missing,
            rejected=rejected,
        )

    _reject_recursive_overclaims(
        payload,
        template_only=template_only,
        real_artifact_mode=real_artifact_mode,
        rejected=rejected,
    )
    _reject_secret_fields(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        real_artifact_shape_valid=real_artifact_mode and not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase42_legal_retention_runtime_attestation_blockers() -> list[str]:
    """Return blockers that remain until reviewed runtime artifacts exist."""

    return list(RUNTIME_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "template_only",
        "evidence_status",
        "brutal_honesty_kit",
        "environment",
        "repository_revision",
        "reviewed_range",
        "captured_at",
        "freshness_checked_at",
        "sections",
        "claimability_guardrails",
        "required_before_phase42_close",
    ):
        if _is_blank(payload.get(field)):
            missing.append(field)

    template_only = payload.get("template_only") is True
    real_artifact_mode = payload.get("template_only") is False
    if template_only and _is_blank(payload.get("template_notice")):
        missing.append("template_notice")

    if template_only:
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != "template_non_evidence":
            rejected.append("evidence_status must be template_non_evidence")
    elif real_artifact_mode:
        if payload.get("artifact_type") != REAL_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {REAL_ARTIFACT_TYPE}")
        if payload.get("schema_version") != REAL_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {REAL_SCHEMA_VERSION}")
        if payload.get("evidence_status") != "external_runtime_attestation_shape_only":
            rejected.append(
                "evidence_status must be external_runtime_attestation_shape_only"
            )
    else:
        rejected.append(
            "template_only must be true for templates or false for real artifact shape"
        )

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    real_artifact_mode: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        *REQUIRED_COMMON_SECTION_FIELDS,
        *SECTION_REQUIRED_FIELDS[section_name],
    ):
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    if template_only:
        if status not in TEMPLATE_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be one of {sorted(TEMPLATE_STATUSES)}"
            )
        if status.casefold() in CLAIMING_STATUSES:
            rejected.append(f"sections.{section_name}.status must not claim evidence")
        for ref_field in ("artifact_ref", "review_ref"):
            ref = str(section.get(ref_field, "")).strip()
            if ref and not _is_placeholder(ref):
                rejected.append(
                    f"sections.{section_name}.{ref_field} must be a placeholder, not a real evidence ref"
                )
    elif real_artifact_mode:
        if status not in REAL_REVIEW_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be one of {sorted(REAL_REVIEW_STATUSES)}"
            )
        for ref_field in ("artifact_ref", "review_ref"):
            ref = str(section.get(ref_field, "")).strip()
            if not ref or _is_placeholder(ref):
                rejected.append(
                    f"sections.{section_name}.{ref_field} must reference a reviewed real artifact"
                )

    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list real artifacts needed before close"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list checks needed before close"
        )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "phase42_claimable_100",
        "claimable_bhs_100",
        "official_bhs_score",
        "phase42_score_claimed",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "tsa_verification_claimed",
        "retention_enforcement_claimed",
        "manual_review_claimed",
        "contains_secret_values",
        "requires_real_reviewed_external_artifacts",
        "reject_template_as_evidence",
        "shape_only_validation",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "phase42_claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "tsa_verification_claimed",
        "retention_enforcement_claimed",
        "manual_review_claimed",
        "contains_secret_values",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("official_bhs_score", "phase42_score_claimed"):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in (
        "requires_real_reviewed_external_artifacts",
        "reject_template_as_evidence",
        "shape_only_validation",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_real_top_level(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if payload.get("environment") != "production":
        rejected.append("environment must be production for PHASE-42 runtime attestation")

    repository_revision = str(payload.get("repository_revision", "")).strip()
    if not _is_commit_sha(repository_revision):
        rejected.append("repository_revision must identify the current commit SHA")

    reviewed_range = str(payload.get("reviewed_range", "")).strip()
    if not _is_reviewed_range(reviewed_range):
        rejected.append("reviewed_range must be an explicit commit range")
    elif repository_revision and repository_revision not in reviewed_range:
        rejected.append("reviewed_range must bind repository_revision")

    captured_at = _parse_timestamp(str(payload.get("captured_at", "")))
    freshness_checked_at = _parse_timestamp(str(payload.get("freshness_checked_at", "")))
    if not captured_at:
        rejected.append("captured_at must be an ISO-8601 timestamp")
    if not freshness_checked_at:
        rejected.append("freshness_checked_at must be an ISO-8601 timestamp")
    if captured_at and freshness_checked_at:
        _reject_stale_timestamp(
            "captured_at",
            captured_at,
            checked_at=freshness_checked_at,
            rejected=rejected,
        )


def _validate_real_section_consistency(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    freshness_checked_at = _parse_timestamp(str(payload.get("freshness_checked_at", "")))
    repository_revision = str(payload.get("repository_revision", "")).strip()
    reviewed_range = str(payload.get("reviewed_range", "")).strip()

    tsa = _mapping(sections.get("tsa_endpoint_approval"))
    roundtrip = _mapping(sections.get("rfc3161_roundtrip_verification"))
    legal_hold = _mapping(sections.get("legal_hold_status"))
    retention = _mapping(sections.get("retention_policy_binding"))
    storage = _mapping(sections.get("storage_retention_proof"))
    disposition = _mapping(sections.get("disposition_process"))
    approvals = _mapping(sections.get("approval_evidence"))
    manual = _mapping(sections.get("manual_review_linkage"))
    binding = _mapping(sections.get("current_repository_binding"))

    _validate_tsa_endpoint_approval(
        tsa,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )
    _validate_rfc3161_roundtrip(
        roundtrip,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )
    _validate_legal_hold_status(
        legal_hold,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )
    _validate_retention_policy_binding(
        retention,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )
    _validate_storage_retention_proof(
        storage,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )
    _validate_disposition_process(
        disposition,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )
    _validate_approval_evidence(
        approvals,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )
    _validate_manual_review_linkage(
        manual,
        repository_revision=repository_revision,
        reviewed_range=reviewed_range,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )
    _validate_current_repository_binding(
        binding,
        repository_revision=repository_revision,
        reviewed_range=reviewed_range,
        rejected=rejected,
    )

    tsa_chain = str(tsa.get("tsa_certificate_chain_ref", "")).strip()
    roundtrip_chain = str(roundtrip.get("tsa_certificate_chain_ref", "")).strip()
    if tsa_chain and roundtrip_chain and tsa_chain != roundtrip_chain:
        rejected.append(
            "sections.rfc3161_roundtrip_verification.tsa_certificate_chain_ref must match TSA approval"
        )

    retention_backend = str(retention.get("storage_backend_ref", "")).strip()
    storage_backend = str(storage.get("storage_backend_ref", "")).strip()
    if retention_backend and storage_backend and retention_backend != storage_backend:
        rejected.append(
            "sections.storage_retention_proof.storage_backend_ref must match retention policy binding"
        )

    retention_policy = str(retention.get("retention_policy", "")).strip()
    storage_policy = str(storage.get("retention_policy", "")).strip()
    if retention_policy and storage_policy and retention_policy != storage_policy:
        rejected.append(
            "sections.storage_retention_proof.retention_policy must match retention policy binding"
        )

    if _is_blank(binding.get("current_commit")):
        missing.append("sections.current_repository_binding.current_commit")


def _validate_tsa_endpoint_approval(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    tsa_url = str(section.get("tsa_url", "")).strip()
    if not _is_https_url(tsa_url):
        rejected.append("sections.tsa_endpoint_approval.tsa_url must be an HTTPS URL")
    if _is_local_url(tsa_url):
        rejected.append("sections.tsa_endpoint_approval.tsa_url must not be localhost")
    if section.get("tsa_url_reviewed") is not True:
        rejected.append("sections.tsa_endpoint_approval.tsa_url_reviewed must be true")

    profile = str(section.get("rfc3161_profile", "")).casefold()
    if "rfc3161" not in profile and "rfc-3161" not in profile:
        rejected.append("sections.tsa_endpoint_approval.rfc3161_profile must name RFC3161")

    _reject_local_reference(
        "sections.tsa_endpoint_approval.network_destination_ref",
        str(section.get("network_destination_ref", "")),
        rejected=rejected,
    )
    _validate_recent_field(
        "sections.tsa_endpoint_approval.approved_at",
        str(section.get("approved_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_rfc3161_roundtrip(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    started = _validate_recent_field(
        "sections.rfc3161_roundtrip_verification.roundtrip_started_at",
        str(section.get("roundtrip_started_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )
    completed = _validate_recent_field(
        "sections.rfc3161_roundtrip_verification.roundtrip_completed_at",
        str(section.get("roundtrip_completed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )
    verified = _validate_recent_field(
        "sections.rfc3161_roundtrip_verification.verified_at",
        str(section.get("verified_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )
    if started and completed and completed < started:
        rejected.append(
            "sections.rfc3161_roundtrip_verification.roundtrip_completed_at must be >= started"
        )
    if completed and verified and verified < completed:
        rejected.append(
            "sections.rfc3161_roundtrip_verification.verified_at must be >= completed"
        )
    if section.get("verification_result") != "verified":
        rejected.append(
            "sections.rfc3161_roundtrip_verification.verification_result must be verified"
        )
    for field in (
        "request_artifact_sha256",
        "response_artifact_sha256",
        "message_digest_sha256",
        "timestamp_token_sha256",
        "verification_artifact_sha256",
    ):
        if not _is_sha256_ref(str(section.get(field, ""))):
            rejected.append(f"sections.rfc3161_roundtrip_verification.{field} must be SHA-256")


def _validate_legal_hold_status(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    status = str(section.get("legal_hold_status", "")).strip()
    if status not in ALLOWED_LEGAL_HOLD_STATUSES:
        rejected.append("sections.legal_hold_status.legal_hold_status is not approved")
    if section.get("legal_hold_reviewed") is not True:
        rejected.append("sections.legal_hold_status.legal_hold_reviewed must be true")
    matter_ref = str(section.get("matter_ref", "")).strip().casefold()
    if status == "active" and matter_ref in {"", "none", "none-active", "n/a"}:
        rejected.append("sections.legal_hold_status.matter_ref is required for active hold")
    if status == "active":
        _validate_recent_field(
            "sections.legal_hold_status.hold_start_at",
            str(section.get("hold_start_at", "")),
            checked_at=checked_at,
            rejected=rejected,
        )
    _validate_recent_field(
        "sections.legal_hold_status.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_retention_policy_binding(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("policy_reviewed") is not True:
        rejected.append("sections.retention_policy_binding.policy_reviewed must be true")
    retention_class = str(section.get("retention_class", "")).strip()
    if retention_class not in ALLOWED_RETENTION_CLASSES:
        rejected.append("sections.retention_policy_binding.retention_class is not approved")
    keep_days = _int_or_none(section.get("keep_days"))
    if keep_days is None or keep_days < 1:
        rejected.append("sections.retention_policy_binding.keep_days must be positive")
    retention_policy = str(section.get("retention_policy", "")).strip()
    cnpg_policy = str(section.get("cnpg_retention_policy", "")).strip()
    if retention_policy and cnpg_policy and retention_policy != cnpg_policy:
        rejected.append(
            "sections.retention_policy_binding.cnpg_retention_policy must match retention_policy"
        )
    _validate_recent_field(
        "sections.retention_policy_binding.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_storage_retention_proof(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("retention_lock_enabled") is not True:
        rejected.append(
            "sections.storage_retention_proof.retention_lock_enabled must be true"
        )
    if section.get("object_versioning_enabled") is not True:
        rejected.append(
            "sections.storage_retention_proof.object_versioning_enabled must be true"
        )
    retention_mode = str(section.get("retention_mode", "")).strip().casefold()
    if retention_mode not in ALLOWED_RETENTION_MODES:
        rejected.append("sections.storage_retention_proof.retention_mode is not approved")
    if not _is_sha256_ref(str(section.get("storage_retention_proof_sha256", ""))):
        rejected.append(
            "sections.storage_retention_proof.storage_retention_proof_sha256 must be SHA-256"
        )

    retention_until = _parse_timestamp(str(section.get("retention_until_at", "")))
    if not retention_until:
        rejected.append(
            "sections.storage_retention_proof.retention_until_at must be ISO-8601"
        )
    elif checked_at and retention_until <= checked_at:
        rejected.append(
            "sections.storage_retention_proof.retention_until_at must be after freshness_checked_at"
        )
    _validate_recent_field(
        "sections.storage_retention_proof.proof_reviewed_at",
        str(section.get("proof_reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_disposition_process(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("disposition_reviewed") is not True:
        rejected.append("sections.disposition_process.disposition_reviewed must be true")
    if not _is_sha256_ref(str(section.get("disposition_process_sha256", ""))):
        rejected.append(
            "sections.disposition_process.disposition_process_sha256 must be SHA-256"
        )
    _validate_recent_field(
        "sections.disposition_process.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_approval_evidence(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    approval_status = str(section.get("approval_status", "")).strip()
    if approval_status not in ALLOWED_APPROVAL_STATUSES:
        rejected.append("sections.approval_evidence.approval_status is not approved")
    for field in ("legal_approved", "security_reviewed", "operator_approved"):
        if section.get(field) is not True:
            rejected.append(f"sections.approval_evidence.{field} must be true")
    _validate_recent_field(
        "sections.approval_evidence.approved_at",
        str(section.get("approved_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )
    scope = str(section.get("scope", "")).casefold()
    for token in ("tsa", "timestamp", "legal", "retention", "storage", "commit"):
        if token not in scope:
            rejected.append(
                "sections.approval_evidence.scope must cover TSA, timestamp, legal hold, retention, storage, and commit"
            )
            break


def _validate_manual_review_linkage(
    section: Mapping[str, Any],
    *,
    repository_revision: str,
    reviewed_range: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    reviewed_commit = str(section.get("reviewed_commit", "")).strip()
    if not _is_commit_sha(reviewed_commit):
        rejected.append(
            "sections.manual_review_linkage.reviewed_commit must identify the reviewed commit"
        )
    if repository_revision and reviewed_commit and reviewed_commit != repository_revision:
        rejected.append(
            "sections.manual_review_linkage.reviewed_commit must match repository_revision"
        )
    section_range = str(section.get("reviewed_range", "")).strip()
    if reviewed_range and section_range != reviewed_range:
        rejected.append(
            "sections.manual_review_linkage.reviewed_range must match top-level reviewed_range"
        )
    if section.get("blockers_acknowledged") is not True:
        rejected.append(
            "sections.manual_review_linkage.blockers_acknowledged must be true"
        )
    if section.get("no_self_review") is not True:
        rejected.append("sections.manual_review_linkage.no_self_review must be true")
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 20:
        rejected.append(
            "sections.manual_review_linkage.disproof_attempt_summary must summarize review attempts"
        )
    _validate_recent_field(
        "sections.manual_review_linkage.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_current_repository_binding(
    section: Mapping[str, Any],
    *,
    repository_revision: str,
    reviewed_range: str,
    rejected: list[str],
) -> None:
    current_commit = str(section.get("current_commit", "")).strip()
    if not _is_commit_sha(current_commit):
        rejected.append(
            "sections.current_repository_binding.current_commit must identify the current commit"
        )
    if repository_revision and current_commit and current_commit != repository_revision:
        rejected.append(
            "sections.current_repository_binding.current_commit must match repository_revision"
        )
    section_range = str(section.get("reviewed_range", "")).strip()
    if reviewed_range and section_range != reviewed_range:
        rejected.append(
            "sections.current_repository_binding.reviewed_range must match top-level reviewed_range"
        )
    if current_commit and section_range and current_commit not in section_range:
        rejected.append(
            "sections.current_repository_binding.reviewed_range must bind current_commit"
        )
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_repository_binding.range_includes_current_commit must be true"
        )
    if not _is_sha256_ref(str(section.get("evidence_bundle_sha256", ""))):
        rejected.append(
            "sections.current_repository_binding.evidence_bundle_sha256 must be SHA-256"
        )
    _reject_local_reference(
        "sections.current_repository_binding.repository_remote_ref",
        str(section.get("repository_remote_ref", "")),
        rejected=rejected,
    )


def _validate_recent_field(
    path: str,
    value: str,
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> datetime | None:
    parsed = _parse_timestamp(value)
    if not parsed:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return None
    if checked_at:
        _reject_stale_timestamp(path, parsed, checked_at=checked_at, rejected=rejected)
    return parsed


def _reject_stale_timestamp(
    path: str,
    timestamp: datetime,
    *,
    checked_at: datetime,
    rejected: list[str],
) -> None:
    if timestamp > checked_at + timedelta(minutes=5):
        rejected.append(f"{path} must not be after freshness_checked_at")
        return
    if checked_at - timestamp > timedelta(days=MAX_ATTESTATION_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-42 runtime attestation")


def _reject_recursive_overclaims(
    value: Any,
    *,
    template_only: bool,
    real_artifact_mode: bool,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in {
                "bhs_100_claimed",
                "claimable_100",
                "claimable_bhs_100",
                "current_repo_claimable",
                "final_claimable",
                "legal_approval_claimed",
                "manual_review_claimed",
                "phase42_claimable_100",
                "production_or_live_evidence_claimed",
                "retention_enforcement_claimed",
                "tsa_verification_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in {
                "official_bhs_score",
                "official_score",
                "phase42_bhs_score",
                "phase42_score_claimed",
                "production_live_score",
            } and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                template_only
                and lowered == "status"
                and str(nested).strip().casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not claim current evidence")
            if template_only and lowered.endswith("_ref") and isinstance(nested, str):
                nested_text = nested.strip()
                if nested_text and not _is_placeholder(nested_text):
                    rejected.append(f"{nested_path} must be a placeholder in a template")
            if real_artifact_mode and isinstance(nested, str):
                nested_text = nested.strip()
                if _is_placeholder(nested_text):
                    rejected.append(
                        f"{nested_path} must not be a placeholder in real artifact shape"
                    )
                if _has_fake_or_placeholder_marker(nested_text):
                    rejected.append(
                        f"{nested_path} must not contain fake/sample/template markers"
                    )
            _reject_recursive_overclaims(
                nested,
                template_only=template_only,
                real_artifact_mode=real_artifact_mode,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                template_only=template_only,
                real_artifact_mode=real_artifact_mode,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEYS
                or any(token in lowered for token in SECRET_KEY_TOKENS)
            ):
                rejected.append(f"{nested_path} must not contain secret-like metadata")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_local_reference(name: str, value: str, *, rejected: list[str]) -> None:
    text = value.strip()
    lowered = text.casefold()
    if any(token in lowered for token in ("localhost", "127.0.0.1", "::1")):
        rejected.append(f"{name} must not reference localhost")
    parsed = urlparse(text)
    if parsed.scheme in {"http", "https"}:
        if parsed.scheme != "https":
            rejected.append(f"{name} must be HTTPS for production evidence")
        if _is_local_host(parsed.hostname or ""):
            rejected.append(f"{name} must not reference localhost")


def _result(
    *,
    template_shape_valid: bool,
    real_artifact_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "phase42_legal_retention_runtime_attestation_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_shape_valid": template_shape_valid,
        "real_artifact_shape_valid": real_artifact_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_legal_approval": False,
        "helper_claims_tsa_verification": False,
        "helper_claims_retention_enforcement": False,
        "helper_claims_manual_review": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(RUNTIME_BLOCKERS),
    }




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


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


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_commit_sha(value: str) -> bool:
    stripped = value.strip()
    return 7 <= len(stripped) <= 40 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_reviewed_range(value: str) -> bool:
    stripped = value.strip()
    return not _is_placeholder(stripped) and (".." in stripped or "..." in stripped)


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _is_https_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _is_local_url(value: str) -> bool:
    return _is_local_host(urlparse(value).hostname or "")


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _has_fake_or_placeholder_marker(value: str) -> bool:
    lowered = value.casefold()
    return any(marker in lowered for marker in FAKE_OR_PLACEHOLDER_MARKERS)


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
        return parsed
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)
