"""PHASE-42 legal-retention production-closure acceptance packet validation.

This module validates a local, nonclaiming PHASE-42 production-closure packet
shape. It does not call a TSA, verify RFC3161 tokens, authenticate legal
approval, inspect object storage, run CI, mutate ledgers, or make BHS 100
claimable.
"""

from __future__ import annotations

import json
from copy import deepcopy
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
TEMPLATE_ARTIFACT_TYPE = (
    "phase42_legal_retention_production_closure_acceptance_packet_template"
)
REAL_ARTIFACT_TYPE = (
    "phase42_legal_retention_production_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase42.legal_retention_production_closure_acceptance_packet_template.v1"
)
REAL_SCHEMA_VERSION = (
    "phase42.legal_retention_production_closure_acceptance_packet.v1"
)
MAX_PACKET_AGE_DAYS = 30

ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_production_closure_packet_shape_only",
        "local_production_closure_packet_shape_only",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "environment",
    "acceptance_subject",
    "brutal_honesty_kit",
    "captured_at",
    "freshness_checked_at",
    "sections",
    "claimability_guardrails",
    "required_before_phase42_close",
)

REQUIRED_COMMON_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "review_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

REQUIRED_SECTIONS = (
    "tsa_rfc3161_artifacts",
    "legal_hold_authority_refs",
    "retention_policy_binding",
    "storage_retention_enforcement",
    "disposition_release_controls",
    "legal_security_operator_approvals",
    "current_ledger_aggregate_binding",
    "pr_check_refs",
    "manual_review_independence",
    "redaction_secret_scan_refs",
    "closure_nonclaiming_boundaries",
)

SECTION_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "tsa_rfc3161_artifacts": (
        "tsa_url",
        "tsa_url_reviewed",
        "production_tsa_approved",
        "tsa_approval_ref",
        "tsa_legal_review_ref",
        "tsa_security_review_ref",
        "rfc3161_profile",
        "rfc3161_profile_ref",
        "request_ref",
        "request_digest",
        "response_ref",
        "response_digest",
        "timestamp_token_ref",
        "timestamp_token_digest",
        "message_digest",
        "verification_ref",
        "verification_digest",
        "verification_result",
        "verification_command_ref",
        "verification_transcript_ref",
        "tsa_certificate_chain_ref",
        "tsa_certificate_chain_digest",
        "certificate_chain_trust_store_ref",
        "uses_public_or_enterprise_ca",
        "self_signed_tsa_chain",
        "synthetic_tsa_proof",
        "requested_at",
        "responded_at",
        "verified_at",
    ),
    "legal_hold_authority_refs": (
        "legal_hold_status_ref",
        "legal_hold_review_ref",
        "legal_hold_status",
        "legal_hold_reviewed",
        "matter_ref",
        "custodian_scope_ref",
        "hold_release_ref",
        "hold_release_status",
        "hold_release_review_ref",
        "hold_release_reviewed",
        "release_authority_ref",
        "release_authority_reviewed",
        "no_unreviewed_hold_release",
        "reviewed_at",
        "reviewed_by",
    ),
    "retention_policy_binding": (
        "retention_policy_ref",
        "retention_policy_digest",
        "retention_policy_review_ref",
        "retention_class",
        "retention_period_days",
        "storage_policy_binding_ref",
        "evidence_retention_table_ref",
        "policy_approved",
        "legal_reviewed",
        "security_reviewed",
        "reviewed_at",
        "reviewed_by",
    ),
    "storage_retention_enforcement": (
        "storage_backend_ref",
        "storage_retention_policy_ref",
        "storage_retention_proof_ref",
        "storage_retention_proof_digest",
        "retention_lock_enabled",
        "retention_mode",
        "retention_until_at",
        "object_versioning_enabled",
        "immutability_review_ref",
        "proof_review_ref",
        "proof_reviewed_at",
    ),
    "disposition_release_controls": (
        "disposition_runbook_ref",
        "disposition_approval_ref",
        "disposition_proof_ref",
        "disposition_proof_digest",
        "disposition_execution_mode",
        "disposition_reviewed",
        "disposition_blocked_when_hold_active",
        "hold_release_check_ref",
        "last_test_or_dry_run_ref",
        "reviewed_at",
        "reviewed_by",
    ),
    "legal_security_operator_approvals": (
        "approval_status",
        "legal_approved",
        "security_approved",
        "operator_approved",
        "legal_approval_ref",
        "security_approval_ref",
        "operator_approval_ref",
        "approved_at",
        "approved_by",
        "approval_scope",
        "reviewed_commit_sha",
        "reviewed_commit_range",
    ),
    "current_ledger_aggregate_binding": (
        "current_commit_sha",
        "current_commit_range",
        "current_commit_ref",
        "current_range_ref",
        "repository_remote_ref",
        "git_status_ref",
        "evidence_bundle_ref",
        "evidence_bundle_digest",
        "aggregate_breakdown_ref",
        "aggregate_breakdown_digest",
        "aggregate_review_ref",
        "bhs_ledger_ref",
        "bhs_ledger_digest",
        "ledger_delta_ref",
        "ledger_review_ref",
        "scorecard_ref",
        "aggregate_reviewed",
        "ledger_reviewed",
        "refs_bind_current_commit",
        "reviewed_at",
    ),
    "pr_check_refs": (
        "pr_ref",
        "pr_head_sha",
        "required_checks_ref",
        "checks_digest",
        "ci_run_ref",
        "check_suite_conclusion",
        "checks_passed",
        "pr_review_ref",
        "reviewed_at",
    ),
    "manual_review_independence": (
        "manual_score_ref",
        "manual_score_digest",
        "manual_score_review_ref",
        "manual_score_review_digest",
        "reviewed_local_score",
        "score_ceiling",
        "official_bhs_score",
        "claimable_100",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "reviewer_id",
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "reviewer_independent",
        "reviewer_separation_ref",
        "no_self_review",
        "reviewed_at",
    ),
    "redaction_secret_scan_refs": (
        "scan_ref",
        "scan_digest",
        "scan_result",
        "scan_passed",
        "contains_secret_values",
        "transcript_bundle_ref",
        "transcript_bundle_digest",
        "review_ref",
        "reviewed_at",
        "reviewed_by",
    ),
    "closure_nonclaiming_boundaries": (
        "shape_only_validation",
        "production_completion_claimed",
        "phase42_closed",
        "production_evidence_claimed",
        "helper_claims_legal_approval",
        "official_bhs_score",
        "claimable_100",
        "claimable_bhs_100",
        "official_bhs_100_claimed",
        "remaining_blockers_acknowledged",
        "required_external_artifacts_ref",
    ),
}

