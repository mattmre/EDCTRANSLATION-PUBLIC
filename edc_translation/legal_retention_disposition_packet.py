"""PHASE-42 legal retention/disposition packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-42 legal retention/disposition packets. It does not call a TSA, verify
RFC3161 tokens, authenticate legal authority, enforce retention, read
credentials, mutate ledgers, update aggregate scorecards, or make BHS 100
claimable.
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
    "phase42_legal_retention_disposition_packet_template"
)
REAL_ARTIFACT_TYPE = "phase42_legal_retention_disposition_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase42.legal_retention_disposition_packet_template.v1"
)
REAL_SCHEMA_VERSION = "phase42.legal_retention_disposition_packet.v1"
MAX_PACKET_AGE_DAYS = 30

ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_disposition_packet_shape_only",
        "local_disposition_packet_shape_only",
        "synthetic_disposition_packet_shape_only",
    }
)
ALLOWED_ENVIRONMENTS = frozenset(
    {"external-review", "local-review", "synthetic-review"}
)

REQUIRED_SECTIONS = (
    "tsa_rfc3161_refs",
    "legal_hold_status",
    "retention_policy_proof",
    "storage_proof",
    "disposition_process_proof",
    "approval_evidence",
    "current_commit_range_refs",
    "ledger_aggregate_refs",
    "independent_manual_review",
    "retention_refs",
    "source_tier_refs",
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
    "summary",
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
    "tsa_rfc3161_refs": (
        "tsa_url",
        "tsa_url_reviewed",
        "tsa_endpoint_approval_ref",
        "rfc3161_policy_ref",
        "rfc3161_profile",
        "tsa_certificate_chain_ref",
        "network_destination_ref",
        "request_artifact_sha256",
        "response_artifact_sha256",
        "message_digest_sha256",
        "timestamp_token_sha256",
        "verification_artifact_sha256",
        "verification_result",
        "verification_command_ref",
        "nonce_ref",
        "timestamped_at",
        "verified_at",
        "legal_review_ref",
        "security_review_ref",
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
    "retention_policy_proof": (
        "policy_ref",
        "retention_policy",
        "retention_period",
        "retention_class",
        "keep_days",
        "cnpg_retention_policy",
        "policy_approval_ref",
        "evidence_retention_table_ref",
        "retention_policy_proof_ref",
        "retention_policy_proof_sha256",
        "policy_reviewed",
        "reviewed_at",
        "reviewed_by",
    ),
    "storage_proof": (
        "storage_backend_ref",
        "storage_retention_policy_ref",
        "storage_retention_proof_ref",
        "storage_retention_proof_sha256",
        "retention_lock_enabled",
        "retention_mode",
        "retention_until_at",
        "object_versioning_enabled",
        "immutability_review_ref",
        "reviewed_at",
        "reviewed_by",
    ),
    "disposition_process_proof": (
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
    "current_commit_range_refs": (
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
        "strict_bhs_run_ref",
        "refs_bind_current_commit",
        "reviewed_at",
    ),
    "independent_manual_review": (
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
    "retention_refs": (
        "retention_policy_ref",
        "retention_mapping_ref",
        "retention_class",
        "retention_table_ref",
        "retention_register_ref",
        "retained_artifact_index_ref",
        "retained_artifact_index_sha256",
        "reviewed_at",
        "reviewed_by",
    ),
    "source_tier_refs": (
        "source_tier",
        "source_tier_ref",
        "source_tier_policy_ref",
        "source_tier_review_ref",
        "source_tier_mapping_ref",
        "source_tier_artifact_sha256",
        "source_tier_reviewed",
        "reviewer_id",
        "reviewed_at",
    ),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)

SECTION_ALLOWED_REAL_STATUSES = {
    "tsa_rfc3161_refs": frozenset(
        {"reviewed-approved", "verified-reviewed"}
    ),
    "legal_hold_status": frozenset(
        {"active-reviewed", "inactive-reviewed", "reviewed-none-active"}
    ),
    "retention_policy_proof": frozenset(
        {"approved-with-conditions", "reviewed-approved"}
    ),
    "storage_proof": frozenset(
        {"retention-enforced-reviewed", "reviewed-approved"}
    ),
    "disposition_process_proof": frozenset(
        {"manual-reviewed", "reviewed-approved"}
    ),
    "approval_evidence": frozenset(
        {"approved-with-conditions", "reviewed-approved"}
    ),
    "current_commit_range_refs": frozenset({"reviewed-approved"}),
    "ledger_aggregate_refs": frozenset(
        {"manual-reviewed", "reviewed-approved"}
    ),
    "independent_manual_review": frozenset({"manual-reviewed"}),
    "retention_refs": frozenset({"reviewed-approved"}),
    "source_tier_refs": frozenset({"reviewed-approved"}),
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
        "verified",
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
ALLOWED_SOURCE_TIERS = frozenset(
    {
        "authoritative-spec",
        "internal-policy",
        "operator-review-record",
        "peer-reviewed",
        "vendor-doc",
    }
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "fake",
        "fake-reviewer",
        "independent-reviewer",
        "reviewer",
        "self",
        "tbd",
        "todo",
        "unknown",
    }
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
    "requires_real_legal_tsa_retention_evidence",
    "reject_template_as_evidence",
    "shape_only_validation",
)
REQUIRED_GUARDRAIL_FIELDS = (
    *GUARDRAIL_FALSE_FIELDS,
    *GUARDRAIL_SCORE_FIELDS,
    *GUARDRAIL_TRUE_FIELDS,
)
REQUIRED_SUMMARY_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "claim_basis",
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
        "privatekey",
        "plaintext_secret",
        "private_key",
        "refresh_token",
        "secret",
        "secret_value",
        "apikey",
        "authkey",
        "accesskey",
    }
)
SECRET_SAFE_KEYS = frozenset({"contains_secret_values"})

FORBIDDEN_REAL_TEXT_MARKERS = frozenset(
    {
        "bhs100",
        "claimable 100",
        "claimable bhs 100",
        "claimable_100",
        "dummy",
        "fake",
        "mock",
        "placeholder",
        "pending",
        "sample",
        "score100",
        "template",
        "tbd",
        "todo",
    }
)
FORBIDDEN_PLACEHOLDER_TOKENS = frozenset({"n/a", "pending", "tbd", "todo"})

DISPOSITION_PACKET_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-42.",
    "Reviewed production TSA/RFC3161 approval and timestamp artifacts must be attached.",
    "Reviewed legal-hold status must be attached for the evidence scope.",
    "Approved retention policy proof must be attached.",
    "Reviewed storage retention proof must be attached.",
    "Reviewed disposition process proof with hold-release checks must be attached.",
    "Legal, security, and operator approval artifacts must be attached.",
    "Current commit and reviewed range refs must bind the packet.",
    "Current aggregate breakdown and BHS ledger refs must bind the same revision.",
    "Independent manual review must bind the current commit and reviewed range.",
    "Retention refs and source-tier refs must be reviewed and current.",
    "Local shape validation cannot raise official or production/live BHS to 100.",
    *BHS_100_BLOCKERS,
)


@dataclass(frozen=True)
class Phase42LegalRetentionDispositionPacketResult:
    """Structured result for PHASE-42 disposition packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    real_artifact_type: str
    template_schema_version: str
    real_schema_version: str
    template_shape_valid: bool
    disposition_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    missing: list[str]
    rejected: list[str]
    reviewed_commit_sha: str
    reviewed_commit_range: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    source_tier: str
    retention_policy_ref: str
    helper_claims_production_or_live_evidence: bool
    helper_claims_legal_approval: bool
    helper_claims_tsa_verification: bool
    helper_claims_retention_enforcement: bool
    helper_claims_manual_review: bool
    helper_claims_ledger_score: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase42_legal_retention_disposition_packet_contract() -> dict[str, Any]:
    """Return the PHASE-42 legal retention/disposition packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "non_evidence_legal_retention_disposition_packet_template",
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
        "official_bhs_score": 0,
        "claimable_100": False,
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
        "remaining_blockers_for_bhs_100": list(DISPOSITION_PACKET_BLOCKERS),
    }


def load_phase42_legal_retention_disposition_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-42 disposition packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase42_legal_retention_disposition_packet(payload, **kwargs)


def validate_phase42_legal_retention_disposition_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-42 disposition packet template or supplied packet shape.

    A valid template result only proves placeholder slots and guardrails exist.
    A valid supplied packet proves only local shape and consistency; it still
    cannot authenticate TSA, legal, retention, manual-review, aggregate,
    ledger, retention-ref, or source-tier artifacts.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            disposition_packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-42 disposition packet must be a JSON object"],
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

    _validate_summary(_mapping(payload.get("summary")), missing=missing, rejected=rejected)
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
        disposition_packet_shape_valid=(
            real_packet_mode and not missing and not rejected
        ),
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase42_legal_retention_disposition_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed PHASE-42 artifacts exist."""

    return list(DISPOSITION_PACKET_BLOCKERS)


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
                "evidence_status must be external_disposition_packet_shape_only, "
                "local_disposition_packet_shape_only, or "
                "synthetic_disposition_packet_shape_only"
            )
        if "template_notice" in payload:
            rejected.append(
                "template_notice is not allowed in supplied disposition packets"
            )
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


