"""PHASE-43 cloud residency production approval/current-head packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-43 cloud residency production approval packets. It does not call cloud
providers, authenticate legal artifacts, verify production smoke output,
authenticate reviewers, update ledgers, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, TypeGuard
from urllib.parse import urlparse

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-43"
TEMPLATE_ARTIFACT_TYPE = (
    "phase43_cloud_residency_production_approval_current_head_packet_template"
)
REAL_ARTIFACT_TYPE = (
    "phase43_cloud_residency_production_approval_current_head_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase43.cloud_residency_production_approval_current_head_template.v1"
)
REAL_SCHEMA_VERSION = (
    "phase43.cloud_residency_production_approval_current_head_packet.v1"
)
MAX_PACKET_AGE_DAYS = 30

TOP_LEVEL_REQUIRED_FIELDS = (
    "phase",
    "artifact_type",
    "schema_version",
    "template_only",
    "evidence_status",
    "captured_at",
    "environment",
    "provider_id",
    "provider_family",
    "provider_service",
    "claimability_guardrails",
    "helper_summary",
    "sections",
)

REQUIRED_SECTIONS = (
    "provider_legal_approval",
    "baa_legal_equivalent_proof",
    "zero_retention_no_training_terms",
    "dpa_subprocessor_terms",
    "residency_routing_proof",
    "production_smoke_evidence",
    "secret_safe_metadata_review",
    "current_head_acceptance",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_approval_review",
    "nonclaimable_boundaries",
)

REQUIRED_COMMON_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "artifact_sha256",
    "review_ref",
    "review_sha256",
    "required_real_artifacts",
    "acceptance_checks",
)

SECTION_REQUIRED_FIELDS = {
    "provider_legal_approval": (
        "provider_id",
        "provider_family",
        "provider_service",
        "provider_account_ref",
        "provider_terms_ref",
        "provider_terms_sha256",
        "provider_approval_ref",
        "provider_approval_sha256",
        "legal_approval_ref",
        "legal_approval_sha256",
        "legal_reviewer_ref",
        "security_reviewer_ref",
        "provider_reviewed",
        "legal_reviewed",
        "security_reviewed",
        "provider_approved",
        "legal_approved",
        "approved_at",
        "approved_by_ref",
    ),
    "baa_legal_equivalent_proof": (
        "agreement_type",
        "agreement_ref",
        "agreement_sha256",
        "covered_entity_or_equivalent_ref",
        "signed_by_ref",
        "effective_at",
        "legal_review_ref",
        "baa_or_legal_equivalent_reviewed",
        "legal_reviewed",
        "legal_reviewed_at",
    ),
    "zero_retention_no_training_terms": (
        "provider_policy_ref",
        "provider_policy_sha256",
        "zero_retention_confirmed",
        "no_training_confirmed",
        "prompt_retention_policy",
        "completion_retention_policy",
        "log_retention_policy",
        "retention_duration",
        "deletion_sla",
        "model_training_opt_out_ref",
        "security_review_ref",
        "security_reviewed",
        "reviewed_at",
    ),
    "dpa_subprocessor_terms": (
        "dpa_ref",
        "dpa_sha256",
        "subprocessor_list_ref",
        "subprocessor_list_sha256",
        "data_transfer_terms_ref",
        "breach_notification_terms_ref",
        "model_training_opt_out_ref",
        "dpa_reviewed",
        "subprocessors_reviewed",
        "data_transfer_terms_reviewed",
        "breach_terms_reviewed",
        "reviewed_at",
    ),
    "residency_routing_proof": (
        "requested_region",
        "provider_region",
        "data_processing_region",
        "data_storage_region",
        "approved_regions",
        "residency_policy_ref",
        "routing_policy_ref",
        "egress_policy_ref",
        "processing_route_ref",
        "storage_route_ref",
        "routing_proof_ref",
        "routing_proof_sha256",
        "residency_review_ref",
        "route_reviewed",
        "route_reviewed_at",
        "no_cross_border_transfer",
    ),
    "production_smoke_evidence": (
        "smoke_environment",
        "provider_id",
        "provider_family",
        "provider_service",
        "production_endpoint_ref",
        "request_corpus_ref",
        "result_artifact_ref",
        "result_artifact_sha256",
        "command_ref",
        "command_sha256",
        "smoke_review_ref",
        "smoke_passed",
        "executed_at",
        "reviewed_by_ref",
    ),
    "secret_safe_metadata_review": (
        "metadata_artifact_ref",
        "metadata_artifact_sha256",
        "redaction_review_ref",
        "redaction_review_sha256",
        "no_plaintext_secret_scan_ref",
        "no_plaintext_secret_scan_sha256",
        "contains_secret_values",
        "credential_values_recorded",
        "allowed_secret_reference_kinds",
        "secret_manager_ref",
        "scan_passed",
        "reviewed_at",
        "reviewed_by_ref",
    ),
    "current_head_acceptance": (
        "current_commit_sha",
        "current_commit_range",
        "binding_ref",
        "binding_sha256",
        "range_review_ref",
        "range_review_sha256",
        "range_includes_current_commit",
        "repository_remote_ref",
        "git_status_ref",
        "git_status_sha256",
        "reviewed_at",
    ),
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "ledger_ref",
        "ledger_sha256",
        "ledger_entry_ref",
        "ledger_entry_sha256",
        "aggregate_review_ref",
        "ledger_review_ref",
        "aggregate_reviewed",
        "ledger_reviewed",
        "reviewed_at",
    ),
    "pr_check_refs": (
        "pr_ref",
        "pr_head_sha",
        "required_checks_ref",
        "required_checks_sha256",
        "ci_run_ref",
        "check_suite_conclusion",
        "checks_passed",
        "pr_review_ref",
        "pr_review_sha256",
        "reviewed_at",
    ),
    "independent_approval_review": (
        "reviewer_id",
        "implementer_id",
        "independent_reviewer",
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "separation_ref",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "approval_ref",
        "approval_sha256",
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
        "production_completion_claimed",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "reviewer_approval_claimed",
        "statement",
        "remaining_blockers_acknowledged",
        "shape_only_validation",
    ),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_non_evidence"}
)
REAL_EVIDENCE_STATUSES = frozenset(
    {
        "external_production_approval_current_head_shape_only",
        "synthetic_production_approval_current_head_shape_only",
    }
)
REAL_REVIEW_STATUSES = frozenset(
    {
        "approval-reviewed",
        "bound-reviewed",
        "checks-reviewed",
        "current-reviewed",
        "ledger-reviewed",
        "manual-reviewed",
        "nonclaimable-reviewed",
        "passed-reviewed",
        "route-reviewed",
        "scan-reviewed",
        "terms-reviewed",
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
        "production_complete",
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
ZERO_RETENTION_VALUES = frozenset(
    {"0", "0d", "0 days", "none", "no retention", "zero", "zero retention"}
)
SUCCESSFUL_CHECK_CONCLUSIONS = frozenset({"success", "passed"})
ALLOWED_SECRET_REFERENCE_KINDS = frozenset(
    {"external_secret_manager_ref", "kms_key_ref", "vault_path_ref"}
)
ALLOWED_SECRET_KEY_NAMES = frozenset(
    {
        "allowed_secret_reference_kinds",
        "contains_secret_values",
        "credential_values_recorded",
        "no_plaintext_secret_scan_ref",
        "no_plaintext_secret_scan_sha256",
        "secret_manager_ref",
        "secret_safe_metadata_review",
    }
)
LOCAL_OR_MOCK_MARKERS = frozenset(
    {
        "dev",
        "dummy",
        "example",
        "fake",
        "fixture",
        "localhost",
        "mock",
        "placeholder",
        "sample",
        "sandbox",
        "template",
        "test",
        "todo",
    }
)
SECRET_KEY_MARKERS = frozenset(
    {
        "access_key",
        "api_key",
        "bearer",
        "client_secret",
        "password",
        "private_key",
        "secret",
        "token",
    }
)
SECRET_VALUE_MARKERS = (
    "api_key=",
    "authorization: bearer ",
    "bearer ",
    "client_secret=",
    "password=",
    "secret=",
    "sk-",
    "token=",
)
BHS_100_BLOCKERS = (
    "Provider and legal approvals must be authenticated outside this helper.",
    "BAA or legal-equivalent proof must be reviewed by legal authority.",
    "Zero-retention and no-training terms need reviewed provider proof.",
    "DPA, subprocessor, transfer, and breach terms need reviewed legal proof.",
    "Residency routing proof must come from reviewed production route artifacts.",
    "Production smoke output must be executed and independently reviewed.",
    "Secret-safe metadata proof must show no credential values were recorded.",
    "Current HEAD and reviewed range must be bound to the packet.",
    "Aggregate, ledger, PR, and required-check refs must be current.",
    "Independent approval must prove reviewer separation and no self-review.",
    "Official BHS and production completion remain nonclaimable here.",
)


@dataclass(frozen=True)
class ProductionApprovalCurrentHeadResult:
    """Typed fail-closed result for PHASE-43 local packet checks."""

    template_shape_valid: bool
    production_approval_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: tuple[str, ...]
    missing: tuple[str, ...]
    rejected: tuple[str, ...]
    helper_summary: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase": PHASE_ID,
            "template_shape_valid": self.template_shape_valid,
            "production_approval_packet_shape_valid": (
                self.production_approval_packet_shape_valid
            ),
            "shape_only_valid": self.shape_only_valid,
            "validated_sections": list(self.validated_sections),
            "missing": list(self.missing),
            "rejected": list(self.rejected),
            "helper_summary": dict(self.helper_summary),
            "official_bhs_score": 0,
            "claimable_bhs_100": False,
            "claimable_100": False,
            "phase43_claimable_100": False,
            "helper_claims_production_completion": bool(
                self.helper_summary.get("production_completion_claimed")
            ),
            "helper_claims_production_or_live_evidence": bool(
                self.helper_summary.get("production_or_live_evidence_claimed")
            ),
            "helper_claims_legal_approval": bool(
                self.helper_summary.get("legal_approval_claimed")
            ),
            "helper_claims_provider_approval": bool(
                self.helper_summary.get("provider_approval_claimed")
            ),
            "helper_claims_reviewer_approval": bool(
                self.helper_summary.get("reviewer_approval_claimed")
            ),
            "remaining_blockers_for_bhs_100": (
                phase43_cloud_residency_production_approval_current_head_packet_blockers()
            ),
        }


def phase43_cloud_residency_production_approval_current_head_packet_contract() -> dict[str, Any]:
    """Return the PHASE-43 production approval/current-head packet contract."""

    return {
        "phase": PHASE_ID,
        "scope": "cloud_residency_production_approval_current_head_shape",
        "bhk": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "max_packet_age_days": MAX_PACKET_AGE_DAYS,
        "top_level_required_fields": list(TOP_LEVEL_REQUIRED_FIELDS),
        "required_sections": list(REQUIRED_SECTIONS),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_evidence_statuses": sorted(REAL_EVIDENCE_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "shells_out": False,
        "uses_or_records_credentials": False,
        "calls_cloud_provider": False,
        "authenticates_legal_artifacts": False,
        "verifies_production_smoke": False,
        "authenticates_reviewers": False,
        "updates_scorecard_or_ledger": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "remaining_blockers_for_bhs_100": (
            phase43_cloud_residency_production_approval_current_head_packet_blockers()
        ),
    }


def phase43_cloud_residency_production_approval_current_head_packet_blockers() -> list[str]:
    """Return blockers that remain until external PHASE-43 evidence exists."""

    return list(BHS_100_BLOCKERS)


def phase43_cloud_residency_production_approval_current_head_packet_summary() -> dict[str, Any]:
    """Return a nonclaiming helper summary for local shape validation."""

    return {
        "phase": PHASE_ID,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "production_completion_claimed": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "reviewer_approval_claimed": False,
        "shape_only_validation": True,
        "statement": (
            "Local shape validation only; not production completion, legal "
            "approval, provider approval, reviewer authentication, or BHS 100."
        ),
    }


def phase43_cloud_residency_production_approval_current_head_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-43 production approval template."""

    return deepcopy(_TEMPLATE)


