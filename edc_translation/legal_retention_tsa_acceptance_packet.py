"""PHASE-42 TSA/legal-retention acceptance packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-42 TSA/legal-retention acceptance packets. It does not call a TSA,
verify RFC3161 tokens, authenticate legal authority, enforce storage
retention, run commands, read credentials, update scorecards or ledgers, or
make BHS 100 claimable.
"""

from __future__ import annotations

import json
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


PHASE_ID = "PHASE-42"
TEMPLATE_ARTIFACT_TYPE = (
    "phase42_legal_retention_tsa_acceptance_packet_template"
)
REAL_ARTIFACT_TYPE = "phase42_legal_retention_tsa_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase42.legal_retention_tsa_acceptance_packet_template.v1"
)
REAL_SCHEMA_VERSION = "phase42.legal_retention_tsa_acceptance_packet.v1"
MAX_PACKET_AGE_DAYS = 30
FULL_SCORE = 100

ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_acceptance_packet_shape_only",
        "local_acceptance_packet_shape_only",
        "synthetic_acceptance_packet_shape_only",
    }
)

REQUIRED_SECTIONS = (
    "tsa_approval_refs",
    "rfc3161_evidence_refs",
    "legal_hold_refs",
    "retention_policy_binding_refs",
    "storage_retention_proof_refs",
    "disposition_process_refs",
    "approval_refs",
    "current_commit_range_refs",
    "aggregate_ledger_refs",
    "strict_bhs_run_refs",
    "manual_reviewed_score_refs",
    "source_tier_retention_refs",
    "command_transcript_digest_refs",
    "redaction_scan_refs",
    "independent_reviewer_refs",
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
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

SECTION_REQUIRED_FIELDS = {
    "tsa_approval_refs": (
        "tsa_url",
        "tsa_url_reviewed",
        "production_tsa_approved",
        "tsa_approval_ref",
        "tsa_approval_review_ref",
        "tsa_policy_ref",
        "rfc3161_profile_ref",
        "tsa_certificate_chain_ref",
        "tsa_certificate_chain_digest",
        "tsa_chain_review_ref",
        "certificate_chain_trust_store_ref",
        "network_destination_ref",
        "uses_public_or_enterprise_ca",
        "self_signed_tsa_chain",
        "synthetic_tsa_proof",
        "approved_at",
        "approved_by",
        "legal_review_ref",
        "security_review_ref",
    ),
    "rfc3161_evidence_refs": (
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
        "nonce_ref",
        "requested_at",
        "responded_at",
        "verified_at",
        "verified_by",
    ),
    "legal_hold_refs": (
        "legal_hold_status_ref",
        "legal_hold_review_ref",
        "legal_hold_status",
        "legal_hold_reviewed",
        "policy_ref",
        "matter_ref",
        "custodian_scope_ref",
        "release_authority_ref",
        "reviewed_at",
        "reviewed_by",
    ),
    "retention_policy_binding_refs": (
        "retention_policy_ref",
        "retention_policy_review_ref",
        "retention_policy_digest",
        "retention_policy",
        "retention_period",
        "retention_class",
        "keep_days",
        "cnpg_retention_policy",
        "evidence_retention_table_ref",
        "storage_policy_binding_ref",
        "policy_approved",
        "reviewed_at",
        "reviewed_by",
    ),
    "storage_retention_proof_refs": (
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
    "disposition_process_refs": (
        "disposition_process_ref",
        "disposition_process_digest",
        "disposition_runbook_ref",
        "disposition_approval_ref",
        "hold_release_check_ref",
        "last_test_or_dry_run_ref",
        "disposition_reviewed",
        "reviewed_at",
        "reviewed_by",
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
        "scope",
    ),
    "current_commit_range_refs": (
        "current_commit",
        "reviewed_range",
        "current_commit_ref",
        "reviewed_range_ref",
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
        "refs_bind_current_commit",
        "reviewed_at",
    ),
    "strict_bhs_run_refs": (
        "manifest_ref",
        "transcript_ref",
        "digest",
        "command_ref",
        "expected_exit_code",
        "actual_exit_code",
        "claimable_100",
        "official_bhs_score",
        "current_commit",
        "reviewed_range",
        "reviewed_at",
    ),
    "manual_reviewed_score_refs": (
        "manual_score_ref",
        "manual_score_digest",
        "manual_score_review_ref",
        "manual_score_review_digest",
        "reviewed_local_score",
        "score_ceiling",
        "official_bhs_score",
        "claimable_100",
        "current_commit",
        "reviewed_range",
        "reviewed_at",
        "reviewed_by",
    ),
    "source_tier_retention_refs": (
        "source_tier_ref",
        "source_tier_digest",
        "source_tier_review_ref",
        "source_tier_reviewed",
        "retention_policy_ref",
        "artifact_retention_ref",
        "evidence_retention_table_ref",
        "retention_review_ref",
        "retention_reviewed",
        "reviewed_at",
    ),
    "command_transcript_digest_refs": (
        "commands",
        "transcript_bundle_ref",
        "transcript_bundle_digest",
        "reviewed_at",
        "reviewed_by",
    ),
    "redaction_scan_refs": (
        "scan_ref",
        "scan_digest",
        "transcript_bundle_ref",
        "result",
        "scan_passed",
        "reviewed_at",
        "reviewed_by",
    ),
    "independent_reviewer_refs": (
        "reviewer_id",
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "reviewer_separation_ref",
        "reviewer_independent",
        "reviewer_separation",
        "no_self_review",
        "reviewed_at",
    ),
}

SECTION_ALLOWED_STATUSES = {
    "tsa_approval_refs": frozenset({"approved-with-conditions", "reviewed-approved"}),
    "rfc3161_evidence_refs": frozenset({"verified"}),
    "legal_hold_refs": frozenset(
        {"active-reviewed", "inactive-reviewed", "reviewed-none-active"}
    ),
    "retention_policy_binding_refs": frozenset(
        {"approved-with-conditions", "retention-enforced-reviewed", "reviewed-approved"}
    ),
    "storage_retention_proof_refs": frozenset(
        {"retention-enforced-reviewed", "reviewed-approved"}
    ),
    "disposition_process_refs": frozenset({"manual-reviewed", "reviewed-approved"}),
    "approval_refs": frozenset({"approved-with-conditions", "reviewed-approved"}),
    "current_commit_range_refs": frozenset({"reviewed-approved"}),
    "aggregate_ledger_refs": frozenset({"manual-reviewed", "reviewed-approved"}),
    "strict_bhs_run_refs": frozenset(
        {"expected-fail-reviewed", "manual-reviewed", "reviewed-blocked"}
    ),
    "manual_reviewed_score_refs": frozenset({"manual-reviewed"}),
    "source_tier_retention_refs": frozenset({"manual-reviewed", "reviewed-approved"}),
    "command_transcript_digest_refs": frozenset({"reviewed-redacted"}),
    "redaction_scan_refs": frozenset({"passed-reviewed"}),
    "independent_reviewer_refs": frozenset({"manual-reviewed"}),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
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
        "enforced",
        "passed",
        "production-approved",
        "production_validated",
        "ready_for_claim",
        "satisfied",
        "score100",
        "valid",
        "validated",
    }
)
ALLOWED_LEGAL_HOLD_STATUSES = frozenset(
    {"active", "inactive-reviewed", "reviewed-none-active"}
)
ALLOWED_RETENTION_CLASSES = frozenset(
    {"commit", "external-artifact", "hash-only", "local-only", "redacted-summary"}
)
ALLOWED_RETENTION_MODES = frozenset(
    {"compliance", "governance", "immutable", "locked", "worm"}
)
ALLOWED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "aggregate_ledger_validation",
        "phase42_legal_retention_tsa_acceptance_packet_tests",
        "redaction_scan",
        "strict_bhs_run_expected_fail",
    }
)
BLOCKED_PLACEHOLDER_VALUES = frozenset(
    {
        "example",
        "fake",
        "fake-reviewer",
        "placeholder",
        "same-agent",
        "sample",
        "self",
        "tbd",
        "todo",
        "unknown",
    }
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
SECRET_SAFE_KEYS = frozenset(
    {
        "timestamp_token_digest",
        "timestamp_token_ref",
    }
)

BHS_100_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-42.",
    "Reviewed production TSA endpoint approval refs must be attached.",
    "Reviewed RFC3161 request, response, timestamp token, and verification refs must be attached.",
    "Reviewed TSA certificate chain refs and trust-store binding must be attached.",
    "Reviewed legal-hold status refs must be attached.",
    "Approved retention policy binding and storage retention proof refs must be attached.",
    "Reviewed disposition process refs must be attached.",
    "Legal, security, and operator approval refs must all be attached.",
    "Current commit/range refs, aggregate refs, ledger refs, and strict bhs-run refs must bind the same revision.",
    "Manual reviewed score refs and independent reviewer refs must be attached.",
    "Source-tier, retention, command transcript, digest, and redaction scan refs must be attached.",
    "Local shape validation cannot authenticate real legal/TSA/retention evidence or make BHS 100 claimable.",
)


