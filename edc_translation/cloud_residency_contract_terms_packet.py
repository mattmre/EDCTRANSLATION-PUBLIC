"""PHASE-43 cloud residency contract/legal terms packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-43 cloud residency contract/legal terms packets. It does not call cloud
providers, authenticate legal artifacts, verify production smoke evidence,
authenticate reviewers, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-43"
TEMPLATE_ARTIFACT_TYPE = "phase43_cloud_residency_contract_terms_packet_template"
REAL_ARTIFACT_TYPE = "phase43_cloud_residency_contract_terms_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase43.cloud_residency_contract_terms_packet_template.v1"
)
REAL_SCHEMA_VERSION = "phase43.cloud_residency_contract_terms_packet.v1"
MAX_PACKET_AGE_DAYS = 30

REQUIRED_SECTIONS = (
    "reviewed_region_boundary",
    "provider_service_identity",
    "baa_legal_equivalent_terms",
    "zero_retention_no_training_terms",
    "dpa_subprocessor_terms",
    "data_residency_routing_proof",
    "production_smoke_refs",
    "secret_safe_metadata_refs",
    "current_commit_range",
    "manual_review_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "nonclaimable_boundaries",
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
    "reviewed_region_boundary": (
        "provider_region",
        "requested_region",
        "data_processing_region",
        "data_storage_region",
        "approved_regions",
        "residency_policy_ref",
        "cross_border_transfer_policy_ref",
        "residency_reviewed",
        "residency_approved",
        "boundary_policy_ref",
        "boundary_artifact_ref",
        "boundary_artifact_sha256",
        "boundary_reviewed_at",
        "boundary_reviewed_by",
        "no_cross_border_transfer",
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
    "baa_legal_equivalent_terms": (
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
    "zero_retention_no_training_terms": (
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
    "data_residency_routing_proof": (
        "routing_policy_ref",
        "egress_policy_ref",
        "processing_route_ref",
        "storage_route_ref",
        "approved_regions",
        "data_processing_region",
        "data_storage_region",
        "no_cross_border_transfer",
        "routing_proof_ref",
        "routing_proof_sha256",
        "routing_reviewed",
        "routing_reviewed_at",
        "routing_reviewed_by",
    ),
    "production_smoke_refs": (
        "smoke_artifact_ref",
        "smoke_environment",
        "provider_id",
        "provider_family",
        "provider_service",
        "production_endpoint_ref",
        "request_corpus_ref",
        "result_artifact_sha256",
        "command_ref",
        "smoke_passed",
        "executed_at",
        "reviewed_by",
    ),
    "secret_safe_metadata_refs": (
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
    "current_commit_range": (
        "current_commit_sha",
        "current_commit_range",
        "binding_ref",
        "binding_sha256",
        "binding_status",
        "range_includes_current_commit",
        "repository_remote_ref",
        "git_status_ref",
    ),
    "manual_review_refs": (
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
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "ledger_ref",
        "ledger_sha256",
        "evidence_ledger_ref",
        "evidence_ledger_sha256",
        "aggregate_reviewed",
        "ledger_reviewed",
        "reviewed_at",
    ),
    "pr_check_refs": (
        "pr_ref",
        "pr_head_sha",
        "required_checks_ref",
        "checks_sha256",
        "ci_run_ref",
        "check_suite_conclusion",
        "checks_passed",
        "pr_review_ref",
        "reviewed_at",
    ),
    "nonclaimable_boundaries": (
        "official_bhs_score",
        "claimable_bhs_100",
        "claimable_100",
        "phase43_claimable_100",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "manual_review_claimed",
        "statement",
        "remaining_blockers_acknowledged",
        "shape_only_validation",
    ),
}

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder",
    "template_required",
}

REAL_REVIEW_STATUSES = {
    "bound-reviewed",
    "checks-reviewed",
    "current-reviewed",
    "ledger-reviewed",
    "manual-reviewed",
    "nonclaimable-reviewed",
    "passed-reviewed",
    "reviewed-approved",
    "route-reviewed",
    "scan-reviewed",
    "verified",
    "verified-reviewed",
}

REAL_EVIDENCE_STATUSES = {
    "external_contract_terms_packet_shape_only",
    "synthetic_contract_terms_packet_shape_only",
}

CLAIMING_STATUSES = {
    "accepted",
    "approved",
    "bhs100",
    "claimable",
    "claimable100",
    "claimable_100",
    "complete",
    "current",
    "green",
    "passed",
    "production_validated",
    "ready_for_claim",
    "satisfied",
    "score100",
    "score_100",
    "valid",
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

LOCAL_OR_DEV_ENVIRONMENTS = {
    "dev",
    "development",
    "local",
    "local-staging-candidate",
    "localhost",
    "mock",
    "test",
}

FAKE_OR_DEV_MARKERS = {
    "dev",
    "development",
    "fake",
    "localhost",
    "mock",
    "placeholder",
    "sample",
    "template",
    "test",
    "todo",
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
    "bearer_token",
    "client_secret",
    "id_token",
    "password",
    "plaintext_secret",
    "private_key",
    "refresh_token",
    "secret_value",
)

APPROVED_CHECK_CONCLUSIONS = {
    "passed",
    "success",
    "successful",
}

BHS_100_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-43.",
    "Reviewed cloud residency region boundary artifact must be attached.",
    "Reviewed provider/service identity approval must be attached.",
    "Reviewed BAA or legal-equivalent agreement terms must be attached.",
    "Reviewed zero-retention and no-training provider terms must be attached.",
    "Reviewed DPA and subprocessor terms must be attached.",
    "Reviewed data residency routing proof must be attached.",
    "Reviewed production cloud-provider smoke references must be attached.",
    "Reviewed secret-safe metadata references must be attached.",
    "Current commit/range binding must be attached and current.",
    "Independent manual review references must be attached.",
    "Aggregate breakdown and evidence ledger references must be attached.",
    "PR and required check references must be attached.",
    "Local shape validation cannot raise production/live BHS to 100.",
)


@dataclass(frozen=True)
class ContractTermsValidationResult:
    """Typed fail-closed validation result for PHASE-43 local shape checks."""

    template_shape_valid: bool
    contract_terms_packet_shape_valid: bool
    missing: tuple[str, ...]
    rejected: tuple[str, ...]
    validated_sections: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        helper_summary = phase43_cloud_residency_contract_terms_packet_summary()
        return {
            "phase": PHASE_ID,
            "scope": "phase43_cloud_residency_contract_terms_packet_validation",
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "real_artifact_type": REAL_ARTIFACT_TYPE,
            "template_shape_valid": self.template_shape_valid,
            "contract_terms_packet_shape_valid": (
                self.contract_terms_packet_shape_valid
            ),
            "shape_only_valid": self.contract_terms_packet_shape_valid,
            "validated_sections": list(self.validated_sections),
            "missing": list(self.missing),
            "rejected": list(self.rejected),
            "helper_claims_production_or_live_evidence": False,
            "helper_claims_legal_approval": False,
            "helper_claims_provider_approval": False,
            "helper_claims_manual_review": False,
            "official_bhs_score": 0,
            "claimable_bhs_100": False,
            "helper_summary": helper_summary,
            "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        }


def phase43_cloud_residency_contract_terms_packet_contract() -> dict[str, Any]:
    """Return the PHASE-43 contract/legal terms packet shape contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "cloud_residency_contract_terms_packet_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "calls_cloud_provider": False,
        "authenticates_legal_artifacts": False,
        "verifies_production_smoke": False,
        "authenticates_reviewers": False,
        "template_only": True,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "max_packet_age_days": MAX_PACKET_AGE_DAYS,
        "typed_result": ContractTermsValidationResult.__name__,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_artifact_statuses": sorted(REAL_REVIEW_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase43_cloud_residency_contract_terms_packet_summary() -> dict[str, Any]:
    """Return the nonclaimable helper summary emitted with every validation."""

    return {
        "phase": PHASE_ID,
        "scope": "phase43_contract_terms_packet_shape_only_summary",
        "official_bhs_score": 0,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "manual_review_claimed": False,
        "shape_only_validation": True,
        "nonclaimable_boundary": (
            "Local packet validation checks field shape only and is not official "
            "BHS movement or claimable BHS 100 evidence."
        ),
    }