def load_phase43_cloud_residency_production_approval_current_head_packet(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    current_time: datetime | None = None,
) -> dict[str, Any]:
    """Load and validate a PHASE-43 production approval/current-head packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase43_cloud_residency_production_approval_current_head_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
    )


def validate_phase43_cloud_residency_production_approval_current_head_packet(
    payload: Any,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    current_time: datetime | None = None,
) -> dict[str, Any]:
    """Validate a PHASE-43 template or supplied packet shape.

    A successful supplied packet remains local shape-only. It organizes reviewed
    refs and digests but cannot authenticate them or claim PHASE-43 closure.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            production_approval_packet_shape_valid=False,
            validated_sections=(),
            missing=(),
            rejected=("PHASE-43 production approval packet must be a JSON object",),
            helper_summary=(
                phase43_cloud_residency_production_approval_current_head_packet_summary()
            ),
        ).to_dict()

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    helper_summary = _helper_summary_from_payload(payload, rejected)
    _validate_top_level(payload, missing, rejected)
    is_template = _is_template_payload(payload)
    if not is_template:
        _reject_placeholders_recursive(payload, "", rejected)
        _reject_secret_like_values(payload, "", rejected)

    sections = payload.get("sections")
    if not isinstance(sections, Mapping):
        missing.append("sections")
        sections = {}

    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        section_path = f"sections.{section_name}"
        if not isinstance(section, Mapping):
            missing.append(section_path)
            continue

        missing_before = len(missing)
        _validate_section_shape(section_name, section, missing, rejected)
        if is_template:
            _validate_template_section(section_name, section, rejected)
        else:
            _validate_real_section_common(section_name, section, rejected)

        if len(missing) == missing_before:
            validated_sections.append(section_name)

    if is_template:
        _validate_template_payload(payload, rejected)
    else:
        _validate_real_payload(
            payload,
            _section_map(sections),
            rejected,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            current_time=current_time,
        )

    template_shape_valid = is_template and not missing and not rejected
    production_packet_shape_valid = (
        not is_template
        and not missing
        and not rejected
        and payload.get("artifact_type") == REAL_ARTIFACT_TYPE
        and payload.get("schema_version") == REAL_SCHEMA_VERSION
    )

    return _result(
        template_shape_valid=template_shape_valid,
        production_approval_packet_shape_valid=production_packet_shape_valid,
        validated_sections=tuple(validated_sections),
        missing=tuple(missing),
        rejected=tuple(rejected),
        helper_summary=helper_summary,
    ).to_dict()


