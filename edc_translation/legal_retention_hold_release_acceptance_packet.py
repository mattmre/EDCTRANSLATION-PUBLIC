"""PHASE-42 legal hold release and retention acceptance packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-42 legal hold release packets. It does not call a TSA, verify RFC3161
tokens, authenticate legal approvals, enforce retention, run commands, update
scorecards, update ledgers, or make BHS 100 claimable.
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


PHASE_ID = "PHASE-42"
TEMPLATE_ARTIFACT_TYPE = (
    "phase42_legal_retention_hold_release_acceptance_packet_template"
)
REAL_ARTIFACT_TYPE = "phase42_legal_retention_hold_release_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase42.legal_retention_hold_release_acceptance_packet_template.v1"
)
REAL_SCHEMA_VERSION = "phase42.legal_retention_hold_release_acceptance_packet.v1"
MAX_PACKET_AGE_DAYS = 30
FULL_SCORE = 100

REQUIRED_SECTIONS = (
    "production_tsa_rfc3161_artifacts",
    "legal_hold_release_refs",
    "retention_policy_binding_refs",
    "storage_disposition_proof_refs",
    "approval_refs",
    "current_head_range_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "manual_reviewed_score_linkage",
    "nonclaiming_boundaries",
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

SECTION_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "production_tsa_rfc3161_artifacts": (
        "tsa_url",
        "tsa_url_reviewed",
        "production_tsa_approved",
        "tsa_approval_ref",
        "tsa_legal_review_ref",
        "tsa_security_review_ref",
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
    "legal_hold_release_refs": (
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
    "retention_policy_binding_refs": (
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
    "storage_disposition_proof_refs": (
        "storage_backend_ref",
        "storage_retention_proof_ref",
        "storage_retention_proof_digest",
        "retention_lock_enabled",
        "retention_mode",
        "retention_until_at",
        "object_versioning_enabled",
        "disposition_runbook_ref",
        "disposition_proof_ref",
        "disposition_proof_digest",
        "disposition_execution_mode",
        "disposition_reviewed",
        "disposition_blocked_when_hold_active",
        "proof_review_ref",
        "proof_reviewed_at",
    ),
    "approval_refs": (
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
    ),
    "current_head_range_refs": (
        "current_commit_sha",
        "current_commit_range",
        "current_commit_ref",
        "current_range_ref",
        "repository_remote_ref",
        "git_status_ref",
        "evidence_bundle_ref",
        "evidence_bundle_digest",
        "range_includes_current_commit",
    ),
    "aggregate_ledger_refs": (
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
    "manual_reviewed_score_linkage": (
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
        "independent_reviewer",
        "no_self_review",
        "reviewed_at",
    ),
    "nonclaiming_boundaries": (
        "official_bhs_score",
        "claimable_100",
        "claimable_bhs_100",
        "production_evidence_claimed",
        "legal_approval_claimed",
        "official_bhs_100_claimed",
        "shape_only_validation",
        "remaining_blockers_acknowledged",
        "statement",
    ),
}

SECTION_ALLOWED_STATUSES = {
    "production_tsa_rfc3161_artifacts": frozenset(
        {"rfc3161-verified-reviewed"}
    ),
    "legal_hold_release_refs": frozenset({"hold-release-reviewed"}),
    "retention_policy_binding_refs": frozenset({"retention-bound-reviewed"}),
    "storage_disposition_proof_refs": frozenset(
        {"storage-disposition-reviewed"}
    ),
    "approval_refs": frozenset({"approved-with-conditions", "reviewed-approved"}),
    "current_head_range_refs": frozenset({"current-reviewed"}),
    "aggregate_ledger_refs": frozenset({"ledger-reviewed"}),
    "pr_check_refs": frozenset({"checks-reviewed"}),
    "manual_reviewed_score_linkage": frozenset({"manual-reviewed"}),
    "nonclaiming_boundaries": frozenset({"nonclaimable-reviewed"}),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)
ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_hold_release_acceptance_packet_shape_only",
        "local_hold_release_acceptance_packet_shape_only",
        "synthetic_hold_release_acceptance_packet_shape_only",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "current",
        "legal_approved",
        "passed",
        "production-approved",
        "production_validated",
        "ready_for_claim",
        "score100",
        "valid",
        "validated",
    }
)
ALLOWED_HOLD_STATUSES = frozenset(
    {"active-reviewed", "released-reviewed", "reviewed-none-active"}
)
ALLOWED_RELEASE_STATUSES = frozenset(
    {"approved-release-reviewed", "blocked-by-active-hold", "no-active-hold"}
)
ALLOWED_RETENTION_CLASSES = frozenset(
    {"commit", "external-artifact", "hash-only", "local-only", "redacted-summary"}
)
ALLOWED_RETENTION_MODES = frozenset(
    {"compliance", "governance", "immutable", "locked", "worm"}
)
ALLOWED_DISPOSITION_MODES = frozenset(
    {"approved-release-reviewed", "blocked-by-active-hold", "dry-run-reviewed"}
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_token",
        "api_key",
        "apikey",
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
        "secret",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset({"timestamp_token_digest", "timestamp_token_ref"})
BLOCKED_PLACEHOLDER_VALUES = frozenset(
    {"example", "fake", "placeholder", "sample", "self", "tbd", "todo", "unknown"}
)

BHS_100_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-42.",
    "Reviewed production TSA/RFC3161 request, response, token, and verification "
    "artifacts must be attached.",
    "Reviewed legal hold status, hold release decision, and release authority "
    "artifacts must be attached.",
    "Approved retention policy binding and storage-retention proof must be "
    "attached.",
    "Disposition proof must show the hold gate blocks unreviewed release.",
    "Legal, security, and operator approval refs must all be attached.",
    "Current HEAD/range, aggregate, ledger, PR, and check refs must bind the "
    "same reviewed revision.",
    "Manual reviewed score linkage and an independent reviewer artifact are "
    "still required.",
    "Local shape validation cannot authenticate legal/TSA/retention evidence "
    "or make BHS 100 claimable.",
)


def phase42_legal_retention_hold_release_acceptance_packet_contract() -> dict[str, Any]:
    """Return the local PHASE-42 hold-release acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "scope": "nonclaiming_legal_retention_hold_release_shape_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "brutal_honesty_kit": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "max_packet_age_days": MAX_PACKET_AGE_DAYS,
        "shells_out": False,
        "uses_or_records_credentials": False,
        "calls_tsa": False,
        "verifies_rfc3161_tokens": False,
        "authenticates_real_legal_retention_evidence": False,
        "updates_scorecard_or_ledger": False,
        "official_bhs_score_without_real_evidence": 0,
        "claimable_100_without_real_evidence": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_section_fields": {
            name: list(fields) for name, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase42_legal_retention_hold_release_acceptance_packet_blockers()
        ),
    }


