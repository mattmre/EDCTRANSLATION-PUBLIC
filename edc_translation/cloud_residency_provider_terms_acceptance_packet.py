"""PHASE-43 cloud residency provider/legal terms acceptance packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-43 provider/legal terms acceptance packets. It does not call providers,
authenticate legal artifacts, verify production smoke output, authenticate
reviewers, or make BHS 100 claimable.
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
    "phase43_cloud_residency_provider_terms_acceptance_packet_template"
)
REAL_ARTIFACT_TYPE = "phase43_cloud_residency_provider_terms_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase43.cloud_residency_provider_terms_acceptance_packet_template.v1"
)
REAL_SCHEMA_VERSION = (
    "phase43.cloud_residency_provider_terms_acceptance_packet.v1"
)
MAX_PACKET_AGE_DAYS = 30

TOP_LEVEL_REQUIRED_FIELDS = (
    "phase",
    "artifact_type",
    "schema_version",
    "template_only",
    "evidence_status",
    "captured_at",
    "provider_id",
    "provider_family",
    "provider_service",
    "claimability_guardrails",
    "helper_summary",
    "sections",
)

REQUIRED_SECTIONS = (
    "provider_legal_artifacts",
    "baa_legal_equivalent_proof",
    "zero_retention_no_training_terms",
    "dpa_subprocessor_terms",
    "residency_routing_proof",
    "production_smoke",
    "current_commit_range",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval",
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
    "provider_legal_artifacts": (
        "provider_id",
        "provider_family",
        "provider_service",
        "provider_account_ref",
        "provider_terms_ref",
        "provider_terms_sha256",
        "legal_terms_ref",
        "legal_terms_sha256",
        "provider_approval_ref",
        "legal_approval_ref",
        "provider_reviewed",
        "legal_reviewed",
        "security_reviewed",
        "operator_reviewed",
        "provider_approved",
        "legal_approved",
        "approved_at",
        "approved_by",
    ),
    "baa_legal_equivalent_proof": (
        "agreement_type",
        "agreement_ref",
        "agreement_sha256",
        "covered_entity_or_equivalent_ref",
        "effective_at",
        "signed_by_ref",
        "baa_or_legal_equivalent_reviewed",
        "legal_reviewed",
        "legal_reviewed_at",
    ),
    "zero_retention_no_training_terms": (
        "provider_policy_ref",
        "provider_policy_sha256",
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
        "dpa_sha256",
        "subprocessor_list_ref",
        "subprocessor_list_sha256",
        "dpa_reviewed",
        "subprocessors_reviewed",
        "data_transfer_terms_ref",
        "breach_notification_terms_ref",
        "model_training_opt_out_ref",
        "effective_at",
        "reviewed_at",
    ),
    "residency_routing_proof": (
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
        "command_sha256",
        "smoke_passed",
        "executed_at",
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
    "reviewer_approval": (
        "reviewer_id",
        "independent_reviewer",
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
    {"missing_real_evidence", "placeholder", "template_required"}
)
REAL_EVIDENCE_STATUSES = frozenset(
    {
        "external_provider_terms_acceptance_packet_shape_only",
        "synthetic_provider_terms_acceptance_packet_shape_only",
    }
)
REAL_REVIEW_STATUSES = frozenset(
    {
        "approved-reviewed",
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
ZERO_RETENTION_VALUES = frozenset(
    {"0", "0d", "0 days", "none", "no retention", "zero", "zero retention"}
)
SUCCESSFUL_CHECK_CONCLUSIONS = frozenset({"success", "passed"})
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
        "credential",
        "password",
        "private_key",
        "secret",
        "token",
    }
)


@dataclass(frozen=True)
class Phase43ProviderTermsAcceptanceResult:
    """Typed fail-closed validation result for PHASE-43 local shape checks."""

    template_shape_valid: bool
    provider_terms_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: tuple[str, ...]
    missing: tuple[str, ...]
    rejected: tuple[str, ...]
    helper_summary: Mapping[str, Any]
    official_bhs_score: int
    claimable_bhs_100: bool
    helper_claims_production_or_live_evidence: bool
    helper_claims_legal_approval: bool
    helper_claims_provider_approval: bool
    helper_claims_reviewer_approval: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase": PHASE_ID,
            "template_shape_valid": self.template_shape_valid,
            "provider_terms_packet_shape_valid": (
                self.provider_terms_packet_shape_valid
            ),
            "shape_only_valid": self.shape_only_valid,
            "validated_sections": list(self.validated_sections),
            "missing": list(self.missing),
            "rejected": list(self.rejected),
            "helper_summary": dict(self.helper_summary),
            "official_bhs_score": self.official_bhs_score,
            "claimable_bhs_100": self.claimable_bhs_100,
            "claimable_100": False,
            "helper_claims_production_or_live_evidence": (
                self.helper_claims_production_or_live_evidence
            ),
            "helper_claims_legal_approval": self.helper_claims_legal_approval,
            "helper_claims_provider_approval": self.helper_claims_provider_approval,
            "helper_claims_reviewer_approval": (
                self.helper_claims_reviewer_approval
            ),
            "remaining_blockers_for_bhs_100": (
                phase43_cloud_residency_provider_terms_acceptance_packet_blockers()
            ),
        }


def phase43_cloud_residency_provider_terms_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-43 provider/legal terms acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "bhk": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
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
        "legal_agreement_types": sorted(LEGAL_AGREEMENT_TYPES),
        "shells_out": False,
        "uses_or_records_credentials": False,
        "calls_cloud_provider": False,
        "authenticates_legal_artifacts": False,
        "verifies_production_smoke": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "remaining_blockers_for_bhs_100": (
            phase43_cloud_residency_provider_terms_acceptance_packet_blockers()
        ),
    }


def phase43_cloud_residency_provider_terms_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until reviewed external PHASE-43 evidence exists."""

    return [
        "Reviewed provider/legal terms artifacts are not authenticated here.",
        "BAA or legal-equivalent proof is not authenticated here.",
        "Zero-retention and no-training provider terms are not authenticated here.",
        "DPA and subprocessor terms are not authenticated here.",
        "Cloud residency routing proof is not replayed against a live provider.",
        "Production smoke output is not executed or verified by this helper.",
        "Current HEAD/range binding is checked by string shape only.",
        "Aggregate, ledger, PR, and check refs are not fetched or authenticated.",
        "Reviewer approval and score artifacts still require independent review.",
        "Official BHS 100 remains nonclaimable from local shape evidence alone.",
    ]


