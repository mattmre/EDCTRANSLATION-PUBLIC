"""PHASE-43 cloud residency route/legal acceptance packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-43 route/legal acceptance packets. It does not call cloud providers,
authenticate legal artifacts, verify production smoke output, authenticate
reviewers, or make BHS 100 claimable.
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
TEMPLATE_ARTIFACT_TYPE = "phase43_cloud_residency_route_acceptance_template"
REAL_ARTIFACT_TYPE = "phase43_cloud_residency_route_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase43.cloud_residency_route_acceptance_template.v1"
REAL_SCHEMA_VERSION = "phase43.cloud_residency_route_acceptance_packet.v1"
MAX_PACKET_AGE_DAYS = 30

REQUIRED_SECTIONS = (
    "provider_legal_acceptance",
    "baa_legal_equivalent_proof",
    "zero_retention_no_training_terms",
    "dpa_subprocessor_terms",
    "residency_route_proof",
    "production_smoke",
    "secret_safe_metadata_review",
    "current_commit_range",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_manual_review",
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
    "provider_legal_acceptance": (
        "provider_id",
        "provider_family",
        "provider_service",
        "provider_account_ref",
        "provider_artifact_ref",
        "legal_artifact_ref",
        "provider_approval_ref",
        "legal_acceptance_ref",
        "provider_reviewed",
        "legal_reviewed",
        "operator_approved",
        "security_reviewed",
        "provider_approved",
        "legal_approved",
        "approved_at",
        "approved_by",
    ),
    "baa_legal_equivalent_proof": (
        "agreement_type",
        "agreement_ref",
        "covered_entity_or_equivalent_ref",
        "effective_at",
        "signed_by_ref",
        "baa_or_legal_equivalent_reviewed",
        "legal_reviewed",
        "legal_reviewed_at",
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
    "residency_route_proof": (
        "requested_region",
        "provider_region",
        "data_processing_region",
        "data_storage_region",
        "approved_regions",
        "routing_policy_ref",
        "egress_policy_ref",
        "processing_route_ref",
        "storage_route_ref",
        "routing_proof_ref",
        "routing_proof_sha256",
        "route_reviewed",
        "route_reviewed_at",
        "route_reviewed_by",
        "no_cross_border_transfer",
    ),
    "production_smoke": (
        "smoke_environment",
        "provider_id",
        "provider_family",
        "provider_service",
        "production_endpoint_ref",
        "request_corpus_ref",
        "result_artifact_ref",
        "result_artifact_sha256",
        "command_ref",
        "smoke_passed",
        "executed_at",
        "reviewed_by",
    ),
    "secret_safe_metadata_review": (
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
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "ledger_ref",
        "ledger_sha256",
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
    "independent_manual_review": (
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

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)
REAL_EVIDENCE_STATUSES = frozenset(
    {
        "external_route_acceptance_packet_shape_only",
        "synthetic_route_acceptance_packet_shape_only",
    }
)
REAL_REVIEW_STATUSES = frozenset(
    {
        "accepted-reviewed",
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
        "terms-reviewed",
        "verified-reviewed",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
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
        "verified",
    }
)
LEGAL_AGREEMENT_TYPES = frozenset(
    {"baa", "business_associate_agreement", "legal_equivalent"}
)
ALLOWED_SECRET_REFERENCE_KINDS = frozenset(
    {
        "external_secret_manager_ref",
        "kms_key_ref",
        "vault_path_ref",
        "credential_handle_ref",
    }
)
FORBIDDEN_PROVIDER_MARKERS = (
    "dev",
    "fake",
    "local",
    "mock",
    "placeholder",
    "sample",
    "stub",
    "test",
)
SECRET_KEY_MARKERS = (
    "api_key",
    "client_secret",
    "password",
    "private_key",
    "secret_value",
    "token_value",
)

BHS_100_BLOCKERS = (
    "Real reviewed provider/legal acceptance artifacts are still required.",
    "BAA or legal-equivalent proof must be reviewed by legal authority.",
    "Zero-retention and no-training terms need reviewed provider proof.",
    "DPA and subprocessor terms need reviewed legal proof.",
    "Residency routing proof must come from production provider artifacts.",
    "Production smoke must run against the reviewed cloud route.",
    "Secret-safe metadata review must prove no credential values are recorded.",
    "Current commit and range must be bound to reviewed evidence.",
    "Aggregate breakdown and BHS ledger references must be current and reviewed.",
    "PR/check references must prove the reviewed head and required checks.",
    "Independent manual review and score artifact are still required.",
)


@dataclass(frozen=True)
class RouteAcceptanceValidation:
    """Typed fail-closed validation result for PHASE-43 local shape checks."""

    phase: str
    artifact_type: str | None
    schema_version: str | None
    template_shape_valid: bool
    route_acceptance_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    missing: list[str]
    rejected: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "phase": self.phase,
            "artifact_type": self.artifact_type,
            "schema_version": self.schema_version,
            "template_shape_valid": self.template_shape_valid,
            "route_acceptance_packet_shape_valid": (
                self.route_acceptance_packet_shape_valid
            ),
            "shape_only_valid": self.shape_only_valid,
            "validated_sections": self.validated_sections,
            "missing": self.missing,
            "rejected": self.rejected,
            "official_bhs_score": 0,
            "claimable_bhs_100": False,
            "claimable_100": False,
            "phase43_claimable_100": False,
            "helper_claims_production_or_live_evidence": False,
            "helper_claims_legal_approval": False,
            "helper_claims_provider_approval": False,
            "helper_claims_manual_review": False,
            "remaining_blockers_for_bhs_100": (
                phase43_cloud_residency_route_acceptance_packet_blockers()
            ),
            "helper_summary": phase43_cloud_residency_route_acceptance_packet_summary(),
        }


def phase43_cloud_residency_route_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-43 route/legal acceptance packet shape contract."""

    return {
        "phase": PHASE_ID,
        "scope": "cloud_residency_route_acceptance_packet_shape_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "brutal_honesty_kit": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "max_packet_age_days": MAX_PACKET_AGE_DAYS,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            key: list(value) for key, value in SECTION_REQUIRED_FIELDS.items()
        },
        "shells_out": False,
        "uses_or_records_credentials": False,
        "calls_cloud_provider": False,
        "authenticates_legal_artifacts": False,
        "verifies_production_smoke": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase43_cloud_residency_route_acceptance_packet_blockers()
        ),
    }