def _validate_top_level(
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in TOP_LEVEL_REQUIRED_FIELDS:
        if field not in payload:
            missing.append(field)

    if payload.get("phase") != PHASE_ID:
        rejected.append("phase must be PHASE-43")

    evidence_status = payload.get("evidence_status")
    if evidence_status in CLAIMING_STATUSES:
        rejected.append("evidence_status must not claim PHASE-43 completion")

    for key in ("official_bhs_score", "phase43_bhs_score"):
        value = payload.get(key)
        if isinstance(value, int) and value > 0:
            rejected.append(f"{key} must be 0 for local shape validation")

    for key in (
        "claimable_bhs_100",
        "claimable_100",
        "phase43_claimable_100",
        "production_completion_claimed",
    ):
        if payload.get(key) is True:
            rejected.append(f"{key} must be false")

    guardrails = payload.get("claimability_guardrails")
    if isinstance(guardrails, Mapping):
        _validate_nonclaiming_guardrails("claimability_guardrails", guardrails, rejected)


def _validate_section_shape(
    section_name: str,
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    path = f"sections.{section_name}"
    for field in REQUIRED_COMMON_SECTION_FIELDS:
        if field not in section:
            missing.append(f"{path}.{field}")
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        if field not in section:
            missing.append(f"{path}.{field}")

    if section.get("slot_type") != section_name:
        rejected.append(f"{path}.slot_type must be {section_name}")

    artifacts = section.get("required_real_artifacts")
    if not _is_nonempty_string_list(artifacts):
        rejected.append(f"{path}.required_real_artifacts must be a non-empty list")
    elif not all("reviewed external PHASE-43" in item for item in artifacts):
        rejected.append(
            f"{path}.required_real_artifacts must name reviewed external PHASE-43 artifacts"
        )

    checks = section.get("acceptance_checks")
    if not _is_nonempty_string_list(checks):
        rejected.append(f"{path}.acceptance_checks must be a non-empty list")


def _validate_template_payload(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template artifact_type must be production approval template")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append("template schema_version must be production approval template")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true for the checked-in template")
    if payload.get("evidence_status") not in TEMPLATE_STATUSES:
        rejected.append("template evidence_status must be non-evidence")

    helper = payload.get("helper_summary")
    if isinstance(helper, Mapping):
        _validate_nonclaiming_guardrails("helper_summary", helper, rejected)


def _validate_template_section(
    section_name: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    path = f"sections.{section_name}"
    status = section.get("status")
    if status not in TEMPLATE_STATUSES:
        rejected.append(f"{path}.status must be non-evidence template status")
    if status in CLAIMING_STATUSES:
        rejected.append(f"{path}.status must not claim evidence")

    for ref_name in ("artifact_ref", "review_ref"):
        value = section.get(ref_name)
        if isinstance(value, str) and not _is_placeholder(value):
            rejected.append(f"{path}.{ref_name} must be a placeholder in a template")

    if section_name == "nonclaimable_boundaries":
        _validate_nonclaiming_guardrails(path, section, rejected)
        if section.get("shape_only_validation") is not False:
            rejected.append(f"{path}.shape_only_validation must be false in a template")


def _validate_real_payload(
    payload: Mapping[str, Any],
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    current_time: datetime | None,
) -> None:
    if payload.get("artifact_type") != REAL_ARTIFACT_TYPE:
        rejected.append("artifact_type must be the production approval packet type")
    if payload.get("schema_version") != REAL_SCHEMA_VERSION:
        rejected.append("schema_version must be the production approval packet schema")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("evidence_status") not in REAL_EVIDENCE_STATUSES:
        rejected.append("evidence_status must be production-approval shape-only")
    if payload.get("environment") != "production":
        rejected.append("environment must be production for PHASE-43 packet review")
    if payload.get("provider_family") != "llm_cloud":
        rejected.append("provider_family must be llm_cloud for PHASE-43 closure")

    _reject_placeholder_identity("provider_id", payload.get("provider_id"), rejected)
    _reject_placeholder_identity(
        "provider_service", payload.get("provider_service"), rejected
    )
    _validate_fresh_timestamp(
        "captured_at",
        payload.get("captured_at"),
        rejected,
        current_time=current_time,
    )

    _validate_provider_legal_approval(payload, sections, rejected, current_time)
    _validate_baa_legal_equivalent(sections, rejected, current_time)
    _validate_zero_retention(sections, rejected, current_time)
    _validate_dpa_subprocessor_terms(sections, rejected, current_time)
    _validate_residency_routing(payload, sections, rejected, current_time)
    _validate_production_smoke(payload, sections, rejected, current_time)
    _validate_secret_safe_metadata(sections, rejected, current_time)
    _validate_current_head_acceptance(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
    )
    _validate_aggregate_ledger_refs(sections, rejected, current_time)
    _validate_pr_check_refs(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_time=current_time,
    )
    _validate_independent_approval_review(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
    )
    _validate_nonclaimable_boundaries(sections, rejected)


def _validate_real_section_common(
    section_name: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    path = f"sections.{section_name}"
    status = section.get("status")
    if status in CLAIMING_STATUSES:
        rejected.append(f"{path}.status must not claim PHASE-43 completion")
    if status not in REAL_REVIEW_STATUSES:
        rejected.append(f"{path}.status must be a reviewed shape-only status")

    for ref_name in ("artifact_ref", "review_ref"):
        _validate_real_ref(f"{path}.{ref_name}", section.get(ref_name), rejected)
    for digest_name in ("artifact_sha256", "review_sha256"):
        _validate_sha256(f"{path}.{digest_name}", section.get(digest_name), rejected)


def _validate_provider_legal_approval(
    payload: Mapping[str, Any],
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    section = sections.get("provider_legal_approval")
    if not section:
        return

    for field in ("provider_id", "provider_family", "provider_service"):
        _require_same(
            f"sections.provider_legal_approval.{field}",
            section.get(field),
            payload.get(field),
            rejected,
        )
    _reject_placeholder_identity(
        "sections.provider_legal_approval.provider_id",
        section.get("provider_id"),
        rejected,
    )
    _reject_placeholder_identity(
        "sections.provider_legal_approval.provider_service",
        section.get("provider_service"),
        rejected,
    )
    for key in (
        "provider_account_ref",
        "provider_terms_ref",
        "provider_approval_ref",
        "legal_approval_ref",
        "legal_reviewer_ref",
        "security_reviewer_ref",
        "approved_by_ref",
    ):
        _validate_real_ref(
            f"sections.provider_legal_approval.{key}",
            section.get(key),
            rejected,
        )
    for key in (
        "provider_terms_sha256",
        "provider_approval_sha256",
        "legal_approval_sha256",
    ):
        _validate_sha256(f"sections.provider_legal_approval.{key}", section.get(key), rejected)
    for key in (
        "provider_reviewed",
        "legal_reviewed",
        "security_reviewed",
        "provider_approved",
        "legal_approved",
    ):
        _require_true(f"sections.provider_legal_approval.{key}", section.get(key), rejected)
    _validate_fresh_timestamp(
        "sections.provider_legal_approval.approved_at",
        section.get("approved_at"),
        rejected,
        current_time=current_time,
    )


def _validate_baa_legal_equivalent(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    section = sections.get("baa_legal_equivalent_proof")
    if not section:
        return

    if section.get("agreement_type") not in LEGAL_AGREEMENT_TYPES:
        rejected.append(
            "sections.baa_legal_equivalent_proof.agreement_type must be BAA "
            "or legal_equivalent"
        )
    for key in (
        "agreement_ref",
        "covered_entity_or_equivalent_ref",
        "signed_by_ref",
        "legal_review_ref",
    ):
        _validate_real_ref(
            f"sections.baa_legal_equivalent_proof.{key}",
            section.get(key),
            rejected,
        )
    _validate_sha256(
        "sections.baa_legal_equivalent_proof.agreement_sha256",
        section.get("agreement_sha256"),
        rejected,
    )
    for key in ("baa_or_legal_equivalent_reviewed", "legal_reviewed"):
        _require_true(
            f"sections.baa_legal_equivalent_proof.{key}",
            section.get(key),
            rejected,
        )
    _validate_timestamp_shape(
        "sections.baa_legal_equivalent_proof.effective_at",
        section.get("effective_at"),
        rejected,
    )
    _validate_fresh_timestamp(
        "sections.baa_legal_equivalent_proof.legal_reviewed_at",
        section.get("legal_reviewed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_zero_retention(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    section = sections.get("zero_retention_no_training_terms")
    if not section:
        return

    for key in ("provider_policy_ref", "model_training_opt_out_ref", "security_review_ref"):
        _validate_real_ref(
            f"sections.zero_retention_no_training_terms.{key}",
            section.get(key),
            rejected,
        )
    _validate_sha256(
        "sections.zero_retention_no_training_terms.provider_policy_sha256",
        section.get("provider_policy_sha256"),
        rejected,
    )
    for key in ("zero_retention_confirmed", "no_training_confirmed", "security_reviewed"):
        _require_true(
            f"sections.zero_retention_no_training_terms.{key}",
            section.get(key),
            rejected,
        )
    retention_duration = section.get("retention_duration")
    if not isinstance(retention_duration, str) or (
        retention_duration.strip().lower() not in ZERO_RETENTION_VALUES
    ):
        rejected.append(
            "sections.zero_retention_no_training_terms.retention_duration "
            "must be zero retention"
        )
    for key in (
        "prompt_retention_policy",
        "completion_retention_policy",
        "log_retention_policy",
    ):
        _require_zero_or_no_policy(
            f"sections.zero_retention_no_training_terms.{key}",
            section.get(key),
            rejected,
        )
    _validate_fresh_timestamp(
        "sections.zero_retention_no_training_terms.reviewed_at",
        section.get("reviewed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_dpa_subprocessor_terms(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    section = sections.get("dpa_subprocessor_terms")
    if not section:
        return

    for key in (
        "dpa_ref",
        "subprocessor_list_ref",
        "data_transfer_terms_ref",
        "breach_notification_terms_ref",
        "model_training_opt_out_ref",
    ):
        _validate_real_ref(
            f"sections.dpa_subprocessor_terms.{key}",
            section.get(key),
            rejected,
        )
    for key in ("dpa_sha256", "subprocessor_list_sha256"):
        _validate_sha256(f"sections.dpa_subprocessor_terms.{key}", section.get(key), rejected)
    for key in (
        "dpa_reviewed",
        "subprocessors_reviewed",
        "data_transfer_terms_reviewed",
        "breach_terms_reviewed",
    ):
        _require_true(f"sections.dpa_subprocessor_terms.{key}", section.get(key), rejected)
    _validate_fresh_timestamp(
        "sections.dpa_subprocessor_terms.reviewed_at",
        section.get("reviewed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_residency_routing(
    payload: Mapping[str, Any],
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    section = sections.get("residency_routing_proof")
    if not section:
        return

    approved_regions = section.get("approved_regions")
    if not _is_nonempty_string_list(approved_regions):
        rejected.append(
            "sections.residency_routing_proof.approved_regions must be a non-empty list"
        )
        approved_regions = []

    for key in (
        "requested_region",
        "provider_region",
        "data_processing_region",
        "data_storage_region",
    ):
        if isinstance(section.get(key), str) and section[key] not in approved_regions:
            rejected.append(f"sections.residency_routing_proof.{key} must be approved")

    for key in (
        "residency_policy_ref",
        "routing_policy_ref",
        "egress_policy_ref",
        "processing_route_ref",
        "storage_route_ref",
        "routing_proof_ref",
        "residency_review_ref",
    ):
        _validate_real_ref(
            f"sections.residency_routing_proof.{key}",
            section.get(key),
            rejected,
        )
    _validate_sha256(
        "sections.residency_routing_proof.routing_proof_sha256",
        section.get("routing_proof_sha256"),
        rejected,
    )
    _require_true(
        "sections.residency_routing_proof.route_reviewed",
        section.get("route_reviewed"),
        rejected,
    )
    _require_true(
        "sections.residency_routing_proof.no_cross_border_transfer",
        section.get("no_cross_border_transfer"),
        rejected,
    )
    _validate_fresh_timestamp(
        "sections.residency_routing_proof.route_reviewed_at",
        section.get("route_reviewed_at"),
        rejected,
        current_time=current_time,
    )
    if payload.get("provider_family") != "llm_cloud":
        rejected.append("provider_family must be llm_cloud for residency routing proof")


def _validate_production_smoke(
    payload: Mapping[str, Any],
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    section = sections.get("production_smoke_evidence")
    if not section:
        return

    if section.get("smoke_environment") != "production":
        rejected.append(
            "sections.production_smoke_evidence.smoke_environment must be production"
        )
    for key in ("provider_id", "provider_family", "provider_service"):
        _require_same(
            f"sections.production_smoke_evidence.{key}",
            section.get(key),
            payload.get(key),
            rejected,
        )
    _reject_placeholder_identity(
        "sections.production_smoke_evidence.provider_id",
        section.get("provider_id"),
        rejected,
    )
    _reject_placeholder_identity(
        "sections.production_smoke_evidence.provider_service",
        section.get("provider_service"),
        rejected,
    )
    for key in (
        "production_endpoint_ref",
        "request_corpus_ref",
        "result_artifact_ref",
        "command_ref",
        "smoke_review_ref",
        "reviewed_by_ref",
    ):
        _validate_real_ref(
            f"sections.production_smoke_evidence.{key}",
            section.get(key),
            rejected,
        )
    for key in ("result_artifact_sha256", "command_sha256"):
        _validate_sha256(
            f"sections.production_smoke_evidence.{key}",
            section.get(key),
            rejected,
        )
    _require_true(
        "sections.production_smoke_evidence.smoke_passed",
        section.get("smoke_passed"),
        rejected,
    )
    _validate_fresh_timestamp(
        "sections.production_smoke_evidence.executed_at",
        section.get("executed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_secret_safe_metadata(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    section = sections.get("secret_safe_metadata_review")
    if not section:
        return

    if section.get("contains_secret_values") is not False:
        rejected.append(
            "sections.secret_safe_metadata_review.contains_secret_values must be false"
        )
    if section.get("credential_values_recorded") is not False:
        rejected.append(
            "sections.secret_safe_metadata_review.credential_values_recorded "
            "must be false"
        )
    for key in (
        "metadata_artifact_ref",
        "redaction_review_ref",
        "no_plaintext_secret_scan_ref",
        "secret_manager_ref",
        "reviewed_by_ref",
    ):
        _validate_real_ref(
            f"sections.secret_safe_metadata_review.{key}",
            section.get(key),
            rejected,
        )
    for key in (
        "metadata_artifact_sha256",
        "redaction_review_sha256",
        "no_plaintext_secret_scan_sha256",
    ):
        _validate_sha256(
            f"sections.secret_safe_metadata_review.{key}",
            section.get(key),
            rejected,
        )
    kinds = set(_string_list(section.get("allowed_secret_reference_kinds")))
    if not kinds or not kinds <= ALLOWED_SECRET_REFERENCE_KINDS:
        rejected.append(
            "sections.secret_safe_metadata_review.allowed_secret_reference_kinds "
            "must contain only approved external secret reference kinds"
        )
    _require_true(
        "sections.secret_safe_metadata_review.scan_passed",
        section.get("scan_passed"),
        rejected,
    )
    _validate_fresh_timestamp(
        "sections.secret_safe_metadata_review.reviewed_at",
        section.get("reviewed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_current_head_acceptance(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    current_time: datetime | None,
) -> None:
    section = sections.get("current_head_acceptance")
    if not section:
        return

    commit_sha = section.get("current_commit_sha")
    commit_range = section.get("current_commit_range")
    _validate_commit_sha(
        "sections.current_head_acceptance.current_commit_sha",
        commit_sha,
        rejected,
    )
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("sections.current_head_acceptance.current_commit_sha is stale")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(
            "sections.current_head_acceptance.current_commit_range is stale"
        )
    if isinstance(commit_range, str) and isinstance(commit_sha, str):
        if ".." not in commit_range or not commit_range.endswith(commit_sha):
            rejected.append(
                "sections.current_head_acceptance.current_commit_range must end "
                "at current_commit_sha"
            )
    for key in ("binding_ref", "range_review_ref", "repository_remote_ref", "git_status_ref"):
        _validate_real_ref(
            f"sections.current_head_acceptance.{key}",
            section.get(key),
            rejected,
        )
    for key in ("binding_sha256", "range_review_sha256", "git_status_sha256"):
        _validate_sha256(
            f"sections.current_head_acceptance.{key}",
            section.get(key),
            rejected,
        )
    _require_true(
        "sections.current_head_acceptance.range_includes_current_commit",
        section.get("range_includes_current_commit"),
        rejected,
    )
    _validate_fresh_timestamp(
        "sections.current_head_acceptance.reviewed_at",
        section.get("reviewed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_aggregate_ledger_refs(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    current_time: datetime | None,
) -> None:
    section = sections.get("aggregate_ledger_refs")
    if not section:
        return

    for key in (
        "aggregate_breakdown_ref",
        "ledger_ref",
        "ledger_entry_ref",
        "aggregate_review_ref",
        "ledger_review_ref",
    ):
        _validate_real_ref(
            f"sections.aggregate_ledger_refs.{key}",
            section.get(key),
            rejected,
        )
    for key in (
        "aggregate_breakdown_sha256",
        "ledger_sha256",
        "ledger_entry_sha256",
    ):
        _validate_sha256(f"sections.aggregate_ledger_refs.{key}", section.get(key), rejected)
    for key in ("aggregate_reviewed", "ledger_reviewed"):
        _require_true(f"sections.aggregate_ledger_refs.{key}", section.get(key), rejected)
    _validate_fresh_timestamp(
        "sections.aggregate_ledger_refs.reviewed_at",
        section.get("reviewed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_pr_check_refs(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_time: datetime | None,
) -> None:
    section = sections.get("pr_check_refs")
    if not section:
        return

    for key in ("pr_ref", "required_checks_ref", "ci_run_ref", "pr_review_ref"):
        _validate_real_ref(f"sections.pr_check_refs.{key}", section.get(key), rejected)
    pr_head_sha = section.get("pr_head_sha")
    _validate_commit_sha("sections.pr_check_refs.pr_head_sha", pr_head_sha, rejected)
    if current_commit_sha and pr_head_sha != current_commit_sha:
        rejected.append("sections.pr_check_refs.pr_head_sha must match current HEAD")
    for key in ("required_checks_sha256", "pr_review_sha256"):
        _validate_sha256(f"sections.pr_check_refs.{key}", section.get(key), rejected)
    if section.get("check_suite_conclusion") not in SUCCESSFUL_CHECK_CONCLUSIONS:
        rejected.append("sections.pr_check_refs.check_suite_conclusion must pass")
    _require_true("sections.pr_check_refs.checks_passed", section.get("checks_passed"), rejected)
    _validate_fresh_timestamp(
        "sections.pr_check_refs.reviewed_at",
        section.get("reviewed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_independent_approval_review(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    current_time: datetime | None,
) -> None:
    section = sections.get("independent_approval_review")
    if not section:
        return

    reviewed_sha = section.get("reviewed_commit_sha")
    reviewed_range = section.get("reviewed_commit_range")
    _validate_commit_sha(
        "sections.independent_approval_review.reviewed_commit_sha",
        reviewed_sha,
        rejected,
    )
    if current_commit_sha and reviewed_sha != current_commit_sha:
        rejected.append(
            "sections.independent_approval_review.reviewed_commit_sha is stale"
        )
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append(
            "sections.independent_approval_review.reviewed_commit_range is stale"
        )
    reviewer_id = section.get("reviewer_id")
    implementer_id = section.get("implementer_id")
    if (
        isinstance(reviewer_id, str)
        and isinstance(implementer_id, str)
        and reviewer_id.strip().lower() == implementer_id.strip().lower()
    ):
        rejected.append(
            "sections.independent_approval_review.reviewer_id must not match "
            "implementer_id"
        )
    _reject_placeholder_identity(
        "sections.independent_approval_review.reviewer_id",
        reviewer_id,
        rejected,
    )
    for key in (
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "separation_ref",
        "approval_ref",
        "score_artifact_ref",
    ):
        _validate_real_ref(
            f"sections.independent_approval_review.{key}",
            section.get(key),
            rejected,
        )
    for key in ("approval_sha256", "score_artifact_sha256"):
        _validate_sha256(
            f"sections.independent_approval_review.{key}",
            section.get(key),
            rejected,
        )
    for key in ("independent_reviewer", "blockers_acknowledged", "no_self_review"):
        _require_true(
            f"sections.independent_approval_review.{key}",
            section.get(key),
            rejected,
        )
    summary = section.get("disproof_attempt_summary")
    if not isinstance(summary, str) or len(summary.strip()) < 40:
        rejected.append(
            "sections.independent_approval_review.disproof_attempt_summary "
            "must describe the disproof review attempt"
        )
    _validate_fresh_timestamp(
        "sections.independent_approval_review.reviewed_at",
        section.get("reviewed_at"),
        rejected,
        current_time=current_time,
    )


def _validate_nonclaimable_boundaries(
    sections: Mapping[str, Mapping[str, Any]],
    rejected: list[str],
) -> None:
    section = sections.get("nonclaimable_boundaries")
    if not section:
        return

    _validate_nonclaiming_guardrails("sections.nonclaimable_boundaries", section, rejected)
    _require_true(
        "sections.nonclaimable_boundaries.remaining_blockers_acknowledged",
        section.get("remaining_blockers_acknowledged"),
        rejected,
    )
    _require_true(
        "sections.nonclaimable_boundaries.shape_only_validation",
        section.get("shape_only_validation"),
        rejected,
    )
    statement = section.get("statement")
    if not isinstance(statement, str) or "not" not in statement.lower():
        rejected.append(
            "sections.nonclaimable_boundaries.statement must explicitly deny "
            "production completion or BHS 100"
        )


def _validate_nonclaiming_guardrails(
    path: str,
    data: Mapping[str, Any],
    rejected: list[str],
) -> None:
    score = data.get("official_bhs_score")
    if isinstance(score, int) and score != 0:
        rejected.append(f"{path}.official_bhs_score must be 0")

    for key in (
        "claimable_bhs_100",
        "claimable_100",
        "phase43_claimable_100",
        "production_completion_claimed",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "reviewer_approval_claimed",
    ):
        if data.get(key) is True:
            rejected.append(f"{path}.{key} must be false")


def _helper_summary_from_payload(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> dict[str, Any]:
    summary = (
        phase43_cloud_residency_production_approval_current_head_packet_summary()
    )
    helper = payload.get("helper_summary")
    if isinstance(helper, Mapping):
        summary.update(helper)
        _validate_nonclaiming_guardrails("helper_summary", helper, rejected)
    return summary


def _result(
    *,
    template_shape_valid: bool,
    production_approval_packet_shape_valid: bool,
    validated_sections: tuple[str, ...],
    missing: tuple[str, ...],
    rejected: tuple[str, ...],
    helper_summary: Mapping[str, Any],
) -> ProductionApprovalCurrentHeadResult:
    return ProductionApprovalCurrentHeadResult(
        template_shape_valid=template_shape_valid,
        production_approval_packet_shape_valid=(
            production_approval_packet_shape_valid
        ),
        shape_only_valid=production_approval_packet_shape_valid,
        validated_sections=validated_sections,
        missing=missing,
        rejected=rejected,
        helper_summary=helper_summary,
    )


def _section_map(value: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {
        key: section
        for key, section in value.items()
        if isinstance(key, str) and isinstance(section, Mapping)
    }


def _is_template_payload(payload: Mapping[str, Any]) -> bool:
    return (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("schema_version") == TEMPLATE_SCHEMA_VERSION
        or payload.get("template_only") is True
    )


def _is_nonempty_string_list(value: Any) -> TypeGuard[list[str]]:
    return bool(_string_list(value))


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        if isinstance(item, str) and item.strip():
            result.append(item.strip())
    return result if len(result) == len(value) else []


def _validate_real_ref(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or not value.strip():
        rejected.append(f"{path} must be a reviewed real artifact ref")
        return
    if _is_placeholder(value):
        rejected.append(f"{path} must be a reviewed real artifact ref")
    if "evidence-templates" in value or value.endswith(".template.json"):
        rejected.append(f"{path} must not point to a template")
    if _is_local_url(value):
        rejected.append(f"{path} must not be localhost/local-url evidence")


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or not _is_sha256(value):
        rejected.append(f"{path} must be a SHA-256 digest")


def _validate_commit_sha(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or not _is_hex(value, length=40):
        rejected.append(f"{path} must be a 40-character commit SHA")


def _require_true(path: str, value: Any, rejected: list[str]) -> None:
    if value is not True:
        rejected.append(f"{path} must be true")


def _require_same(path: str, actual: Any, expected: Any, rejected: list[str]) -> None:
    if actual != expected:
        rejected.append(f"{path} must match top-level provider identity")


def _require_zero_or_no_policy(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str):
        rejected.append(f"{path} must state no retention or zero retention")
        return
    normalized = value.strip().lower()
    if "zero" not in normalized and "no " not in normalized:
        rejected.append(f"{path} must state no retention or zero retention")


def _reject_placeholder_identity(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or _has_local_or_mock_marker(value):
        rejected.append(f"{path} must not be local/mock/dev/provider placeholder")


def _reject_placeholders_recursive(
    value: Any,
    path: str,
    rejected: list[str],
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_placeholders_recursive(child, child_path, rejected)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_placeholders_recursive(child, f"{path}[{index}]", rejected)
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be placeholder evidence")


def _reject_secret_like_values(value: Any, path: str, rejected: list[str]) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_path = f"{path}.{key}" if path else str(key)
            key_lower = str(key).lower()
            if (
                any(marker in key_lower for marker in SECRET_KEY_MARKERS)
                and key_lower not in ALLOWED_SECRET_KEY_NAMES
            ):
                rejected.append(f"{key_path} must not contain secret-like metadata")
            _reject_secret_like_values(child, key_path, rejected)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_like_values(child, f"{path}[{index}]", rejected)
    elif isinstance(value, str):
        lowered = value.strip().lower()
        if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _validate_fresh_timestamp(
    path: str,
    value: Any,
    rejected: list[str],
    *,
    current_time: datetime | None,
) -> None:
    parsed = _parse_datetime(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    now = current_time or datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if parsed > now + timedelta(minutes=5) or now - parsed > timedelta(
        days=MAX_PACKET_AGE_DAYS
    ):
        rejected.append(f"{path} is stale for PHASE-43 production approval packet")


def _validate_timestamp_shape(
    path: str,
    value: Any,
    rejected: list[str],
) -> None:
    if _parse_datetime(value) is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _is_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    return (
        not normalized
        or normalized.startswith("<")
        or normalized.startswith("template://")
        or any(marker in normalized for marker in ("placeholder", "todo", "example"))
    )


def _has_local_or_mock_marker(value: str) -> bool:
    normalized = value.strip().lower()
    return any(marker in normalized for marker in LOCAL_OR_MOCK_MARKERS)


def _is_local_url(value: str) -> bool:
    parsed = urlparse(value)
    host = parsed.hostname or ""
    return host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def _is_sha256(value: str) -> bool:
    normalized = value.removeprefix("sha256:")
    return _is_hex(normalized, length=64)


def _is_hex(value: str, *, length: int) -> bool:
    return len(value) == length and all(char in "0123456789abcdef" for char in value)


def _template_section(
    section_name: str,
    *,
    required_real_artifact: str,
    acceptance_checks: list[str],
) -> dict[str, Any]:
    section: dict[str, Any] = {
        "slot_type": section_name,
        "status": "missing_real_evidence",
        "artifact_ref": f"<reviewed external PHASE-43 {section_name} artifact>",
        "artifact_sha256": "<sha256>",
        "review_ref": f"<reviewed external PHASE-43 {section_name} review>",
        "review_sha256": "<sha256>",
        "required_real_artifacts": [required_real_artifact],
        "acceptance_checks": acceptance_checks,
    }
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        section[field] = _template_value_for(field)
    return section


def _template_value_for(field: str) -> Any:
    if field == "approved_regions":
        return ["<approved-region>"]
    if field == "allowed_secret_reference_kinds":
        return ["external_secret_manager_ref"]
    if field == "official_bhs_score":
        return 0
    if field in {
        "claimable_bhs_100",
        "claimable_100",
        "phase43_claimable_100",
        "production_completion_claimed",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "reviewer_approval_claimed",
        "shape_only_validation",
    }:
        return False
    if field in {
        "provider_reviewed",
        "legal_reviewed",
        "security_reviewed",
        "provider_approved",
        "legal_approved",
        "baa_or_legal_equivalent_reviewed",
        "zero_retention_confirmed",
        "no_training_confirmed",
        "dpa_reviewed",
        "subprocessors_reviewed",
        "data_transfer_terms_reviewed",
        "breach_terms_reviewed",
        "route_reviewed",
        "no_cross_border_transfer",
        "smoke_passed",
        "contains_secret_values",
        "credential_values_recorded",
        "scan_passed",
        "range_includes_current_commit",
        "aggregate_reviewed",
        "ledger_reviewed",
        "checks_passed",
        "independent_reviewer",
        "blockers_acknowledged",
        "no_self_review",
        "remaining_blockers_acknowledged",
    }:
        return False
    if field.endswith("_sha256") or field == "artifact_sha256":
        return "<sha256>"
    if field.endswith("_at") or field == "effective_at":
        return "<iso8601 timestamp>"
    if field.endswith("_ref"):
        return f"<{field.replace('_', '-')}>"
    if field.endswith("_sha") or field == "current_commit_sha":
        return "<current-head-sha>"
    if field == "current_commit_range" or field == "reviewed_commit_range":
        return "<reviewed-base-sha>..<current-head-sha>"
    if field == "agreement_type":
        return "<baa|legal_equivalent>"
    if field == "provider_family":
        return "<llm_cloud>"
    if field == "retention_duration":
        return "<zero retention>"
    if field == "statement":
        return "Template only; not PHASE-43 production completion or BHS 100."
    return f"<{field.replace('_', '-')}>"


_TEMPLATE: dict[str, Any] = {
    "phase": PHASE_ID,
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "template_only": True,
    "evidence_status": "missing_real_evidence",
    "captured_at": "<iso8601 timestamp>",
    "environment": "<production>",
    "provider_id": "<approved provider id>",
    "provider_family": "<llm_cloud>",
    "provider_service": "<approved provider service>",
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "production_completion_claimed": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "reviewer_approval_claimed": False,
    },
    "helper_summary": (
        phase43_cloud_residency_production_approval_current_head_packet_summary()
    ),
    "sections": {
        "provider_legal_approval": _template_section(
            "provider_legal_approval",
            required_real_artifact=(
                "reviewed external PHASE-43 provider and legal approval artifact"
            ),
            acceptance_checks=[
                "provider identity is reviewed",
                "provider and legal approvals are attached with digests",
            ],
        ),
        "baa_legal_equivalent_proof": _template_section(
            "baa_legal_equivalent_proof",
            required_real_artifact=(
                "reviewed external PHASE-43 BAA or legal-equivalent proof"
            ),
            acceptance_checks=[
                "BAA or legal-equivalent agreement is attached",
                "legal review is attached with digest",
            ],
        ),
        "zero_retention_no_training_terms": _template_section(
            "zero_retention_no_training_terms",
            required_real_artifact=(
                "reviewed external PHASE-43 zero-retention/no-training terms"
            ),
            acceptance_checks=[
                "zero retention is confirmed",
                "provider no-training terms are confirmed",
            ],
        ),
        "dpa_subprocessor_terms": _template_section(
            "dpa_subprocessor_terms",
            required_real_artifact=(
                "reviewed external PHASE-43 DPA and subprocessor terms"
            ),
            acceptance_checks=[
                "DPA is reviewed",
                "subprocessor, transfer, and breach terms are reviewed",
            ],
        ),
        "residency_routing_proof": _template_section(
            "residency_routing_proof",
            required_real_artifact=(
                "reviewed external PHASE-43 residency routing proof"
            ),
            acceptance_checks=[
                "requested, processing, and storage regions are approved",
                "no cross-border transfer is attested",
            ],
        ),
        "production_smoke_evidence": _template_section(
            "production_smoke_evidence",
            required_real_artifact=(
                "reviewed external PHASE-43 production smoke artifact"
            ),
            acceptance_checks=[
                "production endpoint smoke refs are attached",
                "result and command digests are attached",
            ],
        ),
        "secret_safe_metadata_review": _template_section(
            "secret_safe_metadata_review",
            required_real_artifact=(
                "reviewed external PHASE-43 secret-safe metadata review"
            ),
            acceptance_checks=[
                "no plaintext credential values are recorded",
                "only external secret references are present",
            ],
        ),
        "current_head_acceptance": _template_section(
            "current_head_acceptance",
            required_real_artifact=(
                "reviewed external PHASE-43 current HEAD/range acceptance"
            ),
            acceptance_checks=[
                "current HEAD is a 40-character SHA",
                "reviewed range ends at current HEAD",
            ],
        ),
        "aggregate_ledger_refs": _template_section(
            "aggregate_ledger_refs",
            required_real_artifact=(
                "reviewed external PHASE-43 aggregate and ledger refs"
            ),
            acceptance_checks=[
                "aggregate breakdown ref is attached",
                "ledger and ledger-entry refs are attached",
            ],
        ),
        "pr_check_refs": _template_section(
            "pr_check_refs",
            required_real_artifact=(
                "reviewed external PHASE-43 PR and required-check refs"
            ),
            acceptance_checks=[
                "PR ref is attached",
                "required checks pass for the current head",
            ],
        ),
        "independent_approval_review": _template_section(
            "independent_approval_review",
            required_real_artifact=(
                "reviewed external PHASE-43 independent approval review"
            ),
            acceptance_checks=[
                "reviewer is independent and not the implementer",
                "approval and score artifacts are attached",
            ],
        ),
        "nonclaimable_boundaries": _template_section(
            "nonclaimable_boundaries",
            required_real_artifact=(
                "reviewed external PHASE-43 nonclaimable boundary artifact"
            ),
            acceptance_checks=[
                "local packet does not claim official BHS",
                "remaining blockers are acknowledged",
            ],
        ),
    },
}
