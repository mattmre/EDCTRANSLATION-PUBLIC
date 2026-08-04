"""PHASE-43 cloud residency runtime-attestation shape validation.

This module validates a non-evidence template and supplied PHASE-43 cloud
residency runtime-attestation shapes. It does not call cloud providers, read
credentials, authenticate legal artifacts, verify production smoke output, or
make BHS 100 claimable.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)
from edc_translation.cloud_residency_approval_bundle import (
    BHS_100_BLOCKERS as APPROVAL_BUNDLE_BLOCKERS,
)


PHASE_ID = "PHASE-43"
TEMPLATE_ARTIFACT_TYPE = "phase43_cloud_residency_runtime_attestation_template"
REAL_ARTIFACT_TYPE = "phase43_cloud_residency_runtime_attestation"
TEMPLATE_SCHEMA_VERSION = "phase43.cloud_residency_runtime_attestation_template.v1"
REAL_SCHEMA_VERSION = "phase43.cloud_residency_runtime_attestation.v1"
MAX_ATTESTATION_AGE_DAYS = 30

REQUIRED_SECTIONS = (
    "reviewed_cloud_region",
    "provider_service_identity",
    "residency_boundary_proof",
    "baa_legal_equivalent",
    "zero_retention_no_training",
    "dpa_subprocessor_terms",
    "production_smoke_artifact",
    "secret_safe_metadata_scan",
    "command_transcripts",
    "artifact_digests",
    "current_commit_binding",
    "manual_review_linkage",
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
    "reviewed_cloud_region": (
        "provider_region",
        "requested_region",
        "data_processing_region",
        "data_storage_region",
        "approved_regions",
        "residency_policy_ref",
        "cross_border_transfer_policy_ref",
        "residency_reviewed",
        "residency_approved",
        "reviewed_at",
        "reviewed_by",
    ),
    "provider_service_identity": (
        "provider_id",
        "provider_family",
        "provider_service",
        "provider_account_ref",
        "tenant_id",
        "tenant_policy_ref",
        "service_endpoint_ref",
        "network_destination_ref",
        "secret_manager_ref",
        "provider_identity_reviewed",
        "tenant_policy_allows_provider",
        "provider_approved",
        "legal_approved",
        "security_reviewed",
        "operator_approved",
        "approved_at",
        "approved_by",
        "scope",
    ),
    "residency_boundary_proof": (
        "boundary_policy_ref",
        "processing_boundary_ref",
        "storage_boundary_ref",
        "approved_regions",
        "data_processing_region",
        "data_storage_region",
        "no_cross_border_transfer",
        "boundary_test_artifact_ref",
        "boundary_artifact_sha256",
        "residency_boundary_reviewed",
        "boundary_verified_at",
        "boundary_verified_by",
    ),
    "baa_legal_equivalent": (
        "agreement_type",
        "agreement_ref",
        "covered_entity_or_equivalent_ref",
        "effective_at",
        "signed_by_ref",
        "baa_or_legal_equivalent_reviewed",
        "legal_reviewed",
        "legal_reviewed_at",
        "phi_or_sensitive_data_scope",
    ),
    "zero_retention_no_training": (
        "provider_policy_ref",
        "zero_retention_confirmed",
        "no_training_confirmed",
        "log_retention_policy",
        "retention_duration",
        "deletion_sla",
        "security_reviewed",
        "reviewed_at",
    ),
    "dpa_subprocessor_terms": (
        "dpa_ref",
        "subprocessor_list_ref",
        "dpa_reviewed",
        "subprocessors_reviewed",
        "data_transfer_terms_ref",
        "breach_notification_terms_ref",
        "model_training_opt_out_ref",
        "effective_at",
        "reviewed_at",
    ),
    "production_smoke_artifact": (
        "smoke_artifact_ref",
        "smoke_environment",
        "provider_id",
        "provider_family",
        "provider_service",
        "production_endpoint_ref",
        "request_corpus_ref",
        "result_artifact_sha256",
        "smoke_command_name",
        "smoke_passed",
        "executed_at",
        "reviewed_by",
    ),
    "secret_safe_metadata_scan": (
        "metadata_artifact_ref",
        "metadata_artifact_sha256",
        "redaction_review_ref",
        "contains_secret_values",
        "credential_values_recorded",
        "allowed_secret_reference_kinds",
        "secret_manager_ref",
        "no_plaintext_secret_scan_ref",
        "scan_artifact_sha256",
        "scan_passed",
        "reviewed_at",
        "reviewed_by",
    ),
    "command_transcripts": ("items",),
    "artifact_digests": ("items",),
    "current_commit_binding": (
        "current_commit_sha",
        "current_commit_range",
        "binding_ref",
        "binding_sha256",
        "binding_status",
        "range_includes_current_commit",
        "repository_remote_ref",
        "git_status_ref",
    ),
    "manual_review_linkage": (
        "reviewer_id",
        "independent_reviewer",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "manual_review_ref",
        "manual_review_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
        "disproof_attempt_summary",
        "blockers_acknowledged",
        "no_self_review",
        "reviewed_at",
    ),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)
REAL_REVIEW_STATUSES = frozenset(
    {
        "approved-with-conditions",
        "current-reviewed",
        "manual-reviewed",
        "passed-reviewed",
        "reviewed-approved",
        "scan-reviewed",
        "verified",
        "verified-reviewed",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "approved",
        "bhs100",
        "claimable",
        "complete",
        "current",
        "passed",
        "production_validated",
        "proven",
        "ready_for_claim",
        "satisfied",
        "score100",
        "valid",
        "validated",
    }
)
REAL_EVIDENCE_STATUSES = frozenset(
    {
        "external_runtime_attestation_shape_only",
        "synthetic_runtime_attestation_shape_only",
    }
)
ALLOWED_AGREEMENT_TYPES = frozenset(
    {"baa", "baa-equivalent", "dpa-with-hipaa-equivalent", "legal-equivalent"}
)
ALLOWED_ZERO_RETENTION_DURATIONS = frozenset(
    {"0", "0d", "none", "no-retention", "request-only", "zero"}
)
ALLOWED_SECRET_REFERENCE_KINDS = frozenset(
    {"external_secret_ref", "secret_manager_ref", "vault_path_ref"}
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "cloud_region_review",
        "provider_service_identity_review",
        "residency_boundary_verification",
        "legal_terms_review",
        "production_smoke",
        "secret_safe_metadata_scan",
        "artifact_digest_review",
        "manual_review_linkage_validation",
    }
)
REQUIRED_COMMAND_FIELDS = (
    "name",
    "command",
    "transcript_ref",
    "transcript_sha256",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "captured_at",
)
REQUIRED_DIGEST_NAMES = frozenset(
    {
        "cloud_region_review_artifact",
        "provider_service_identity_artifact",
        "residency_boundary_proof_artifact",
        "baa_legal_equivalent_artifact",
        "zero_retention_no_training_artifact",
        "dpa_subprocessor_terms_artifact",
        "production_smoke_artifact",
        "secret_safe_metadata_scan_artifact",
        "command_transcripts_index",
        "manual_review_artifact",
    }
)
REQUIRED_DIGEST_FIELDS = (
    "name",
    "artifact_ref",
    "sha256",
    "digest_algorithm",
    "reviewed",
)
LOCAL_OR_DEV_ENVIRONMENTS = frozenset(
    {"dev", "development", "local", "local-staging-candidate", "localhost", "mock", "test"}
)
BLOCKED_IDENTITIES = frozenset(
    {
        "approver",
        "fake",
        "fake-reviewer",
        "independent-reviewer",
        "operator",
        "reviewer",
        "self",
        "security",
        "tbd",
        "todo",
        "unknown",
    }
)
FAKE_OR_PLACEHOLDER_MARKERS = (
    "dummy",
    "fake",
    "localhost",
    "mock",
    "placeholder",
    "sample",
    "template",
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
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
)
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
    "secret_values",
)
SECRET_SAFE_KEYS = frozenset(
    {
        "allowed_secret_reference_kinds",
        "contains_secret_values",
        "credential_values_recorded",
        "no_plaintext_secret_scan_ref",
        "secret_manager_ref",
    }
)

RUNTIME_ATTESTATION_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-43.",
    "Reviewed cloud residency region approval artifact must be attached.",
    "Reviewed provider and service identity approval must bind tenant, region, network, and secret manager.",
    "Reviewed residency boundary proof must demonstrate processing and storage remain in approved regions.",
    "Reviewed BAA or legal-equivalent artifact must be attached.",
    "Reviewed zero-retention and no-training provider proof must be attached.",
    "Reviewed DPA and subprocessor terms must be attached.",
    "Reviewed production cloud-provider smoke artifact must be attached.",
    "Reviewed secret-safe metadata scan, command transcripts, and artifact digests must be attached.",
    "Current commit/range binding and independent manual review linkage must be attached.",
    *APPROVAL_BUNDLE_BLOCKERS,
)


def phase43_cloud_residency_runtime_attestation_contract() -> dict[str, Any]:
    """Return the PHASE-43 runtime-attestation shape contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "cloud_residency_runtime_attestation_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "calls_cloud_provider": False,
        "authenticates_legal_artifacts": False,
        "verifies_production_smoke": False,
        "authenticates_reviewers": False,
        "template_only": True,
        "claimable_bhs_100": False,
        "max_attestation_age_days": MAX_ATTESTATION_AGE_DAYS,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_digest_names": sorted(REQUIRED_DIGEST_NAMES),
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_artifact_statuses": sorted(REAL_REVIEW_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": phase43_cloud_residency_runtime_attestation_blockers(),
    }