def phase43_cloud_residency_route_acceptance_packet_summary() -> dict[str, Any]:
    """Return the nonclaiming helper summary for PHASE-43 route acceptance."""

    return {
        "phase": PHASE_ID,
        "scope": "phase43_cloud_residency_route_acceptance_packet_validation",
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "claims_production_or_live_evidence": False,
        "claims_legal_approval": False,
        "claims_provider_approval": False,
        "claims_manual_review": False,
        "shape_only_validation": True,
        "remaining_blockers_for_bhs_100": (
            phase43_cloud_residency_route_acceptance_packet_blockers()
        ),
    }


def phase43_cloud_residency_route_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-43 route acceptance template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase43_cloud_residency_route_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    current_time: datetime | None = None,
) -> dict[str, Any]:
    """Load and validate a PHASE-43 route acceptance packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase43_cloud_residency_route_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
    )


def validate_phase43_cloud_residency_route_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    current_time: datetime | None = None,
) -> dict[str, Any]:
    """Validate a PHASE-43 template or supplied route acceptance packet shape.

    A successful real-packet result is only a local structural check. Reviewed
    provider, legal, production, PR, ledger, and independent score artifacts
    still require external review before any PHASE-43 closure claim.
    """

    if not isinstance(payload, Mapping):
        return RouteAcceptanceValidation(
            phase=PHASE_ID,
            artifact_type=None,
            schema_version=None,
            template_shape_valid=False,
            route_acceptance_packet_shape_valid=False,
            shape_only_valid=False,
            validated_sections=[],
            missing=[],
            rejected=["PHASE-43 route acceptance packet must be a JSON object"],
        ).as_dict()

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections = _validate_required_shape(payload, missing)
    _reject_secret_like_metadata(payload, rejected)
    _validate_claimability_guardrails(payload, rejected)

    artifact_type = _str(payload.get("artifact_type"))
    schema_version = _str(payload.get("schema_version"))
    if _str(payload.get("phase")) != PHASE_ID:
        rejected.append("phase must be PHASE-43")

    if artifact_type == TEMPLATE_ARTIFACT_TYPE:
        if schema_version != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        _validate_template_packet(payload, rejected)
        template_shape_valid = not missing and not rejected
        return RouteAcceptanceValidation(
            phase=PHASE_ID,
            artifact_type=artifact_type,
            schema_version=schema_version,
            template_shape_valid=template_shape_valid,
            route_acceptance_packet_shape_valid=False,
            shape_only_valid=False,
            validated_sections=validated_sections,
            missing=missing,
            rejected=rejected,
        ).as_dict()

    if artifact_type != REAL_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {REAL_ARTIFACT_TYPE}")
    if schema_version != REAL_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {REAL_SCHEMA_VERSION}")
    _validate_real_packet(
        payload,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
    )
    packet_shape_valid = not missing and not rejected
    return RouteAcceptanceValidation(
        phase=PHASE_ID,
        artifact_type=artifact_type,
        schema_version=schema_version,
        template_shape_valid=False,
        route_acceptance_packet_shape_valid=packet_shape_valid,
        shape_only_valid=packet_shape_valid,
        validated_sections=validated_sections,
        missing=missing,
        rejected=rejected,
    ).as_dict()


def phase43_cloud_residency_route_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until reviewed external PHASE-43 evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate_required_shape(payload: Mapping[str, Any], missing: list[str]) -> list[str]:
    sections = _mapping(payload.get("sections"))
    validated_sections: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = _mapping(sections.get(section_name))
        if not section:
            missing.append(f"sections.{section_name}")
            continue
        section_missing = False
        for field in REQUIRED_COMMON_SECTION_FIELDS:
            if field not in section:
                missing.append(f"sections.{section_name}.{field}")
                section_missing = True
        for field in SECTION_REQUIRED_FIELDS[section_name]:
            if field not in section:
                missing.append(f"sections.{section_name}.{field}")
                section_missing = True
        if not section_missing:
            validated_sections.append(section_name)
    return validated_sections


def _validate_template_packet(payload: Mapping[str, Any], rejected: list[str]) -> None:
    if _str(payload.get("evidence_status")) not in TEMPLATE_STATUSES:
        rejected.append("evidence_status must be a non-evidence template status")

    for section_name, section in _sections(payload).items():
        status = _str(section.get("status"))
        if status not in TEMPLATE_STATUSES:
            rejected.append(f"sections.{section_name}.status must not claim evidence")
        for ref_name in ("artifact_ref", "review_ref"):
            value = _str(section.get(ref_name))
            if value and not _is_placeholder(value):
                rejected.append(
                    f"sections.{section_name}.{ref_name} must be a placeholder"
                )


def _validate_real_packet(
    payload: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    current_time: datetime | None,
) -> None:
    evidence_status = _str(payload.get("evidence_status"))
    if evidence_status in CLAIMING_STATUSES:
        rejected.append("evidence_status must not claim PHASE-43 completion")
    elif evidence_status not in REAL_EVIDENCE_STATUSES:
        rejected.append("evidence_status must be external/synthetic shape-only")

    if _str(payload.get("environment")) != "production":
        rejected.append("environment must be production for PHASE-43 route acceptance")
    if _str(payload.get("provider_family")) != "llm_cloud":
        rejected.append("provider_family must be llm_cloud for PHASE-43 closure")

    _reject_forbidden_provider_value("provider_id", payload.get("provider_id"), rejected)
    _reject_forbidden_provider_value(
        "provider_service", payload.get("provider_service"), rejected
    )
    _validate_timestamp("captured_at", payload.get("captured_at"), rejected, current_time)

    sections = _sections(payload)
    _validate_real_section_statuses(sections, rejected)
    _validate_provider_legal_acceptance(payload, sections, rejected)
    _validate_baa_legal_equivalent(sections, rejected)
    _validate_zero_retention(sections, rejected)
    _validate_dpa_subprocessor_terms(sections, rejected)
    _validate_residency_route(payload, sections, rejected)
    _validate_production_smoke(payload, sections, rejected)
    _validate_secret_safe_metadata(sections, rejected)
    _validate_current_commit_binding(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_aggregate_ledger_refs(sections, rejected)
    _validate_pr_check_refs(sections, rejected)
    _validate_independent_manual_review(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_nonclaimable_boundaries(sections, rejected)


def _validate_real_section_statuses(
    sections: Mapping[str, Mapping[str, Any]], rejected: list[str]
) -> None:
    for section_name, section in sections.items():
        status = _str(section.get("status"))
        if status in CLAIMING_STATUSES or status in TEMPLATE_STATUSES:
            rejected.append(f"sections.{section_name}.status must be reviewed shape-only")
        elif status and status not in REAL_REVIEW_STATUSES:
            rejected.append(f"sections.{section_name}.status is not an accepted status")

        for ref_name in ("artifact_ref", "review_ref"):
            value = _str(section.get(ref_name))
            if _is_placeholder(value):
                rejected.append(
                    f"sections.{section_name}.{ref_name} must be a reviewed real ref"
                )


def _validate_provider_legal_acceptance(
    payload: Mapping[str, Any],
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
) -> None:
    section = sections.get("provider_legal_acceptance", {})
    for field in ("provider_id", "provider_service"):
        _reject_forbidden_provider_value(
            f"sections.provider_legal_acceptance.{field}",
            section.get(field),
            rejected,
        )
    if _str(section.get("provider_family")) != "llm_cloud":
        rejected.append(
            "sections.provider_legal_acceptance.provider_family must be llm_cloud"
        )
    for field in (
        "provider_reviewed",
        "legal_reviewed",
        "operator_approved",
        "security_reviewed",
        "provider_approved",
        "legal_approved",
    ):
        _require_true(f"sections.provider_legal_acceptance.{field}", section, rejected)
    for ref_name in (
        "provider_account_ref",
        "provider_artifact_ref",
        "legal_artifact_ref",
        "provider_approval_ref",
        "legal_acceptance_ref",
    ):
        _reject_bad_ref(
            f"sections.provider_legal_acceptance.{ref_name}",
            section.get(ref_name),
            rejected,
        )
    if section.get("provider_id") != payload.get("provider_id"):
        rejected.append("sections.provider_legal_acceptance.provider_id must match")
    if section.get("provider_service") != payload.get("provider_service"):
        rejected.append("sections.provider_legal_acceptance.provider_service must match")


def _validate_baa_legal_equivalent(
    sections: Mapping[str, Mapping[str, Any]], rejected: list[str]
) -> None:
    section = sections.get("baa_legal_equivalent_proof", {})
    if _str(section.get("agreement_type")) not in LEGAL_AGREEMENT_TYPES:
        rejected.append(
            "sections.baa_legal_equivalent_proof.agreement_type must be BAA "
            "or legal_equivalent"
        )
    for field in ("baa_or_legal_equivalent_reviewed", "legal_reviewed"):
        _require_true(f"sections.baa_legal_equivalent_proof.{field}", section, rejected)
    for ref_name in ("agreement_ref", "signed_by_ref"):
        _reject_bad_ref(
            f"sections.baa_legal_equivalent_proof.{ref_name}",
            section.get(ref_name),
            rejected,
        )


def _validate_zero_retention(
    sections: Mapping[str, Mapping[str, Any]], rejected: list[str]
) -> None:
    section = sections.get("zero_retention_no_training_terms", {})
    for field in (
        "zero_retention_confirmed",
        "no_training_confirmed",
        "security_reviewed",
    ):
        _require_true(
            f"sections.zero_retention_no_training_terms.{field}",
            section,
            rejected,
        )
    if _str(section.get("retention_duration")).lower() not in {"0", "0d", "zero"}:
        rejected.append(
            "sections.zero_retention_no_training_terms.retention_duration must be zero"
        )
    for ref_name in ("provider_policy_ref", "deletion_sla"):
        _reject_bad_ref(
            f"sections.zero_retention_no_training_terms.{ref_name}",
            section.get(ref_name),
            rejected,
        )


def _validate_dpa_subprocessor_terms(
    sections: Mapping[str, Mapping[str, Any]], rejected: list[str]
) -> None:
    section = sections.get("dpa_subprocessor_terms", {})
    for field in ("dpa_reviewed", "subprocessors_reviewed"):
        _require_true(f"sections.dpa_subprocessor_terms.{field}", section, rejected)
    for ref_name in (
        "dpa_ref",
        "subprocessor_list_ref",
        "data_transfer_terms_ref",
        "breach_notification_terms_ref",
        "model_training_opt_out_ref",
    ):
        _reject_bad_ref(
            f"sections.dpa_subprocessor_terms.{ref_name}",
            section.get(ref_name),
            rejected,
        )


def _validate_residency_route(
    payload: Mapping[str, Any],
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
) -> None:
    section = sections.get("residency_route_proof", {})
    approved_regions = _str_list(section.get("approved_regions"))
    requested_region = _str(section.get("requested_region"))
    top_region = _str(payload.get("region"))
    if requested_region != top_region:
        rejected.append("sections.residency_route_proof.requested_region must match")
    for field in ("requested_region", "provider_region", "data_processing_region"):
        if _str(section.get(field)) not in approved_regions:
            rejected.append(
                f"sections.residency_route_proof.{field} must be in approved_regions"
            )
    if _str(section.get("data_storage_region")) not in approved_regions:
        rejected.append(
            "sections.residency_route_proof.data_storage_region must be in "
            "approved_regions"
        )
    for field in ("route_reviewed", "no_cross_border_transfer"):
        _require_true(f"sections.residency_route_proof.{field}", section, rejected)
    for ref_name in (
        "routing_policy_ref",
        "egress_policy_ref",
        "processing_route_ref",
        "storage_route_ref",
        "routing_proof_ref",
    ):
        _reject_bad_ref(
            f"sections.residency_route_proof.{ref_name}",
            section.get(ref_name),
            rejected,
        )
    _require_sha256(
        "sections.residency_route_proof.routing_proof_sha256",
        section.get("routing_proof_sha256"),
        rejected,
    )


def _validate_production_smoke(
    payload: Mapping[str, Any],
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
) -> None:
    section = sections.get("production_smoke", {})
    if _str(section.get("smoke_environment")) != "production":
        rejected.append("sections.production_smoke.smoke_environment must be production")
    for field in ("provider_id", "provider_service"):
        _reject_forbidden_provider_value(
            f"sections.production_smoke.{field}", section.get(field), rejected
        )
    if section.get("provider_id") != payload.get("provider_id"):
        rejected.append("sections.production_smoke.provider_id must match")
    if section.get("provider_service") != payload.get("provider_service"):
        rejected.append("sections.production_smoke.provider_service must match")
    if _str(section.get("provider_family")) != "llm_cloud":
        rejected.append("sections.production_smoke.provider_family must be llm_cloud")
    _require_true("sections.production_smoke.smoke_passed", section, rejected)
    for ref_name in (
        "production_endpoint_ref",
        "request_corpus_ref",
        "result_artifact_ref",
        "command_ref",
    ):
        _reject_bad_ref(
            f"sections.production_smoke.{ref_name}", section.get(ref_name), rejected
        )
    _require_sha256(
        "sections.production_smoke.result_artifact_sha256",
        section.get("result_artifact_sha256"),
        rejected,
    )


def _validate_secret_safe_metadata(
    sections: Mapping[str, Mapping[str, Any]], rejected: list[str]
) -> None:
    section = sections.get("secret_safe_metadata_review", {})
    if section.get("contains_secret_values") is not False:
        rejected.append(
            "sections.secret_safe_metadata_review.contains_secret_values must be false"
        )
    if section.get("credential_values_recorded") is not False:
        rejected.append(
            "sections.secret_safe_metadata_review.credential_values_recorded "
            "must be false"
        )
    _require_true("sections.secret_safe_metadata_review.scan_passed", section, rejected)
    kinds = set(_str_list(section.get("allowed_secret_reference_kinds")))
    if not kinds or kinds - ALLOWED_SECRET_REFERENCE_KINDS:
        rejected.append(
            "sections.secret_safe_metadata_review.allowed_secret_reference_kinds "
            "must use external references only"
        )
    for ref_name in (
        "metadata_artifact_ref",
        "redaction_review_ref",
        "secret_manager_ref",
        "no_plaintext_secret_scan_ref",
    ):
        _reject_bad_ref(
            f"sections.secret_safe_metadata_review.{ref_name}",
            section.get(ref_name),
            rejected,
        )
    for field in ("metadata_artifact_sha256", "scan_artifact_sha256"):
        _require_sha256(
            f"sections.secret_safe_metadata_review.{field}",
            section.get(field),
            rejected,
        )


def _validate_current_commit_binding(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    section = sections.get("current_commit_range", {})
    commit_sha = _str(section.get("current_commit_sha"))
    commit_range = _str(section.get("current_commit_range"))
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("sections.current_commit_range.current_commit_sha is stale")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("sections.current_commit_range.current_commit_range is stale")
    if not _is_sha1(commit_sha):
        rejected.append("sections.current_commit_range.current_commit_sha is invalid")
    if commit_sha and commit_sha not in commit_range:
        rejected.append("sections.current_commit_range must include current commit")
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_commit_range.range_includes_current_commit must be true"
        )
    if _str(section.get("binding_status")) != "current-reviewed":
        rejected.append(
            "sections.current_commit_range.binding_status must be current-reviewed"
        )
    _reject_bad_ref(
        "sections.current_commit_range.binding_ref",
        section.get("binding_ref"),
        rejected,
    )
    _require_sha256(
        "sections.current_commit_range.binding_sha256",
        section.get("binding_sha256"),
        rejected,
    )


def _validate_aggregate_ledger_refs(
    sections: Mapping[str, Mapping[str, Any]], rejected: list[str]
) -> None:
    section = sections.get("aggregate_ledger_refs", {})
    for field in ("aggregate_reviewed", "ledger_reviewed"):
        _require_true(f"sections.aggregate_ledger_refs.{field}", section, rejected)
    for ref_name in ("aggregate_breakdown_ref", "ledger_ref"):
        _reject_bad_ref(
            f"sections.aggregate_ledger_refs.{ref_name}",
            section.get(ref_name),
            rejected,
        )
    for field in ("aggregate_breakdown_sha256", "ledger_sha256"):
        _require_sha256(
            f"sections.aggregate_ledger_refs.{field}", section.get(field), rejected
        )


def _validate_pr_check_refs(
    sections: Mapping[str, Mapping[str, Any]], rejected: list[str]
) -> None:
    section = sections.get("pr_check_refs", {})
    _require_true("sections.pr_check_refs.checks_passed", section, rejected)
    if _str(section.get("check_suite_conclusion")) != "success":
        rejected.append("sections.pr_check_refs.check_suite_conclusion must be success")
    if not _is_sha1(_str(section.get("pr_head_sha"))):
        rejected.append("sections.pr_check_refs.pr_head_sha is invalid")
    for ref_name in ("pr_ref", "required_checks_ref", "ci_run_ref", "pr_review_ref"):
        _reject_bad_ref(
            f"sections.pr_check_refs.{ref_name}", section.get(ref_name), rejected
        )
    _require_sha256(
        "sections.pr_check_refs.checks_sha256",
        section.get("checks_sha256"),
        rejected,
    )


def _validate_independent_manual_review(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    section = sections.get("independent_manual_review", {})
    for field in ("independent_reviewer", "blockers_acknowledged", "no_self_review"):
        _require_true(f"sections.independent_manual_review.{field}", section, rejected)
    if current_commit_sha and section.get("reviewed_commit_sha") != current_commit_sha:
        rejected.append("sections.independent_manual_review.reviewed_commit_sha is stale")
    if (
        current_commit_range
        and section.get("reviewed_commit_range") != current_commit_range
    ):
        rejected.append(
            "sections.independent_manual_review.reviewed_commit_range is stale"
        )
    for ref_name in ("manual_review_ref", "score_artifact_ref"):
        _reject_bad_ref(
            f"sections.independent_manual_review.{ref_name}",
            section.get(ref_name),
            rejected,
        )
    for field in ("manual_review_sha256", "score_artifact_sha256"):
        _require_sha256(
            f"sections.independent_manual_review.{field}",
            section.get(field),
            rejected,
        )


def _validate_nonclaimable_boundaries(
    sections: Mapping[str, Mapping[str, Any]], rejected: list[str]
) -> None:
    section = sections.get("nonclaimable_boundaries", {})
    _validate_guardrail_values("sections.nonclaimable_boundaries", section, rejected)
    for field in (
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "manual_review_claimed",
    ):
        if section.get(field) is not False:
            rejected.append(f"sections.nonclaimable_boundaries.{field} must be false")
    for field in ("remaining_blockers_acknowledged", "shape_only_validation"):
        _require_true(f"sections.nonclaimable_boundaries.{field}", section, rejected)


def _validate_claimability_guardrails(
    payload: Mapping[str, Any], rejected: list[str]
) -> None:
    _validate_guardrail_values(
        "claimability_guardrails",
        _mapping(payload.get("claimability_guardrails")),
        rejected,
    )
    if payload.get("phase43_bhs_score") in (100, "100"):
        rejected.append("phase43_bhs_score must not be 100")
    if payload.get("official_bhs_score") not in (None, 0):
        rejected.append("official_bhs_score must be null or 0")


def _validate_guardrail_values(
    name: str, values: Mapping[str, Any], rejected: list[str]
) -> None:
    for field in ("claimable_bhs_100", "claimable_100", "phase43_claimable_100"):
        if values.get(field) is not False:
            rejected.append(f"{name}.{field} must be false")
    if values.get("official_bhs_score") not in (None, 0):
        rejected.append(f"{name}.official_bhs_score must be null or 0")


def _reject_secret_like_metadata(payload: Mapping[str, Any], rejected: list[str]) -> None:
    def walk(value: Any, path: str) -> None:
        if isinstance(value, Mapping):
            for key, child in value.items():
                key_text = str(key).lower()
                child_path = f"{path}.{key}" if path else str(key)
                if key_text in SECRET_KEY_MARKERS:
                    rejected.append(f"{child_path} must not contain secret-like metadata")
                walk(child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{path}[{index}]")

    walk(payload, "")


def _validate_timestamp(
    name: str,
    value: Any,
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    captured_at = _parse_timestamp(value)
    if captured_at is None:
        rejected.append(f"{name} must be an ISO-8601 timestamp")
        return
    now = current_time or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if captured_at < now - timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append(f"{name} is stale for PHASE-43 route acceptance packet")
    if captured_at > now + timedelta(minutes=5):
        rejected.append(f"{name} is in the future")


def _reject_forbidden_provider_value(
    name: str, value: Any, rejected: list[str]
) -> None:
    text = _str(value).lower()
    if not text:
        return
    if any(marker in text for marker in FORBIDDEN_PROVIDER_MARKERS):
        rejected.append(f"{name} must not be local/mock/dev/provider placeholder")


def _reject_bad_ref(name: str, value: Any, rejected: list[str]) -> None:
    text = _str(value)
    lowered = text.lower()
    if not text:
        return
    if _is_placeholder(text) or "template" in lowered:
        rejected.append(f"{name} must be a reviewed real artifact ref")
    if _is_local_url(text):
        rejected.append(f"{name} must not be localhost/local-url evidence")


def _require_true(name: str, section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get(name.rsplit(".", 1)[-1]) is not True:
        rejected.append(f"{name} must be true")


def _require_sha256(name: str, value: Any, rejected: list[str]) -> None:
    if not _is_sha256(_str(value)):
        rejected.append(f"{name} must be sha256")


def _sections(payload: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {
        name: _mapping(value)
        for name, value in _mapping(payload.get("sections")).items()
        if isinstance(name, str)
    }




def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _is_placeholder(value: str) -> bool:
    lowered = value.lower()
    return (
        not value.strip()
        or value.startswith("<")
        or value.endswith(">")
        or "placeholder" in lowered
        or "todo" in lowered
        or "sample" in lowered
    )


def _is_local_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"file"} or parsed.hostname in {
        "localhost",
        "127.0.0.1",
        "::1",
    }


def _is_sha1(value: str) -> bool:
    return len(value) == 40 and all(char in "0123456789abcdef" for char in value)


def _is_sha256(value: str) -> bool:
    return len(value) == 64 and all(char in "0123456789abcdef" for char in value)


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _placeholder_section(slot_type: str) -> dict[str, Any]:
    section: dict[str, Any] = {
        "slot_type": slot_type,
        "status": "template_required",
        "artifact_ref": "<path-to-reviewed-artifact>",
        "review_ref": "<path-to-independent-review>",
        "required_real_artifacts": [f"reviewed external PHASE-43 {slot_type} artifact"],
        "acceptance_checks": [
            "reviewed external artifact exists",
            "artifact is bound to current commit and range",
            "artifact is independently reviewed",
        ],
    }
    for field in SECTION_REQUIRED_FIELDS[slot_type]:
        if field in {
            "approved_regions",
            "allowed_secret_reference_kinds",
        }:
            section[field] = []
        elif field.startswith(("contains_", "credential_")):
            section[field] = False
        elif field in {
            "official_bhs_score",
        }:
            section[field] = 0
        elif field in {
            "claimable_bhs_100",
            "claimable_100",
            "phase43_claimable_100",
            "production_or_live_evidence_claimed",
            "legal_approval_claimed",
            "provider_approval_claimed",
            "manual_review_claimed",
        }:
            section[field] = False
        elif field in {"remaining_blockers_acknowledged", "shape_only_validation"}:
            section[field] = True
        elif field in {
            "provider_reviewed",
            "legal_reviewed",
            "operator_approved",
            "security_reviewed",
            "provider_approved",
            "legal_approved",
        }:
            section[field] = False
        elif field in {
            "baa_or_legal_equivalent_reviewed",
            "zero_retention_confirmed",
            "no_training_confirmed",
            "dpa_reviewed",
            "subprocessors_reviewed",
            "route_reviewed",
            "no_cross_border_transfer",
            "smoke_passed",
            "scan_passed",
            "range_includes_current_commit",
            "aggregate_reviewed",
            "ledger_reviewed",
            "checks_passed",
            "independent_reviewer",
            "blockers_acknowledged",
            "no_self_review",
        }:
            section[field] = False
        else:
            section[field] = f"<{field}>"
    return section


_TEMPLATE_PACKET: dict[str, Any] = {
    "phase": PHASE_ID,
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "evidence_status": "template_required",
    "environment": "<production>",
    "provider_family": "<llm_cloud>",
    "provider_id": "<reviewed-cloud-provider-id>",
    "provider_service": "<reviewed-cloud-provider-service>",
    "region": "<approved-region>",
    "captured_at": "<iso-8601-reviewed-timestamp>",
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
    },
    "helper_summary": phase43_cloud_residency_route_acceptance_packet_summary(),
    "sections": {name: _placeholder_section(name) for name in REQUIRED_SECTIONS},
}