def phase43_cloud_residency_provider_terms_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return a fresh non-evidence PHASE-43 provider/legal terms template."""

    return deepcopy(_TEMPLATE)


def phase43_cloud_residency_provider_terms_acceptance_packet_summary() -> (
    dict[str, Any]
):
    """Return a nonclaiming helper summary for local shape validation."""

    return {
        "phase": PHASE_ID,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "reviewer_approval_claimed": False,
        "statement": (
            "Local shape validation only; not legal approval, provider approval, "
            "production smoke proof, reviewer authentication, or official BHS 100."
        ),
    }


def load_phase43_cloud_residency_provider_terms_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    current_time: datetime | None = None,
) -> dict[str, Any]:
    """Load and validate a PHASE-43 provider/legal terms JSON packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase43_cloud_residency_provider_terms_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
    )


def validate_phase43_cloud_residency_provider_terms_acceptance_packet(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    current_time: datetime | None = None,
) -> dict[str, Any]:
    """Validate a PHASE-43 template or supplied packet shape.

    A valid supplied packet is still local shape-only. It can help organize
    provider/legal terms evidence, but it cannot raise the official BHS score
    without external artifacts and independent review.
    """

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            provider_terms_packet_shape_valid=False,
            validated_sections=(),
            missing=(),
            rejected=("PHASE-43 provider terms packet must be a JSON object",),
            helper_summary=phase43_cloud_residency_provider_terms_acceptance_packet_summary(),
        ).to_dict()

    helper_summary = _helper_summary_from_payload(payload, rejected)
    _validate_top_level(payload, missing, rejected)
    _validate_secret_safe_metadata(payload, "", rejected)

    is_template = _is_template_payload(payload)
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

        section_missing_before = len(missing)
        _validate_section_shape(section_name, section, missing, rejected)
        _validate_secret_safe_metadata(section, section_path, rejected)
        if is_template:
            _validate_template_section(section_name, section, rejected)
        else:
            _validate_real_section_common(section_name, section, rejected)

        if len(missing) == section_missing_before:
            validated_sections.append(section_name)

    if is_template:
        _validate_template_payload(payload, rejected)
    else:
        _validate_real_payload(
            payload,
            sections,
            rejected,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            current_time=current_time,
        )

    template_shape_valid = is_template and not missing and not rejected
    provider_terms_packet_shape_valid = (
        not is_template
        and not missing
        and not rejected
        and payload.get("artifact_type") == REAL_ARTIFACT_TYPE
        and payload.get("schema_version") == REAL_SCHEMA_VERSION
    )

    return _result(
        template_shape_valid=template_shape_valid,
        provider_terms_packet_shape_valid=provider_terms_packet_shape_valid,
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

    for key in ("claimable_bhs_100", "claimable_100"):
        if payload.get(key) is True:
            rejected.append(f"{key} must be false")

    guardrails = payload.get("claimability_guardrails", {})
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

    required_artifacts = section.get("required_real_artifacts")
    if not _is_nonempty_string_list(required_artifacts):
        rejected.append(f"{path}.required_real_artifacts must be a non-empty list")
    elif not all("reviewed external PHASE-43" in item for item in required_artifacts):
        rejected.append(
            f"{path}.required_real_artifacts must name reviewed external PHASE-43 artifacts"
        )

    acceptance_checks = section.get("acceptance_checks")
    if not _is_nonempty_string_list(acceptance_checks):
        rejected.append(f"{path}.acceptance_checks must be a non-empty list")


def _validate_template_payload(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template artifact_type must be the provider terms template type")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append("template schema_version must be the provider terms template schema")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true for the checked-in template")
    if payload.get("evidence_status") not in TEMPLATE_STATUSES:
        rejected.append("template evidence_status must be non-evidence")

    helper = payload.get("helper_summary", {})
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

    for key in ("artifact_ref", "review_ref"):
        value = section.get(key)
        if isinstance(value, str) and not _is_placeholder(value):
            rejected.append(f"{path}.{key} must be a placeholder in a template")

    if section_name == "nonclaimable_boundaries":
        _validate_nonclaiming_guardrails(path, section, rejected)
        if section.get("shape_only_validation") is not False:
            rejected.append(
                "sections.nonclaimable_boundaries.shape_only_validation "
                "must be false in a template"
            )


def _validate_real_payload(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    current_time: datetime | None,
) -> None:
    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("provider terms template must not be used as evidence")
    if payload.get("schema_version") == TEMPLATE_SCHEMA_VERSION:
        rejected.append("provider terms template schema must not be used as evidence")
    if payload.get("artifact_type") != REAL_ARTIFACT_TYPE:
        rejected.append("artifact_type must be the provider terms packet type")
    if payload.get("schema_version") != REAL_SCHEMA_VERSION:
        rejected.append("schema_version must be the provider terms packet schema")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied acceptance packets")
    if payload.get("evidence_status") not in REAL_EVIDENCE_STATUSES:
        rejected.append("evidence_status must be provider-terms shape-only")

    _reject_placeholder_identity("provider_id", payload.get("provider_id"), rejected)
    _reject_placeholder_identity(
        "provider_service", payload.get("provider_service"), rejected
    )
    if payload.get("provider_family") != "llm_cloud":
        rejected.append("provider_family must be llm_cloud for PHASE-43 closure")

    captured_at = payload.get("captured_at")
    if not _is_fresh_iso8601(captured_at, current_time=current_time):
        rejected.append("captured_at is stale for PHASE-43 provider terms packet")

    _validate_provider_legal_artifacts(payload, sections, rejected)
    _validate_baa_legal_equivalent(sections, rejected)
    _validate_zero_retention_terms(sections, rejected)
    _validate_dpa_subprocessor_terms(sections, rejected)
    _validate_residency_routing(sections, rejected)
    _validate_production_smoke(payload, sections, rejected)
    _validate_current_commit_range(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_aggregate_ledger_refs(sections, rejected)
    _validate_pr_check_refs(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
    )
    _validate_reviewer_approval(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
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

    for key in ("artifact_ref", "review_ref"):
        _validate_real_ref(f"{path}.{key}", section.get(key), rejected)


def _validate_provider_legal_artifacts(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _section(sections, "provider_legal_artifacts")
    if not section:
        return

    _require_same(
        "sections.provider_legal_artifacts.provider_id",
        section.get("provider_id"),
        payload.get("provider_id"),
        rejected,
    )
    _require_same(
        "sections.provider_legal_artifacts.provider_family",
        section.get("provider_family"),
        payload.get("provider_family"),
        rejected,
    )
    _require_same(
        "sections.provider_legal_artifacts.provider_service",
        section.get("provider_service"),
        payload.get("provider_service"),
        rejected,
    )
    _reject_placeholder_identity(
        "sections.provider_legal_artifacts.provider_id",
        section.get("provider_id"),
        rejected,
    )
    _reject_placeholder_identity(
        "sections.provider_legal_artifacts.provider_service",
        section.get("provider_service"),
        rejected,
    )

    for key in (
        "provider_account_ref",
        "provider_terms_ref",
        "legal_terms_ref",
        "provider_approval_ref",
        "legal_approval_ref",
    ):
        _validate_real_ref(
            f"sections.provider_legal_artifacts.{key}",
            section.get(key),
            rejected,
        )
    for key in ("provider_terms_sha256", "legal_terms_sha256"):
        _validate_sha256(f"sections.provider_legal_artifacts.{key}", section.get(key), rejected)
    for key in (
        "provider_reviewed",
        "legal_reviewed",
        "security_reviewed",
        "operator_reviewed",
        "provider_approved",
        "legal_approved",
    ):
        _require_true(f"sections.provider_legal_artifacts.{key}", section.get(key), rejected)


def _validate_baa_legal_equivalent(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _section(sections, "baa_legal_equivalent_proof")
    if not section:
        return

    agreement_type = section.get("agreement_type")
    if agreement_type not in LEGAL_AGREEMENT_TYPES:
        rejected.append(
            "sections.baa_legal_equivalent_proof.agreement_type must be BAA "
            "or legal_equivalent"
        )
    for key in ("agreement_ref", "covered_entity_or_equivalent_ref", "signed_by_ref"):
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


def _validate_zero_retention_terms(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _section(sections, "zero_retention_no_training_terms")
    if not section:
        return

    for key in ("provider_policy_ref",):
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


def _validate_dpa_subprocessor_terms(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _section(sections, "dpa_subprocessor_terms")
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
    for key in ("dpa_reviewed", "subprocessors_reviewed"):
        _require_true(f"sections.dpa_subprocessor_terms.{key}", section.get(key), rejected)


def _validate_residency_routing(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _section(sections, "residency_routing_proof")
    if not section:
        return

    approved_regions = section.get("approved_regions")
    if not _is_nonempty_string_list(approved_regions):
        rejected.append(
            "sections.residency_routing_proof.approved_regions must be a non-empty list"
        )
        approved_regions = []

    for key in ("requested_region", "data_processing_region", "data_storage_region"):
        value = section.get(key)
        if isinstance(value, str) and value not in approved_regions:
            rejected.append(f"sections.residency_routing_proof.{key} must be approved")

    for key in (
        "routing_policy_ref",
        "egress_policy_ref",
        "processing_route_ref",
        "storage_route_ref",
        "routing_proof_ref",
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


def _validate_production_smoke(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _section(sections, "production_smoke")
    if not section:
        return

    if section.get("smoke_environment") != "production":
        rejected.append("sections.production_smoke.smoke_environment must be production")
    for key in ("provider_id", "provider_family", "provider_service"):
        _require_same(
            f"sections.production_smoke.{key}",
            section.get(key),
            payload.get(key),
            rejected,
        )
    _reject_placeholder_identity(
        "sections.production_smoke.provider_id",
        section.get("provider_id"),
        rejected,
    )
    _reject_placeholder_identity(
        "sections.production_smoke.provider_service",
        section.get("provider_service"),
        rejected,
    )
    for key in (
        "production_endpoint_ref",
        "request_corpus_ref",
        "result_artifact_ref",
        "command_ref",
    ):
        _validate_real_ref(f"sections.production_smoke.{key}", section.get(key), rejected)
    for key in ("result_artifact_sha256", "command_sha256"):
        _validate_sha256(f"sections.production_smoke.{key}", section.get(key), rejected)
    _require_true(
        "sections.production_smoke.smoke_passed",
        section.get("smoke_passed"),
        rejected,
    )


def _validate_current_commit_range(
    sections: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    section = _section(sections, "current_commit_range")
    if not section:
        return

    commit_sha = section.get("current_commit_sha")
    commit_range = section.get("current_commit_range")
    _validate_commit_sha("sections.current_commit_range.current_commit_sha", commit_sha, rejected)
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("sections.current_commit_range.current_commit_sha is stale")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("sections.current_commit_range.current_commit_range is stale")
    if isinstance(commit_range, str) and isinstance(commit_sha, str):
        if ".." not in commit_range or not commit_range.endswith(commit_sha):
            rejected.append(
                "sections.current_commit_range.current_commit_range must end at "
                "current_commit_sha"
            )
    _validate_real_ref(
        "sections.current_commit_range.binding_ref",
        section.get("binding_ref"),
        rejected,
    )
    _validate_sha256(
        "sections.current_commit_range.binding_sha256",
        section.get("binding_sha256"),
        rejected,
    )
    _require_true(
        "sections.current_commit_range.range_includes_current_commit",
        section.get("range_includes_current_commit"),
        rejected,
    )
    if section.get("binding_status") not in {"bound-reviewed", "current-reviewed"}:
        rejected.append("sections.current_commit_range.binding_status must be reviewed")


def _validate_aggregate_ledger_refs(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _section(sections, "aggregate_ledger_refs")
    if not section:
        return

    for key in ("aggregate_breakdown_ref", "ledger_ref"):
        _validate_real_ref(f"sections.aggregate_ledger_refs.{key}", section.get(key), rejected)
    for key in ("aggregate_breakdown_sha256", "ledger_sha256"):
        _validate_sha256(f"sections.aggregate_ledger_refs.{key}", section.get(key), rejected)
    for key in ("aggregate_reviewed", "ledger_reviewed"):
        _require_true(f"sections.aggregate_ledger_refs.{key}", section.get(key), rejected)


def _validate_pr_check_refs(
    sections: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
) -> None:
    section = _section(sections, "pr_check_refs")
    if not section:
        return

    for key in ("pr_ref", "required_checks_ref", "ci_run_ref", "pr_review_ref"):
        _validate_real_ref(f"sections.pr_check_refs.{key}", section.get(key), rejected)
    pr_head_sha = section.get("pr_head_sha")
    _validate_commit_sha("sections.pr_check_refs.pr_head_sha", pr_head_sha, rejected)
    if current_commit_sha and pr_head_sha != current_commit_sha:
        rejected.append("sections.pr_check_refs.pr_head_sha must match current HEAD")
    _validate_sha256("sections.pr_check_refs.checks_sha256", section.get("checks_sha256"), rejected)
    if section.get("check_suite_conclusion") not in SUCCESSFUL_CHECK_CONCLUSIONS:
        rejected.append("sections.pr_check_refs.check_suite_conclusion must pass")
    _require_true("sections.pr_check_refs.checks_passed", section.get("checks_passed"), rejected)


def _validate_reviewer_approval(
    sections: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    section = _section(sections, "reviewer_approval")
    if not section:
        return

    reviewed_sha = section.get("reviewed_commit_sha")
    reviewed_range = section.get("reviewed_commit_range")
    _validate_commit_sha("sections.reviewer_approval.reviewed_commit_sha", reviewed_sha, rejected)
    if current_commit_sha and reviewed_sha != current_commit_sha:
        rejected.append("sections.reviewer_approval.reviewed_commit_sha is stale")
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append("sections.reviewer_approval.reviewed_commit_range is stale")

    for key in ("approval_ref", "score_artifact_ref"):
        _validate_real_ref(f"sections.reviewer_approval.{key}", section.get(key), rejected)
    for key in ("approval_sha256", "score_artifact_sha256"):
        _validate_sha256(f"sections.reviewer_approval.{key}", section.get(key), rejected)
    for key in ("independent_reviewer", "blockers_acknowledged", "no_self_review"):
        _require_true(f"sections.reviewer_approval.{key}", section.get(key), rejected)

    summary = section.get("disproof_attempt_summary")
    if not isinstance(summary, str) or len(summary.strip()) < 25:
        rejected.append(
            "sections.reviewer_approval.disproof_attempt_summary "
            "must describe the review attempt"
        )


def _validate_nonclaimable_boundaries(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _section(sections, "nonclaimable_boundaries")
    if not section:
        return

    _validate_nonclaiming_guardrails(
        "sections.nonclaimable_boundaries",
        section,
        rejected,
    )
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
    summary = phase43_cloud_residency_provider_terms_acceptance_packet_summary()
    helper = payload.get("helper_summary")
    if isinstance(helper, Mapping):
        summary.update(helper)
        _validate_nonclaiming_guardrails("helper_summary", helper, rejected)
    return summary


def _result(
    *,
    template_shape_valid: bool,
    provider_terms_packet_shape_valid: bool,
    validated_sections: tuple[str, ...],
    missing: tuple[str, ...],
    rejected: tuple[str, ...],
    helper_summary: Mapping[str, Any],
) -> Phase43ProviderTermsAcceptanceResult:
    return Phase43ProviderTermsAcceptanceResult(
        template_shape_valid=template_shape_valid,
        provider_terms_packet_shape_valid=provider_terms_packet_shape_valid,
        shape_only_valid=provider_terms_packet_shape_valid,
        validated_sections=validated_sections,
        missing=missing,
        rejected=rejected,
        helper_summary=helper_summary,
        official_bhs_score=0,
        claimable_bhs_100=False,
        helper_claims_production_or_live_evidence=bool(
            helper_summary.get("production_or_live_evidence_claimed")
        ),
        helper_claims_legal_approval=bool(
            helper_summary.get("legal_approval_claimed")
        ),
        helper_claims_provider_approval=bool(
            helper_summary.get("provider_approval_claimed")
        ),
        helper_claims_reviewer_approval=bool(
            helper_summary.get("reviewer_approval_claimed")
        ),
    )


def _section(sections: Mapping[str, Any], name: str) -> Mapping[str, Any] | None:
    section = sections.get(name)
    return section if isinstance(section, Mapping) else None


def _is_template_payload(payload: Mapping[str, Any]) -> bool:
    return (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("schema_version") == TEMPLATE_SCHEMA_VERSION
        or payload.get("template_only") is True
    )


def _is_nonempty_string_list(value: Any) -> TypeGuard[list[str]]:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and bool(item.strip()) for item in value)
    )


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


def _reject_placeholder_identity(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or _has_local_or_mock_marker(value):
        rejected.append(f"{path} must not be local/mock/dev/provider placeholder")


def _validate_secret_safe_metadata(
    value: Any,
    path: str,
    rejected: list[str],
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_path = f"{path}.{key}" if path else str(key)
            key_lower = str(key).lower()
            if any(marker in key_lower for marker in SECRET_KEY_MARKERS):
                rejected.append(f"{key_path} must not contain secret-like metadata")
            _validate_secret_safe_metadata(child, key_path, rejected)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _validate_secret_safe_metadata(child, f"{path}[{index}]", rejected)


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
    return _is_hex(value, length=64)


def _is_hex(value: str, *, length: int) -> bool:
    return len(value) == length and all(char in "0123456789abcdef" for char in value)


def _is_fresh_iso8601(
    value: Any,
    *,
    current_time: datetime | None,
) -> bool:
    parsed = _parse_datetime(value)
    if parsed is None:
        return False
    now = current_time or datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return parsed <= now + timedelta(minutes=5) and now - parsed <= timedelta(
        days=MAX_PACKET_AGE_DAYS
    )


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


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
        "review_ref": f"<reviewed external PHASE-43 {section_name} review>",
        "required_real_artifacts": [required_real_artifact],
        "acceptance_checks": acceptance_checks,
    }
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        section[field] = _template_value_for(field)
    return section


def _template_value_for(field: str) -> Any:
    if field in {
        "approved_regions",
        "acceptance_checks",
        "required_real_artifacts",
    }:
        return ["<approved-region>"]
    if field in {
        "official_bhs_score",
    }:
        return 0
    if field in {
        "claimable_bhs_100",
        "claimable_100",
        "phase43_claimable_100",
        "production_or_live_evidence_claimed",
        "legal_approval_claimed",
        "provider_approval_claimed",
        "reviewer_approval_claimed",
        "remaining_blockers_acknowledged",
        "shape_only_validation",
    }:
        return False
    if field.endswith("_reviewed") or field.endswith("_approved"):
        return False
    if field in {
        "zero_retention_confirmed",
        "no_training_confirmed",
        "no_cross_border_transfer",
        "smoke_passed",
        "range_includes_current_commit",
        "aggregate_reviewed",
        "ledger_reviewed",
        "checks_passed",
        "independent_reviewer",
        "blockers_acknowledged",
        "no_self_review",
    }:
        return False
    if field.endswith("_sha256"):
        return "<sha256>"
    if field.endswith("_at") or field in {"effective_at", "executed_at"}:
        return "<iso8601 timestamp>"
    if field == "statement":
        return "Template only; not PHASE-43 closure evidence."
    return f"<{field}>"


_TEMPLATE: dict[str, Any] = {
    "phase": PHASE_ID,
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "template_only": True,
    "evidence_status": "missing_real_evidence",
    "captured_at": "<iso8601 timestamp>",
    "provider_id": "<approved provider id>",
    "provider_family": "<llm_cloud>",
    "provider_service": "<approved provider service>",
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "reviewer_approval_claimed": False,
    },
    "helper_summary": phase43_cloud_residency_provider_terms_acceptance_packet_summary(),
    "sections": {
        "provider_legal_artifacts": _template_section(
            "provider_legal_artifacts",
            required_real_artifact=(
                "reviewed external PHASE-43 provider/legal terms artifact"
            ),
            acceptance_checks=[
                "provider identity and service are reviewed",
                "provider and legal approvals are attached",
            ],
        ),
        "baa_legal_equivalent_proof": _template_section(
            "baa_legal_equivalent_proof",
            required_real_artifact=(
                "reviewed external PHASE-43 BAA or legal-equivalent proof"
            ),
            acceptance_checks=[
                "BAA or legal-equivalent agreement is attached",
                "legal review is attached",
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
                "subprocessor list and transfer terms are reviewed",
            ],
        ),
        "residency_routing_proof": _template_section(
            "residency_routing_proof",
            required_real_artifact=(
                "reviewed external PHASE-43 residency routing proof"
            ),
            acceptance_checks=[
                "approved regions include processing and storage regions",
                "no cross-border transfer is attested",
            ],
        ),
        "production_smoke": _template_section(
            "production_smoke",
            required_real_artifact=(
                "reviewed external PHASE-43 production smoke artifact"
            ),
            acceptance_checks=[
                "production endpoint smoke is attached",
                "smoke result digest is attached",
            ],
        ),
        "current_commit_range": _template_section(
            "current_commit_range",
            required_real_artifact=(
                "reviewed external PHASE-43 current HEAD/range binding"
            ),
            acceptance_checks=[
                "current commit SHA is bound",
                "current commit range is bound",
            ],
        ),
        "aggregate_ledger_refs": _template_section(
            "aggregate_ledger_refs",
            required_real_artifact=(
                "reviewed external PHASE-43 aggregate and ledger refs"
            ),
            acceptance_checks=[
                "aggregate breakdown ref is attached",
                "ledger ref is attached",
            ],
        ),
        "pr_check_refs": _template_section(
            "pr_check_refs",
            required_real_artifact=(
                "reviewed external PHASE-43 PR and required checks refs"
            ),
            acceptance_checks=[
                "PR ref is attached",
                "required checks ref is attached",
            ],
        ),
        "reviewer_approval": _template_section(
            "reviewer_approval",
            required_real_artifact=(
                "reviewed external PHASE-43 independent reviewer approval"
            ),
            acceptance_checks=[
                "independent reviewer approval is attached",
                "reviewed score artifact is attached",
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