def phase43_cloud_residency_contract_terms_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-43 contract/legal terms template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase43_cloud_residency_contract_terms_packet(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
) -> dict[str, Any]:
    """Load and validate a PHASE-43 contract/legal terms packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase43_cloud_residency_contract_terms_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def validate_phase43_cloud_residency_contract_terms_packet(
    payload: Any,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
) -> dict[str, Any]:
    """Validate a PHASE-43 template or supplied contract/legal packet shape.

    A valid template proves only that placeholder slots and fail-closed
    guardrails exist. A valid supplied packet proves only local field shape and
    internal consistency; external legal, provider, smoke, PR, and manual
    review artifacts still require review before any PHASE-43 closure claim.
    """

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            contract_terms_packet_shape_valid=False,
            missing=[],
            rejected=["PHASE-43 contract terms packet must be a JSON object"],
            validated_sections=[],
        ).to_dict()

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

    _validate_claimability_boundary(
        "claimability_guardrails",
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_claimability_boundary(
        "helper_summary",
        _mapping(payload.get("helper_summary")),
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

    _reject_recursive_overclaims(
        payload,
        template_only=template_only,
        real_artifact_mode=real_artifact_mode,
        rejected=rejected,
    )
    _reject_secret_fields(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        contract_terms_packet_shape_valid=(
            real_artifact_mode and not missing and not rejected
        ),
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    ).to_dict()


def phase43_cloud_residency_contract_terms_packet_blockers() -> list[str]:
    """Return blockers that remain until reviewed external PHASE-43 evidence exists."""

    return list(BHS_100_BLOCKERS)


def _result(
    *,
    template_shape_valid: bool,
    contract_terms_packet_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> ContractTermsValidationResult:
    return ContractTermsValidationResult(
        template_shape_valid=template_shape_valid,
        contract_terms_packet_shape_valid=contract_terms_packet_shape_valid,
        missing=tuple(missing),
        rejected=tuple(rejected),
        validated_sections=tuple(validated_sections),
    )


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
        "helper_summary",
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


def _validate_real_top_level(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if payload.get("environment") != "production":
        rejected.append("environment must be production for PHASE-43 contract terms")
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
                f"sections.{section_name}.status must be one of "
                f"{sorted(TEMPLATE_STATUSES)}"
            )
        if status.casefold() in CLAIMING_STATUSES:
            rejected.append(f"sections.{section_name}.status must not claim evidence")
        for ref_field in ("artifact_ref", "review_ref"):
            ref = str(section.get(ref_field, "")).strip()
            if ref and not _is_placeholder(ref):
                rejected.append(
                    f"sections.{section_name}.{ref_field} must be a placeholder, "
                    "not a real evidence ref"
                )
    elif real_artifact_mode:
        if status not in REAL_REVIEW_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be one of "
                f"{sorted(REAL_REVIEW_STATUSES)}"
            )
        for ref_field in ("artifact_ref", "review_ref"):
            ref = str(section.get(ref_field, "")).strip()
            if not ref or _is_placeholder(ref):
                rejected.append(
                    f"sections.{section_name}.{ref_field} must reference a "
                    "reviewed real artifact"
                )

    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list real "
            "artifacts needed before close"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list checks needed "
            "before close"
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

    region_boundary = _mapping(sections.get("reviewed_region_boundary"))
    provider_identity = _mapping(sections.get("provider_service_identity"))
    routing = _mapping(sections.get("data_residency_routing_proof"))
    smoke = _mapping(sections.get("production_smoke_refs"))
    secret_metadata = _mapping(sections.get("secret_safe_metadata_refs"))

    _validate_reviewed_region_boundary(
        region_boundary,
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
    _validate_baa_legal_equivalent_terms(
        _mapping(sections.get("baa_legal_equivalent_terms")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_zero_retention_no_training_terms(
        _mapping(sections.get("zero_retention_no_training_terms")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_dpa_subprocessor_terms(
        _mapping(sections.get("dpa_subprocessor_terms")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_data_residency_routing_proof(
        routing,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_production_smoke_refs(
        smoke,
        top_provider_id=top_provider_id,
        top_provider_service=top_provider_service,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_secret_safe_metadata_refs(
        secret_metadata,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_current_commit_range(
        _mapping(sections.get("current_commit_range")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_manual_review_refs(
        _mapping(sections.get("manual_review_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(
        _mapping(sections.get("aggregate_ledger_refs")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_pr_check_refs(
        _mapping(sections.get("pr_check_refs")),
        current_commit_sha=current_commit_sha,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_nonclaimable_boundaries(
        _mapping(sections.get("nonclaimable_boundaries")),
        rejected=rejected,
    )

    identity_secret_ref = str(provider_identity.get("secret_manager_ref", "")).strip()
    metadata_secret_ref = str(secret_metadata.get("secret_manager_ref", "")).strip()
    if identity_secret_ref and metadata_secret_ref:
        if identity_secret_ref != metadata_secret_ref:
            rejected.append(
                "sections.secret_safe_metadata_refs.secret_manager_ref must match "
                "provider service identity"
            )

    region_approved = _string_set(region_boundary.get("approved_regions"))
    routing_approved = _string_set(routing.get("approved_regions"))
    if region_approved and routing_approved and not routing_approved <= region_approved:
        rejected.append(
            "sections.data_residency_routing_proof.approved_regions must be "
            "within reviewed region boundary"
        )


def _validate_reviewed_region_boundary(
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
                f"sections.reviewed_region_boundary.{field} must be in "
                "approved_regions"
            )
    if top_region and section.get("requested_region") != top_region:
        rejected.append(
            "sections.reviewed_region_boundary.requested_region must match "
            "top-level region"
        )
    for field in (
        "residency_reviewed",
        "residency_approved",
        "no_cross_border_transfer",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.reviewed_region_boundary.{field} must be true")
    if not _is_sha256_ref(str(section.get("boundary_artifact_sha256", ""))):
        rejected.append(
            "sections.reviewed_region_boundary.boundary_artifact_sha256 must be "
            "SHA-256"
        )
    _validate_recent_field(
        "sections.reviewed_region_boundary.boundary_reviewed_at",
        str(section.get("boundary_reviewed_at", "")),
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
            "sections.provider_service_identity.provider_id must match top-level "
            "provider_id"
        )
    if provider_service != top_provider_service:
        rejected.append(
            "sections.provider_service_identity.provider_service must match top-level "
            "provider_service"
        )
    if section.get("provider_family") != "llm_cloud":
        rejected.append(
            "sections.provider_service_identity.provider_family must be llm_cloud"
        )
    if _is_dev_provider(provider_id):
        rejected.append(
            "sections.provider_service_identity.provider_id must not be localhost, "
            "mock, or dev"
        )
    if _is_dev_provider(provider_service):
        rejected.append(
            "sections.provider_service_identity.provider_service must not be "
            "localhost, mock, or dev"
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
                "sections.provider_service_identity.scope must cover tenant, "
                "provider, service, and region"
            )
            break
    _validate_recent_field(
        "sections.provider_service_identity.approved_at",
        str(section.get("approved_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_baa_legal_equivalent_terms(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    agreement_type = str(section.get("agreement_type", "")).strip().lower()
    if agreement_type not in ALLOWED_AGREEMENT_TYPES:
        rejected.append(
            "sections.baa_legal_equivalent_terms.agreement_type is not approved"
        )
    for field in ("baa_or_legal_equivalent_reviewed", "legal_reviewed"):
        if section.get(field) is not True:
            rejected.append(
                f"sections.baa_legal_equivalent_terms.{field} must be true"
            )
    if not _parse_timestamp(str(section.get("effective_at", ""))):
        rejected.append(
            "sections.baa_legal_equivalent_terms.effective_at must be ISO-8601"
        )
    _validate_recent_field(
        "sections.baa_legal_equivalent_terms.legal_reviewed_at",
        str(section.get("legal_reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_zero_retention_no_training_terms(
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
            rejected.append(
                f"sections.zero_retention_no_training_terms.{field} must be true"
            )
    retention_duration = str(section.get("retention_duration", "")).strip().lower()
    if retention_duration not in ALLOWED_ZERO_RETENTION_DURATIONS:
        rejected.append(
            "sections.zero_retention_no_training_terms.retention_duration must "
            "indicate zero retention"
        )
    _validate_recent_field(
        "sections.zero_retention_no_training_terms.reviewed_at",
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


def _validate_data_residency_routing_proof(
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
                f"sections.data_residency_routing_proof.{field} must be in "
                "approved_regions"
            )
    if section.get("no_cross_border_transfer") is not True:
        rejected.append(
            "sections.data_residency_routing_proof.no_cross_border_transfer must be "
            "true"
        )
    if section.get("routing_reviewed") is not True:
        rejected.append(
            "sections.data_residency_routing_proof.routing_reviewed must be true"
        )
    if not _is_sha256_ref(str(section.get("routing_proof_sha256", ""))):
        rejected.append(
            "sections.data_residency_routing_proof.routing_proof_sha256 must be "
            "SHA-256"
        )
    for field in (
        "egress_policy_ref",
        "processing_route_ref",
        "storage_route_ref",
        "routing_proof_ref",
    ):
        _reject_local_reference(
            f"sections.data_residency_routing_proof.{field}",
            str(section.get(field, "")),
            rejected=rejected,
        )
    _validate_recent_field(
        "sections.data_residency_routing_proof.routing_reviewed_at",
        str(section.get("routing_reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_production_smoke_refs(
    section: Mapping[str, Any],
    *,
    top_provider_id: str,
    top_provider_service: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("smoke_environment") != "production":
        rejected.append("sections.production_smoke_refs.smoke_environment must be production")
    if section.get("provider_family") != "llm_cloud":
        rejected.append("sections.production_smoke_refs.provider_family must be llm_cloud")
    provider_id = str(section.get("provider_id", "")).strip()
    provider_service = str(section.get("provider_service", "")).strip()
    if provider_id != top_provider_id:
        rejected.append(
            "sections.production_smoke_refs.provider_id must match top-level "
            "provider_id"
        )
    if provider_service != top_provider_service:
        rejected.append(
            "sections.production_smoke_refs.provider_service must match top-level "
            "provider_service"
        )
    if _is_dev_provider(provider_id):
        rejected.append(
            "sections.production_smoke_refs.provider_id must not be localhost, "
            "mock, or dev"
        )
    if section.get("smoke_passed") is not True:
        rejected.append("sections.production_smoke_refs.smoke_passed must be true")
    if not _is_sha256_ref(str(section.get("result_artifact_sha256", ""))):
        rejected.append(
            "sections.production_smoke_refs.result_artifact_sha256 must be SHA-256"
        )
    _reject_local_reference(
        "sections.production_smoke_refs.production_endpoint_ref",
        str(section.get("production_endpoint_ref", "")),
        rejected=rejected,
    )
    _validate_recent_field(
        "sections.production_smoke_refs.executed_at",
        str(section.get("executed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_secret_safe_metadata_refs(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("contains_secret_values") is not False:
        rejected.append(
            "sections.secret_safe_metadata_refs.contains_secret_values must be false"
        )
    if section.get("credential_values_recorded") is not False:
        rejected.append(
            "sections.secret_safe_metadata_refs.credential_values_recorded must be false"
        )
    if section.get("scan_passed") is not True:
        rejected.append("sections.secret_safe_metadata_refs.scan_passed must be true")
    kinds = _string_set(section.get("allowed_secret_reference_kinds"))
    if not kinds:
        rejected.append(
            "sections.secret_safe_metadata_refs.allowed_secret_reference_kinds must "
            "not be empty"
        )
    if kinds and not kinds <= ALLOWED_SECRET_REFERENCE_KINDS:
        rejected.append(
            "sections.secret_safe_metadata_refs.allowed_secret_reference_kinds "
            "contains unapproved reference kinds"
        )
    if "plaintext" in kinds or "inline_secret" in kinds:
        rejected.append(
            "sections.secret_safe_metadata_refs.allowed_secret_reference_kinds must "
            "not allow plaintext secrets"
        )
    for field in ("metadata_artifact_sha256", "scan_artifact_sha256"):
        if not _is_sha256_ref(str(section.get(field, ""))):
            rejected.append(f"sections.secret_safe_metadata_refs.{field} must be SHA-256")
    _validate_recent_field(
        "sections.secret_safe_metadata_refs.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_current_commit_range(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    section_sha = str(section.get("current_commit_sha", "")).strip()
    section_range = str(section.get("current_commit_range", "")).strip()
    if section_sha != current_commit_sha:
        rejected.append(
            "sections.current_commit_range.current_commit_sha must match top-level "
            "current_commit_sha"
        )
    if section_range != current_commit_range:
        rejected.append(
            "sections.current_commit_range.current_commit_range must match top-level "
            "current_commit_range"
        )
    if not _is_reviewed_range(section_range):
        rejected.append(
            "sections.current_commit_range.current_commit_range must be explicit"
        )
    elif section_sha and section_sha not in section_range:
        rejected.append(
            "sections.current_commit_range.current_commit_range must bind current "
            "commit"
        )
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_commit_range.range_includes_current_commit must be true"
        )
    if str(section.get("binding_status", "")).strip() not in {
        "bound-reviewed",
        "current-reviewed",
        "reviewed-approved",
    }:
        rejected.append("sections.current_commit_range.binding_status is not approved")
    if not _is_sha256_ref(str(section.get("binding_sha256", ""))):
        rejected.append("sections.current_commit_range.binding_sha256 must be SHA-256")
    _reject_local_reference(
        "sections.current_commit_range.repository_remote_ref",
        str(section.get("repository_remote_ref", "")),
        rejected=rejected,
    )


def _validate_manual_review_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("independent_reviewer") is not True:
        rejected.append("sections.manual_review_refs.independent_reviewer must be true")
    if section.get("no_self_review") is not True:
        rejected.append("sections.manual_review_refs.no_self_review must be true")
    if section.get("blockers_acknowledged") is not True:
        rejected.append("sections.manual_review_refs.blockers_acknowledged must be true")
    if section.get("reviewed_commit_sha") != current_commit_sha:
        rejected.append(
            "sections.manual_review_refs.reviewed_commit_sha must match current commit"
        )
    if section.get("reviewed_commit_range") != current_commit_range:
        rejected.append(
            "sections.manual_review_refs.reviewed_commit_range must match current range"
        )
    if not _is_sha256_ref(str(section.get("manual_review_sha256", ""))):
        rejected.append("sections.manual_review_refs.manual_review_sha256 must be SHA-256")
    if not _is_sha256_ref(str(section.get("score_artifact_sha256", ""))):
        rejected.append(
            "sections.manual_review_refs.score_artifact_sha256 must be SHA-256"
        )
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 40:
        rejected.append(
            "sections.manual_review_refs.disproof_attempt_summary must summarize "
            "attempts to disprove the packet"
        )
    _validate_recent_field(
        "sections.manual_review_refs.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    for field in (
        "aggregate_breakdown_sha256",
        "ledger_sha256",
        "evidence_ledger_sha256",
    ):
        if not _is_sha256_ref(str(section.get(field, ""))):
            rejected.append(f"sections.aggregate_ledger_refs.{field} must be SHA-256")
    for field in ("aggregate_reviewed", "ledger_reviewed"):
        if section.get(field) is not True:
            rejected.append(f"sections.aggregate_ledger_refs.{field} must be true")
    _validate_recent_field(
        "sections.aggregate_ledger_refs.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("pr_head_sha") != current_commit_sha:
        rejected.append("sections.pr_check_refs.pr_head_sha must match current commit")
    if section.get("checks_passed") is not True:
        rejected.append("sections.pr_check_refs.checks_passed must be true")
    conclusion = str(section.get("check_suite_conclusion", "")).strip().lower()
    if conclusion not in APPROVED_CHECK_CONCLUSIONS:
        rejected.append(
            "sections.pr_check_refs.check_suite_conclusion must be success or passed"
        )
    if not _is_sha256_ref(str(section.get("checks_sha256", ""))):
        rejected.append("sections.pr_check_refs.checks_sha256 must be SHA-256")
    _validate_recent_field(
        "sections.pr_check_refs.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_nonclaimable_boundaries(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _validate_nonclaimable_values("sections.nonclaimable_boundaries", section, rejected)
    if section.get("remaining_blockers_acknowledged") is not True:
        rejected.append(
            "sections.nonclaimable_boundaries.remaining_blockers_acknowledged must "
            "be true"
        )
    if section.get("shape_only_validation") is not True:
        rejected.append(
            "sections.nonclaimable_boundaries.shape_only_validation must be true"
        )
    statement = str(section.get("statement", "")).casefold()
    if "not claimable" not in statement and "nonclaimable" not in statement:
        rejected.append(
            "sections.nonclaimable_boundaries.statement must explicitly state "
            "nonclaimable boundaries"
        )


def _validate_claimability_boundary(
    name: str,
    values: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "phase43_claimable_100",
        "claimable_bhs_100",
        "official_bhs_score",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "manual_review_claimed",
        "shape_only_validation",
    ):
        if field not in values:
            missing.append(f"{name}.{field}")

    _validate_nonclaimable_values(name, values, rejected)
    if values.get("shape_only_validation") is not True:
        rejected.append(f"{name}.shape_only_validation must be true")


def _validate_nonclaimable_values(
    name: str,
    values: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "phase43_claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "manual_review_claimed",
    ):
        if values.get(field) is not False:
            rejected.append(f"{name}.{field} must be false")
    if values.get("official_bhs_score") not in (None, 0):
        rejected.append(f"{name}.official_bhs_score must be null or 0")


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
                isinstance(nested, str)
                and nested.strip().casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not use claimable status language")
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
                _reject_real_string_markers(nested_path, nested, rejected=rejected)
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


def _reject_real_string_markers(
    name: str,
    value: str,
    *,
    rejected: list[str],
) -> None:
    text = value.strip()
    if not text:
        return
    lowered = text.casefold()
    if _is_placeholder(text):
        rejected.append(f"{name} must not be a placeholder in real artifact shape")
    if ".template.json" in lowered or "docs/evidence-templates" in lowered:
        rejected.append(f"{name} must not reference template evidence")
    if any(token in lowered for token in ("localhost", "127.0.0.1", "::1")):
        rejected.append(f"{name} must not reference localhost")
    marker_tokens = _split_marker_tokens(lowered)
    if marker_tokens & FAKE_OR_DEV_MARKERS:
        rejected.append(f"{name} must not contain fake/sample/template markers")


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


def _validate_recent_field(
    name: str,
    value: str,
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if not parsed:
        rejected.append(f"{name} must be an ISO-8601 timestamp")
        return
    if checked_at:
        _reject_stale_timestamp(name, parsed, checked_at=checked_at, rejected=rejected)


def _reject_stale_timestamp(
    name: str,
    timestamp: datetime,
    *,
    checked_at: datetime,
    rejected: list[str],
) -> None:
    checked = _aware_utc(checked_at)
    observed = _aware_utc(timestamp)
    if observed > checked + timedelta(minutes=5):
        rejected.append(f"{name} must not be later than freshness_checked_at")
    if checked - observed > timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append(f"{name} is stale for PHASE-43 contract terms packet")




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


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _is_commit_sha(value: str) -> bool:
    stripped = value.strip()
    return 7 <= len(stripped) <= 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_reviewed_range(value: str) -> bool:
    stripped = value.strip()
    return (
        not _is_placeholder(stripped)
        and (".." in stripped or "..." in stripped)
        and len(stripped) >= 16
    )


def _is_local_or_dev_environment(value: str) -> bool:
    return value.strip().casefold() in LOCAL_OR_DEV_ENVIRONMENTS


def _is_dev_provider(value: str) -> bool:
    lowered = value.strip().casefold().replace("_", "-")
    if lowered in {"", "disabled", "local-openai-compat", "localhost", "passthrough"}:
        return True
    return bool(_split_marker_tokens(lowered) & {"dev", "development", "fake", "mock"})


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _split_marker_tokens(value: str) -> set[str]:
    normalized = value
    for delimiter in ("\\", "/", ".", ":", "_", "-", " ", "@", "?"):
        normalized = normalized.replace(delimiter, " ")
    return {token for token in normalized.split() if token}


def _template_section(slot_type: str, artifact_ref: str) -> dict[str, Any]:
    return {
        "slot_type": slot_type,
        "status": "missing_real_evidence",
        "artifact_ref": f"<path-to-reviewed-{artifact_ref}-artifact>",
        "review_ref": f"<path-to-reviewed-{artifact_ref}-review>",
        "required_real_artifacts": [
            f"reviewed external PHASE-43 {artifact_ref} artifact"
        ],
        "acceptance_checks": [
            "local shape, reviewed refs, and nonclaimable boundaries are present"
        ],
    }


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": "template_non_evidence",
    "template_notice": (
        "This file is a template and is not cloud residency proof, legal "
        "approval, provider approval, production smoke proof, PR proof, manual "
        "review proof, or claimable BHS 100 evidence."
    ),
    "brutal_honesty_kit": {
        "name": BRUTAL_HONESTY_KIT_NAME,
        "version": BRUTAL_HONESTY_KIT_VERSION,
    },
    "environment": "<production-after-real-reviewed-artifacts>",
    "repository_revision": "<current-commit-sha>",
    "current_commit_sha": "<current-commit-sha>",
    "current_commit_range": "<reviewed-commit-range>",
    "captured_at": "<ISO-8601-capture-timestamp>",
    "freshness_checked_at": "<ISO-8601-freshness-check-timestamp>",
    "provider_id": "<approved-cloud-provider-id>",
    "provider_family": "<llm_cloud-after-real-provider-approval>",
    "provider_service": "<approved-provider-service>",
    "region": "<approved-residency-region>",
    "sections": {
        "reviewed_region_boundary": {
            **_template_section(
                "reviewed_region_boundary_contract_terms",
                "region-boundary",
            ),
            "provider_region": "<approved-provider-region>",
            "requested_region": "<approved-requested-region>",
            "data_processing_region": "<approved-processing-region>",
            "data_storage_region": "<approved-storage-region>",
            "approved_regions": ["<approved-region-1>", "<approved-region-2>"],
            "residency_policy_ref": "<reviewed-residency-policy-ref>",
            "cross_border_transfer_policy_ref": (
                "<reviewed-cross-border-transfer-policy-ref>"
            ),
            "residency_reviewed": "<true-after-real-review>",
            "residency_approved": "<true-after-real-approval>",
            "boundary_policy_ref": "<reviewed-boundary-policy-ref>",
            "boundary_artifact_ref": "<reviewed-boundary-proof-ref>",
            "boundary_artifact_sha256": "<sha256-of-reviewed-boundary-proof>",
            "boundary_reviewed_at": "<ISO-8601-boundary-review-timestamp>",
            "boundary_reviewed_by": "<boundary-reviewer-ref>",
            "no_cross_border_transfer": "<true-after-real-review>",
        },
        "provider_service_identity": {
            **_template_section(
                "reviewed_provider_service_identity_contract_terms",
                "provider-service-identity",
            ),
            "provider_id": "<approved-cloud-provider-id>",
            "provider_family": "<llm_cloud>",
            "provider_service": "<approved-provider-service>",
            "provider_account_ref": "<approved-provider-account-ref>",
            "tenant_id": "<approved-tenant-id>",
            "tenant_policy_ref": "<reviewed-tenant-policy-ref>",
            "service_endpoint_ref": "<approved-provider-service-endpoint-ref>",
            "network_destination_ref": "<approved-network-destination-ref>",
            "secret_manager_ref": "<external-secret-manager-reference-only>",
            "provider_identity_reviewed": "<true-after-real-review>",
            "tenant_policy_allows_provider": "<true-after-real-review>",
            "provider_approved": "<true-after-real-provider-approval>",
            "legal_approved": "<true-after-real-legal-approval>",
            "security_reviewed": "<true-after-real-security-review>",
            "operator_approved": "<true-after-real-operator-approval>",
            "approved_at": "<ISO-8601-provider-approval-timestamp>",
            "approved_by": "<review-board-or-approver-ref>",
            "scope": "<provider-tenant-service-region-scope>",
        },
        "baa_legal_equivalent_terms": {
            **_template_section(
                "reviewed_baa_or_legal_equivalent_terms",
                "baa-legal-equivalent",
            ),
            "agreement_type": "<baa-or-approved-legal-equivalent>",
            "agreement_ref": "<reviewed-agreement-ref>",
            "covered_entity_or_equivalent_ref": "<covered-entity-or-equivalent-ref>",
            "effective_at": "<ISO-8601-effective-timestamp>",
            "signed_by_ref": "<signature-or-approval-ref>",
            "baa_or_legal_equivalent_reviewed": "<true-after-real-review>",
            "legal_reviewed": "<true-after-real-legal-review>",
            "legal_reviewed_at": "<ISO-8601-legal-review-timestamp>",
            "phi_or_sensitive_data_scope": "<approved-sensitive-data-scope>",
        },
        "zero_retention_no_training_terms": {
            **_template_section(
                "reviewed_zero_retention_no_training_terms",
                "zero-retention-no-training",
            ),
            "provider_policy_ref": "<reviewed-provider-policy-ref>",
            "zero_retention_confirmed": "<true-after-real-provider-review>",
            "no_training_confirmed": "<true-after-real-provider-review>",
            "log_retention_policy": "<reviewed-log-retention-policy>",
            "retention_duration": "<zero-retention-duration>",
            "deletion_sla": "<reviewed-deletion-sla>",
            "security_reviewed": "<true-after-real-security-review>",
            "reviewed_at": "<ISO-8601-zero-retention-review-timestamp>",
        },
        "dpa_subprocessor_terms": {
            **_template_section(
                "reviewed_dpa_and_subprocessor_terms",
                "dpa-subprocessor-terms",
            ),
            "dpa_ref": "<reviewed-dpa-ref>",
            "subprocessor_list_ref": "<reviewed-subprocessor-list-ref>",
            "dpa_reviewed": "<true-after-real-dpa-review>",
            "subprocessors_reviewed": "<true-after-real-subprocessor-review>",
            "data_transfer_terms_ref": "<reviewed-data-transfer-terms-ref>",
            "breach_notification_terms_ref": "<reviewed-breach-notification-ref>",
            "model_training_opt_out_ref": "<reviewed-model-training-opt-out-ref>",
            "effective_at": "<ISO-8601-dpa-effective-timestamp>",
            "reviewed_at": "<ISO-8601-dpa-review-timestamp>",
        },
        "data_residency_routing_proof": {
            **_template_section(
                "reviewed_data_residency_routing_proof",
                "data-residency-routing-proof",
            ),
            "routing_policy_ref": "<reviewed-routing-policy-ref>",
            "egress_policy_ref": "<reviewed-egress-policy-ref>",
            "processing_route_ref": "<reviewed-processing-route-ref>",
            "storage_route_ref": "<reviewed-storage-route-ref>",
            "approved_regions": ["<approved-region-1>"],
            "data_processing_region": "<approved-processing-region>",
            "data_storage_region": "<approved-storage-region>",
            "no_cross_border_transfer": "<true-after-real-review>",
            "routing_proof_ref": "<reviewed-routing-proof-ref>",
            "routing_proof_sha256": "<sha256-of-reviewed-routing-proof>",
            "routing_reviewed": "<true-after-real-routing-review>",
            "routing_reviewed_at": "<ISO-8601-routing-review-timestamp>",
            "routing_reviewed_by": "<routing-reviewer-ref>",
        },
        "production_smoke_refs": {
            **_template_section(
                "reviewed_production_cloud_provider_smoke_refs",
                "production-smoke",
            ),
            "smoke_artifact_ref": "<path-to-reviewed-production-smoke-artifact>",
            "smoke_environment": "<production-after-real-smoke>",
            "provider_id": "<approved-cloud-provider-id>",
            "provider_family": "<llm_cloud>",
            "provider_service": "<approved-provider-service>",
            "production_endpoint_ref": "<approved-production-provider-endpoint-ref>",
            "request_corpus_ref": "<reviewed-no-phi-smoke-corpus-ref>",
            "result_artifact_sha256": "<sha256-of-reviewed-smoke-result>",
            "command_ref": "<path-to-redacted-smoke-command-transcript>",
            "smoke_passed": "<true-after-real-production-smoke>",
            "executed_at": "<ISO-8601-smoke-execution-timestamp>",
            "reviewed_by": "<production-smoke-reviewer-ref>",
        },
        "secret_safe_metadata_refs": {
            **_template_section(
                "reviewed_secret_safe_metadata_refs",
                "secret-safe-metadata",
            ),
            "metadata_artifact_ref": "<path-to-reviewed-secret-safe-metadata>",
            "metadata_artifact_sha256": "<sha256-of-reviewed-secret-safe-metadata>",
            "redaction_review_ref": "<path-to-reviewed-redaction-review>",
            "contains_secret_values": "<false-after-real-redaction-review>",
            "credential_values_recorded": "<false-after-real-redaction-review>",
            "allowed_secret_reference_kinds": [
                "external_secret_ref",
                "secret_manager_ref",
            ],
            "secret_manager_ref": "<external-secret-manager-reference-only>",
            "no_plaintext_secret_scan_ref": "<path-to-no-plaintext-secret-scan>",
            "scan_artifact_sha256": "<sha256-of-reviewed-secret-scan>",
            "scan_passed": "<true-after-real-scan>",
            "reviewed_at": "<ISO-8601-secret-safety-review-timestamp>",
            "reviewed_by": "<security-reviewer-ref>",
        },
        "current_commit_range": {
            **_template_section(
                "current_commit_range_binding",
                "current-commit-range",
            ),
            "current_commit_sha": "<current-commit-sha>",
            "current_commit_range": "<reviewed-commit-range>",
            "binding_ref": "<path-to-reviewed-current-commit-binding>",
            "binding_sha256": "<sha256-of-reviewed-current-commit-binding>",
            "binding_status": "<current-reviewed-after-real-review>",
            "range_includes_current_commit": "<true-after-real-review>",
            "repository_remote_ref": "<repository-remote-ref>",
            "git_status_ref": "<path-to-reviewed-git-status-ref>",
        },
        "manual_review_refs": {
            **_template_section(
                "independent_manual_review_refs",
                "manual-review",
            ),
            "reviewer_id": "<independent-reviewer-id>",
            "independent_reviewer": "<true-after-real-independent-review>",
            "reviewed_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<reviewed-commit-range>",
            "manual_review_ref": "<path-to-independent-manual-review>",
            "manual_review_sha256": "<sha256-of-independent-manual-review>",
            "score_artifact_ref": "<path-to-manual-score-artifact>",
            "score_artifact_sha256": "<sha256-of-manual-score-artifact>",
            "disproof_attempt_summary": "<manual-review-disproof-summary>",
            "blockers_acknowledged": "<true-after-real-review>",
            "no_self_review": "<true-after-real-review>",
            "reviewed_at": "<ISO-8601-manual-review-timestamp>",
        },
        "aggregate_ledger_refs": {
            **_template_section(
                "reviewed_aggregate_and_ledger_refs",
                "aggregate-ledger",
            ),
            "aggregate_breakdown_ref": "<path-to-reviewed-aggregate-breakdown>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
            "ledger_ref": "<path-to-reviewed-bhs-ledger>",
            "ledger_sha256": "<sha256-of-reviewed-bhs-ledger>",
            "evidence_ledger_ref": "<path-to-reviewed-evidence-ledger>",
            "evidence_ledger_sha256": "<sha256-of-reviewed-evidence-ledger>",
            "aggregate_reviewed": "<true-after-real-review>",
            "ledger_reviewed": "<true-after-real-review>",
            "reviewed_at": "<ISO-8601-aggregate-ledger-review-timestamp>",
        },
        "pr_check_refs": {
            **_template_section(
                "reviewed_pr_and_required_check_refs",
                "pr-checks",
            ),
            "pr_ref": "<pull-request-ref>",
            "pr_head_sha": "<current-commit-sha>",
            "required_checks_ref": "<path-to-required-checks-artifact>",
            "checks_sha256": "<sha256-of-required-checks-artifact>",
            "ci_run_ref": "<ci-run-ref>",
            "check_suite_conclusion": "<success-after-real-checks>",
            "checks_passed": "<true-after-real-checks>",
            "pr_review_ref": "<path-to-pr-review-artifact>",
            "reviewed_at": "<ISO-8601-pr-check-review-timestamp>",
        },
        "nonclaimable_boundaries": {
            **_template_section(
                "explicit_nonclaimable_boundaries",
                "nonclaimable-boundaries",
            ),
            "official_bhs_score": 0,
            "claimable_bhs_100": False,
            "claimable_100": False,
            "phase43_claimable_100": False,
            "production_or_live_evidence_claimed": False,
            "legal_approval_claimed": False,
            "provider_approval_claimed": False,
            "manual_review_claimed": False,
            "statement": (
                "This packet is not claimable BHS 100 evidence and records only "
                "local shape readiness."
            ),
            "remaining_blockers_acknowledged": "<true-after-real-review>",
            "shape_only_validation": True,
        },
    },
    "claimability_guardrails": {
        "claimable_100": False,
        "phase43_claimable_100": False,
        "claimable_bhs_100": False,
        "official_bhs_score": 0,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "manual_review_claimed": False,
        "shape_only_validation": True,
    },
    "helper_summary": phase43_cloud_residency_contract_terms_packet_summary(),
    "required_before_phase43_close": [
        "attach reviewed region boundary artifact",
        "attach reviewed provider and service identity approval",
        "attach reviewed BAA or legal-equivalent terms",
        "attach reviewed zero-retention and no-training terms",
        "attach reviewed DPA and subprocessor terms",
        "attach reviewed data residency routing proof",
        "attach reviewed production cloud smoke references",
        "attach reviewed secret-safe metadata references",
        "attach current commit and range binding",
        "attach independent manual review references",
        "attach aggregate breakdown and ledger references",
        "attach PR and required check references",
    ],
}