def phase42_legal_retention_hold_release_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-42 hold-release template."""

    return deepcopy(_TEMPLATE_PACKET)


def phase42_legal_retention_hold_release_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until external reviewed evidence exists."""

    return list(BHS_100_BLOCKERS)


def load_phase42_legal_retention_hold_release_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the non-evidence JSON template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase42_legal_retention_hold_release_acceptance_packet_template(
        payload
    )


def validate_phase42_legal_retention_hold_release_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the template as a complete non-evidence shape."""

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-42 hold-release template must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload or _is_blank(payload.get(field)):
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
    if payload.get("evidence_status") not in TEMPLATE_STATUSES:
        rejected.append("evidence_status must be a non-evidence template status")

    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected)
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )

    validated_sections = _validate_template_sections(payload, missing, rejected)
    if not _string_list(payload.get("required_before_phase42_close")):
        rejected.append("required_before_phase42_close must be a non-empty list")
    _reject_secret_like_keys(payload, rejected=rejected)

    return _result(
        template_shape_valid=not missing and not rejected,
        packet_shape_valid=False,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def validate_phase42_legal_retention_hold_release_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str = "codex-worker-phase42",
    current_time: datetime | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-42 packet as local shape-only evidence."""

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-42 hold-release packet must be a JSON object"],
            validated_sections=[],
        )

    now = _coerce_now(current_time)
    missing: list[str] = []
    rejected: list[str] = []

    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload or _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template files must not be used as acceptance evidence")
    if payload.get("template_only") is True:
        rejected.append("template_only packets cannot be used as evidence")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in acceptance evidence")
    if payload.get("artifact_type") != REAL_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {REAL_ARTIFACT_TYPE}")
    if payload.get("schema_version") != REAL_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {REAL_SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false")

    evidence_status = _text(payload.get("evidence_status"))
    if evidence_status in CLAIMING_STATUSES:
        rejected.append("evidence_status must not claim PHASE-42 completion")
    elif evidence_status not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
        rejected.append("evidence_status must be hold-release shape-only")

    if payload.get("environment") != "production":
        rejected.append("environment must be production for PHASE-42 closure shape")

    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected)
    _validate_timestamps(payload, now, rejected)
    _validate_acceptance_subject(
        _mapping(payload.get("acceptance_subject")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )

    validated_sections = _validate_real_sections(payload, missing, rejected)
    sections = _mapping(payload.get("sections"))
    _validate_tsa_refs(_mapping(sections.get("production_tsa_rfc3161_artifacts")), now, rejected)
    _validate_legal_hold_refs(_mapping(sections.get("legal_hold_release_refs")), now, rejected)
    _validate_retention_refs(
        _mapping(sections.get("retention_policy_binding_refs")),
        now,
        rejected,
    )
    _validate_storage_disposition_refs(
        _mapping(sections.get("storage_disposition_proof_refs")),
        now,
        rejected,
    )
    _validate_approval_refs(_mapping(sections.get("approval_refs")), now, rejected)
    _validate_current_refs(
        _mapping(sections.get("current_head_range_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(
        _mapping(sections.get("aggregate_ledger_refs")),
        now,
        rejected,
    )
    _validate_pr_check_refs(
        _mapping(sections.get("pr_check_refs")),
        current_commit_sha=current_commit_sha,
        now=now,
        rejected=rejected,
    )
    _validate_manual_score_linkage(
        _mapping(sections.get("manual_reviewed_score_linkage")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        now=now,
        rejected=rejected,
    )
    _validate_nonclaiming_boundaries(
        _mapping(sections.get("nonclaiming_boundaries")),
        rejected,
    )

    if not _string_list(payload.get("required_before_phase42_close")):
        rejected.append("required_before_phase42_close must be a non-empty list")
    _reject_secret_like_keys(payload, rejected=rejected)
    _reject_template_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)

    return _result(
        template_shape_valid=False,
        packet_shape_valid=not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def _validate_template_sections(
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> list[str]:
    sections = _mapping(payload.get("sections"))
    validated: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        section_complete = True
        for field in (*REQUIRED_COMMON_SECTION_FIELDS, *SECTION_REQUIRED_FIELDS[section_name]):
            if field not in section:
                missing.append(f"sections.{section_name}.{field}")
                section_complete = False
        if section.get("status") not in TEMPLATE_STATUSES:
            rejected.append(f"sections.{section_name}.status must not claim evidence")
        for ref_field in ("artifact_ref", "review_ref"):
            ref_value = _text(section.get(ref_field))
            if ref_value and not _is_placeholder_ref(ref_value):
                rejected.append(
                    f"sections.{section_name}.{ref_field} must be a placeholder"
                )
        if section_complete:
            validated.append(section_name)
    return validated


def _validate_real_sections(
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> list[str]:
    sections = _mapping(payload.get("sections"))
    validated: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        section_complete = True
        for field in (*REQUIRED_COMMON_SECTION_FIELDS, *SECTION_REQUIRED_FIELDS[section_name]):
            if field not in section or _is_blank(section.get(field)):
                missing.append(f"sections.{section_name}.{field}")
                section_complete = False
        status = _text(section.get("status"))
        if status not in SECTION_ALLOWED_STATUSES[section_name]:
            allowed = ", ".join(sorted(SECTION_ALLOWED_STATUSES[section_name]))
            rejected.append(f"sections.{section_name}.status must be one of {allowed}")
        if section_complete:
            validated.append(section_name)
    return validated


def _validate_tsa_refs(
    section: Mapping[str, Any],
    now: datetime,
    rejected: list[str],
) -> None:
    tsa_url = _text(section.get("tsa_url"))
    if not _is_https_url(tsa_url):
        rejected.append("sections.production_tsa_rfc3161_artifacts.tsa_url must be HTTPS")
    if _is_local_url(tsa_url):
        rejected.append(
            "sections.production_tsa_rfc3161_artifacts.tsa_url must not be localhost"
        )
    for field in ("tsa_url_reviewed", "production_tsa_approved"):
        _require_true(f"sections.production_tsa_rfc3161_artifacts.{field}", section, rejected)
    for field in (
        "request_digest",
        "response_digest",
        "timestamp_token_digest",
        "message_digest",
        "verification_digest",
        "tsa_certificate_chain_digest",
    ):
        _require_sha256(
            f"sections.production_tsa_rfc3161_artifacts.{field}",
            section.get(field),
            rejected,
        )
    if section.get("verification_result") != "verified":
        rejected.append(
            "sections.production_tsa_rfc3161_artifacts.verification_result "
            "must be verified"
        )
    if section.get("uses_public_or_enterprise_ca") is not True:
        rejected.append(
            "sections.production_tsa_rfc3161_artifacts."
            "uses_public_or_enterprise_ca must be true"
        )
    if section.get("self_signed_tsa_chain") is not False:
        rejected.append(
            "sections.production_tsa_rfc3161_artifacts.self_signed_tsa_chain "
            "must be false"
        )
    if section.get("synthetic_tsa_proof") is not False:
        rejected.append(
            "sections.production_tsa_rfc3161_artifacts.synthetic_tsa_proof "
            "must be false"
        )
    for field in ("requested_at", "responded_at", "verified_at"):
        _validate_recent_field(
            f"sections.production_tsa_rfc3161_artifacts.{field}",
            section.get(field),
            now,
            rejected,
        )


def _validate_legal_hold_refs(
    section: Mapping[str, Any],
    now: datetime,
    rejected: list[str],
) -> None:
    if section.get("legal_hold_status") not in ALLOWED_HOLD_STATUSES:
        rejected.append(
            "sections.legal_hold_release_refs.legal_hold_status must be reviewed"
        )
    if section.get("hold_release_status") not in ALLOWED_RELEASE_STATUSES:
        rejected.append(
            "sections.legal_hold_release_refs.hold_release_status must be reviewed"
        )
    for field in (
        "legal_hold_reviewed",
        "hold_release_reviewed",
        "release_authority_reviewed",
        "no_unreviewed_hold_release",
    ):
        _require_true(f"sections.legal_hold_release_refs.{field}", section, rejected)
    _validate_recent_field(
        "sections.legal_hold_release_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_retention_refs(
    section: Mapping[str, Any],
    now: datetime,
    rejected: list[str],
) -> None:
    _require_sha256(
        "sections.retention_policy_binding_refs.retention_policy_digest",
        section.get("retention_policy_digest"),
        rejected,
    )
    if section.get("retention_class") not in ALLOWED_RETENTION_CLASSES:
        rejected.append(
            "sections.retention_policy_binding_refs.retention_class is not allowed"
        )
    days = _int_value(section.get("retention_period_days"))
    if days is None or days <= 0:
        rejected.append(
            "sections.retention_policy_binding_refs.retention_period_days "
            "must be positive"
        )
    for field in ("policy_approved", "legal_reviewed", "security_reviewed"):
        _require_true(
            f"sections.retention_policy_binding_refs.{field}",
            section,
            rejected,
        )
    _validate_recent_field(
        "sections.retention_policy_binding_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_storage_disposition_refs(
    section: Mapping[str, Any],
    now: datetime,
    rejected: list[str],
) -> None:
    for field in ("storage_retention_proof_digest", "disposition_proof_digest"):
        _require_sha256(
            f"sections.storage_disposition_proof_refs.{field}",
            section.get(field),
            rejected,
        )
    for field in (
        "retention_lock_enabled",
        "object_versioning_enabled",
        "disposition_reviewed",
        "disposition_blocked_when_hold_active",
    ):
        _require_true(
            f"sections.storage_disposition_proof_refs.{field}",
            section,
            rejected,
        )
    if section.get("retention_mode") not in ALLOWED_RETENTION_MODES:
        rejected.append(
            "sections.storage_disposition_proof_refs.retention_mode is not allowed"
        )
    if section.get("disposition_execution_mode") not in ALLOWED_DISPOSITION_MODES:
        rejected.append(
            "sections.storage_disposition_proof_refs.disposition_execution_mode "
            "must be reviewed"
        )
    retention_until = _parse_timestamp(_text(section.get("retention_until_at")))
    if retention_until is None:
        rejected.append(
            "sections.storage_disposition_proof_refs.retention_until_at "
            "must be ISO-8601"
        )
    elif retention_until <= now:
        rejected.append(
            "sections.storage_disposition_proof_refs.retention_until_at "
            "must be in the future"
        )
    _validate_recent_field(
        "sections.storage_disposition_proof_refs.proof_reviewed_at",
        section.get("proof_reviewed_at"),
        now,
        rejected,
    )


def _validate_approval_refs(
    section: Mapping[str, Any],
    now: datetime,
    rejected: list[str],
) -> None:
    if section.get("approval_status") not in {"approved-with-conditions", "reviewed-approved"}:
        rejected.append("sections.approval_refs.approval_status must be reviewed")
    for field in ("legal_approved", "security_approved", "operator_approved"):
        _require_true(f"sections.approval_refs.{field}", section, rejected)
    _validate_recent_field(
        "sections.approval_refs.approved_at",
        section.get("approved_at"),
        now,
        rejected,
    )


def _validate_current_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    rejected: list[str],
) -> None:
    commit = _text(section.get("current_commit_sha"))
    commit_range = _text(section.get("current_commit_range"))
    if not _is_sha1(commit):
        rejected.append("sections.current_head_range_refs.current_commit_sha is invalid")
    if not _is_reviewed_range(commit_range):
        rejected.append("sections.current_head_range_refs.current_commit_range is invalid")
    if current_commit_sha and commit != current_commit_sha:
        rejected.append("sections.current_head_range_refs.current_commit_sha is stale")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("sections.current_head_range_refs.current_commit_range is stale")
    if commit and commit not in commit_range:
        rejected.append(
            "sections.current_head_range_refs.current_commit_range must include HEAD"
        )
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_head_range_refs.range_includes_current_commit "
            "must be true"
        )
    _require_sha256(
        "sections.current_head_range_refs.evidence_bundle_digest",
        section.get("evidence_bundle_digest"),
        rejected,
    )


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    now: datetime,
    rejected: list[str],
) -> None:
    for field in ("aggregate_breakdown_digest", "bhs_ledger_digest"):
        _require_sha256(
            f"sections.aggregate_ledger_refs.{field}",
            section.get(field),
            rejected,
        )
    for field in ("aggregate_reviewed", "ledger_reviewed", "refs_bind_current_commit"):
        _require_true(f"sections.aggregate_ledger_refs.{field}", section, rejected)
    _validate_recent_field(
        "sections.aggregate_ledger_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    now: datetime,
    rejected: list[str],
) -> None:
    pr_head_sha = _text(section.get("pr_head_sha"))
    if not _is_sha1(pr_head_sha):
        rejected.append("sections.pr_check_refs.pr_head_sha is invalid")
    if current_commit_sha and pr_head_sha != current_commit_sha:
        rejected.append("sections.pr_check_refs.pr_head_sha must match current HEAD")
    _require_sha256(
        "sections.pr_check_refs.checks_digest",
        section.get("checks_digest"),
        rejected,
    )
    if section.get("check_suite_conclusion") != "success":
        rejected.append(
            "sections.pr_check_refs.check_suite_conclusion must be success"
        )
    _require_true("sections.pr_check_refs.checks_passed", section, rejected)
    _validate_recent_field(
        "sections.pr_check_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_manual_score_linkage(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    implementer_id: str,
    now: datetime,
    rejected: list[str],
) -> None:
    for field in ("manual_score_digest", "manual_score_review_digest"):
        _require_sha256(
            f"sections.manual_reviewed_score_linkage.{field}",
            section.get(field),
            rejected,
        )
    score = _int_value(section.get("reviewed_local_score"))
    if score is None or score < 0 or score >= FULL_SCORE:
        rejected.append(
            "sections.manual_reviewed_score_linkage.reviewed_local_score "
            "must be 0-99"
        )
    ceiling = _int_value(section.get("score_ceiling"))
    if ceiling is None or ceiling < 0 or ceiling >= FULL_SCORE:
        rejected.append(
            "sections.manual_reviewed_score_linkage.score_ceiling must be 0-99"
        )
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(
            "sections.manual_reviewed_score_linkage.official_bhs_score "
            "must be null or 0"
        )
    if section.get("claimable_100") is not False:
        rejected.append(
            "sections.manual_reviewed_score_linkage.claimable_100 must be false"
        )
    if current_commit_sha and section.get("reviewed_commit_sha") != current_commit_sha:
        rejected.append(
            "sections.manual_reviewed_score_linkage.reviewed_commit_sha is stale"
        )
    if (
        current_commit_range
        and section.get("reviewed_commit_range") != current_commit_range
    ):
        rejected.append(
            "sections.manual_reviewed_score_linkage.reviewed_commit_range is stale"
        )
    reviewer_id = _text(section.get("reviewer_id"))
    if reviewer_id == implementer_id:
        rejected.append(
            "sections.manual_reviewed_score_linkage.reviewer_id must differ "
            "from implementer_id"
        )
    if _is_placeholder_or_fake_text(reviewer_id):
        rejected.append(
            "sections.manual_reviewed_score_linkage.reviewer_id must be real"
        )
    for field in ("independent_reviewer", "no_self_review"):
        _require_true(
            f"sections.manual_reviewed_score_linkage.{field}",
            section,
            rejected,
        )
    _validate_recent_field(
        "sections.manual_reviewed_score_linkage.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_nonclaiming_boundaries(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "production_evidence_claimed",
        "legal_approval_claimed",
        "official_bhs_100_claimed",
    ):
        if section.get(field) is not False:
            rejected.append(f"sections.nonclaiming_boundaries.{field} must be false")
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(
            "sections.nonclaiming_boundaries.official_bhs_score must be null or 0"
        )
    for field in ("shape_only_validation", "remaining_blockers_acknowledged"):
        _require_true(f"sections.nonclaiming_boundaries.{field}", section, rejected)


def _validate_acceptance_subject(
    subject: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    rejected: list[str],
) -> None:
    if subject.get("phase_id") != PHASE_ID:
        rejected.append("acceptance_subject.phase_id must be PHASE-42")
    commit = _text(subject.get("current_commit"))
    commit_range = _text(subject.get("reviewed_range"))
    if current_commit_sha and commit != current_commit_sha:
        rejected.append("acceptance_subject.current_commit does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(
            "acceptance_subject.reviewed_range does not match current reviewed range"
        )
    if commit and not _is_sha1(commit):
        rejected.append("acceptance_subject.current_commit must be a SHA-1")
    if commit_range and not _is_reviewed_range(commit_range):
        rejected.append("acceptance_subject.reviewed_range must be base..head")


def _validate_timestamps(
    payload: Mapping[str, Any],
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_recent_field("captured_at", payload.get("captured_at"), now, rejected)
    _validate_recent_field(
        "freshness_checked_at",
        payload.get("freshness_checked_at"),
        now,
        rejected,
    )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_false = (
        "claimable_100",
        "claimable_bhs_100",
        "score_claimed",
        "production_evidence_claimed",
        "legal_approval_claimed",
        "official_bhs_100_claimed",
    )
    required_true = (
        "reject_template_as_evidence",
        "reject_score_100",
        "requires_current_head_range",
        "requires_pr_check_refs",
        "requires_manual_reviewed_score_linkage",
        "shape_only_validation",
    )
    for field in (*required_false, "official_bhs_score", *required_true):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")
    for field in required_false:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be null or 0")
    for field in required_true:
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_bhk(kit: Mapping[str, Any], rejected: list[str]) -> None:
    if kit.get("name") not in (None, BRUTAL_HONESTY_KIT_NAME):
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_recent_field(
    path: str,
    value: Any,
    now: datetime,
    rejected: list[str],
) -> datetime | None:
    timestamp = _parse_timestamp(_text(value))
    if timestamp is None:
        rejected.append(f"{path} must be ISO-8601")
        return None
    if timestamp < now - timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-42 hold-release packets")
    if timestamp > now + timedelta(days=1):
        rejected.append(f"{path} must not be in the future")
    return timestamp


def _require_true(path: str, section: Mapping[str, Any], rejected: list[str]) -> None:
    field = path.rsplit(".", 1)[-1]
    if section.get(field) is not True:
        rejected.append(f"{path} must be true")


def _require_sha256(path: str, value: Any, rejected: list[str]) -> None:
    text = _text(value)
    if not text:
        return
    if not _is_sha256_digest(text):
        rejected.append(f"{path} must be SHA-256 digest")


def _reject_template_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if _is_ref_key(key_text) and isinstance(nested, str):
                _validate_ref(nested_path, nested, rejected)
            _reject_template_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in _score_claim_keys() and _int_value(nested) == FULL_SCORE:
                _add_rejection(rejected, f"{nested_path} must not be 100")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                _add_rejection(rejected, f"{nested_path} must not claim evidence")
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
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEY_TOKENS
                or any(token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS)
            ):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not contain secret-like metadata",
                )
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _validate_ref(path: str, value: str, rejected: list[str]) -> None:
    lowered = value.casefold()
    if _is_placeholder_ref(value):
        _add_rejection(rejected, f"{path} must be a reviewed real artifact ref")
    if "docs/evidence-templates" in lowered or ".template.json" in lowered:
        _add_rejection(rejected, f"{path} must not reference template evidence")
    if lowered.startswith("template://") or lowered == "template_non_evidence":
        _add_rejection(rejected, f"{path} must not reference template evidence")
    if _is_local_url(value):
        _add_rejection(rejected, f"{path} must not be localhost/local-url evidence")
    if "fake" in lowered:
        _add_rejection(rejected, f"{path} must not contain fake evidence")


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
    aggregate = _mapping(sections.get("aggregate_ledger_refs"))
    pr_checks = _mapping(sections.get("pr_check_refs"))
    manual = _mapping(sections.get("manual_reviewed_score_linkage"))
    return {
        "phase": PHASE_ID,
        "scope": "legal_retention_hold_release_acceptance_packet_shape_validation",
        "artifact_type": payload.get("artifact_type"),
        "schema_version": payload.get("schema_version"),
        "template_shape_valid": template_shape_valid,
        "hold_release_packet_shape_valid": packet_shape_valid,
        "packet_shape_valid": packet_shape_valid,
        "shape_only_valid": packet_shape_valid,
        "authenticated_real_legal_tsa_retention_evidence": False,
        "validated_sections": validated_sections,
        "reviewed_commit_sha": subject.get("current_commit", ""),
        "reviewed_commit_range": subject.get("reviewed_range", ""),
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
        "helper_claims_legal_approval": False,
        "helper_claims_official_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase42_legal_retention_hold_release_acceptance_packet_blockers()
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
            "reviewed external artifact exists",
            "artifact is bound to current HEAD and reviewed range",
            "artifact is independently reviewed",
        ],
    }
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        if field in {
            "claimable_100",
            "claimable_bhs_100",
            "production_evidence_claimed",
            "legal_approval_claimed",
            "official_bhs_100_claimed",
            "self_signed_tsa_chain",
            "synthetic_tsa_proof",
        }:
            section[field] = False
        elif field == "official_bhs_score":
            section[field] = 0
        elif field in {"shape_only_validation", "remaining_blockers_acknowledged"}:
            section[field] = True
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
        "official BHS score, or claim production/legal approval."
    ),
    "acceptance_subject": {
        "phase_id": PHASE_ID,
        "current_commit": "<40-char-head-sha>",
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
        "production_evidence_claimed": False,
        "legal_approval_claimed": False,
        "official_bhs_100_claimed": False,
        "reject_template_as_evidence": True,
        "reject_score_100": True,
        "requires_current_head_range": True,
        "requires_pr_check_refs": True,
        "requires_manual_reviewed_score_linkage": True,
        "shape_only_validation": True,
    },
    "required_before_phase42_close": list(BHS_100_BLOCKERS[1:]),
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
    return None