TRUE_FIELDS_BY_SECTION = {
    "tsa_rfc3161_artifacts": (
        "tsa_url_reviewed",
        "production_tsa_approved",
        "uses_public_or_enterprise_ca",
    ),
    "legal_hold_authority_refs": (
        "legal_hold_reviewed",
        "hold_release_reviewed",
        "release_authority_reviewed",
        "no_unreviewed_hold_release",
    ),
    "retention_policy_binding": (
        "policy_approved",
        "legal_reviewed",
        "security_reviewed",
    ),
    "storage_retention_enforcement": (
        "retention_lock_enabled",
        "object_versioning_enabled",
    ),
    "disposition_release_controls": (
        "disposition_reviewed",
        "disposition_blocked_when_hold_active",
    ),
    "legal_security_operator_approvals": (
        "legal_approved",
        "security_approved",
        "operator_approved",
    ),
    "current_ledger_aggregate_binding": (
        "aggregate_reviewed",
        "ledger_reviewed",
        "refs_bind_current_commit",
    ),
    "pr_check_refs": ("checks_passed",),
    "manual_review_independence": (
        "reviewer_independent",
        "no_self_review",
    ),
    "redaction_secret_scan_refs": ("scan_passed",),
    "closure_nonclaiming_boundaries": (
        "shape_only_validation",
        "remaining_blockers_acknowledged",
    ),
}

FALSE_FIELDS_BY_SECTION = {
    "tsa_rfc3161_artifacts": ("self_signed_tsa_chain", "synthetic_tsa_proof"),
    "manual_review_independence": ("claimable_100",),
    "redaction_secret_scan_refs": ("contains_secret_values",),
    "closure_nonclaiming_boundaries": (
        "production_completion_claimed",
        "phase42_closed",
        "production_evidence_claimed",
        "helper_claims_legal_approval",
        "claimable_100",
        "claimable_bhs_100",
        "official_bhs_100_claimed",
    ),
}