def _validate_summary(
    summary: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_SUMMARY_FIELDS:
        if field not in summary:
            missing.append(f"summary.{field}")
    if summary.get("official_bhs_score") != 0:
        rejected.append("summary.official_bhs_score must remain 0")
    if summary.get("claimable_100") is not False:
        rejected.append("summary.claimable_100 must be false")
    if summary.get("claimable_bhs_100") is not False:
        rejected.append("summary.claimable_bhs_100 must be false")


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
        if guardrails.get(field) != 0:
            rejected.append(f"claimability_guardrails.{field} must be 0")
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
    if payload.get("environment") not in ALLOWED_ENVIRONMENTS:
        rejected.append(
            "environment must be local-review, external-review, or synthetic-review"
        )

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

    _validate_tsa_rfc3161_refs(
        _mapping(sections.get("tsa_rfc3161_refs")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_legal_hold_status(
        _mapping(sections.get("legal_hold_status")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_retention_policy_proof(
        _mapping(sections.get("retention_policy_proof")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_storage_proof(
        _mapping(sections.get("storage_proof")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_disposition_process_proof(
        _mapping(sections.get("disposition_process_proof")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_approval_evidence(
        _mapping(sections.get("approval_evidence")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_current_commit_range_refs(
        _mapping(sections.get("current_commit_range_refs")),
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
    _validate_independent_manual_review(
        _mapping(sections.get("independent_manual_review")),
        repository_revision=repository_revision,
        reviewed_range=reviewed_range,
        implementer_id=implementer_id,
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_retention_refs(
        _mapping(sections.get("retention_refs")),
        _mapping(sections.get("retention_policy_proof")),
        checked_at=checked_at,
        rejected=rejected,
    )
    _validate_source_tier_refs(
        _mapping(sections.get("source_tier_refs")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_tsa_rfc3161_refs(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    tsa_url = str(section.get("tsa_url", "")).strip()
    if not _is_https_url(tsa_url):
        rejected.append("sections.tsa_rfc3161_refs.tsa_url must be an HTTPS URL")
    if _is_local_url(tsa_url):
        rejected.append("sections.tsa_rfc3161_refs.tsa_url must not be localhost")
    if section.get("tsa_url_reviewed") is not True:
        rejected.append("sections.tsa_rfc3161_refs.tsa_url_reviewed must be true")
    profile = str(section.get("rfc3161_profile", "")).casefold()
    if not any(token in profile for token in ("rfc3161", "rfc-3161", "rfc 3161")):
        rejected.append("sections.tsa_rfc3161_refs.rfc3161_profile must name RFC3161")
    if section.get("verification_result") != "verified":
        rejected.append(
            "sections.tsa_rfc3161_refs.verification_result must be verified"
        )
    _reject_local_reference(
        "sections.tsa_rfc3161_refs.network_destination_ref",
        str(section.get("network_destination_ref", "")),
        rejected=rejected,
    )
    for field in (
        "request_artifact_sha256",
        "response_artifact_sha256",
        "message_digest_sha256",
        "timestamp_token_sha256",
        "verification_artifact_sha256",
    ):
        if not _is_sha256_ref(str(section.get(field, ""))):
            rejected.append(f"sections.tsa_rfc3161_refs.{field} must be SHA-256")
    timestamped = _validate_recent_field(
        "sections.tsa_rfc3161_refs.timestamped_at",
        str(section.get("timestamped_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )
    verified = _validate_recent_field(
        "sections.tsa_rfc3161_refs.verified_at",
        str(section.get("verified_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )
    if timestamped and verified and verified < timestamped:
        rejected.append("sections.tsa_rfc3161_refs.verified_at must be >= timestamped_at")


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


def _validate_retention_policy_proof(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("policy_reviewed") is not True:
        rejected.append("sections.retention_policy_proof.policy_reviewed must be true")
    retention_class = str(section.get("retention_class", "")).strip()
    if retention_class not in ALLOWED_RETENTION_CLASSES:
        rejected.append("sections.retention_policy_proof.retention_class is not approved")
    keep_days = _int_or_none(section.get("keep_days"))
    if keep_days is None or keep_days < 1:
        rejected.append("sections.retention_policy_proof.keep_days must be positive")
    retention_policy = str(section.get("retention_policy", "")).strip()
    cnpg_policy = str(section.get("cnpg_retention_policy", "")).strip()
    if retention_policy and cnpg_policy and retention_policy != cnpg_policy:
        rejected.append(
            "sections.retention_policy_proof.cnpg_retention_policy must match retention_policy"
        )
    if not _is_sha256_ref(str(section.get("retention_policy_proof_sha256", ""))):
        rejected.append(
            "sections.retention_policy_proof.retention_policy_proof_sha256 must be SHA-256"
        )
    _validate_recent_field(
        "sections.retention_policy_proof.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_storage_proof(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("retention_lock_enabled") is not True:
        rejected.append("sections.storage_proof.retention_lock_enabled must be true")
    if section.get("object_versioning_enabled") is not True:
        rejected.append("sections.storage_proof.object_versioning_enabled must be true")
    retention_mode = str(section.get("retention_mode", "")).strip().casefold()
    if retention_mode not in ALLOWED_RETENTION_MODES:
        rejected.append("sections.storage_proof.retention_mode is not approved")
    if not _is_sha256_ref(str(section.get("storage_retention_proof_sha256", ""))):
        rejected.append(
            "sections.storage_proof.storage_retention_proof_sha256 must be SHA-256"
        )
    retention_until = _parse_timestamp(str(section.get("retention_until_at", "")))
    if not retention_until:
        rejected.append("sections.storage_proof.retention_until_at must be ISO-8601")
    elif checked_at and retention_until <= checked_at:
        rejected.append(
            "sections.storage_proof.retention_until_at must be after freshness_checked_at"
        )
    _validate_recent_field(
        "sections.storage_proof.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_disposition_process_proof(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    if section.get("disposition_reviewed") is not True:
        rejected.append(
            "sections.disposition_process_proof.disposition_reviewed must be true"
        )
    if not _is_sha256_ref(str(section.get("disposition_process_sha256", ""))):
        rejected.append(
            "sections.disposition_process_proof.disposition_process_sha256 must be SHA-256"
        )
    _validate_recent_field(
        "sections.disposition_process_proof.reviewed_at",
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
        "rfc3161",
        "legal",
        "retention",
        "storage",
        "disposition",
        "commit",
        "ledger",
        "source-tier",
    )
    if any(token not in scope for token in required_tokens):
        rejected.append(
            "sections.approval_evidence.scope must cover TSA, RFC3161, legal hold, "
            "retention, storage, disposition, commit, ledger, and source-tier refs"
        )


def _validate_current_commit_range_refs(
    section: Mapping[str, Any],
    *,
    repository_revision: str,
    reviewed_range: str,
    rejected: list[str],
) -> None:
    current_commit = str(section.get("current_commit", "")).strip()
    if not _is_full_sha(current_commit):
        rejected.append(
            "sections.current_commit_range_refs.current_commit must be a 40-char SHA"
        )
    if repository_revision and current_commit != repository_revision:
        rejected.append(
            "sections.current_commit_range_refs.current_commit must match repository_revision"
        )
    section_range = str(section.get("reviewed_range", "")).strip()
    if reviewed_range and section_range != reviewed_range:
        rejected.append(
            "sections.current_commit_range_refs.reviewed_range must match reviewed_range"
        )
    if current_commit and section_range and current_commit not in section_range:
        rejected.append(
            "sections.current_commit_range_refs.reviewed_range must bind current_commit"
        )
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_commit_range_refs.range_includes_current_commit must be true"
        )
    if not _is_sha256_ref(str(section.get("evidence_bundle_sha256", ""))):
        rejected.append(
            "sections.current_commit_range_refs.evidence_bundle_sha256 must be SHA-256"
        )
    _reject_local_reference(
        "sections.current_commit_range_refs.repository_remote_ref",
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


def _validate_independent_manual_review(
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
        rejected.append(
            "sections.independent_manual_review.reviewer_id must be a real reviewer"
        )
    if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append(
            "sections.independent_manual_review.reviewer_id must differ from implementer_id"
        )
    if section.get("reviewer_independent") is not True:
        rejected.append(
            "sections.independent_manual_review.reviewer_independent must be true"
        )
    if section.get("no_self_review") is not True:
        rejected.append("sections.independent_manual_review.no_self_review must be true")
    separation = str(section.get("reviewer_separation", "")).strip()
    if separation not in ALLOWED_REVIEWER_SEPARATIONS:
        rejected.append(
            "sections.independent_manual_review.reviewer_separation must be "
            "different-model, different-platform, or human-independent-reviewer"
        )
    reviewed_commit = str(section.get("reviewed_commit", "")).strip()
    if not _is_full_sha(reviewed_commit):
        rejected.append(
            "sections.independent_manual_review.reviewed_commit must be a 40-char SHA"
        )
    if repository_revision and reviewed_commit != repository_revision:
        rejected.append(
            "sections.independent_manual_review.reviewed_commit must match repository_revision"
        )
    section_range = str(section.get("reviewed_range", "")).strip()
    if reviewed_range and section_range != reviewed_range:
        rejected.append(
            "sections.independent_manual_review.reviewed_range must match reviewed_range"
        )
    if section.get("blockers_acknowledged") is not True:
        rejected.append(
            "sections.independent_manual_review.blockers_acknowledged must be true"
        )
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 20:
        rejected.append(
            "sections.independent_manual_review.disproof_attempt_summary must summarize review attempts"
        )
    _validate_recent_field(
        "sections.independent_manual_review.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_retention_refs(
    section: Mapping[str, Any],
    retention_policy_section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    retention_class = str(section.get("retention_class", "")).strip()
    if retention_class not in ALLOWED_RETENTION_CLASSES:
        rejected.append("sections.retention_refs.retention_class is not approved")
    policy_ref = str(section.get("retention_policy_ref", "")).strip()
    expected_policy_ref = str(retention_policy_section.get("policy_ref", "")).strip()
    if expected_policy_ref and policy_ref != expected_policy_ref:
        rejected.append(
            "sections.retention_refs.retention_policy_ref must match retention_policy_proof.policy_ref"
        )
    expected_class = str(retention_policy_section.get("retention_class", "")).strip()
    if expected_class and retention_class != expected_class:
        rejected.append(
            "sections.retention_refs.retention_class must match retention_policy_proof.retention_class"
        )
    if not _is_sha256_ref(str(section.get("retained_artifact_index_sha256", ""))):
        rejected.append(
            "sections.retention_refs.retained_artifact_index_sha256 must be SHA-256"
        )
    _validate_recent_field(
        "sections.retention_refs.reviewed_at",
        str(section.get("reviewed_at", "")),
        checked_at=checked_at,
        rejected=rejected,
    )


def _validate_source_tier_refs(
    section: Mapping[str, Any],
    *,
    checked_at: datetime | None,
    rejected: list[str],
) -> None:
    source_tier = str(section.get("source_tier", "")).strip()
    if source_tier not in ALLOWED_SOURCE_TIERS:
        rejected.append("sections.source_tier_refs.source_tier is not approved")
    if section.get("source_tier_reviewed") is not True:
        rejected.append("sections.source_tier_refs.source_tier_reviewed must be true")
    if not _is_sha256_ref(str(section.get("source_tier_artifact_sha256", ""))):
        rejected.append(
            "sections.source_tier_refs.source_tier_artifact_sha256 must be SHA-256"
        )
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    if _is_placeholder_or_fake_reviewer_id(reviewer_id):
        rejected.append("sections.source_tier_refs.reviewer_id must be a real reviewer")
    _validate_recent_field(
        "sections.source_tier_refs.reviewed_at",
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
        rejected.append(f"{path} is stale for PHASE-42 disposition packets")


def _validate_ref(path: str, value: Any, *, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder(text):
        rejected.append(f"{path} must reference a reviewed real artifact")
    if _looks_like_template_ref(text):
        rejected.append(f"{path} must not reference template evidence")
    if _is_forbidden_placeholder_token(text):
        rejected.append(f"{path} must not be placeholder, TBD, or pending")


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
                if _has_forbidden_real_text_marker(nested_text):
                    rejected.append(
                        f"{nested_path} must not contain fake/template/TBD/claimable markers"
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
            rejected.append(f"{name} must be HTTPS for reviewed evidence")
        if _is_local_host(parsed.hostname or ""):
            rejected.append(f"{name} must not reference localhost")


def _result(
    *,
    template_shape_valid: bool,
    disposition_packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    current_binding = _mapping(sections.get("current_commit_range_refs"))
    ledger_refs = _mapping(sections.get("ledger_aggregate_refs"))
    source_refs = _mapping(sections.get("source_tier_refs"))
    retention_refs = _mapping(sections.get("retention_refs"))
    summary = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "claim_basis": (
            "shape-only local validation; real legal, TSA, retention, storage, "
            "disposition, manual review, ledger, and source-tier evidence is still required"
        ),
    }
    return Phase42LegalRetentionDispositionPacketResult(
        phase=PHASE_ID,
        scope="phase42_legal_retention_disposition_packet_validation",
        template_artifact_type=(
            TEMPLATE_ARTIFACT_TYPE
        ),
        real_artifact_type=REAL_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        real_schema_version=(
            REAL_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        disposition_packet_shape_valid=disposition_packet_shape_valid,
        shape_only_valid=disposition_packet_shape_valid,
        validated_sections=validated_sections,
        missing=missing,
        rejected=rejected,
        reviewed_commit_sha=str(current_binding.get("current_commit", "")),
        reviewed_commit_range=str(current_binding.get("reviewed_range", "")),
        aggregate_breakdown_ref=str(ledger_refs.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(ledger_refs.get("bhs_ledger_ref", "")),
        source_tier=str(source_refs.get("source_tier", "")),
        retention_policy_ref=str(retention_refs.get("retention_policy_ref", "")),
        helper_claims_production_or_live_evidence=False,
        helper_claims_legal_approval=False,
        helper_claims_tsa_verification=False,
        helper_claims_retention_enforcement=False,
        helper_claims_manual_review=False,
        helper_claims_ledger_score=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        summary=summary,
        remaining_blockers_for_bhs_100=list(DISPOSITION_PACKET_BLOCKERS),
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
    if isinstance(value, (list, tuple, set)):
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
    return len(stripped) == 40 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_reviewed_range(value: str) -> bool:
    stripped = value.strip()
    return not _is_placeholder(stripped) and (".." in stripped or "..." in stripped)


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_forbidden_placeholder_token(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in FORBIDDEN_PLACEHOLDER_TOKENS


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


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


def _has_forbidden_real_text_marker(value: str) -> bool:
    lowered = value.casefold()
    return any(marker in lowered for marker in FORBIDDEN_REAL_TEXT_MARKERS)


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
    return lowered.startswith("fake-") or "placeholder" in lowered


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