@dataclass(frozen=True)
class Phase42LegalRetentionTsaAcceptancePacketResult:
    phase: str
    scope: str
    artifact_type: str
    schema_version: str
    packet_shape_valid: bool
    shape_only_valid: bool
    authenticated_real_legal_tsa_retention_evidence: bool
    validated_sections: list[str]
    reviewed_commit_sha: str
    reviewed_commit_range: str
    tsa_url: str
    strict_bhs_run_manifest_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    manual_reviewed_score: int | None
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase42_legal_retention_tsa_acceptance_packet_contract() -> dict[str, Any]:
    """Return the local PHASE-42 acceptance-packet validation contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "nonclaiming_legal_retention_tsa_acceptance_packet",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "authenticates_real_legal_tsa_retention_evidence": False,
        "official_bhs_score_without_real_evidence": 0,
        "claimable_100_without_real_evidence": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase42_legal_retention_tsa_acceptance_packet_blockers()
        ),
    }


def load_phase42_legal_retention_tsa_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the non-evidence acceptance-packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase42_legal_retention_tsa_acceptance_packet_template(payload)


def validate_phase42_legal_retention_tsa_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the acceptance-packet template as non-evidence."""

    if not isinstance(payload, Mapping):
        return _template_result(
            template_shape_valid=False,
            missing=[],
            rejected=["PHASE-42 acceptance packet template must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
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
    if payload.get("evidence_status") != "template_non_evidence":
        rejected.append("evidence_status must be template_non_evidence")

    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)

    sections = _mapping(payload.get("sections"))
    validated_sections: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        validated_sections.append(section_name)
        _validate_template_section(
            section_name,
            section,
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
    _reject_secret_like_keys(payload, rejected=rejected)
    _reject_template_overclaims(payload, rejected=rejected)

    return _template_result(
        template_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def validate_phase42_legal_retention_tsa_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase42",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Validate a supplied acceptance packet as shape-only local evidence.

    A true ``packet_shape_valid`` result means required references and local
    consistency checks are present. The helper still returns official score
    ``0`` and ``claimable_100: false`` because only real reviewed legal, TSA,
    retention, storage, manual review, ledger, and strict ``bhs-run`` evidence
    can close PHASE-42.
    """

    if not isinstance(payload, Mapping):
        return _packet_result(
            packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-42 acceptance packet must be a JSON object"],
            validated_sections=[],
        )

    check_now = _coerce_now(now)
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
        _validate_real_section(
            section_name,
            section,
            missing=missing,
            rejected=rejected,
        )

    _validate_tsa_approval_refs(
        _mapping(sections.get("tsa_approval_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_rfc3161_evidence_refs(
        _mapping(sections.get("rfc3161_evidence_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_legal_hold_refs(
        _mapping(sections.get("legal_hold_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_retention_policy_binding_refs(
        _mapping(sections.get("retention_policy_binding_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_storage_retention_proof_refs(
        _mapping(sections.get("storage_retention_proof_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_disposition_process_refs(
        _mapping(sections.get("disposition_process_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_approval_refs(_mapping(sections.get("approval_refs")), rejected=rejected)
    _validate_current_commit_range_refs(
        _mapping(sections.get("current_commit_range_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(
        _mapping(sections.get("aggregate_ledger_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_strict_bhs_run_refs(
        _mapping(sections.get("strict_bhs_run_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=check_now,
        rejected=rejected,
    )
    _validate_manual_reviewed_score_refs(
        _mapping(sections.get("manual_reviewed_score_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=check_now,
        rejected=rejected,
    )
    _validate_source_tier_retention_refs(
        _mapping(sections.get("source_tier_retention_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_command_transcript_digest_refs(
        _mapping(sections.get("command_transcript_digest_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_redaction_scan_refs(
        _mapping(sections.get("redaction_scan_refs")),
        now=check_now,
        rejected=rejected,
    )
    _validate_independent_reviewer_refs(
        _mapping(sections.get("independent_reviewer_refs")),
        implementer_id=implementer_id,
        now=check_now,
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
    _reject_secret_like_keys(payload, rejected=rejected)

    return _packet_result(
        packet_shape_valid=not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase42_legal_retention_tsa_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain outside this local shape validator."""

    return list(BHS_100_BLOCKERS)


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
        rejected.append("template_only must be false for supplied acceptance packets")
    if payload.get("evidence_status") == "template_non_evidence":
        rejected.append("template files must not be used as acceptance evidence")
    if payload.get("evidence_status") not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be external_acceptance_packet_shape_only, "
            "local_acceptance_packet_shape_only, or "
            "synthetic_acceptance_packet_shape_only"
        )
    if _is_claiming_status(payload.get("evidence_status")):
        rejected.append("evidence_status must not claim current evidence")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in acceptance evidence")

    subject = _mapping(payload.get("acceptance_subject"))
    for field in ("current_commit", "reviewed_range", "phase_id"):
        if _is_blank(subject.get(field)):
            missing.append(f"acceptance_subject.{field}")
    if subject.get("phase_id") not in (None, PHASE_ID):
        rejected.append("acceptance_subject.phase_id must be PHASE-42")
    commit = str(subject.get("current_commit", "")).strip()
    reviewed_range = str(subject.get("reviewed_range", "")).strip()
    if commit != current_commit_sha:
        rejected.append("acceptance_subject.current_commit does not match current HEAD")
    if reviewed_range != current_commit_range:
        rejected.append(
            "acceptance_subject.reviewed_range does not match current reviewed range"
        )
    if commit and not _is_full_sha(commit):
        rejected.append("acceptance_subject.current_commit must be a 40-character SHA")
    if reviewed_range and not _is_reviewed_range(reviewed_range):
        rejected.append("acceptance_subject.reviewed_range must be <sha>..<sha>")

    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)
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
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (*REQUIRED_COMMON_SECTION_FIELDS, *SECTION_REQUIRED_FIELDS[section_name]):
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    if status not in TEMPLATE_STATUSES:
        rejected.append(
            f"sections.{section_name}.status must be one of {sorted(TEMPLATE_STATUSES)}"
        )
    if _is_claiming_status(status):
        rejected.append(f"sections.{section_name}.status must not claim evidence")
    artifact_ref = str(section.get("artifact_ref", "")).strip()
    if artifact_ref and not _is_placeholder_ref(artifact_ref):
        rejected.append(
            f"sections.{section_name}.artifact_ref must be a placeholder, not evidence"
        )
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must be non-empty"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(f"sections.{section_name}.acceptance_checks must be non-empty")


def _validate_real_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (*REQUIRED_COMMON_SECTION_FIELDS, *SECTION_REQUIRED_FIELDS[section_name]):
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    allowed = SECTION_ALLOWED_STATUSES[section_name]
    if status not in allowed:
        rejected.append(
            f"sections.{section_name}.status must be one of {sorted(allowed)}"
        )
    if _is_claiming_status(status) and status not in allowed:
        rejected.append(f"sections.{section_name}.status must not claim current evidence")

    for field in ("artifact_ref", "review_ref"):
        _validate_ref(f"sections.{section_name}.{field}", section.get(field), rejected)
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must be non-empty"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(f"sections.{section_name}.acceptance_checks must be non-empty")


def _validate_tsa_approval_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    url = str(section.get("tsa_url", "")).strip()
    if url and not _is_https_url(url):
        rejected.append("sections.tsa_approval_refs.tsa_url must be an HTTPS URL")
    if url and _is_local_url(url):
        rejected.append("sections.tsa_approval_refs.tsa_url must not be localhost")
    for field in (
        "tsa_url_reviewed",
        "production_tsa_approved",
        "uses_public_or_enterprise_ca",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.tsa_approval_refs.{field} must be true")
    for field in ("self_signed_tsa_chain", "synthetic_tsa_proof"):
        if section.get(field) is not False:
            rejected.append(f"sections.tsa_approval_refs.{field} must be false")
    _validate_digest_field(
        "sections.tsa_approval_refs.tsa_certificate_chain_digest",
        section.get("tsa_certificate_chain_digest"),
        rejected,
    )
    _validate_recent_field(
        "sections.tsa_approval_refs.approved_at",
        section.get("approved_at"),
        now,
        rejected,
    )
    for field in ("tsa_certificate_chain_ref", "certificate_chain_trust_store_ref"):
        text = str(section.get(field, "")).casefold()
        if "self-signed" in text or "self_signed" in text:
            rejected.append(f"sections.tsa_approval_refs.{field} must not be self-signed")
        if "synthetic" in text:
            rejected.append(
                f"sections.tsa_approval_refs.{field} must not be synthetic final proof"
            )


def _validate_rfc3161_evidence_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    for field in (
        "request_digest",
        "response_digest",
        "timestamp_token_digest",
        "message_digest",
        "verification_digest",
    ):
        _validate_digest_field(
            f"sections.rfc3161_evidence_refs.{field}",
            section.get(field),
            rejected,
        )
    if section.get("verification_result") != "verified":
        rejected.append(
            "sections.rfc3161_evidence_refs.verification_result must be verified"
        )
    for field in ("requested_at", "responded_at", "verified_at"):
        _validate_recent_field(
            f"sections.rfc3161_evidence_refs.{field}",
            section.get(field),
            now,
            rejected,
        )
    requested = _parse_timestamp(str(section.get("requested_at", "")))
    responded = _parse_timestamp(str(section.get("responded_at", "")))
    verified = _parse_timestamp(str(section.get("verified_at", "")))
    if requested and responded and responded < requested:
        rejected.append(
            "sections.rfc3161_evidence_refs.responded_at must be after requested_at"
        )
    if responded and verified and verified < responded:
        rejected.append(
            "sections.rfc3161_evidence_refs.verified_at must be after responded_at"
        )


def _validate_legal_hold_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    if section.get("legal_hold_reviewed") is not True:
        rejected.append("sections.legal_hold_refs.legal_hold_reviewed must be true")
    if section.get("legal_hold_status") not in ALLOWED_LEGAL_HOLD_STATUSES:
        rejected.append("sections.legal_hold_refs.legal_hold_status is not approved")
    _validate_recent_field(
        "sections.legal_hold_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_retention_policy_binding_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_digest_field(
        "sections.retention_policy_binding_refs.retention_policy_digest",
        section.get("retention_policy_digest"),
        rejected,
    )
    if section.get("policy_approved") is not True:
        rejected.append(
            "sections.retention_policy_binding_refs.policy_approved must be true"
        )
    if section.get("retention_class") not in ALLOWED_RETENTION_CLASSES:
        rejected.append(
            "sections.retention_policy_binding_refs.retention_class is not allowed"
        )
    keep_days = _int_value(section.get("keep_days"))
    if keep_days is None or keep_days <= 0:
        rejected.append("sections.retention_policy_binding_refs.keep_days must be positive")
    expected = f"{keep_days}d" if keep_days is not None else ""
    cnpg = str(section.get("cnpg_retention_policy", "")).strip()
    policy = str(section.get("retention_policy", "")).strip()
    if expected and cnpg != expected:
        rejected.append(
            "sections.retention_policy_binding_refs.cnpg_retention_policy must match keep_days"
        )
    if expected and policy and policy != expected:
        rejected.append(
            "sections.retention_policy_binding_refs.retention_policy must match keep_days"
        )
    _validate_recent_field(
        "sections.retention_policy_binding_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_storage_retention_proof_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_digest_field(
        "sections.storage_retention_proof_refs.storage_retention_proof_digest",
        section.get("storage_retention_proof_digest"),
        rejected,
    )
    if section.get("retention_lock_enabled") is not True:
        rejected.append(
            "sections.storage_retention_proof_refs.retention_lock_enabled must be true"
        )
    if section.get("object_versioning_enabled") is not True:
        rejected.append(
            "sections.storage_retention_proof_refs.object_versioning_enabled must be true"
        )
    if section.get("retention_mode") not in ALLOWED_RETENTION_MODES:
        rejected.append("sections.storage_retention_proof_refs.retention_mode is not allowed")
    proof_reviewed_at = _validate_recent_field(
        "sections.storage_retention_proof_refs.proof_reviewed_at",
        section.get("proof_reviewed_at"),
        now,
        rejected,
    )
    retention_until_at = _parse_timestamp(str(section.get("retention_until_at", "")))
    if retention_until_at is None:
        rejected.append(
            "sections.storage_retention_proof_refs.retention_until_at must be ISO-8601"
        )
    elif proof_reviewed_at and retention_until_at <= proof_reviewed_at:
        rejected.append(
            "sections.storage_retention_proof_refs.retention_until_at must be after proof_reviewed_at"
        )


def _validate_disposition_process_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_digest_field(
        "sections.disposition_process_refs.disposition_process_digest",
        section.get("disposition_process_digest"),
        rejected,
    )
    if section.get("disposition_reviewed") is not True:
        rejected.append(
            "sections.disposition_process_refs.disposition_reviewed must be true"
        )
    _validate_recent_field(
        "sections.disposition_process_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_approval_refs(section: Mapping[str, Any], *, rejected: list[str]) -> None:
    if section.get("approval_status") not in {
        "approved-with-conditions",
        "reviewed-approved",
    }:
        rejected.append("sections.approval_refs.approval_status is not approved")
    for field in ("legal_approved", "security_approved", "operator_approved"):
        if section.get(field) is not True:
            rejected.append(f"sections.approval_refs.{field} must be true")
    for field in ("legal_approval_ref", "security_approval_ref", "operator_approval_ref"):
        _validate_ref(f"sections.approval_refs.{field}", section.get(field), rejected)


def _validate_current_commit_range_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit = str(section.get("current_commit", "")).strip()
    reviewed_range = str(section.get("reviewed_range", "")).strip()
    if commit != current_commit_sha:
        rejected.append("sections.current_commit_range_refs.current_commit does not match current HEAD")
    if reviewed_range != current_commit_range:
        rejected.append(
            "sections.current_commit_range_refs.reviewed_range does not match current reviewed range"
        )
    if commit and not _is_full_sha(commit):
        rejected.append("sections.current_commit_range_refs.current_commit must be a 40-character SHA")
    if reviewed_range and not _is_reviewed_range(reviewed_range):
        rejected.append("sections.current_commit_range_refs.reviewed_range must be <sha>..<sha>")
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_commit_range_refs.range_includes_current_commit must be true"
        )
    _validate_digest_field(
        "sections.current_commit_range_refs.evidence_bundle_digest",
        section.get("evidence_bundle_digest"),
        rejected,
    )


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    for field in ("aggregate_breakdown_digest", "bhs_ledger_digest"):
        _validate_digest_field(
            f"sections.aggregate_ledger_refs.{field}",
            section.get(field),
            rejected,
        )
    if section.get("refs_bind_current_commit") is not True:
        rejected.append(
            "sections.aggregate_ledger_refs.refs_bind_current_commit must be true"
        )
    _validate_recent_field(
        "sections.aggregate_ledger_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_strict_bhs_run_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_digest_field(
        "sections.strict_bhs_run_refs.digest",
        section.get("digest"),
        rejected,
    )
    if _int_value(section.get("expected_exit_code")) != _int_value(
        section.get("actual_exit_code")
    ):
        rejected.append(
            "sections.strict_bhs_run_refs.expected_exit_code must match actual_exit_code"
        )
    if section.get("claimable_100") is not False:
        rejected.append("sections.strict_bhs_run_refs.claimable_100 must be false")
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(
            "sections.strict_bhs_run_refs.official_bhs_score must be null or 0"
        )
    if section.get("current_commit") != current_commit_sha:
        rejected.append("sections.strict_bhs_run_refs.current_commit does not match current HEAD")
    if section.get("reviewed_range") != current_commit_range:
        rejected.append(
            "sections.strict_bhs_run_refs.reviewed_range does not match current reviewed range"
        )
    _validate_recent_field(
        "sections.strict_bhs_run_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_manual_reviewed_score_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime,
    rejected: list[str],
) -> None:
    for field in ("manual_score_digest", "manual_score_review_digest"):
        _validate_digest_field(
            f"sections.manual_reviewed_score_refs.{field}",
            section.get(field),
            rejected,
        )
    reviewed_score = _int_value(section.get("reviewed_local_score"))
    score_ceiling = _int_value(section.get("score_ceiling"))
    if reviewed_score is None or reviewed_score < 0 or reviewed_score >= FULL_SCORE:
        rejected.append(
            "sections.manual_reviewed_score_refs.reviewed_local_score must be 0-99"
        )
    if score_ceiling is None or score_ceiling < 0 or score_ceiling >= FULL_SCORE:
        rejected.append("sections.manual_reviewed_score_refs.score_ceiling must be 0-99")
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(
            "sections.manual_reviewed_score_refs.official_bhs_score must be null or 0"
        )
    if section.get("claimable_100") is not False:
        rejected.append("sections.manual_reviewed_score_refs.claimable_100 must be false")
    if section.get("current_commit") != current_commit_sha:
        rejected.append(
            "sections.manual_reviewed_score_refs.current_commit does not match current HEAD"
        )
    if section.get("reviewed_range") != current_commit_range:
        rejected.append(
            "sections.manual_reviewed_score_refs.reviewed_range does not match current reviewed range"
        )
    _validate_recent_field(
        "sections.manual_reviewed_score_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_source_tier_retention_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_digest_field(
        "sections.source_tier_retention_refs.source_tier_digest",
        section.get("source_tier_digest"),
        rejected,
    )
    for field in ("source_tier_reviewed", "retention_reviewed"):
        if section.get(field) is not True:
            rejected.append(f"sections.source_tier_retention_refs.{field} must be true")
    _validate_recent_field(
        "sections.source_tier_retention_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_command_transcript_digest_refs(
    section: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    _validate_digest_field(
        "sections.command_transcript_digest_refs.transcript_bundle_digest",
        section.get("transcript_bundle_digest"),
        rejected,
    )
    commands = section.get("commands")
    if not isinstance(commands, list) or not commands:
        rejected.append("sections.command_transcript_digest_refs.commands must be non-empty")
        return

    seen: set[str] = set()
    for index, command in enumerate(commands):
        if not isinstance(command, Mapping):
            rejected.append(f"sections.command_transcript_digest_refs.commands[{index}] must be an object")
            continue
        for field in (
            "name",
            "command",
            "transcript_ref",
            "digest",
            "expected_exit_code",
            "actual_exit_code",
            "redacted",
            "reviewed_by",
        ):
            if _is_blank(command.get(field)):
                rejected.append(
                    f"sections.command_transcript_digest_refs.commands[{index}].{field} is required"
                )
        name = str(command.get("name", "")).strip()
        seen.add(name)
        _validate_digest_field(
            f"sections.command_transcript_digest_refs.commands[{index}].digest",
            command.get("digest"),
            rejected,
        )
        if _int_value(command.get("expected_exit_code")) != _int_value(
            command.get("actual_exit_code")
        ):
            rejected.append(
                f"sections.command_transcript_digest_refs.commands[{index}].expected_exit_code must match actual_exit_code"
            )
        if command.get("redacted") is not True:
            rejected.append(
                f"sections.command_transcript_digest_refs.commands[{index}].redacted must be true"
            )
    missing_commands = sorted(REQUIRED_COMMAND_NAMES - seen)
    if missing_commands:
        rejected.append(
            "sections.command_transcript_digest_refs.commands missing required names: "
            + ", ".join(missing_commands)
        )
    _validate_recent_field(
        "sections.command_transcript_digest_refs.reviewed_at",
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
    _validate_digest_field(
        "sections.redaction_scan_refs.scan_digest",
        section.get("scan_digest"),
        rejected,
    )
    if section.get("result") != "passed":
        rejected.append("sections.redaction_scan_refs.result must be passed")
    if section.get("scan_passed") is not True:
        rejected.append("sections.redaction_scan_refs.scan_passed must be true")
    _validate_recent_field(
        "sections.redaction_scan_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_independent_reviewer_refs(
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    now: datetime,
    rejected: list[str],
) -> None:
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    if reviewer_id == implementer_id:
        rejected.append("sections.independent_reviewer_refs.reviewer_id must differ from implementer_id")
    if _is_placeholder_or_fake_text(reviewer_id):
        rejected.append("sections.independent_reviewer_refs.reviewer_id must be a real reviewer")
    if section.get("reviewer_independent") is not True:
        rejected.append(
            "sections.independent_reviewer_refs.reviewer_independent must be true"
        )
    if section.get("no_self_review") is not True:
        rejected.append("sections.independent_reviewer_refs.no_self_review must be true")
    if section.get("reviewer_separation") not in ALLOWED_REVIEWER_SEPARATIONS:
        rejected.append(
            "sections.independent_reviewer_refs.reviewer_separation must be different-model, different-platform, or human-independent-reviewer"
        )
    _validate_recent_field(
        "sections.independent_reviewer_refs.reviewed_at",
        section.get("reviewed_at"),
        now,
        rejected,
    )


def _validate_bhk(kit: Mapping[str, Any], *, rejected: list[str]) -> None:
    if kit.get("name") not in (None, BRUTAL_HONESTY_KIT_NAME):
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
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
        "bhs_100_claimed",
        "production_tsa_approval_claimed",
        "legal_retention_approval_claimed",
        "retention_enforcement_claimed",
    )
    required_true = (
        "reject_template_as_evidence",
        "reject_score_100",
        "requires_real_legal_tsa_retention_approval",
        "requires_current_commit_range",
        "requires_independent_reviewer",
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


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    lowered = text.casefold()
    if not text:
        return
    if _is_placeholder_ref(text):
        _add_rejection(rejected, f"{path} must be a real reference, not a placeholder")
    if "docs/evidence-templates" in lowered or ".template.json" in lowered:
        _add_rejection(rejected, f"{path} must not reference template evidence")
    if lowered.startswith("template://") or lowered == "template_non_evidence":
        _add_rejection(rejected, f"{path} must not reference template evidence")
    if "fake" in lowered:
        _add_rejection(rejected, f"{path} must not contain fake approval language")


def _validate_digest_field(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        return
    if not _is_sha256_digest(text):
        _add_rejection(rejected, f"{path} must be SHA-256 digest")


def _validate_recent_field(
    path: str,
    value: Any,
    now: datetime,
    rejected: list[str],
) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    timestamp = _parse_timestamp(text)
    if timestamp is None:
        rejected.append(f"{path} must be ISO-8601")
        return None
    if timestamp < now - timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-42 acceptance packets")
    if timestamp > now + timedelta(days=1):
        rejected.append(f"{path} must not be in the future")
    return timestamp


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
    elif isinstance(value, str):
        if _is_placeholder_ref(value):
            _add_rejection(rejected, f"{path} must not be a placeholder or TBD value")
        lowered = value.casefold()
        if "fake-" in lowered or "fake " in lowered:
            _add_rejection(rejected, f"{path} must not contain fake/sample language")
        if "score100" in lowered or "bhs100" in lowered or "claimable" in lowered:
            _add_rejection(rejected, f"{path} must not contain score100/claimable language")


def _reject_recursive_template_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if (
                (key_text.casefold().endswith("_ref") or key_text == "artifact_ref")
                and isinstance(nested, str)
            ):
                _validate_ref(nested_path, nested, rejected)
            _reject_recursive_template_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_template_refs(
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
            if lowered in _boolean_claim_keys() and nested is True:
                _add_rejection(rejected, f"{nested_path} must not be true")
            if lowered in _score_claim_keys() and _int_value(nested) == FULL_SCORE:
                _add_rejection(rejected, f"{nested_path} must not be 100")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not claim current evidence",
                )
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_template_overclaims(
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
            if lowered in _boolean_claim_keys() and nested is True:
                _add_rejection(
                    rejected,
                    f"{nested_path} must not be true in the template",
                )
            if lowered in _score_claim_keys() and _int_value(nested) == FULL_SCORE:
                _add_rejection(
                    rejected,
                    f"{nested_path} must not be 100 in the template",
                )
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not claim evidence in the template",
                )
            _reject_template_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_overclaims(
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


def _packet_result(
    *,
    packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    tsa = _mapping(sections.get("tsa_approval_refs"))
    subject = _mapping(payload.get("acceptance_subject"))
    strict = _mapping(sections.get("strict_bhs_run_refs"))
    aggregate = _mapping(sections.get("aggregate_ledger_refs"))
    manual = _mapping(sections.get("manual_reviewed_score_refs"))
    return Phase42LegalRetentionTsaAcceptancePacketResult(
        phase=PHASE_ID,
        scope="legal_retention_tsa_acceptance_packet_shape_validation",
        artifact_type=REAL_ARTIFACT_TYPE,
        schema_version=(
            REAL_SCHEMA_VERSION
        ),
        packet_shape_valid=packet_shape_valid,
        shape_only_valid=packet_shape_valid,
        authenticated_real_legal_tsa_retention_evidence=False,
        validated_sections=validated_sections,
        reviewed_commit_sha=str(subject.get("current_commit", "")),
        reviewed_commit_range=str(subject.get("reviewed_range", "")),
        tsa_url=str(tsa.get("tsa_url", "")),
        strict_bhs_run_manifest_ref=str(strict.get("manifest_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        manual_reviewed_score=_int_value(manual.get("reviewed_local_score")),
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=(
            phase42_legal_retention_tsa_acceptance_packet_blockers()
        ),
    ).to_dict()


def _template_result(
    *,
    template_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "legal_retention_tsa_acceptance_packet_template_validation",
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_legal_tsa_retention_approval": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase42_legal_retention_tsa_acceptance_packet_blockers()
        ),
    }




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


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _is_reviewed_range(value: str) -> bool:
    start, separator, end = value.partition("..")
    return bool(separator) and _is_full_sha(start) and _is_full_sha(end)


def _is_sha256_digest(value: str) -> bool:
    text = value.strip()
    if text.startswith("sha256:"):
        text = text.removeprefix("sha256:")
    if len(text) != 64:
        return False
    try:
        int(text, 16)
    except ValueError:
        return False
    return True


def _is_placeholder_ref(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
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
    return lowered.startswith("fake-") or lowered in {"reviewer", "independent-reviewer"}


def _is_https_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _is_local_url(value: str) -> bool:
    parsed = urlparse(value)
    return _is_local_host(parsed.hostname or "")


def _is_local_host(hostname: str) -> bool:
    host = hostname.strip().casefold()
    return host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or host.endswith(
        ".localhost"
    )


def _parse_timestamp(value: str) -> datetime | None:
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _coerce_now(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _boolean_claim_keys() -> set[str]:
    return {
        "approved",
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "legal_retention_approval_claimed",
        "packet_can_raise_score",
        "production_tsa_approval_claimed",
        "retention_enforcement_claimed",
        "score_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase42_bhs_score",
        "production_live_score",
        "reviewed_local_score",
        "score",
        "score_ceiling",
    }


def _status_claim_keys() -> set[str]:
    return {"approval_status", "evidence_status", "review_status", "status"}


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _add_rejection(rejected: list[str], message: str) -> None:
    if message not in rejected:
        rejected.append(message)