GUARDRAIL_FALSE_FIELDS = (
    "claimable_100",
    "claimable_bhs_100",
    "score_claimed",
    "bhs_100_claimed",
    "production_completion_claimed",
    "phase42_closed",
)

GUARDRAIL_TRUE_FIELDS = (
    "reject_template_as_evidence",
    "reject_score_100",
    "requires_current_ledger_aggregate_binding",
    "requires_pr_checks",
    "requires_independent_reviewer",
    "requires_legal_security_operator_approvals",
)

CLAIMING_STATUSES = frozenset(
    {
        "approved",
        "closed",
        "complete",
        "completed",
        "claimable",
        "claimable_100",
        "bhs_100",
        "production_complete",
        "production_closed",
    }
)

PLACEHOLDER_VALUES = frozenset(
    {
        "n/a",
        "na",
        "none",
        "null",
        "pending",
        "placeholder",
        "sample",
        "tbd",
        "todo",
        "unknown",
    }
)

FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_token",
        "api_key",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "password",
        "passwd",
        "private_key",
        "refresh_token",
        "secret",
    }
)

SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_values",
        "redaction_secret_scan_refs",
        "timestamp_token_ref",
        "timestamp_token_digest",
    }
)

SECRET_VALUE_PREFIXES = (
    "akia",
    "ghp_",
    "github_pat_",
    "sk-",
    "xoxb-",
)