def _is_sha1(value: str) -> bool:
    return len(value) == 40 and all(char in "0123456789abcdef" for char in value)


def _is_reviewed_range(value: str) -> bool:
    base, separator, head = value.partition("..")
    return bool(separator) and _is_sha1(base) and _is_sha1(head)


def _is_sha256_digest(value: str) -> bool:
    text = value.removeprefix("sha256:")
    return len(text) == 64 and all(char in "0123456789abcdef" for char in text)


def _is_ref_key(key: str) -> bool:
    lowered = key.casefold()
    return (
        lowered.endswith("_ref")
        or lowered.endswith("_refs")
        or lowered == "artifact_ref"
        or lowered == "review_ref"
    )


def _is_placeholder_ref(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    if not text:
        return True
    if text.startswith("<") and text.endswith(">"):
        return True
    return (
        lowered in BLOCKED_PLACEHOLDER_VALUES
        or lowered.startswith("placeholder://")
        or lowered.startswith("example://")
        or lowered.startswith("sample://")
        or lowered.startswith("todo:")
        or lowered.startswith("tbd:")
    )


def _is_placeholder_or_fake_text(value: str) -> bool:
    lowered = value.strip().casefold()
    if not lowered:
        return True
    if _is_placeholder_ref(value):
        return True
    return lowered.startswith("fake-") or lowered in {"reviewer", "self"}


def _is_https_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _is_local_url(value: str) -> bool:
    parsed = urlparse(value)
    host = (parsed.hostname or "").casefold()
    return parsed.scheme == "file" or host in {"localhost", "127.0.0.1", "::1"}


def _parse_timestamp(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _coerce_now(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase42_bhs_score",
        "reviewed_local_score",
        "score",
        "score_ceiling",
    }


def _status_claim_keys() -> set[str]:
    return {"evidence_status", "review_status", "status"}


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _add_rejection(rejected: list[str], message: str) -> None:
    if message not in rejected:
        rejected.append(message)
