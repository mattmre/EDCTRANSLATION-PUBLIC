"""PHASE-42 legal-retention review packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-42 review packets. It does not call a TSA, verify RFC3161 tokens,
authenticate legal authority, enforce retention, read credentials, mutate
ledger state, or make BHS 100 claimable.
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
from edc_translation.legal_retention_evidence import BHS_100_BLOCKERS


PHASE_ID = "PHASE-42"
TEMPLATE_ARTIFACT_TYPE = (
    "phase42_legal_retention_" "review_packet_template"
)
REAL_ARTIFACT_TYPE = "phase42_legal_retention_" "review_packet"
TEMPLATE_SCHEMA_VERSION = "phase42.legal_retention_review_packet_template.v1"
REAL_SCHEMA_VERSION = "phase42.legal_retention_review_packet.v1"
MAX_PACKET_AGE_DAYS = 30

ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {"external_review_packet_shape_only", "synthetic_review_packet_shape_only"}
)

REQUIRED_SECTIONS = (
    "tsa_approval",
    "rfc3161_roundtrip_verification",
    "legal_hold_status",
    "retention_policy_storage_proof",
    "disposition_process",
    "approval_evidence",
    "manual_review",
    "current_repository_binding",
    "ledger_aggregate_refs",
)

REQUIRED_TOP_LEVEL_FIELDS = (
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
    "tsa_approval": (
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
    "retention_policy_storage_proof": (
        "policy_ref",
        "retention_policy",
        "retention_period",
        "retention_class",
        "keep_days",
        "cnpg_retention_policy",
        "evidence_retention_table_ref",
        "storage_backend_ref",
        "storage_retention_policy_ref",
        "storage_retention_proof_ref",
        "storage_retention_proof_sha256",
        "retention_lock_enabled",
        "retention_mode",
        "retention_until_at",
        "object_versioning_enabled",
        "policy_approval_ref",
        "immutability_review_ref",
        "policy_reviewed",
        "policy_reviewed_at",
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
        "reviewed_by",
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
    "manual_review": (
        "reviewer_id",
        "reviewer_independent",
        "reviewer_identity_ref",
        "reviewer_separation",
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
    "ledger_aggregate_refs": (
        "current_commit",
        "reviewed_range",
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "aggregate_review_ref",
        "bhs_ledger_ref",
        "bhs_ledger_sha256",
        "ledger_delta_ref",
        "ledger_review_ref",
        "phase42_scorecard_ref",
        "strict_bhs_run_ref",
        "refs_bind_current_commit",
        "reviewed_at",
    ),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)

SECTION_ALLOWED_REAL_STATUSES = {
    "tsa_approval": frozenset({"approved-with-conditions", "reviewed-approved"}),
    "rfc3161_roundtrip_verification": frozenset({"verified"}),
    "legal_hold_status": frozenset(
        {"active-reviewed", "inactive-reviewed", "reviewed-none-active"}
    ),
    "retention_policy_storage_proof": frozenset(
        {
            "approved-with-conditions",
            "retention-enforced-reviewed",
            "reviewed-approved",
        }
    ),
    "disposition_process": frozenset({"manual-reviewed", "reviewed-approved"}),
    "approval_evidence": frozenset(
        {"approved-with-conditions", "reviewed-approved"}
    ),
    "manual_review": frozenset({"manual-reviewed"}),
    "current_repository_binding": frozenset({"reviewed-approved"}),
    "ledger_aggregate_refs": frozenset({"manual-reviewed", "reviewed-approved"}),
}

CLAIMING_STATUSES = frozenset(
    {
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
ALLOWED_APPROVAL_STATUSES = frozenset(
    {"approved-with-conditions", "reviewed-approved"}
)
ALLOWED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
)
BLOCKED_REVIEWER_IDS = frozenset(
    {"fake", "fake-reviewer", "independent-reviewer", "reviewer", "self", "tbd", "todo", "unknown"}
)

GUARDRAIL_FALSE_FIELDS = (
    "claimable_100",
    "phase42_claimable_100",
    "claimable_bhs_100",
    "production_or_live_evidence_claimed",
    "legal_approval_claimed",
    "tsa_verification_claimed",
    "retention_enforcement_claimed",
    "manual_review_claimed",
    "ledger_score_claimed",
    "contains_secret_values",
)
GUARDRAIL_SCORE_FIELDS = ("official_bhs_score", "phase42_score_claimed")
GUARDRAIL_TRUE_FIELDS = (
    "requires_real_reviewed_external_artifacts",
    "reject_template_as_evidence",
    "shape_only_validation",
)
REQUIRED_GUARDRAIL_FIELDS = (
    *GUARDRAIL_FALSE_FIELDS,
    *GUARDRAIL_SCORE_FIELDS,
    *GUARDRAIL_TRUE_FIELDS,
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
SECRET_KEY_TOKENS = frozenset(
    {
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
    }
)
SECRET_SAFE_KEYS = frozenset({"contains_secret_values"})

FAKE_OR_PLACEHOLDER_MARKERS = frozenset(
    {"dummy", "fake", "mock", "placeholder", "sample", "template"}
)

REVIEW_PACKET_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-42.",
    "Reviewed production TSA approval must be attached.",
    "Reviewed RFC3161 request, response, timestamp token, and verification digests must be attached.",
    "Reviewed legal-hold status must be attached for the evidence scope.",
    "Approved retention policy and reviewed storage retention proof must be attached.",
    "Reviewed disposition process with hold-release checks must be attached.",
    "Legal, security, and operator approval artifacts must be attached.",
    "Independent manual review must bind the current commit and reviewed range.",
    "Current aggregate breakdown and BHS ledger refs must bind the same revision.",
    "Local shape validation cannot raise production/live BHS to 100.",
    *BHS_100_BLOCKERS,
)


@dataclass(frozen=True)
class Phase42LegalRetentionReviewPacketResult:
    """Structured result for PHASE-42 review packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    real_artifact_type: str
    template_schema_version: str
    real_schema_version: str
    template_shape_valid: bool
    review_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    missing: list[str]
    rejected: list[str]
    reviewed_commit_sha: str
    reviewed_commit_range: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    helper_claims_production_or_live_evidence: bool
    helper_claims_legal_approval: bool
    helper_claims_tsa_verification: bool
    helper_claims_retention_enforcement: bool
    helper_claims_manual_review: bool
    helper_claims_ledger_score: bool
    official_bhs_score: int
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase42_legal_retention_review_packet_contract() -> dict[str, Any]:
    """Return the PHASE-42 legal-retention review packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "non_evidence_legal_retention_review_packet_template",
        "template_only": True,
        "shells_out": False,
        "uses_or_records_credentials": False,
        "authenticates_real_reviewer": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "tsa_verification_claimed": False,
        "retention_enforcement_claimed": False,
        "manual_review_claimed": False,
        "ledger_score_claimed": False,
        "claimable_bhs_100": False,
        "max_packet_age_days": MAX_PACKET_AGE_DAYS,
        "accepted_packet_evidence_statuses": sorted(
            ACCEPTED_PACKET_EVIDENCE_STATUSES
        ),
        "required_sections": list(REQUIRED_SECTIONS),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_artifact_statuses_by_section": {
            section: sorted(statuses)
            for section, statuses in SECTION_ALLOWED_REAL_STATUSES.items()
        },
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": list(REVIEW_PACKET_BLOCKERS),
    }


def load_phase42_legal_retention_review_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-42 review packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase42_legal_retention_review_packet(payload, **kwargs)


def validate_phase42_legal_retention_review_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-42 review packet template or supplied packet shape.

    A valid template result only proves that placeholder slots and guardrails
    exist. A valid supplied packet proves only local shape and consistency; it
    still cannot authenticate TSA, legal, retention, manual-review, aggregate,
    or ledger artifacts.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            review_packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-42 review packet must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []

    _validate_top_level(
        payload,
        expected_bhk_version=expected_bhk_version,
        missing=missing,
        rejected=rejected,
    )

    template_only = payload.get("template_only") is True
    real_packet_mode = payload.get("template_only") is False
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
            real_packet_mode=real_packet_mode,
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

    if real_packet_mode:
        _validate_real_top_level(
            payload,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_real_section_consistency(
            payload,
            sections,
            implementer_id=implementer_id,
            rejected=rejected,
        )

    _reject_recursive_overclaims(
        payload,
        template_only=template_only,
        real_packet_mode=real_packet_mode,
        rejected=rejected,
    )
    _reject_secret_fields(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        review_packet_shape_valid=real_packet_mode and not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase42_legal_retention_review_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed PHASE-42 artifacts exist."""

    return list(REVIEW_PACKET_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    expected_bhk_version: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    template_only = payload.get("template_only") is True
    real_packet_mode = payload.get("template_only") is False
    if template_only and _is_blank(payload.get("template_notice")):
        missing.append("template_notice")

    if template_only:
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != "template_non_evidence":
            rejected.append("evidence_status must be template_non_evidence")
    elif real_packet_mode:
        if payload.get("artifact_type") != REAL_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {REAL_ARTIFACT_TYPE}")
        if payload.get("schema_version") != REAL_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {REAL_SCHEMA_VERSION}")
        if payload.get("evidence_status") not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
            rejected.append(
                "evidence_status must be external_review_packet_shape_only "
                "or synthetic_review_packet_shape_only"
            )
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied review packets")
    else:
        rejected.append(
            "template_only must be true for templates or false for supplied packets"
        )

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")


def _validate_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    real_packet_mode: bool,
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
                    f"sections.{section_name}.{ref_field} must be a placeholder, not evidence"
                )
    elif real_packet_mode:
        allowed_statuses = SECTION_ALLOWED_REAL_STATUSES[section_name]
        if status not in allowed_statuses:
            rejected.append(
                f"sections.{section_name}.status must be one of {sorted(allowed_statuses)}"
            )
        for ref_field in ("artifact_ref", "review_ref"):
            _validate_ref(
                f"sections.{section_name}.{ref_field}",
                section.get(ref_field),
                rejected=rejected,
            )

    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list required artifacts"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list acceptance checks"
        )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_GUARDRAIL_FIELDS:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in GUARDRAIL_FALSE_FIELDS:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in GUARDRAIL_SCORE_FIELDS:
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in GUARDRAIL_TRUE_FIELDS:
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
        rejected.append("environment must be production for PHASE-42 review packets")

    repository_revision = str(payload.get("repository_revision", "")).strip()
    reviewed_range = str(payload.get("reviewed_range", "")).strip()
    if repository_revision and not _is_full_sha(repository_revision):
        rejected.append("repository_revision must identify the current 40-char commit SHA")
    if current_commit_sha and repository_revision != current_commit_sha:
        rejected.append("repository_revision must match current_commit_sha")

    if reviewed_range and not _is_reviewed_range(reviewed_range):
        rejected.append("reviewed_range must be an explicit commit range")
    elif repository_revision and repository_revision not in reviewed_range:
        rejected.append("reviewed_range must bind repository_revision")
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append("reviewed_range must match current_commit_range")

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
    implementer_id: str,
    rejected: list[str],
) -> None:
    checked_at = _parse_timestamp(str(payload.get("freshness_checked_at", "")))
    repository_revision = str(payload.get("repository_revision", "")).strip()
    reviewed_range = str(payload.get("reviewed_range", "")).strip()

    _validate_tsa_approval(
        _mapping(sections.get("tsa_approval")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_rfc3161_roundtrip(
        _mapping(sections.get("rfc3161_roundtrip_verification")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_legal_hold_status(
        _mapping(sections.get("legal_hold_status")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_retention_policy_storage_proof(
        _mapping(sections.get("retention_policy_storage_proof")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_disposition_process(
        _mapping(sections.get("disposition_process")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_approval_evidence(
        _mapping(sections.get("approval_evidence")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_manual_review(
        _mapping(sections.get("manual_review")),
        repository_revision=repository_revision,
        reviewed_range=reviewed_range,
        implementer_id=implementer_id,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_current_repository_binding(
        _mapping(sections.get("current_repository_binding")),
        repository_revision=repository_revision,
        reviewed_range=reviewed_range,
        rejected=rejected,
    )
    _validate_ledger_aggregate_refs(
        _mapping(sections.get("ledger_aggregate_refs")),
        repository_revision=repository_revision,
        reviewed_range=reviewed_range,
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_tsa_approval(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    tsa_url = str(section.get("tsa_url", "")).strip()
    if not _is_https_url(tsa_url):
        rejected.append("sections.tsa_approval.tsa_url must be an HTTPS URL")
    if _is_local_url(tsa_url):
        rejected.append("sections.tsa_approval.tsa_url must not be localhost")
    if section.get("tsa_url_reviewed") is not True:
        rejected.append("sections.tsa_approval.tsa_url_reviewed must be true")
    profile = str(section.get("rfc3161_profile", "")).casefold()
    if "rfc3161" not in profile and "rfc-3161" not in profile:
        rejected.append("sections.tsa_approval.rfc3161_profile must name RFC3161")
    _reject_local_reference(
        "sections.tsa_approval.network_destination_ref",
        str(section.get("network_destination_ref", "")),
        rejected=rejected,
    )
    _validate_recent_field(
        "sections.tsa_approval.approved_at",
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
            rejected.append(
                f"sections.rfc3161_roundtrip_verification.{field} must be SHA-256"
            )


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
    if status == "active" and matter_ref in {"", "n/a", "none", "none-active"}:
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


def _validate_retention_policy_storage_proof(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("policy_reviewed") is not True:
        rejected.append(
            "sections.retention_policy_storage_proof.policy_reviewed must be true"
        )
    retention_class = str(section.get("retention_class", "")).strip()
    if retention_class not in ALLOWED_RETENTION_CLASSES:
        rejected.append(
            "sections.retention_policy_storage_proof.retention_class is not approved"
        )
    keep_days = _int_or_none(section.get("keep_days"))
    if keep_days is None or keep_days < 1:
        rejected.append(
            "sections.retention_policy_storage_proof.keep_days must be positive"
        )
    retention_policy = str(section.get("retention_policy", "")).strip()
    cnpg_policy = str(section.get("cnpg_retention_policy", "")).strip()
    if retention_policy and cnpg_policy and retention_policy != cnpg_policy:
        rejected.append(
            "sections.retention_policy_storage_proof.cnpg_retention_policy must match retention_policy"
        )
    if section.get("retention_lock_enabled") is not True:
        rejected.append(
            "sections.retention_policy_storage_proof.retention_lock_enabled must be true"
        )
    if section.get("object_versioning_enabled") is not True:
        rejected.append(
            "sections.retention_policy_storage_proof.object_versioning_enabled must be true"
        )
    retention_mode = str(section.get("retention_mode", "")).strip().casefold()
    if retention_mode not in ALLOWED_RETENTION_MODES:
        rejected.append(
            "sections.retention_policy_storage_proof.retention_mode is not approved"
        )
    if not _is_sha256_ref(str(section.get("storage_retention_proof_sha256", ""))):
        rejected.append(
            "sections.retention_policy_storage_proof.storage_retention_proof_sha256 must be SHA-256"
        )
    retention_until = _parse_timestamp(str(section.get("retention_until_at", "")))
    if not retention_until:
        rejected.append(
            "sections.retention_policy_storage_proof.retention_until_at must be ISO-8601"
        )
    elif checked_at and retention_until <= checked_at:
        rejected.append(
            "sections.retention_policy_storage_proof.retention_until_at must be after freshness_checked_at"
        )
    for field in ("policy_reviewed_at", "proof_reviewed_at"):
        _validate_recent_field(
            f"sections.retention_policy_storage_proof.{field}",
            str(section.get(field, "")),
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
    required_tokens = (
        "tsa",
        "timestamp",
        "legal",
        "retention",
        "storage",
        "disposition",
        "commit",
        "ledger",
    )
    if any(token not in scope for token in required_tokens):
        rejected.append(
            "sections.approval_evidence.scope must cover TSA, timestamp, legal hold, "
            "retention, storage, disposition, commit, and ledger refs"
        )


def _validate_manual_review(
    section: Mapping[str, Any],
    *,
    repository_revision: str,
    reviewed_range: str,
    implementer_id: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    if _is_placeholder_or_fake_reviewer_id(reviewer_id):
        rejected.append("sections.manual_review.reviewer_id must be a real reviewer")
    if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append("sections.manual_review.reviewer_id must differ from implementer_id")
    if section.get("reviewer_independent") is not True:
        rejected.append("sections.manual_review.reviewer_independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append("sections.manual_review.no_self_review must be true")
    separation = str(section.get("reviewer_separation", "")).strip()
    if separation not in ALLOWED_REVIEWER_SEPARATIONS:
        rejected.append(
            "sections.manual_review.reviewer_separation must be different-model, "
            "different-platform, or human-independent-reviewer"
        )
    reviewed_commit = str(section.get("reviewed_commit", "")).strip()
    if not _is_full_sha(reviewed_commit):
        rejected.append("sections.manual_review.reviewed_commit must be a 40-char SHA")
    if repository_revision and reviewed_commit != repository_revision:
        rejected.append("sections.manual_review.reviewed_commit must match repository_revision")
    section_range = str(section.get("reviewed_range", "")).strip()
    if reviewed_range and section_range != reviewed_range:
        rejected.append("sections.manual_review.reviewed_range must match reviewed_range")
    if section.get("blockers_acknowledged") is not True:
        rejected.append("sections.manual_review.blockers_acknowledged must be true")
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 20:
        rejected.append(
            "sections.manual_review.disproof_attempt_summary must summarize review attempts"
        )
    _validate_recent_field(
        "sections.manual_review.reviewed_at",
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
    if not _is_full_sha(current_commit):
        rejected.append(
            "sections.current_repository_binding.current_commit must be a 40-char SHA"
        )
    if repository_revision and current_commit != repository_revision:
        rejected.append(
            "sections.current_repository_binding.current_commit must match repository_revision"
        )
    section_range = str(section.get("reviewed_range", "")).strip()
    if reviewed_range and section_range != reviewed_range:
        rejected.append(
            "sections.current_repository_binding.reviewed_range must match reviewed_range"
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


def _validate_ledger_aggregate_refs(
    section: Mapping[str, Any],
    *,
    repository_revision: str,
    reviewed_range: str,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    current_commit = str(section.get("current_commit", "")).strip()
    if not _is_full_sha(current_commit):
        rejected.append("sections.ledger_aggregate_refs.current_commit must be a 40-char SHA")
    if repository_revision and current_commit != repository_revision:
        rejected.append(
            "sections.ledger_aggregate_refs.current_commit must match repository_revision"
        )
    section_range = str(section.get("reviewed_range", "")).strip()
    if reviewed_range and section_range != reviewed_range:
        rejected.append(
            "sections.ledger_aggregate_refs.reviewed_range must match reviewed_range"
        )
    if section.get("refs_bind_current_commit") is not True:
        rejected.append(
            "sections.ledger_aggregate_refs.refs_bind_current_commit must be true"
        )
    for field in ("aggregate_breakdown_sha256", "bhs_ledger_sha256"):
        if not _is_sha256_ref(str(section.get(field, ""))):
            rejected.append(f"sections.ledger_aggregate_refs.{field} must be SHA-256")
    _validate_recent_field(
        "sections.ledger_aggregate_refs.reviewed_at",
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
    if timestamp > checked_at + timedelta(minutes=5):
        rejected.append(f"{path} must not be after freshness_checked_at")
        return
    if checked_at - timestamp > timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-42 review packets")


def _validate_ref(path: str, value: Any, *, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder(text):
        rejected.append(f"{path} must reference a reviewed real artifact")
    if _looks_like_template_ref(text):
        rejected.append(f"{path} must not reference template evidence")


def _reject_recursive_overclaims(
    value: Any,
    *,
    template_only: bool,
    real_packet_mode: bool,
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
                "final_claimable",
                "legal_approval_claimed",
                "manual_review_claimed",
                "phase42_claimable_100",
                "production_or_live_evidence_claimed",
                "retention_enforcement_claimed",
                "tsa_verification_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if _is_score_key(lowered) and _int_or_none(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                lowered == "status"
                and str(nested).strip().casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not claim current evidence")
            if template_only and lowered.endswith("_ref") and isinstance(nested, str):
                nested_text = nested.strip()
                if nested_text and not _is_placeholder(nested_text):
                    rejected.append(f"{nested_path} must be a placeholder in a template")
            if real_packet_mode and isinstance(nested, str):
                nested_text = nested.strip()
                if _is_placeholder(nested_text):
                    rejected.append(
                        f"{nested_path} must not be a placeholder in supplied packets"
                    )
                if _looks_like_template_ref(nested_text):
                    rejected.append(f"{nested_path} must not reference template evidence")
                if _has_fake_or_placeholder_marker(nested_text):
                    rejected.append(
                        f"{nested_path} must not contain fake/sample/template markers"
                    )
            _reject_recursive_overclaims(
                nested,
                template_only=template_only,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                template_only=template_only,
                real_packet_mode=real_packet_mode,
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
    review_packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    current_binding = _mapping(sections.get("current_repository_binding"))
    ledger_refs = _mapping(sections.get("ledger_aggregate_refs"))
    return Phase42LegalRetentionReviewPacketResult(
        phase=PHASE_ID,
        scope="phase42_legal_retention_review_packet_validation",
        template_artifact_type=(
            TEMPLATE_ARTIFACT_TYPE
        ),
        real_artifact_type=(
            REAL_ARTIFACT_TYPE
        ),
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        real_schema_version=(
            REAL_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        review_packet_shape_valid=review_packet_shape_valid,
        shape_only_valid=review_packet_shape_valid,
        validated_sections=validated_sections,
        missing=missing,
        rejected=rejected,
        reviewed_commit_sha=str(current_binding.get("current_commit", "")),
        reviewed_commit_range=str(current_binding.get("reviewed_range", "")),
        aggregate_breakdown_ref=str(ledger_refs.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(ledger_refs.get("bhs_ledger_ref", "")),
        helper_claims_production_or_live_evidence=False,
        helper_claims_legal_approval=False,
        helper_claims_tsa_verification=False,
        helper_claims_retention_enforcement=False,
        helper_claims_manual_review=False,
        helper_claims_ledger_score=False,
        official_bhs_score=0,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=list(REVIEW_PACKET_BLOCKERS),
    ).to_dict()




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
    if isinstance(value, list | tuple | set):
        return not value
    return False


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    return len(stripped) == 40 and all(char in "0123456789abcdefABCDEF" for char in stripped)


def _is_reviewed_range(value: str) -> bool:
    stripped = value.strip()
    return not _is_placeholder(stripped) and (".." in stripped or "..." in stripped)


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(char in "0123456789abcdefABCDEF" for char in stripped)


def _is_https_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _is_local_url(value: str) -> bool:
    return _is_local_host(urlparse(value).hostname or "")


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _looks_like_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        "docs/evidence-templates" in lowered
        or ".template.json" in lowered
        or lowered.startswith("template://")
        or lowered == "template_non_evidence"
    )


def _has_fake_or_placeholder_marker(value: str) -> bool:
    lowered = value.casefold()
    return any(marker in lowered for marker in FAKE_OR_PLACEHOLDER_MARKERS)


def _is_score_key(key: str) -> bool:
    return key in {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase42_bhs_score",
        "phase42_score_claimed",
        "production_live_score",
    } or key.endswith("_score")


def _is_placeholder_or_fake_reviewer_id(value: str) -> bool:
    lowered = value.strip().casefold()
    if not lowered:
        return True
    if _is_placeholder(value):
        return True
    if lowered in BLOCKED_REVIEWER_IDS:
        return True
    return lowered.startswith("fake-") or "placeholder" in lowered or "example" in lowered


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