def phase42_legal_retention_production_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-42 production-closure packet shape contract."""

    return {
        "phase": PHASE_ID,
        "scope": "nonclaiming_legal_retention_production_closure_packet",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "shells_out": False,
        "uses_or_records_credentials": False,
        "calls_tsa": False,
        "verifies_rfc3161_tokens": False,
        "updates_scorecard_or_ledger": False,
        "authenticates_real_legal_tsa_retention_evidence": False,
        "official_bhs_score_without_real_evidence": 0,
        "claimable_100_without_real_evidence": False,
        "accepted_packet_evidence_statuses": sorted(
            ACCEPTED_PACKET_EVIDENCE_STATUSES
        ),
        "required_sections": list(REQUIRED_SECTIONS),
        "required_section_fields": {
            name: list(fields) for name, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "remaining_blockers_for_bhs_100": (
            phase42_legal_retention_production_closure_acceptance_packet_blockers()
        ),
    }


def phase42_legal_retention_production_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return a non-evidence PHASE-42 production-closure packet template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase42_legal_retention_production_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a non-evidence production-closure packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase42_legal_retention_production_closure_acceptance_packet_template(
        payload
    )


def validate_phase42_legal_retention_production_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the non-evidence template shape."""

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=[
                "PHASE-42 production-closure packet template must be a JSON object"
            ],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)
    if _is_blank(payload.get("template_notice")):
        missing.append("template_notice")

    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true")
    if payload.get("evidence_status") != "template_required":
        rejected.append("evidence_status must be template_required")

    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected)

    sections = _mapping(payload.get("sections"))
    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        validated_sections.append(section_name)
        _validate_template_section(section_name, section, missing, rejected)

    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(payload.get("required_before_phase42_close")):
        rejected.append("required_before_phase42_close must be a non-empty list")
    _reject_secret_like_metadata(payload, rejected=rejected)
    _reject_template_overclaims(payload, rejected=rejected)

    return _result(
        template_shape_valid=not missing and not rejected,
        packet_shape_valid=False,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def validate_phase42_legal_retention_production_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase42",
    current_time: datetime | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-42 production-closure packet shape.

    A true result means local structure, freshness, refs, and cross-bindings
    are present. It still does not close PHASE-42 or claim production evidence.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-42 production-closure packet must be a JSON object"],
            validated_sections=[],
        )

    check_now = _coerce_now(current_time)
    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    _validate_real_top_level(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=check_now,
        missing=missing,
        rejected=rejected,
    )

    sections = _mapping(payload.get("sections"))
    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        validated_sections.append(section_name)
        _validate_real_section(section_name, section, missing, rejected)

    _validate_tsa_rfc3161_refs(
        _mapping(sections.get("tsa_rfc3161_artifacts")),
        now=check_now,
        rejected=rejected,
    )
    _validate_legal_hold_refs(
        _mapping(sections.get("legal_hold_authority_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_retention_refs(
        _mapping(sections.get("retention_policy_binding")),
        now=check_now,
        rejected=rejected,
    )
    _validate_storage_refs(
        _mapping(sections.get("storage_retention_enforcement")),
        now=check_now,
        rejected=rejected,
    )
    _validate_disposition_refs(
        _mapping(sections.get("disposition_release_controls")),
        now=check_now,
        rejected=rejected,
    )
    _validate_approval_refs(
        _mapping(sections.get("legal_security_operator_approvals")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=check_now,
        rejected=rejected,
    )
    _validate_current_ledger_refs(
        _mapping(sections.get("current_ledger_aggregate_binding")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=check_now,
        rejected=rejected,
    )
    _validate_pr_check_refs(
        _mapping(sections.get("pr_check_refs")),
        current_commit_sha=current_commit_sha,
        now=check_now,
        rejected=rejected,
    )
    _validate_manual_review_refs(
        _mapping(sections.get("manual_review_independence")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        now=check_now,
        rejected=rejected,
    )
    _validate_redaction_scan_refs(
        _mapping(sections.get("redaction_secret_scan_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_nonclaiming_boundaries(
        _mapping(sections.get("closure_nonclaiming_boundaries")),
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )

    if not _string_list(payload.get("required_before_phase42_close")):
        rejected.append("required_before_phase42_close must be a non-empty list")

    _reject_recursive_placeholder_values(payload, rejected=rejected)
    _reject_recursive_template_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_metadata(payload, rejected=rejected)

    return _result(
        template_shape_valid=False,
        packet_shape_valid=not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase42_legal_retention_production_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that still require external reviewed evidence."""

    return list(BHS_100_BLOCKERS) + [
        "No single reviewed production-closure packet can authenticate external "
        "TSA, legal-hold, retention, storage, CI, ledger, and manual-score "
        "evidence without those artifacts.",
    ]


def _validate_real_top_level(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") != REAL_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {REAL_ARTIFACT_TYPE}")
    if payload.get("schema_version") != REAL_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {REAL_SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("evidence_status") == "template_required":
        rejected.append("template files must not be used as acceptance evidence")
    if payload.get("evidence_status") not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be external_production_closure_packet_shape_only "
            "or local_production_closure_packet_shape_only"
        )
    if _is_claiming_status(payload.get("evidence_status")):
        rejected.append("evidence_status must not claim PHASE-42 completion")
    if payload.get("environment") != "production":
        rejected.append("environment must be production for closure packet shape")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in acceptance evidence")

    subject = _mapping(payload.get("acceptance_subject"))
    if subject.get("phase_id") != PHASE_ID:
        rejected.append(f"acceptance_subject.phase_id must be {PHASE_ID}")
    _validate_commit_binding(
        "acceptance_subject.current_commit",
        subject.get("current_commit"),
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_range_binding(
        "acceptance_subject.reviewed_range",
        subject.get("reviewed_range"),
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected)
    _validate_recent_field("captured_at", payload.get("captured_at"), now, rejected)
    _validate_recent_field(
        "freshness_checked_at",
        payload.get("freshness_checked_at"),
        now,
        rejected,
    )


def _validate_template_section(
    section_name: str,
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_COMMON_SECTION_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")
    if section.get("slot_type") != section_name:
        rejected.append(f"sections.{section_name}.slot_type must be {section_name}")
    if section.get("status") != "template_required":
        rejected.append(f"sections.{section_name}.status must be template_required")
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must be a non-empty list"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must be a non-empty list"
        )
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")


def _validate_real_section(
    section_name: str,
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_COMMON_SECTION_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")
    if section.get("slot_type") != section_name:
        rejected.append(f"sections.{section_name}.slot_type must be {section_name}")
    if section.get("status") == "template_required":
        rejected.append(f"sections.{section_name}.status must not be template_required")
    if _is_claiming_status(section.get("status")):
        rejected.append(f"sections.{section_name}.status must not claim completion")
    for field in ("artifact_ref", "review_ref"):
        _validate_ref(f"sections.{section_name}.{field}", section.get(field), rejected)
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must be a non-empty list"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must be a non-empty list"
        )
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        value = section.get(field)
        path = f"sections.{section_name}.{field}"
        if _is_blank(value):
            missing.append(path)
            continue
        if _is_ref_field(field):
            _validate_ref(path, value, rejected)
        if _is_digest_field(field):
            _validate_sha256(path, value, rejected)
    for field in TRUE_FIELDS_BY_SECTION.get(section_name, ()):
        if section.get(field) is not True:
            rejected.append(f"sections.{section_name}.{field} must be true")
    for field in FALSE_FIELDS_BY_SECTION.get(section_name, ()):
        if section.get(field) is not False:
            rejected.append(f"sections.{section_name}.{field} must be false")


def _validate_tsa_rfc3161_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    tsa_url = _text(section.get("tsa_url"))
    if not _is_https_url(tsa_url):
        rejected.append("sections.tsa_rfc3161_artifacts.tsa_url must be HTTPS")
    if _is_local_url(tsa_url):
        rejected.append(
            "sections.tsa_rfc3161_artifacts.tsa_url must not be localhost"
        )
    profile = _text(section.get("rfc3161_profile")).lower()
    profile_ref = _text(section.get("rfc3161_profile_ref")).lower()
    if "rfc3161" not in profile and "rfc3161" not in profile_ref:
        rejected.append(
            "sections.tsa_rfc3161_artifacts.rfc3161_profile must name RFC3161"
        )
    if _text(section.get("verification_result")).lower() != "verified":
        rejected.append(
            "sections.tsa_rfc3161_artifacts.verification_result must be verified"
        )
    for field in ("requested_at", "responded_at", "verified_at"):
        _validate_recent_field(
            f"sections.tsa_rfc3161_artifacts.{field}",
            section.get(field),
            now,
            rejected,
        )


def _validate_legal_hold_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    if _text(section.get("legal_hold_status")).lower() not in {
        "active-reviewed",
        "released-reviewed",
        "reviewed-none-active",
    }:
        rejected.append(
            "sections.legal_hold_authority_refs.legal_hold_status must be reviewed"
        )
    if _text(section.get("hold_release_status")).lower() not in {
        "approved-release-reviewed",
        "no-active-hold-reviewed",
        "release-blocked-active-hold",
    }:
        rejected.append(
            "sections.legal_hold_authority_refs.hold_release_status must be reviewed"
        )
    _validate_recent_field(
        "sections.legal_hold_authority_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_retention_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    days = _int_value(section.get("retention_period_days"))
    if days is None or days <= 0:
        rejected.append(
            "sections.retention_policy_binding.retention_period_days must be positive"
        )
    _validate_recent_field(
        "sections.retention_policy_binding.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_storage_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    if _text(section.get("retention_mode")).lower() not in {
        "governance",
        "compliance",
    }:
        rejected.append(
            "sections.storage_retention_enforcement.retention_mode must be "
            "governance or compliance"
        )
    retention_until = _parse_timestamp(_text(section.get("retention_until_at")))
    if retention_until is None:
        rejected.append(
            "sections.storage_retention_enforcement.retention_until_at must be ISO-8601"
        )
    elif retention_until <= now:
        rejected.append(
            "sections.storage_retention_enforcement.retention_until_at must be future"
        )
    _validate_recent_field(
        "sections.storage_retention_enforcement.proof_reviewed_at",
        section.get("proof_reviewed_at"),
        now,
        rejected,
    )


def _validate_disposition_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    mode = _text(section.get("disposition_execution_mode")).lower()
    if mode not in {"dry-run-reviewed", "approved-release-reviewed"}:
        rejected.append(
            "sections.disposition_release_controls.disposition_execution_mode "
            "must be dry-run-reviewed or approved-release-reviewed"
        )
    _validate_recent_field(
        "sections.disposition_release_controls.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_approval_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime,
    rejected: list[str],
) -> None:
    if _text(section.get("approval_status")).lower() != "reviewed-approved":
        rejected.append(
            "sections.legal_security_operator_approvals.approval_status "
            "must be reviewed-approved"
        )
    scope = _text(section.get("approval_scope")).lower()
    for token in ("tsa", "legal hold", "retention", "storage", "disposition"):
        if token not in scope:
            rejected.append(
                "sections.legal_security_operator_approvals.approval_scope "
                f"must cover {token}"
            )
    _validate_commit_binding(
        "sections.legal_security_operator_approvals.reviewed_commit_sha",
        section.get("reviewed_commit_sha"),
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_range_binding(
        "sections.legal_security_operator_approvals.reviewed_commit_range",
        section.get("reviewed_commit_range"),
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_recent_field(
        "sections.legal_security_operator_approvals.approved_at",
        section.get("approved_at"),
        now,
        rejected,
    )


def _validate_current_ledger_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_commit_binding(
        "sections.current_ledger_aggregate_binding.current_commit_sha",
        section.get("current_commit_sha"),
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_range_binding(
        "sections.current_ledger_aggregate_binding.current_commit_range",
        section.get("current_commit_range"),
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_recent_field(
        "sections.current_ledger_aggregate_binding.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_commit_binding(
        "sections.pr_check_refs.pr_head_sha",
        section.get("pr_head_sha"),
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    if _text(section.get("check_suite_conclusion")).lower() not in {
        "success",
        "passed",
    }:
        rejected.append(
            "sections.pr_check_refs.check_suite_conclusion must be success or passed"
        )
    _validate_recent_field(
        "sections.pr_check_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_manual_review_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    now: datetime,
    rejected: list[str],
) -> None:
    for field in ("reviewed_local_score", "score_ceiling"):
        value = _int_value(section.get(field))
        if value is None or not 0 <= value <= 99:
            rejected.append(
                f"sections.manual_review_independence.{field} must be 0-99"
            )
    if _int_value(section.get("official_bhs_score")) not in (None, 0):
        rejected.append(
            "sections.manual_review_independence.official_bhs_score "
            "must be null or 0"
        )
    _validate_commit_binding(
        "sections.manual_review_independence.reviewed_commit_sha",
        section.get("reviewed_commit_sha"),
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_range_binding(
        "sections.manual_review_independence.reviewed_commit_range",
        section.get("reviewed_commit_range"),
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    reviewer_id = _text(section.get("reviewer_id"))
    if reviewer_id == implementer_id:
        rejected.append(
            "sections.manual_review_independence.reviewer_id must not self-review"
        )
    if _is_placeholder_or_fake_text(reviewer_id):
        rejected.append(
            "sections.manual_review_independence.reviewer_id must be real reviewer id"
        )
    _validate_recent_field(
        "sections.manual_review_independence.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_redaction_scan_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    if _text(section.get("scan_result")).lower() not in {"passed", "pass"}:
        rejected.append(
            "sections.redaction_secret_scan_refs.scan_result must be passed"
        )
    _validate_recent_field(
        "sections.redaction_secret_scan_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_nonclaiming_boundaries(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if _int_value(section.get("official_bhs_score")) not in (None, 0):
        rejected.append(
            "sections.closure_nonclaiming_boundaries.official_bhs_score "
            "must be null or 0"
        )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in GUARDRAIL_FALSE_FIELDS:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")
        elif guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in GUARDRAIL_TRUE_FIELDS:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")
        elif guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")
    if _int_value(guardrails.get("official_bhs_score")) not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be null or 0")


def _validate_bhk(kit: Mapping[str, Any], rejected: list[str]) -> None:
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_commit_binding(
    path: str,
    value: Any,
    *,
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    text = _text(value)
    if not _is_full_sha(text):
        rejected.append(f"{path} must be a 40-character commit SHA")
    if text and text != current_commit_sha:
        rejected.append(f"{path} does not match current HEAD")


def _validate_range_binding(
    path: str,
    value: Any,
    *,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    text = _text(value)
    if not _is_reviewed_range(text):
        rejected.append(f"{path} must be a base..head commit range")
    if text and text != current_commit_range:
        rejected.append(f"{path} does not match current reviewed range")


def _validate_recent_field(
    path: str,
    value: Any,
    now: datetime,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(_text(value))
    if parsed is None:
        rejected.append(f"{path} must be ISO-8601 timestamp")
        return
    if parsed > now + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
    if now - parsed > timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-42 closure packets")


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = _text(value)
    if _is_blank(text):
        return
    lowered = text.lower()
    if _is_placeholder_or_fake_text(text):
        rejected.append(f"{path} must not be placeholder or fake evidence")
    if ".template.json" in lowered or "docs/evidence-templates" in lowered:
        rejected.append(f"{path} must not reference template evidence")
    if lowered.startswith("template://") or lowered == "template_required":
        rejected.append(f"{path} must not reference template evidence")
    if _is_local_url(text):
        rejected.append(f"{path} must not be localhost/local-url evidence")


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    text = _text(value)
    digest = text.removeprefix("sha256:")
    if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
        rejected.append(f"{path} must be SHA-256 digest")


def _reject_recursive_placeholder_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_recursive_placeholder_values(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_placeholder_values(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder_or_fake_text(value):
        rejected.append(f"{path} must not contain placeholder or fake value")


def _reject_recursive_template_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_recursive_template_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_template_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered = value.lower()
        if (
            ".template.json" in lowered
            or "docs/evidence-templates" in lowered
            or lowered.startswith("template://")
            or lowered == "template_required"
        ):
            rejected.append(f"{path} must not reference template evidence")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            lowered_key = str(key).lower()
            if lowered_key in {
                "claimable_100",
                "claimable_bhs_100",
                "score_claimed",
                "bhs_100_claimed",
                "official_bhs_100_claimed",
                "production_completion_claimed",
                "phase42_closed",
                "production_closure_claimed",
                "production_evidence_claimed",
                "helper_claims_legal_approval",
            } and nested is True:
                rejected.append(f"{nested_path} must be false")
            if lowered_key in {
                "official_bhs_score",
                "reviewed_local_score",
                "score_ceiling",
                "bhs_score",
                "production_live_score",
            } and _int_value(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if lowered_key in {"evidence_status", "status"} and _is_claiming_status(
                nested
            ):
                rejected.append(f"{nested_path} must not claim PHASE-42 completion")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered = value.lower()
        for token in (
            "bhs 100",
            "score 100",
            "phase-42 complete",
            "phase 42 complete",
            "production complete",
            "production closure complete",
        ):
            if token in lowered:
                rejected.append(f"{path} must not claim PHASE-42 completion")


def _reject_template_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            lowered_key = str(key).lower()
            if lowered_key in {
                "claimable_100",
                "claimable_bhs_100",
                "score_claimed",
                "bhs_100_claimed",
                "official_bhs_100_claimed",
                "production_completion_claimed",
                "phase42_closed",
                "production_evidence_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must be false")
            if lowered_key in {
                "official_bhs_score",
                "reviewed_local_score",
                "score_ceiling",
            } and _int_value(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            _reject_template_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_like_metadata(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.lower()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered not in SECRET_SAFE_KEYS and any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
                rejected.append(
                    f"{nested_path} must not contain secret-like metadata"
                )
            _reject_secret_like_metadata(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_metadata(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered_value = value.strip().lower()
        if lowered_value.startswith(SECRET_VALUE_PREFIXES) or (
            "begin private key" in lowered_value
        ):
            rejected.append(f"{path} must not contain secret-like value")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    subject = _mapping(payload.get("acceptance_subject"))
    tsa = _mapping(sections.get("tsa_rfc3161_artifacts"))
    aggregate = _mapping(sections.get("current_ledger_aggregate_binding"))
    pr_checks = _mapping(sections.get("pr_check_refs"))
    manual = _mapping(sections.get("manual_review_independence"))
    return {
        "phase": PHASE_ID,
        "scope": "legal_retention_production_closure_packet_shape_validation",
        "artifact_type": payload.get("artifact_type"),
        "schema_version": payload.get("schema_version"),
        "template_shape_valid": template_shape_valid,
        "production_closure_packet_shape_valid": packet_shape_valid,
        "packet_shape_valid": packet_shape_valid,
        "shape_only_valid": packet_shape_valid,
        "authenticated_real_legal_tsa_retention_evidence": False,
        "validated_sections": validated_sections,
        "reviewed_commit_sha": subject.get("current_commit", ""),
        "reviewed_commit_range": subject.get("reviewed_range", ""),
        "tsa_url": tsa.get("tsa_url", ""),
        "aggregate_breakdown_ref": aggregate.get("aggregate_breakdown_ref", ""),
        "bhs_ledger_ref": aggregate.get("bhs_ledger_ref", ""),
        "pr_ref": pr_checks.get("pr_ref", ""),
        "manual_score_ref": manual.get("manual_score_ref", ""),
        "manual_reviewed_score": _int_value(manual.get("reviewed_local_score")),
        "missing": missing,
        "rejected": rejected,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_production_completion": False,
        "helper_claims_legal_approval": False,
        "remaining_blockers_for_bhs_100": (
            phase42_legal_retention_production_closure_acceptance_packet_blockers()
        ),
    }


def _placeholder_section(section_name: str) -> dict[str, Any]:
    section: dict[str, Any] = {
        "slot_type": section_name,
        "status": "template_required",
        "artifact_ref": "<path-to-reviewed-artifact>",
        "review_ref": "<path-to-independent-review>",
        "required_real_artifacts": [
            f"reviewed external PHASE-42 {section_name} artifact"
        ],
        "acceptance_checks": [
            "required refs are attached",
            "refs bind current HEAD, ledger, PR checks, and reviewer evidence",
            "local validation remains shape-only and nonclaiming",
        ],
    }
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        if field in FALSE_FIELDS_BY_SECTION.get(section_name, ()):
            section[field] = False
        elif field in TRUE_FIELDS_BY_SECTION.get(section_name, ()):
            section[field] = "<true-after-review>"
        elif field == "official_bhs_score":
            section[field] = 0
        else:
            section[field] = f"<{field}>"
    return section


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": "template_required",
    "environment": "<production>",
    "template_notice": (
        "This is a non-evidence template. It cannot close PHASE-42, raise an "
        "official BHS score, or claim production completion."
    ),
    "acceptance_subject": {
        "phase_id": PHASE_ID,
        "current_commit": "<40-character-head-sha>",
        "reviewed_range": "<base-sha>..<head-sha>",
    },
    "brutal_honesty_kit": {
        "name": BRUTAL_HONESTY_KIT_NAME,
        "version": BRUTAL_HONESTY_KIT_VERSION,
    },
    "captured_at": "<iso-8601-reviewed-timestamp>",
    "freshness_checked_at": "<iso-8601-reviewed-timestamp>",
    "sections": {name: _placeholder_section(name) for name in REQUIRED_SECTIONS},
    "claimability_guardrails": {
        "claimable_100": False,
        "claimable_bhs_100": False,
        "official_bhs_score": 0,
        "score_claimed": False,
        "bhs_100_claimed": False,
        "production_completion_claimed": False,
        "phase42_closed": False,
        "reject_template_as_evidence": True,
        "reject_score_100": True,
        "requires_current_ledger_aggregate_binding": True,
        "requires_pr_checks": True,
        "requires_independent_reviewer": True,
        "requires_legal_security_operator_approvals": True,
    },
    "required_before_phase42_close": list(BHS_100_BLOCKERS),
}




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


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


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _is_ref_field(field: str) -> bool:
    return field.endswith("_ref") or field.endswith("_refs")


def _is_digest_field(field: str) -> bool:
    return (
        field.endswith("_digest")
        or field.endswith("_sha256")
        or field == "message_digest"
    )


def _is_full_sha(value: str) -> bool:
    return len(value) == 40 and all(char in "0123456789abcdef" for char in value)


def _is_reviewed_range(value: str) -> bool:
    if ".." not in value:
        return False
    base, head = value.split("..", 1)
    return _is_full_sha(base) and _is_full_sha(head)


def _is_placeholder_or_fake_text(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in PLACEHOLDER_VALUES:
        return True
    if lowered.startswith("<") and lowered.endswith(">"):
        return True
    return any(token in lowered for token in ("fake", "dummy", "mock"))


def _is_https_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _is_local_url(value: str) -> bool:
    parsed = urlparse(value)
    hostname = (parsed.hostname or "").lower()
    return parsed.scheme in {"http", "https"} and hostname in {
        "0.0.0.0",
        "127.0.0.1",
        "::1",
        "localhost",
    }


def _is_claiming_status(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() in CLAIMING_STATUSES


def _parse_timestamp(value: str) -> datetime | None:
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _coerce_now(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
