"""PHASE-43 cloud residency and legal approval bundle validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-43 cloud residency approval bundles. It does not call providers, read
credentials, authenticate legal approvals, verify smoke artifacts, or make BHS
100 claimable.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-43"
TEMPLATE_ARTIFACT_TYPE = "phase43_cloud_residency_approval_bundle_template"
REAL_ARTIFACT_TYPE = "phase43_cloud_residency_approval_bundle"
TEMPLATE_SCHEMA_VERSION = "phase43.cloud_residency_approval_bundle_template.v1"
REAL_SCHEMA_VERSION = "phase43.cloud_residency_approval_bundle.v1"

REQUIRED_SECTIONS = (
    "residency_region",
    "provider_approval",
    "baa_legal_equivalent",
    "zero_retention_no_training",
    "dpa_subprocessor_terms",
    "production_smoke_ref",
    "manual_review_linkage",
    "secret_safe_metadata",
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
    "residency_region": (
        "provider_region",
        "requested_region",
        "data_processing_region",
        "data_storage_region",
        "approved_regions",
        "residency_policy_ref",
        "cross_border_transfer_policy_ref",
        "residency_reviewed",
        "residency_approved",
    ),
    "provider_approval": (
        "provider_id",
        "provider_family",
        "provider_service",
        "provider_account_ref",
        "tenant_policy_ref",
        "tenant_policy_allows_provider",
        "provider_approved",
        "legal_approved",
        "security_reviewed",
        "operator_approved",
        "network_destination_ref",
        "secret_manager_ref",
        "approval_ref",
        "approved_at",
        "approved_by",
        "scope",
    ),
    "baa_legal_equivalent": (
        "agreement_type",
        "agreement_ref",
        "covered_entity_or_equivalent_ref",
        "effective_at",
        "signed_by_ref",
        "baa_or_legal_equivalent_reviewed",
        "legal_reviewed",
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
    ),
    "production_smoke_ref": (
        "smoke_artifact_ref",
        "smoke_environment",
        "provider_id",
        "provider_family",
        "production_endpoint_ref",
        "request_corpus_ref",
        "result_artifact_sha256",
        "command_ref",
        "smoke_passed",
        "executed_at",
        "reviewed_by",
    ),
    "manual_review_linkage": (
        "reviewer_id",
        "reviewed_commit",
        "reviewed_range",
        "manual_review_ref",
        "score_artifact_ref",
        "blockers_acknowledged",
        "disproof_attempt_summary",
    ),
    "secret_safe_metadata": (
        "metadata_artifact_ref",
        "redaction_review_ref",
        "contains_secret_values",
        "credential_values_recorded",
        "allowed_secret_reference_kinds",
        "secret_manager_ref",
        "no_plaintext_secret_scan_ref",
        "scan_passed",
        "reviewed_by",
    ),
}

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder",
    "template_required",
}

REAL_REVIEW_STATUSES = {
    "approved-with-conditions",
    "manual-reviewed",
    "passed-reviewed",
    "reviewed-approved",
    "verified",
}

CLAIMING_STATUSES = {
    "accepted",
    "approved",
    "claimable",
    "complete",
    "current",
    "passed",
    "production_validated",
    "ready_for_claim",
    "reviewed-approved",
    "satisfied",
    "validated",
}

ALLOWED_AGREEMENT_TYPES = {
    "baa",
    "baa-equivalent",
    "dpa-with-hipaa-equivalent",
    "legal-equivalent",
}

ALLOWED_ZERO_RETENTION_DURATIONS = {
    "0",
    "0d",
    "none",
    "no-retention",
    "request-only",
    "zero",
}

ALLOWED_SECRET_REFERENCE_KINDS = {
    "external_secret_ref",
    "secret_manager_ref",
    "vault_path_ref",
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

SECRET_SAFE_KEYS = {
    "allowed_secret_reference_kinds",
    "contains_secret_values",
    "credential_values_recorded",
    "no_plaintext_secret_scan_ref",
    "secret_manager_ref",
}

SECRET_KEY_TOKENS = (
    "access_token",
    "api_key",
    "auth_token",
    "authorization",
    "bearer",
    "client_secret",
    "id_token",
    "password",
    "plaintext_secret",
    "private_key",
    "refresh_token",
    "secret_value",
)

LOCAL_OR_DEV_ENVIRONMENTS = {
    "dev",
    "development",
    "local",
    "local-staging-candidate",
    "localhost",
    "mock",
    "test",
}

BHS_100_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-43.",
    "Reviewed cloud residency region approval artifact must be attached.",
    "Reviewed provider approval package must bind tenant, provider, service, region, network, and secret manager.",
    "Reviewed BAA or legal-equivalent agreement artifact must be attached.",
    "Reviewed zero-retention and no-training provider terms must be attached.",
    "Reviewed DPA and subprocessor terms must be attached.",
    "Reviewed production cloud-provider smoke artifact must be attached.",
    "Independent manual score review tied to the current commit must be attached.",
    "Local shape validation cannot raise production/live BHS to 100.",
)


def phase43_cloud_residency_approval_bundle_contract() -> dict[str, Any]:
    """Return the local PHASE-43 approval-bundle contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "non_evidence_cloud_residency_approval_bundle_template",
        "template_only": True,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "manual_review_claimed": False,
        "claimable_bhs_100": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_artifact_statuses": sorted(REAL_REVIEW_STATUSES),
        "claiming_statuses_rejected_for_templates": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def load_phase43_cloud_residency_approval_bundle(path: str | Path) -> dict[str, Any]:
    """Load and validate a PHASE-43 cloud residency approval bundle JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase43_cloud_residency_approval_bundle(payload)


def validate_phase43_cloud_residency_approval_bundle(payload: Any) -> dict[str, Any]:
    """Validate a PHASE-43 template or externally supplied artifact shape.

    A valid template result proves only that the placeholder slots and
    fail-closed guardrails exist. A valid real-artifact shape proves only local
    field consistency; external legal/provider artifacts still require review.
    """

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            real_artifact_shape_valid=False,
            missing=[],
            rejected=["PHASE-43 approval bundle must be a JSON object"],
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

    if not _string_list(payload.get("required_before_phase43_close")):
        rejected.append("required_before_phase43_close must be a non-empty list")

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


def phase43_cloud_residency_approval_bundle_blockers() -> list[str]:
    """Return blockers that remain until reviewed external PHASE-43 evidence exists."""

    return list(BHS_100_BLOCKERS)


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
        "captured_at",
        "provider_id",
        "provider_family",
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
        if payload.get("evidence_status") != "external_artifact_shape_only":
            rejected.append("evidence_status must be external_artifact_shape_only")
    else:
        rejected.append("template_only must be true for templates or false for real artifact shape")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_real_top_level(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if payload.get("environment") != "production":
        rejected.append("environment must be production for PHASE-43 closure")
    if payload.get("provider_family") != "llm_cloud":
        rejected.append("provider_family must be llm_cloud for PHASE-43 closure")
    provider_id = str(payload.get("provider_id", "")).strip()
    if _is_dev_provider(provider_id):
        rejected.append("provider_id must not identify localhost, mock, or dev provider evidence")
    if _is_local_or_dev_environment(str(payload.get("environment", ""))):
        rejected.append("environment must not be localhost or development")
    if not _parse_timestamp(str(payload.get("captured_at", ""))):
        rejected.append("captured_at must be an ISO-8601 timestamp")


def _validate_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    real_artifact_mode: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (*REQUIRED_COMMON_SECTION_FIELDS, *SECTION_REQUIRED_FIELDS[section_name]):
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


def _validate_real_section_consistency(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    top_provider_id = str(payload.get("provider_id", "")).strip()
    top_region = str(payload.get("region", "")).strip()
    _validate_residency_region(
        _mapping(sections.get("residency_region")),
        top_region=top_region,
        rejected=rejected,
    )
    _validate_provider_approval(
        _mapping(sections.get("provider_approval")),
        top_provider_id=top_provider_id,
        rejected=rejected,
    )
    _validate_baa_legal_equivalent(
        _mapping(sections.get("baa_legal_equivalent")),
        rejected=rejected,
    )
    _validate_zero_retention(
        _mapping(sections.get("zero_retention_no_training")),
        rejected=rejected,
    )
    _validate_dpa_subprocessor_terms(
        _mapping(sections.get("dpa_subprocessor_terms")),
        rejected=rejected,
    )
    _validate_production_smoke(
        _mapping(sections.get("production_smoke_ref")),
        top_provider_id=top_provider_id,
        rejected=rejected,
    )
    _validate_manual_review(
        _mapping(sections.get("manual_review_linkage")),
        rejected=rejected,
    )
    _validate_secret_safe_metadata(
        _mapping(sections.get("secret_safe_metadata")),
        missing=missing,
        rejected=rejected,
    )


def _validate_residency_region(
    section: Mapping[str, Any],
    *,
    top_region: str,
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
            rejected.append(f"sections.residency_region.{field} must be in approved_regions")
    if top_region and section.get("requested_region") != top_region:
        rejected.append("sections.residency_region.requested_region must match top-level region")
    for field in ("residency_reviewed", "residency_approved"):
        if section.get(field) is not True:
            rejected.append(f"sections.residency_region.{field} must be true")


def _validate_provider_approval(
    section: Mapping[str, Any],
    *,
    top_provider_id: str,
    rejected: list[str],
) -> None:
    provider_id = str(section.get("provider_id", "")).strip()
    if provider_id != top_provider_id:
        rejected.append("sections.provider_approval.provider_id must match top-level provider_id")
    if _is_dev_provider(provider_id):
        rejected.append("sections.provider_approval.provider_id must not be localhost, mock, or dev")
    if section.get("provider_family") != "llm_cloud":
        rejected.append("sections.provider_approval.provider_family must be llm_cloud")
    for field in (
        "tenant_policy_allows_provider",
        "provider_approved",
        "legal_approved",
        "security_reviewed",
        "operator_approved",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.provider_approval.{field} must be true")
    if not _parse_timestamp(str(section.get("approved_at", ""))):
        rejected.append("sections.provider_approval.approved_at must be ISO-8601")
    _reject_local_reference(
        "sections.provider_approval.network_destination_ref",
        str(section.get("network_destination_ref", "")),
        rejected=rejected,
    )


def _validate_baa_legal_equivalent(
    section: Mapping[str, Any],
    *,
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


def _validate_zero_retention(
    section: Mapping[str, Any],
    *,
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


def _validate_dpa_subprocessor_terms(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in ("dpa_reviewed", "subprocessors_reviewed"):
        if section.get(field) is not True:
            rejected.append(f"sections.dpa_subprocessor_terms.{field} must be true")
    if not _parse_timestamp(str(section.get("effective_at", ""))):
        rejected.append("sections.dpa_subprocessor_terms.effective_at must be ISO-8601")


def _validate_production_smoke(
    section: Mapping[str, Any],
    *,
    top_provider_id: str,
    rejected: list[str],
) -> None:
    if section.get("smoke_environment") != "production":
        rejected.append("sections.production_smoke_ref.smoke_environment must be production")
    if section.get("provider_family") != "llm_cloud":
        rejected.append("sections.production_smoke_ref.provider_family must be llm_cloud")
    provider_id = str(section.get("provider_id", "")).strip()
    if provider_id != top_provider_id:
        rejected.append("sections.production_smoke_ref.provider_id must match top-level provider_id")
    if _is_dev_provider(provider_id):
        rejected.append("sections.production_smoke_ref.provider_id must not be localhost, mock, or dev")
    if section.get("smoke_passed") is not True:
        rejected.append("sections.production_smoke_ref.smoke_passed must be true")
    if not _parse_timestamp(str(section.get("executed_at", ""))):
        rejected.append("sections.production_smoke_ref.executed_at must be ISO-8601")
    if not _is_sha256_ref(str(section.get("result_artifact_sha256", ""))):
        rejected.append("sections.production_smoke_ref.result_artifact_sha256 must be SHA-256")
    _reject_local_reference(
        "sections.production_smoke_ref.production_endpoint_ref",
        str(section.get("production_endpoint_ref", "")),
        rejected=rejected,
    )


def _validate_manual_review(section: Mapping[str, Any], *, rejected: list[str]) -> None:
    if section.get("blockers_acknowledged") is not True:
        rejected.append("sections.manual_review_linkage.blockers_acknowledged must be true")
    if len(str(section.get("reviewed_commit", "")).strip()) < 7:
        rejected.append(
            "sections.manual_review_linkage.reviewed_commit must identify the reviewed commit"
        )
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 20:
        rejected.append(
            "sections.manual_review_linkage.disproof_attempt_summary must summarize review attempts"
        )


def _validate_secret_safe_metadata(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if section.get("contains_secret_values") is not False:
        rejected.append("sections.secret_safe_metadata.contains_secret_values must be false")
    if section.get("credential_values_recorded") is not False:
        rejected.append("sections.secret_safe_metadata.credential_values_recorded must be false")
    if section.get("scan_passed") is not True:
        rejected.append("sections.secret_safe_metadata.scan_passed must be true")
    kinds = _string_set(section.get("allowed_secret_reference_kinds"))
    if not kinds:
        missing.append("sections.secret_safe_metadata.allowed_secret_reference_kinds")
    if "plaintext" in kinds or "inline_secret" in kinds:
        rejected.append(
            "sections.secret_safe_metadata.allowed_secret_reference_kinds must not allow plaintext secrets"
        )
    if kinds and not kinds <= ALLOWED_SECRET_REFERENCE_KINDS:
        rejected.append(
            "sections.secret_safe_metadata.allowed_secret_reference_kinds contains unapproved reference kinds"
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
        "manual_review_claimed",
        "contains_secret_values",
        "requires_real_reviewed_external_artifacts",
        "reject_template_as_evidence",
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
        "manual_review_claimed",
        "contains_secret_values",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("official_bhs_score", "phase43_score_claimed"):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in ("requires_real_reviewed_external_artifacts", "reject_template_as_evidence"):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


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
                nested_text = str(nested).strip()
                if nested_text and not _is_placeholder(nested_text):
                    rejected.append(f"{nested_path} must be a placeholder in a template")
            if real_artifact_mode and isinstance(nested, str) and _is_placeholder(nested):
                rejected.append(f"{nested_path} must not be a placeholder in real artifact shape")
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
                rejected.append(f"{nested_path} must not contain secret-bearing metadata")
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
        "scope": "phase43_cloud_residency_approval_bundle_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_shape_valid": template_shape_valid,
        "real_artifact_shape_valid": real_artifact_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_legal_approval": False,
        "helper_claims_provider_approval": False,
        "helper_claims_manual_review": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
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


def _is_local_or_dev_environment(value: str) -> bool:
    return value.strip().casefold() in LOCAL_OR_DEV_ENVIRONMENTS


def _is_dev_provider(value: str) -> bool:
    lowered = value.strip().casefold().replace("_", "-")
    if lowered in {"", "disabled", "local-openai-compat", "localhost", "passthrough"}:
        return True
    tokens = [token for token in lowered.replace(".", "-").split("-") if token]
    return any(token in {"dev", "development", "fake", "local", "mock", "test"} for token in tokens)


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")