def load_phase43_cloud_residency_runtime_attestation(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
) -> dict[str, Any]:
    """Load and validate a PHASE-43 runtime-attestation JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase43_cloud_residency_runtime_attestation(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def validate_phase43_cloud_residency_runtime_attestation(
    payload: Any,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
) -> dict[str, Any]:
    """Validate a PHASE-43 template or externally supplied attestation shape.

    A valid template result proves only that placeholder slots and guardrails
    exist. A valid supplied shape proves only local field consistency; external
    cloud, legal, production smoke, and manual review artifacts remain required
    before any BHS 100 claim.
    """

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            runtime_attestation_shape_valid=False,
            missing=[],
            rejected=["PHASE-43 runtime attestation must be a JSON object"],
            validated_sections=[],
        )

    _validate_top_level(
        payload,
        current_commit_sha=current_commit_sha or "",
        current_commit_range=current_commit_range or "",
        missing=missing,
        rejected=rejected,
    )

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

    if not _string_list(payload.get("required_before_phase43_close")):
        rejected.append("required_before_phase43_close must be a non-empty list")

    if real_artifact_mode:
        _validate_real_top_level(
            payload,
            current_commit_sha=current_commit_sha or "",
            current_commit_range=current_commit_range or "",
            rejected=rejected,
        )
        _validate_real_section_consistency(payload, sections, rejected=rejected)
        _reject_invalid_sha256_fields(payload, rejected=rejected)

    _reject_recursive_overclaims(
        payload,
        template_only=template_only,
        real_artifact_mode=real_artifact_mode,
        rejected=rejected,
    )
    _reject_secret_fields(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        runtime_attestation_shape_valid=(
            real_artifact_mode and not missing and not rejected
        ),
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase43_cloud_residency_runtime_attestation_blockers() -> list[str]:
    """Return blockers that remain until reviewed runtime artifacts exist."""

    return list(RUNTIME_ATTESTATION_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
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
        "current_commit_sha",
        "current_commit_range",
        "captured_at",
        "freshness_checked_at",
        "provider_id",
        "provider_family",
        "provider_service",
        "region",
        "sections",
        "claimability_guardrails",
        "required_before_phase43_close",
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
        if payload.get("evidence_status") not in REAL_EVIDENCE_STATUSES:
            rejected.append(
                f"evidence_status must be one of {sorted(REAL_EVIDENCE_STATUSES)}"
            )
    else:
        rejected.append(
            "template_only must be true for templates or false for supplied shape"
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

    if current_commit_sha and real_artifact_mode:
        if payload.get("current_commit_sha") != current_commit_sha:
            rejected.append("top-level.current_commit_sha does not match current HEAD")
    if current_commit_range and real_artifact_mode:
        if payload.get("current_commit_range") != current_commit_range:
            rejected.append("top-level.current_commit_range does not match current range")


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
        "phase43_claimable_100",
        "claimable_bhs_100",
        "official_bhs_score",
        "phase43_score_claimed",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "runtime_attestation_claimed",
        "manual_review_claimed",
        "contains_secret_values",
        "requires_real_reviewed_external_artifacts",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "shape_only_validation",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "phase43_claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "runtime_attestation_claimed",
        "manual_review_claimed",
        "contains_secret_values",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("official_bhs_score", "phase43_score_claimed"):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in (
        "requires_real_reviewed_external_artifacts",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "shape_only_validation",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_real_top_level(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if payload.get("environment") != "production":
        rejected.append("environment must be production for PHASE-43 runtime attestation")
    if _is_local_or_dev_environment(str(payload.get("environment", ""))):
        rejected.append("environment must not be localhost, mock, or development")

    repository_revision = str(payload.get("repository_revision", "")).strip()
    top_commit = str(payload.get("current_commit_sha", "")).strip()
    top_range = str(payload.get("current_commit_range", "")).strip()
    if not _is_commit_sha(repository_revision):
        rejected.append("repository_revision must identify the current commit SHA")
    if not _is_commit_sha(top_commit):
        rejected.append("current_commit_sha must identify the current commit SHA")
    if repository_revision and top_commit and repository_revision != top_commit:
        rejected.append("current_commit_sha must match repository_revision")
    if current_commit_sha and top_commit and top_commit != current_commit_sha:
        rejected.append("current_commit_sha must match supplied current HEAD")
    if not _is_reviewed_range(top_range):
        rejected.append("current_commit_range must be an explicit commit range")
    elif top_commit and top_commit not in top_range:
        rejected.append("current_commit_range must bind current_commit_sha")
    if current_commit_range and top_range and top_range != current_commit_range:
        rejected.append("current_commit_range must match supplied current range")

    if payload.get("provider_family") != "llm_cloud":
        rejected.append("provider_family must be llm_cloud for PHASE-43 closure")
    provider_id = str(payload.get("provider_id", "")).strip()
    provider_service = str(payload.get("provider_service", "")).strip()
    if _is_dev_provider(provider_id):
        rejected.append(
            "provider_id must not identify localhost, mock, or dev provider evidence"
        )
    if _is_dev_provider(provider_service):
        rejected.append("provider_service must not identify localhost, mock, or dev")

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
    rejected: list[str],
) -> None:
    checked_at = _parse_timestamp(str(payload.get("freshness_checked_at", "")))
    top_provider_id = str(payload.get("provider_id", "")).strip()
    top_provider_service = str(payload.get("provider_service", "")).strip()
    top_region = str(payload.get("region", "")).strip()
    current_commit_sha = str(payload.get("current_commit_sha", "")).strip()
    current_commit_range = str(payload.get("current_commit_range", "")).strip()

    cloud_region = _mapping(sections.get("reviewed_cloud_region"))
    provider_identity = _mapping(sections.get("provider_service_identity"))
    boundary = _mapping(sections.get("residency_boundary_proof"))
    baa = _mapping(sections.get("baa_legal_equivalent"))
    zero_retention = _mapping(sections.get("zero_retention_no_training"))
    dpa = _mapping(sections.get("dpa_subprocessor_terms"))
    smoke = _mapping(sections.get("production_smoke_artifact"))
    secret_scan = _mapping(sections.get("secret_safe_metadata_scan"))
    command_transcripts = _mapping(sections.get("command_transcripts"))
    artifact_digests = _mapping(sections.get("artifact_digests"))
    commit_binding = _mapping(sections.get("current_commit_binding"))
    manual_review = _mapping(sections.get("manual_review_linkage"))

    _validate_reviewed_cloud_region(
        cloud_region,
        top_region=top_region,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_provider_service_identity(
        provider_identity,
        top_provider_id=top_provider_id,
        top_provider_service=top_provider_service,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_residency_boundary_proof(
        boundary,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_baa_legal_equivalent(baa, checked_at=checked_at, rejected=rejected)
    _validate_zero_retention_no_training(
        zero_retention,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_dpa_subprocessor_terms(dpa, checked_at=checked_at, rejected=rejected)
    _validate_production_smoke_artifact(
        smoke,
        top_provider_id=top_provider_id,
        top_provider_service=top_provider_service,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_secret_safe_metadata_scan(
        secret_scan,
        checked_at=checked_at,
        rejected=rejected,
    )
    command_names = _validate_command_transcripts(
        command_transcripts,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_artifact_digests(artifact_digests, rejected=rejected)
    _validate_current_commit_binding(
        commit_binding,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_manual_review_linkage(
        manual_review,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        checked_at=checked_at,
        rejected=rejected,
    )

    if str(smoke.get("smoke_command_name", "")).strip() not in command_names:
        rejected.append(
            "sections.production_smoke_artifact.smoke_command_name must be present in command_transcripts"
        )

    identity_secret_ref = str(provider_identity.get("secret_manager_ref", "")).strip()
    scan_secret_ref = str(secret_scan.get("secret_manager_ref", "")).strip()
    if identity_secret_ref and scan_secret_ref and identity_secret_ref != scan_secret_ref:
        rejected.append(
            "sections.secret_safe_metadata_scan.secret_manager_ref must match provider service identity"
        )

    region_approved = _string_set(cloud_region.get("approved_regions"))
    boundary_approved = _string_set(boundary.get("approved_regions"))
    if region_approved and boundary_approved and not boundary_approved <= region_approved:
        rejected.append(
            "sections.residency_boundary_proof.approved_regions must be within reviewed cloud regions"
        )


def _validate_reviewed_cloud_region(
    section: Mapping[str, Any],
    *,
    top_region: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    approved_regions = _string_set(section.get("approved_regions"))
    for field in (
        "provider_region",
        "requested_region",
        "data_processing_region",
        "data_storage_region",
    ):
        region = str(section.get(field, "")).strip()
        if region and region not in approved_regions:
            rejected.append(
                f"sections.reviewed_cloud_region.{field} must be in approved_regions"
            )
    if top_region and section.get("requested_region") != top_region:
        rejected.append(
            "sections.reviewed_cloud_region.requested_region must match top-level region"
        )
    for field in ("residency_reviewed", "residency_approved"):
        if section.get(field) is not True:
            rejected.append(f"sections.reviewed_cloud_region.{field} must be true")
    _validate_recent_field(
        "sections.reviewed_cloud_region.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_provider_service_identity(
    section: Mapping[str, Any],
    *,
    top_provider_id: str,
    top_provider_service: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    provider_id = str(section.get("provider_id", "")).strip()
    provider_service = str(section.get("provider_service", "")).strip()
    if provider_id != top_provider_id:
        rejected.append(
            "sections.provider_service_identity.provider_id must match top-level provider_id"
        )
    if provider_service != top_provider_service:
        rejected.append(
            "sections.provider_service_identity.provider_service must match top-level provider_service"
        )
    if section.get("provider_family") != "llm_cloud":
        rejected.append("sections.provider_service_identity.provider_family must be llm_cloud")
    if _is_dev_provider(provider_id):
        rejected.append(
            "sections.provider_service_identity.provider_id must not be localhost, mock, or dev"
        )
    if _is_dev_provider(provider_service):
        rejected.append(
            "sections.provider_service_identity.provider_service must not be localhost, mock, or dev"
        )
    for field in (
        "provider_identity_reviewed",
        "tenant_policy_allows_provider",
        "provider_approved",
        "legal_approved",
        "security_reviewed",
        "operator_approved",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.provider_service_identity.{field} must be true")
    for field in ("service_endpoint_ref", "network_destination_ref"):
        _reject_local_reference(
            f"sections.provider_service_identity.{field}",
            str(section.get(field, "")),
            rejected=rejected,
        )
    scope = str(section.get("scope", "")).casefold()
    for token in ("tenant", "provider", "service", "region"):
        if token not in scope:
            rejected.append(
                "sections.provider_service_identity.scope must cover tenant, provider, service, and region"
            )
            break
    _validate_recent_field(
        "sections.provider_service_identity.approved_at",
        str(section.get("approved_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_residency_boundary_proof(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    approved_regions = _string_set(section.get("approved_regions"))
    for field in ("data_processing_region", "data_storage_region"):
        region = str(section.get(field, "")).strip()
        if region and region not in approved_regions:
            rejected.append(
                f"sections.residency_boundary_proof.{field} must be in approved_regions"
            )
    if section.get("no_cross_border_transfer") is not True:
        rejected.append(
            "sections.residency_boundary_proof.no_cross_border_transfer must be true"
        )
    if section.get("residency_boundary_reviewed") is not True:
        rejected.append(
            "sections.residency_boundary_proof.residency_boundary_reviewed must be true"
        )
    if not _is_sha256_ref(str(section.get("boundary_artifact_sha256", ""))):
        rejected.append(
            "sections.residency_boundary_proof.boundary_artifact_sha256 must be SHA-256"
        )
    _validate_recent_field(
        "sections.residency_boundary_proof.boundary_verified_at",
        str(section.get("boundary_verified_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_baa_legal_equivalent(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    agreement_type = str(section.get("agreement_type", "")).strip().lower()
    if agreement_type not in ALLOWED_AGREEMENT_TYPES:
        rejected.append("sections.baa_legal_equivalent.agreement_type is not approved")
    for field in ("baa_or_legal_equivalent_reviewed", "legal_reviewed"):
        if section.get(field) is not True:
            rejected.append(f"sections.baa_legal_equivalent.{field} must be true")
    if not _parse_timestamp(str(section.get("effective_at", ""))):
        rejected.append("sections.baa_legal_equivalent.effective_at must be ISO-8601")
    _validate_recent_field(
        "sections.baa_legal_equivalent.legal_reviewed_at",
        str(section.get("legal_reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_zero_retention_no_training(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    for field in (
        "zero_retention_confirmed",
        "no_training_confirmed",
        "security_reviewed",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.zero_retention_no_training.{field} must be true")
    retention_duration = str(section.get("retention_duration", "")).strip().lower()
    if retention_duration not in ALLOWED_ZERO_RETENTION_DURATIONS:
        rejected.append(
            "sections.zero_retention_no_training.retention_duration must indicate zero retention"
        )
    _validate_recent_field(
        "sections.zero_retention_no_training.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_dpa_subprocessor_terms(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    for field in ("dpa_reviewed", "subprocessors_reviewed"):
        if section.get(field) is not True:
            rejected.append(f"sections.dpa_subprocessor_terms.{field} must be true")
    if not _parse_timestamp(str(section.get("effective_at", ""))):
        rejected.append("sections.dpa_subprocessor_terms.effective_at must be ISO-8601")
    _validate_recent_field(
        "sections.dpa_subprocessor_terms.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_production_smoke_artifact(
    section: Mapping[str, Any],
    *,
    top_provider_id: str,
    top_provider_service: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("smoke_environment") != "production":
        rejected.append(
            "sections.production_smoke_artifact.smoke_environment must be production"
        )
    if section.get("provider_family") != "llm_cloud":
        rejected.append(
            "sections.production_smoke_artifact.provider_family must be llm_cloud"
        )
    provider_id = str(section.get("provider_id", "")).strip()
    provider_service = str(section.get("provider_service", "")).strip()
    if provider_id != top_provider_id:
        rejected.append(
            "sections.production_smoke_artifact.provider_id must match top-level provider_id"
        )
    if provider_service != top_provider_service:
        rejected.append(
            "sections.production_smoke_artifact.provider_service must match top-level provider_service"
        )
    if _is_dev_provider(provider_id):
        rejected.append(
            "sections.production_smoke_artifact.provider_id must not be localhost, mock, or dev"
        )
    if section.get("smoke_passed") is not True:
        rejected.append("sections.production_smoke_artifact.smoke_passed must be true")
    if not _is_sha256_ref(str(section.get("result_artifact_sha256", ""))):
        rejected.append(
            "sections.production_smoke_artifact.result_artifact_sha256 must be SHA-256"
        )
    _reject_local_reference(
        "sections.production_smoke_artifact.production_endpoint_ref",
        str(section.get("production_endpoint_ref", "")),
        rejected=rejected,
    )
    _validate_recent_field(
        "sections.production_smoke_artifact.executed_at",
        str(section.get("executed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_secret_safe_metadata_scan(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("contains_secret_values") is not False:
        rejected.append(
            "sections.secret_safe_metadata_scan.contains_secret_values must be false"
        )
    if section.get("credential_values_recorded") is not False:
        rejected.append(
            "sections.secret_safe_metadata_scan.credential_values_recorded must be false"
        )
    if section.get("scan_passed") is not True:
        rejected.append("sections.secret_safe_metadata_scan.scan_passed must be true")
    kinds = _string_set(section.get("allowed_secret_reference_kinds"))
    if kinds and not kinds <= ALLOWED_SECRET_REFERENCE_KINDS:
        rejected.append(
            "sections.secret_safe_metadata_scan.allowed_secret_reference_kinds contains unapproved reference kinds"
        )
    if "plaintext" in kinds or "inline_secret" in kinds:
        rejected.append(
            "sections.secret_safe_metadata_scan.allowed_secret_reference_kinds must not allow plaintext secrets"
        )
    for field in ("metadata_artifact_sha256", "scan_artifact_sha256"):
        if not _is_sha256_ref(str(section.get(field, ""))):
            rejected.append(f"sections.secret_safe_metadata_scan.{field} must be SHA-256")
    _validate_recent_field(
        "sections.secret_safe_metadata_scan.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> set[str]:
    items = section.get("items")
    if not isinstance(items, list):
        rejected.append("sections.command_transcripts.items must be a list")
        return set()

    names: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            rejected.append(f"sections.command_transcripts.items[{index}] must be an object")
            continue
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(item.get(field)):
                rejected.append(
                    f"sections.command_transcripts.items[{index}].{field} is required"
                )
        name = str(item.get("name", "")).strip()
        if name:
            names.add(name)
        if not _is_sha256_ref(str(item.get("transcript_sha256", ""))):
            rejected.append(
                f"sections.command_transcripts.items[{index}].transcript_sha256 must be SHA-256"
            )
        if item.get("actual_exit_code") != item.get("expected_exit_code"):
            rejected.append(
                f"sections.command_transcripts.items[{index}].actual_exit_code must equal expected_exit_code"
            )
        if item.get("redacted") is not True:
            rejected.append(
                f"sections.command_transcripts.items[{index}].redacted must be true"
            )
        command = str(item.get("command", ""))
        if _contains_local_reference(command):
            rejected.append(
                f"sections.command_transcripts.items[{index}].command must not reference localhost"
            )
        _validate_recent_field(
            f"sections.command_transcripts.items[{index}].captured_at",
            str(item.get("captured_at", "")),
            checked_at=checked_at,
            rejected=rejected,
        )

    missing_commands = REQUIRED_COMMAND_NAMES - names
    for name in sorted(missing_commands):
        rejected.append(f"sections.command_transcripts.items missing required command {name}")
    return names


def _validate_artifact_digests(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    items = section.get("items")
    if not isinstance(items, list):
        rejected.append("sections.artifact_digests.items must be a list")
        return

    names: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            rejected.append(f"sections.artifact_digests.items[{index}] must be an object")
            continue
        for field in REQUIRED_DIGEST_FIELDS:
            if _is_blank(item.get(field)):
                rejected.append(
                    f"sections.artifact_digests.items[{index}].{field} is required"
                )
        name = str(item.get("name", "")).strip()
        if name:
            names.add(name)
        if str(item.get("digest_algorithm", "")).strip().lower() != "sha256":
            rejected.append(
                f"sections.artifact_digests.items[{index}].digest_algorithm must be sha256"
            )
        if not _is_sha256_ref(str(item.get("sha256", ""))):
            rejected.append(
                f"sections.artifact_digests.items[{index}].sha256 must be SHA-256"
            )
        if item.get("reviewed") is not True:
            rejected.append(
                f"sections.artifact_digests.items[{index}].reviewed must be true"
            )

    missing_digests = REQUIRED_DIGEST_NAMES - names
    for name in sorted(missing_digests):
        rejected.append(f"sections.artifact_digests.items missing required digest {name}")


def _validate_current_commit_binding(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    section_commit = str(section.get("current_commit_sha", "")).strip()
    section_range = str(section.get("current_commit_range", "")).strip()
    if not _is_commit_sha(section_commit):
        rejected.append(
            "sections.current_commit_binding.current_commit_sha must identify the current commit"
        )
    if current_commit_sha and section_commit and section_commit != current_commit_sha:
        rejected.append(
            "sections.current_commit_binding.current_commit_sha must match top-level current_commit_sha"
        )
    if section_range != current_commit_range:
        rejected.append(
            "sections.current_commit_binding.current_commit_range must match top-level current_commit_range"
        )
    if section_commit and section_range and section_commit not in section_range:
        rejected.append(
            "sections.current_commit_binding.current_commit_range must bind current_commit_sha"
        )
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_commit_binding.range_includes_current_commit must be true"
        )
    if not _is_sha256_ref(str(section.get("binding_sha256", ""))):
        rejected.append("sections.current_commit_binding.binding_sha256 must be SHA-256")
    if str(section.get("binding_status", "")).strip() not in {
        "current-reviewed",
        "reviewed-approved",
        "reviewed-current",
    }:
        rejected.append("sections.current_commit_binding.binding_status is not approved")
    _reject_local_reference(
        "sections.current_commit_binding.repository_remote_ref",
        str(section.get("repository_remote_ref", "")),
        rejected=rejected,
    )


def _validate_manual_review_linkage(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    reviewed_commit = str(section.get("reviewed_commit_sha", "")).strip()
    reviewed_range = str(section.get("reviewed_commit_range", "")).strip()
    if _is_blocked_identity(reviewer_id):
        rejected.append("sections.manual_review_linkage.reviewer_id is not independent")
    if section.get("independent_reviewer") is not True:
        rejected.append("sections.manual_review_linkage.independent_reviewer must be true")
    if section.get("no_self_review") is not True:
        rejected.append("sections.manual_review_linkage.no_self_review must be true")
    if section.get("blockers_acknowledged") is not True:
        rejected.append(
            "sections.manual_review_linkage.blockers_acknowledged must be true"
        )
    if not _is_commit_sha(reviewed_commit):
        rejected.append(
            "sections.manual_review_linkage.reviewed_commit_sha must identify the reviewed commit"
        )
    if current_commit_sha and reviewed_commit and reviewed_commit != current_commit_sha:
        rejected.append(
            "sections.manual_review_linkage.reviewed_commit_sha must match current_commit_sha"
        )
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append(
            "sections.manual_review_linkage.reviewed_commit_range must match current_commit_range"
        )
    for field in ("manual_review_sha256", "score_artifact_sha256"):
        if not _is_sha256_ref(str(section.get(field, ""))):
            rejected.append(f"sections.manual_review_linkage.{field} must be SHA-256")
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 30:
        rejected.append(
            "sections.manual_review_linkage.disproof_attempt_summary must summarize review attempts"
        )
    _validate_recent_field(
        "sections.manual_review_linkage.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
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
    comparable_timestamp, comparable_checked_at = _normalize_for_compare(
        timestamp,
        checked_at,
    )
    if comparable_timestamp > comparable_checked_at + timedelta(minutes=5):
        rejected.append(f"{path} must not be after freshness_checked_at")
        return
    if comparable_checked_at - comparable_timestamp > timedelta(
        days=MAX_ATTESTATION_AGE_DAYS
    ):
        rejected.append(f"{path} is stale for PHASE-43 runtime attestation")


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
                "phase43_claimable_100",
                "production_or_live_evidence_claimed",
                "provider_approval_claimed",
                "runtime_attestation_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in {
                "official_bhs_score",
                "official_score",
                "phase43_bhs_score",
                "phase43_score_claimed",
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
                        f"{nested_path} must not be a placeholder in supplied artifact shape"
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


def _reject_invalid_sha256_fields(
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
            if (lowered == "sha256" or lowered.endswith("_sha256")) and not _is_sha256_ref(
                str(nested)
            ):
                rejected.append(f"{nested_path} must be SHA-256")
            _reject_invalid_sha256_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_invalid_sha256_fields(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_local_reference(name: str, value: str, *, rejected: list[str]) -> None:
    text = value.strip()
    if _contains_local_reference(text):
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
    runtime_attestation_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "phase43_cloud_residency_runtime_attestation_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_shape_valid": template_shape_valid,
        "runtime_attestation_shape_valid": runtime_attestation_shape_valid,
        "shape_only_valid": runtime_attestation_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_legal_approval": False,
        "helper_claims_provider_approval": False,
        "helper_claims_runtime_attestation": False,
        "helper_claims_manual_review": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase43_cloud_residency_runtime_attestation_blockers(),
    }




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


def _string_set(value: Any) -> set[str]:
    if isinstance(value, str):
        return {item.strip() for item in value.split(",") if item.strip()}
    if isinstance(value, list | tuple | set):
        return {str(item).strip() for item in value if str(item).strip()}
    return set()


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


def _parse_timestamp(value: str) -> datetime | None:
    if not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _normalize_for_compare(
    timestamp: datetime,
    checked_at: datetime,
) -> tuple[datetime, datetime]:
    if timestamp.tzinfo is None and checked_at.tzinfo is not None:
        timestamp = timestamp.replace(tzinfo=checked_at.tzinfo)
    if timestamp.tzinfo is not None and checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=timestamp.tzinfo)
    return timestamp, checked_at


def _is_commit_sha(value: str) -> bool:
    stripped = value.strip()
    return len(stripped) == 40 and all(char in "0123456789abcdefABCDEF" for char in stripped)


def _is_reviewed_range(value: str) -> bool:
    stripped = value.strip()
    if ".." not in stripped:
        return False
    left, right = stripped.split("..", 1)
    return bool(left.strip() and right.strip())


def _is_local_or_dev_environment(value: str) -> bool:
    return value.strip().casefold() in LOCAL_OR_DEV_ENVIRONMENTS


def _is_dev_provider(value: str) -> bool:
    lowered = value.strip().casefold().replace("_", "-")
    if lowered in {"", "disabled", "local-openai-compat", "localhost", "passthrough"}:
        return True
    tokens = [token for token in lowered.replace(".", "-").split("-") if token]
    return any(
        token in {"dev", "development", "fake", "local", "mock", "test"}
        for token in tokens
    )


def _is_blocked_identity(value: str) -> bool:
    lowered = value.strip().casefold()
    return not lowered or lowered in BLOCKED_IDENTITIES


def _contains_local_reference(value: str) -> bool:
    lowered = value.strip().casefold()
    return any(token in lowered for token in ("localhost", "127.0.0.1", "::1"))


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _has_fake_or_placeholder_marker(value: str) -> bool:
    lowered = value.strip().casefold()
    if any(marker in lowered for marker in FAKE_OR_PLACEHOLDER_MARKERS):
        return True
    return "local-openai-compat" in lowered or "dev-provider" in lowered
