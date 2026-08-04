"""PHASE-26 external provider current-HEAD smoke closure validation.

This module validates a local JSON packet shape for PHASE-26 external-provider
smoke gate closure evidence. It is intentionally fail-closed and nonclaiming:
it does not dereference evidence refs, inspect secret stores, authenticate
reviewers, run provider smoke, verify legal authority, update shared BHS
artifacts, or raise official BHS.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, TypeGuard
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-26"
TEMPLATE_ARTIFACT_TYPE = (
    "phase26_external_provider_current_head_smoke_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase26_external_provider_current_head_smoke_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase26.external_provider_current_head_smoke_closure_"
    "acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase26.external_provider_current_head_smoke_closure_acceptance_packet.v1"
)

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "shape_only_not_official"
CURRENT_PHASE26_SCORE_CONTEXT = 82

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "credential_secret_refs",
    "legal_residency_baa_approval",
    "zero_retention_no_training_terms",
    "no_phi_corpus",
    "reviewed_live_smoke_evidence",
    "current_commit_binding",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval_refs",
    "freshness_policy",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "current_commit_ref",
    "reviewed_range_ref",
    "acceptance_scope",
    "binding_status",
)
REQUIRED_CREDENTIAL_FIELDS = (
    "status",
    "provider_id",
    "provider_contract_ref",
    "provider_contract_sha256",
    "secret_manager_ref",
    "secret_manager_sha256",
    "credential_reference_name",
    "credential_scope_ref",
    "credential_scope_sha256",
    "credential_rotation_policy_ref",
    "credential_rotation_policy_sha256",
    "secret_scan_ref",
    "secret_scan_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "credentials_are_secret_managed",
    "no_plaintext_secret_values",
    "plaintext_secret_observed",
)
REQUIRED_LEGAL_FIELDS = (
    "status",
    "legal_approval_ref",
    "legal_approval_sha256",
    "residency_approval_ref",
    "residency_approval_sha256",
    "baa_or_equivalent_ref",
    "baa_or_equivalent_sha256",
    "data_processing_terms_ref",
    "data_processing_terms_sha256",
    "provider_region",
    "approved_residency_regions",
    "approval_scope",
    "approval_current_as_of",
    "current_head_sha",
    "reviewed_commit_range",
    "legal_approved",
    "residency_approved",
    "baa_or_equivalent_approved",
)
REQUIRED_ZERO_RETENTION_FIELDS = (
    "status",
    "zero_retention_terms_ref",
    "zero_retention_terms_sha256",
    "no_training_terms_ref",
    "no_training_terms_sha256",
    "provider_policy_ref",
    "provider_policy_sha256",
    "terms_current_as_of",
    "current_head_sha",
    "reviewed_commit_range",
    "zero_retention_enabled",
    "training_disabled",
    "data_used_for_training",
    "retention_window_hours",
    "provider_logs_disabled",
)
REQUIRED_CORPUS_FIELDS = (
    "status",
    "corpus_ref",
    "corpus_sha256",
    "corpus_card_ref",
    "corpus_card_sha256",
    "deidentification_review_ref",
    "deidentification_review_sha256",
    "corpus_classification",
    "corpus_approved_at",
    "current_head_sha",
    "reviewed_commit_range",
    "allowed_for_external_provider_smoke",
    "contains_phi",
    "contains_pii",
    "uses_real_customer_data",
)
REQUIRED_LIVE_SMOKE_FIELDS = (
    "status",
    "provider_id",
    "model_id",
    "smoke_result_ref",
    "smoke_result_sha256",
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "provider_status_ref",
    "provider_status_sha256",
    "request_response_binding_ref",
    "request_response_binding_sha256",
    "redaction_review_ref",
    "redaction_review_sha256",
    "reviewer_ref",
    "reviewer_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "executed_at",
    "live_request_executed",
    "mock_provider_used",
    "request_response_artifacts_reviewed",
    "corpus_bound_to_no_phi_review",
    "plaintext_secret_observed",
)
REQUIRED_COMMIT_FIELDS = (
    "status",
    "repository",
    "branch",
    "current_head_sha",
    "reviewed_commit_range",
    "current_commit_ref",
    "reviewed_range_ref",
    "git_status_ref",
    "git_status_sha256",
    "diffstat_ref",
    "diffstat_sha256",
    "branch_tip_checked_at",
    "range_head_matches_current_head",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_review_ref",
    "aggregate_review_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "phase26_ledger_entry_ref",
    "phase26_ledger_entry_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "reviewed_at",
    "refs_bind_current_commit",
    "aggregate_claims_claimable_100",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "branch_ref",
    "head_sha",
    "reviewed_commit_range",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "focused_pytest_ref",
    "focused_pytest_sha256",
    "ruff_check_ref",
    "ruff_check_sha256",
    "py_compile_ref",
    "py_compile_sha256",
    "json_validation_ref",
    "json_validation_sha256",
    "checks_bind_current_commit",
    "required_checks_passed",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "implementer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "approval_ref",
    "approval_sha256",
    "authority_current_as_of",
    "reviewed_at",
    "current_head_sha",
    "reviewed_commit_range",
    "independent",
    "no_self_review",
    "reviewer_accepts_shape_only",
    "reviewer_approves_official_bhs",
)
REQUIRED_FRESHNESS_FIELDS = (
    "generated_at",
    "max_artifact_age_hours",
    "max_review_age_hours",
    "oldest_provider_artifact_at",
    "newest_provider_artifact_at",
    "current_head_checked_at",
    "stale_after",
    "all_provider_refs_within_window",
    "all_review_refs_within_window",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "phase26_score_context",
    "claimable_100",
    "claimable_bhs_100",
    "phase26_bhs_100_claimed",
    "production_or_live_bhs_claimed",
    "helper_claims_secret_manager_authentication",
    "helper_claims_legal_approval_authentication",
    "helper_claims_live_smoke_success",
    "helper_verifies_artifact_existence",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "template_is_evidence",
    "external_provider_evidence_accepted_by_official_bhs",
    "independent_review_accepted",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "credential_secret_refs": REQUIRED_CREDENTIAL_FIELDS,
    "legal_residency_baa_approval": REQUIRED_LEGAL_FIELDS,
    "zero_retention_no_training_terms": REQUIRED_ZERO_RETENTION_FIELDS,
    "no_phi_corpus": REQUIRED_CORPUS_FIELDS,
    "reviewed_live_smoke_evidence": REQUIRED_LIVE_SMOKE_FIELDS,
    "current_commit_binding": REQUIRED_COMMIT_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "reviewer_approval_refs": REQUIRED_REVIEWER_FIELDS,
    "freshness_policy": REQUIRED_FRESHNESS_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

HEAD_RANGE_FIELDS_BY_SECTION = {
    "review_subject": ("current_head_sha", "reviewed_commit_range"),
    "credential_secret_refs": ("current_head_sha", "reviewed_commit_range"),
    "legal_residency_baa_approval": ("current_head_sha", "reviewed_commit_range"),
    "zero_retention_no_training_terms": (
        "current_head_sha",
        "reviewed_commit_range",
    ),
    "no_phi_corpus": ("current_head_sha", "reviewed_commit_range"),
    "reviewed_live_smoke_evidence": (
        "current_head_sha",
        "reviewed_commit_range",
    ),
    "current_commit_binding": ("current_head_sha", "reviewed_commit_range"),
    "aggregate_ledger_refs": ("current_head_sha", "reviewed_commit_range"),
    "pr_check_refs": ("head_sha", "reviewed_commit_range"),
    "reviewer_approval_refs": ("current_head_sha", "reviewed_commit_range"),
}

TIMESTAMP_FIELDS_BY_SECTION = {
    "review_subject": ("generated_at",),
    "legal_residency_baa_approval": ("approval_current_as_of",),
    "zero_retention_no_training_terms": ("terms_current_as_of",),
    "no_phi_corpus": ("corpus_approved_at",),
    "reviewed_live_smoke_evidence": ("executed_at",),
    "current_commit_binding": ("branch_tip_checked_at",),
    "aggregate_ledger_refs": ("reviewed_at",),
    "reviewer_approval_refs": ("authority_current_as_of", "reviewed_at"),
    "freshness_policy": (
        "generated_at",
        "oldest_provider_artifact_at",
        "newest_provider_artifact_at",
        "current_head_checked_at",
        "stale_after",
    ),
}

ACCEPTED_APPROVAL_SCOPES = frozenset(
    {
        "baa_or_equivalent",
        "data_processing_addendum",
        "jurisdictional_residency_approval",
    }
)
ACCEPTED_CORPUS_CLASSIFICATIONS = frozenset(
    {
        "approved_internal_non_phi",
        "approved_public_non_phi",
        "synthetic_non_phi",
    }
)
TEMPLATE_STATUSES = frozenset(
    {"template_required", "missing_real_evidence", "placeholder_non_evidence"}
)
PACKET_STATUSES = frozenset(
    {
        "current_head_range_bound_shape_only",
        "external_review_pending",
        "real_ref_supplied",
        "review_refs_supplied_shape_only",
        "shape_only_reviewed_with_blockers",
        "shape_ready_for_external_review",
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
        "live_validated",
        "ok",
        "passed",
        "production_validated",
        "ready",
        "ready_for_claim",
        "reviewed-approved",
        "reviewed-pass",
        "satisfied",
        "score-100",
        "score100",
        "score_100",
        "validated",
    }
)
STALE_STATUS_VALUES = frozenset({"expired", "outdated", "stale", "stale_data"})
MOCK_TOKENS = frozenset({"fake", "fixture", "mock", "sample", "stub"})
MOCK_PROVIDER_IDS = frozenset(
    {"fake", "fixture_provider", "mock", "mock_openai", "mock_provider"}
)
MOCK_MODEL_IDS = frozenset({"demo-model", "fixture-model", "mock-model"})
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "apikey",
        "auth_token",
        "authorization",
        "bearer_token",
        "client_secret",
        "cookie",
        "id_token",
        "password",
        "passwd",
        "private_key",
        "raw_secret",
        "refresh_token",
        "secret",
        "secret_key",
        "secret_value",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset(
    {
        "credential_reference_name",
        "credential_rotation_policy_ref",
        "credential_rotation_policy_sha256",
        "credential_scope_ref",
        "credential_scope_sha256",
        "credentials_are_secret_managed",
        "no_plaintext_secret_values",
        "plaintext_secret_observed",
        "secret_manager_ref",
        "secret_manager_sha256",
        "secret_scan_ref",
        "secret_scan_sha256",
    }
)
SECRET_VALUE_MARKERS = (
    "-----begin private key-----",
    "authorization: bearer ",
    "bearer ",
    "client_secret=",
    "ghp_",
    "password=",
    "sk-",
    "token=",
    "xoxb-",
)
PLACEHOLDER_MARKERS = ("<", ">", "placeholder", "replace-me", "tbd", "todo")
CLAIM_TEXT_MARKERS = (
    "100/100",
    "bhs 100 achieved",
    "claimable bhs 100",
    "claimable_100=true",
    "official bhs 100",
    "official_bhs_score=100",
    "production complete",
    "production validated",
    "score100",
    "score_100",
)
SHA256_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")
SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")

BHS_100_BLOCKERS = (
    "PHASE-26 current-HEAD smoke closure validation is local shape-only.",
    "Secret-managed credentials and secret-scan refs must be authenticated by "
    "the official review path without plaintext credential values.",
    "Legal, residency, BAA or equivalent, zero-retention, and no-training "
    "provider terms must be independently approved and current.",
    "No-PHI corpus approval and reviewed external-provider live-smoke request, "
    "response, transcript, redaction, and provider-status refs must be accepted.",
    "Aggregate, ledger, PR/check, current HEAD/range, and freshness refs must "
    "be accepted by the official BHS path.",
    "Independent reviewer identity, authority, independence, and no-self-review "
    "approval refs must be externally authenticated.",
    "This helper cannot claim production/live proof, official BHS movement, "
    "or BHS 100.",
)
REMAINING_BLOCKER_ACKS = (
    ("secret", "secret-managed credentials"),
    ("legal", "legal approval"),
    ("residency", "residency approval"),
    ("baa", "BAA or equivalent approval"),
    ("zero-retention", "zero-retention terms"),
    ("no-training", "no-training terms"),
    ("no-phi", "no-PHI corpus"),
    ("live-smoke", "reviewed live-smoke evidence"),
    ("aggregate", "aggregate refs"),
    ("ledger", "ledger refs"),
    ("pr", "PR/check refs"),
    ("check", "PR/check refs"),
    ("reviewer", "reviewer approval"),
    ("current head", "current HEAD binding"),
    ("stale", "stale-data rejection"),
    ("official bhs", "official BHS nonclaiming boundary"),
)


@dataclass(frozen=True)
class ExternalProviderCurrentHeadSmokeClosureAcceptancePacketResult:
    """Structured fail-closed result for PHASE-26 current-HEAD closure."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    current_head_smoke_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    provider_id: str
    provider_region: str
    secret_manager_ref: str
    no_phi_corpus_ref: str
    smoke_result_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    phase26_score_context: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_verifies_artifact_existence: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase26_external_provider_current_head_smoke_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-26 current-HEAD smoke closure packet contract."""

    return {
        "phase": PHASE_ID,
        "scope": "external_provider_current_head_smoke_closure_shape_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "requires_secret_managed_credentials": True,
        "requires_legal_residency_baa_or_equivalent_approval": True,
        "requires_zero_retention_and_no_training_terms": True,
        "requires_no_phi_corpus": True,
        "requires_reviewed_live_smoke_evidence": True,
        "requires_current_head_and_range": True,
        "requires_fresh_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_reviewer_approval": True,
        "rejects_templates_as_evidence": True,
        "rejects_placeholders": True,
        "rejects_stale_data": True,
        "rejects_secret_like_values": True,
        "rejects_mock_provider_or_smoke": True,
        "rejects_official_bhs_or_bhs100_overclaims": True,
        "runs_live_smoke": False,
        "dereferences_artifacts": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "phase26_score_context": CURRENT_PHASE26_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase26_external_provider_current_head_smoke_closure_acceptance_packet_blockers()
        ),
    }


def external_provider_current_head_smoke_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Alias for callers that prefer non-phase-prefixed helper names."""

    return (
        phase26_external_provider_current_head_smoke_closure_acceptance_packet_contract()
    )


def phase26_external_provider_current_head_smoke_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until real PHASE-26 closure evidence exists."""

    return list(BHS_100_BLOCKERS)


def external_provider_current_head_smoke_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return a fresh non-evidence PHASE-26 current-HEAD closure template."""

    return deepcopy(_TEMPLATE_PACKET)


def phase26_external_provider_current_head_smoke_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Alias for phase-prefixed callers."""

    return external_provider_current_head_smoke_closure_acceptance_packet_template()


def load_external_provider_current_head_smoke_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return (
        validate_external_provider_current_head_smoke_closure_acceptance_packet_template(
            payload
        )
    )


def validate_external_provider_current_head_smoke_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the PHASE-26 current-HEAD closure packet template."""

    return _validate(payload, mode="template")


def validate_external_provider_current_head_smoke_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-26 current-HEAD closure packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase26_external_provider_current_head_smoke_closure_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Return a compact nonclaiming summary for a supplied packet."""

    result = validate_external_provider_current_head_smoke_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_external_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "current_head_smoke_closure_refs_complete": result[
            "current_head_smoke_closure_refs_complete"
        ],
        "current_head_sha": result["current_head_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "provider_id": result["provider_id"],
        "smoke_result_ref": result["smoke_result_ref"],
        "aggregate_breakdown_ref": result["aggregate_breakdown_ref"],
        "bhs_ledger_ref": result["bhs_ledger_ref"],
        "pr_ref": result["pr_ref"],
        "reviewer_id": result["reviewer_id"],
        "official_bhs_score": 0,
        "phase26_score_context": CURRENT_PHASE26_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing_count": len(result["missing"]),
        "rejected_count": len(result["rejected"]),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str | None = None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase26_external_provider_current_head_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            refs_complete=False,
            missing=[],
            rejected=[
                "PHASE-26 current-HEAD smoke closure acceptance packet must "
                "be an object"
            ],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(
        _mapping(payload.get("brutal_honesty_kit")),
        missing=missing,
        rejected=rejected,
    )

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing=missing)
        if mode == "packet":
            _require_non_blank_fields(
                section,
                required_fields,
                section_name,
                missing=missing,
            )
            _validate_section_status(section, section_name, rejected)

    if mode == "packet":
        _validate_head_range_fields(
            sections,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_ref_and_digest_fields(sections, rejected=rejected)
        _validate_timestamp_fields(sections, rejected=rejected)
        _validate_credentials(_mapping(sections.get("credential_secret_refs")), rejected)
        _validate_legal(
            _mapping(sections.get("legal_residency_baa_approval")),
            rejected,
        )
        _validate_zero_retention(
            _mapping(sections.get("zero_retention_no_training_terms")),
            rejected,
        )
        _validate_no_phi(_mapping(sections.get("no_phi_corpus")), rejected)
        _validate_smoke(
            _mapping(sections.get("reviewed_live_smoke_evidence")),
            rejected,
        )
        _validate_current_commit_binding(
            _mapping(sections.get("current_commit_binding")),
            rejected,
        )
        _validate_aggregate(
            _mapping(sections.get("aggregate_ledger_refs")),
            rejected,
        )
        _validate_pr_checks(_mapping(sections.get("pr_check_refs")), rejected)
        _validate_reviewer(
            _mapping(sections.get("reviewer_approval_refs")),
            rejected,
            implementer_id=implementer_id,
        )
        _validate_freshness(sections, rejected=rejected)
        _validate_guardrails(
            _mapping(sections.get("claimability_guardrails")),
            rejected,
        )
        _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)
        _reject_recursive_placeholders(payload, rejected=rejected)
        _reject_secret_like_metadata(payload, rejected=rejected)
        _reject_recursive_overclaims(payload, rejected=rejected)
        _reject_claim_text(payload, rejected=rejected)

    refs_complete = (
        mode == "packet"
        and not missing
        and not rejected
        and _all_required_sections_complete(payload)
    )
    packet_shape_valid = mode == "packet" and refs_complete
    template_shape_valid = mode == "template" and not missing and not rejected

    return _result(
        payload=payload,
        scope=f"phase26_external_provider_current_head_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        refs_complete=refs_complete,
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing=missing)
    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append("template artifact_type is invalid")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append("template schema_version is invalid")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for template validation")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        if payload.get("phase_id") != PHASE_ID:
            rejected.append("phase_id must be PHASE-26")
        return

    if (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("schema_version") == TEMPLATE_SCHEMA_VERSION
        or payload.get("template_only") is True
    ):
        rejected.append(
            "PHASE-26 current-HEAD smoke closure template must not be used "
            "as evidence"
        )
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("packet artifact_type is invalid")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("packet schema_version is invalid")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-26")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
    if _is_claiming_status(payload.get("evidence_status")):
        rejected.append("evidence_status must not claim PHASE-26 completion")


def _validate_bhk(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(section, ("name", "version"), "brutal_honesty_kit", missing=missing)
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match Brutal Honesty Kit")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_section_status(
    section: Mapping[str, Any],
    section_name: str,
    rejected: list[str],
) -> None:
    if "status" not in section:
        return
    status = str(section.get("status", "")).strip().casefold()
    if status not in PACKET_STATUSES:
        rejected.append(f"{section_name}.status must be a nonclaiming packet status")
    if status in STALE_STATUS_VALUES:
        rejected.append(f"{section_name}.status must not mark data stale or expired")
    if status in CLAIMING_STATUSES:
        rejected.append(f"{section_name}.status must not claim passed/approved status")


def _validate_head_range_fields(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    for section_name, (head_field, range_field) in HEAD_RANGE_FIELDS_BY_SECTION.items():
        section = _mapping(sections.get(section_name))
        head_value = _text(section.get(head_field))
        range_value = _text(section.get(range_field))
        if head_value and not _is_git_sha(head_value):
            rejected.append(f"{section_name}.{head_field} must be a 40-char SHA")
        if range_value and ".." not in range_value:
            rejected.append(f"{section_name}.{range_field} must be <base>..<head>")
        if current_commit_sha and head_value != current_commit_sha:
            rejected.append(f"{section_name}.{head_field} does not match current HEAD")
        if current_commit_range and range_value != current_commit_range:
            rejected.append(
                f"{section_name}.{range_field} does not match reviewed range"
            )
        if current_commit_sha and range_value and _range_head(range_value) != head_value:
            rejected.append(f"{section_name}.{range_field} head does not match SHA")


def _validate_ref_and_digest_fields(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, section in sections.items():
        for field, value in section.items():
            path = f"{section_name}.{field}"
            if field.endswith("_sha256") and not _is_sha256(value):
                rejected.append(f"{path} must be SHA-256")
            if _is_reference_field(field):
                text = _text(value)
                reason = _disallowed_ref_reason(text)
                if reason:
                    rejected.append(f"{path} {reason}")
                elif not _has_ref_scheme(text):
                    rejected.append(f"{path} must be a structured evidence ref or URL")


def _validate_timestamp_fields(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, fields in TIMESTAMP_FIELDS_BY_SECTION.items():
        section = _mapping(sections.get(section_name))
        for field in fields:
            value = _text(section.get(field))
            if value and _parse_iso(value) is None:
                rejected.append(f"{section_name}.{field} must be ISO-8601")


def _validate_credentials(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true(section, "credentials_are_secret_managed", "credential_secret_refs", rejected)
    _require_true(section, "no_plaintext_secret_values", "credential_secret_refs", rejected)
    _require_false(section, "plaintext_secret_observed", "credential_secret_refs", rejected)


def _validate_legal(section: Mapping[str, Any], rejected: list[str]) -> None:
    _require_true(section, "legal_approved", "legal_residency_baa_approval", rejected)
    _require_true(
        section,
        "residency_approved",
        "legal_residency_baa_approval",
        rejected,
    )
    _require_true(
        section,
        "baa_or_equivalent_approved",
        "legal_residency_baa_approval",
        rejected,
    )
    regions = section.get("approved_residency_regions")
    if not _non_empty_string_list(regions):
        rejected.append(
            "legal_residency_baa_approval.approved_residency_regions "
            "must be non-empty"
        )
    elif _text(section.get("provider_region")) not in regions:
        rejected.append("legal_residency_baa_approval.provider_region must be approved")
    if section.get("approval_scope") not in ACCEPTED_APPROVAL_SCOPES:
        rejected.append(
            "legal_residency_baa_approval.approval_scope must be accepted"
        )


def _validate_zero_retention(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section_name = "zero_retention_no_training_terms"
    _require_true(section, "zero_retention_enabled", section_name, rejected)
    _require_true(section, "training_disabled", section_name, rejected)
    _require_true(section, "provider_logs_disabled", section_name, rejected)
    _require_false(section, "data_used_for_training", section_name, rejected)
    if section.get("retention_window_hours") != 0:
        rejected.append(f"{section_name}.retention_window_hours must be 0")


def _validate_no_phi(section: Mapping[str, Any], rejected: list[str]) -> None:
    section_name = "no_phi_corpus"
    if section.get("corpus_classification") not in ACCEPTED_CORPUS_CLASSIFICATIONS:
        rejected.append("no_phi_corpus.corpus_classification must be non-PHI")
    _require_true(section, "allowed_for_external_provider_smoke", section_name, rejected)
    _require_false(section, "contains_phi", section_name, rejected)
    _require_false(section, "contains_pii", section_name, rejected)
    _require_false(section, "uses_real_customer_data", section_name, rejected)


def _validate_smoke(section: Mapping[str, Any], rejected: list[str]) -> None:
    section_name = "reviewed_live_smoke_evidence"
    provider_id = _text(section.get("provider_id")).casefold()
    model_id = _text(section.get("model_id")).casefold()
    if provider_id in MOCK_PROVIDER_IDS or _contains_mock_token(provider_id):
        rejected.append(f"{section_name}.provider_id must not be mock/fake")
    if model_id in MOCK_MODEL_IDS or _contains_mock_token(model_id):
        rejected.append(f"{section_name}.model_id must not be mock/fixture")
    _require_true(section, "live_request_executed", section_name, rejected)
    _require_true(
        section,
        "request_response_artifacts_reviewed",
        section_name,
        rejected,
    )
    _require_true(section, "corpus_bound_to_no_phi_review", section_name, rejected)
    _require_false(section, "mock_provider_used", section_name, rejected)
    _require_false(section, "plaintext_secret_observed", section_name, rejected)


def _validate_current_commit_binding(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true(
        section,
        "range_head_matches_current_head",
        "current_commit_binding",
        rejected,
    )


def _validate_aggregate(section: Mapping[str, Any], rejected: list[str]) -> None:
    section_name = "aggregate_ledger_refs"
    _require_true(section, "refs_bind_current_commit", section_name, rejected)
    _require_false(section, "aggregate_claims_claimable_100", section_name, rejected)


def _validate_pr_checks(section: Mapping[str, Any], rejected: list[str]) -> None:
    pr_ref = _text(section.get("pr_ref"))
    if not pr_ref.startswith("https://github.com/"):
        rejected.append("pr_check_refs.pr_ref must be a GitHub PR URL")
    _require_true(section, "checks_bind_current_commit", "pr_check_refs", rejected)
    _require_true(section, "required_checks_passed", "pr_check_refs", rejected)


def _validate_reviewer(
    section: Mapping[str, Any],
    rejected: list[str],
    *,
    implementer_id: str | None,
) -> None:
    reviewer_id = _text(section.get("reviewer_id"))
    packet_implementer = _text(section.get("implementer_id"))
    if implementer_id and packet_implementer != implementer_id:
        rejected.append("reviewer_approval_refs.implementer_id does not match worker")
    if implementer_id and reviewer_id == implementer_id:
        rejected.append("reviewer_approval_refs.reviewer_id must not match worker")
    if reviewer_id and reviewer_id == packet_implementer:
        rejected.append("reviewer_approval_refs.reviewer_id must not self-review")
    _require_true(section, "independent", "reviewer_approval_refs", rejected)
    _require_true(section, "no_self_review", "reviewer_approval_refs", rejected)
    _require_true(
        section,
        "reviewer_accepts_shape_only",
        "reviewer_approval_refs",
        rejected,
    )
    _require_false(
        section,
        "reviewer_approves_official_bhs",
        "reviewer_approval_refs",
        rejected,
    )


def _validate_freshness(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    freshness = _mapping(sections.get("freshness_policy"))
    generated_at = _parse_iso(_text(freshness.get("generated_at")))
    stale_after = _parse_iso(_text(freshness.get("stale_after")))
    oldest_provider = _parse_iso(_text(freshness.get("oldest_provider_artifact_at")))
    newest_provider = _parse_iso(_text(freshness.get("newest_provider_artifact_at")))
    current_head_checked = _parse_iso(_text(freshness.get("current_head_checked_at")))
    artifact_hours = _positive_int(freshness.get("max_artifact_age_hours"))
    review_hours = _positive_int(freshness.get("max_review_age_hours"))

    if artifact_hours is None:
        rejected.append("freshness_policy.max_artifact_age_hours must be positive")
    if review_hours is None:
        rejected.append("freshness_policy.max_review_age_hours must be positive")
    if generated_at and stale_after and stale_after <= generated_at:
        rejected.append("freshness_policy.stale_after must be after generated_at")
    if oldest_provider and newest_provider and oldest_provider > newest_provider:
        rejected.append(
            "freshness_policy.oldest_provider_artifact_at must be before newest"
        )
    if generated_at and oldest_provider and artifact_hours is not None:
        if oldest_provider < generated_at - timedelta(hours=artifact_hours):
            rejected.append(
                "freshness_policy.oldest_provider_artifact_at is stale for "
                "the configured freshness window"
            )
    if generated_at and current_head_checked and current_head_checked > generated_at:
        rejected.append(
            "freshness_policy.current_head_checked_at must be at or before generated_at"
        )
    if freshness.get("all_provider_refs_within_window") is not True:
        rejected.append("freshness_policy.all_provider_refs_within_window must be true")
    if freshness.get("all_review_refs_within_window") is not True:
        rejected.append("freshness_policy.all_review_refs_within_window must be true")

    if generated_at and review_hours is not None:
        review_cutoff = generated_at - timedelta(hours=review_hours)
        review_fields = (
            ("legal_residency_baa_approval", "approval_current_as_of"),
            ("zero_retention_no_training_terms", "terms_current_as_of"),
            ("no_phi_corpus", "corpus_approved_at"),
            ("aggregate_ledger_refs", "reviewed_at"),
            ("reviewer_approval_refs", "authority_current_as_of"),
            ("reviewer_approval_refs", "reviewed_at"),
        )
        for section_name, field in review_fields:
            value = _parse_iso(_text(_mapping(sections.get(section_name)).get(field)))
            if value and value < review_cutoff:
                rejected.append(
                    f"{section_name}.{field} is stale for the configured "
                    "review freshness window"
                )


def _validate_guardrails(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    if section.get("phase26_score_context") != CURRENT_PHASE26_SCORE_CONTEXT:
        rejected.append(
            "claimability_guardrails.phase26_score_context must match current "
            "PHASE-26 score context"
        )
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "phase26_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "helper_claims_secret_manager_authentication",
        "helper_claims_legal_approval_authentication",
        "helper_claims_live_smoke_success",
        "helper_verifies_artifact_existence",
        "local_shape_validation_can_raise_official_bhs",
        "template_is_evidence",
        "external_provider_evidence_accepted_by_official_bhs",
        "independent_review_accepted",
    )
    for field in false_fields:
        _require_false(section, field, "claimability_guardrails", rejected)
    _require_true(
        section,
        "local_shape_validation_only",
        "claimability_guardrails",
        rejected,
    )


def _validate_remaining_blockers(value: Any, rejected: list[str]) -> None:
    if not isinstance(value, list) or not value:
        rejected.append("remaining_blockers must be a non-empty list")
        return
    joined = " ".join(str(item).casefold() for item in value)
    for token, label in REMAINING_BLOCKER_ACKS:
        if token not in joined:
            rejected.append(f"remaining_blockers must acknowledge {label}")


def _reject_recursive_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_recursive_placeholders(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_recursive_placeholders(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder in supplied packet")


def _reject_secret_like_metadata(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEYS
                or lowered.endswith(
                    (
                        "_api_key",
                        "_password",
                        "_secret",
                        "_secret_key",
                        "_secret_value",
                        "_token",
                    )
                )
            ):
                rejected.append(f"{child_path} must not contain secret-like keys")
            _reject_secret_like_metadata(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_like_metadata(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in _boolean_claim_keys() and child is True:
                rejected.append(f"{child_path} must not be true")
            if lowered in _score_claim_keys() and child == 100:
                rejected.append(f"{child_path} must not be 100")
            if _is_status_key(lowered) and _is_claiming_status(child):
                rejected.append(f"{child_path} must not claim passed/approved status")
            _reject_recursive_overclaims(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_recursive_overclaims(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_claim_text(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_claim_text(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_claim_text(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in CLAIM_TEXT_MARKERS):
            rejected.append(f"{path} contains fake BHS 100 or claimable wording")


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{prefix}.{field}" if prefix else field)


def _require_non_blank_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if field in payload and _is_blank(payload.get(field)):
            missing.append(f"{prefix}.{field}" if prefix else field)


def _section(
    payload: Mapping[str, Any],
    name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    if name not in payload:
        missing.append(name)
        return None
    section = payload[name]
    if not isinstance(section, Mapping):
        rejected.append(f"{name} must be a JSON object")
        return None
    return section


def _require_true(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    rejected: list[str],
) -> None:
    if section.get(field) is not True:
        rejected.append(f"{section_name}.{field} must be true")


def _require_false(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    rejected: list[str],
) -> None:
    if section.get(field) is not False:
        rejected.append(f"{section_name}.{field} must be false")


def _all_required_sections_complete(payload: Mapping[str, Any]) -> bool:
    for section_name, fields in SECTION_REQUIRED_FIELDS.items():
        section = payload.get(section_name)
        if not isinstance(section, Mapping):
            return False
        if any(field not in section or _is_blank(section.get(field)) for field in fields):
            return False
    return True


def _has_ref_scheme(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"artifact", "branch", "evidence", "gh", "https", "review", "s3"}


def _disallowed_ref_reason(value: str) -> str:
    stripped = value.strip()
    lowered = stripped.casefold()
    if not stripped:
        return "must not be blank"
    if _is_placeholder(value):
        return "must not contain placeholders"
    if ".template." in lowered or "evidence-templates" in lowered:
        return "must not reference a template"
    if lowered.startswith("file://"):
        return "must not use local file refs"
    if "localhost" in lowered or "127.0.0.1" in lowered or "::1" in lowered:
        return "must not use localhost-only refs"
    normalized = lowered.replace("non-mock", "nonruntime").replace(
        "non_mock",
        "nonruntime",
    )
    tokens = {token for token in re.split(r"[^a-z0-9]+", normalized) if token}
    if tokens & MOCK_TOKENS:
        return "must not reference mock, fixture, sample, stub, or fake proof"
    return ""


def _contains_mock_token(value: str) -> bool:
    normalized = value.replace("non-mock", "nonruntime").replace(
        "non_mock",
        "nonruntime",
    )
    tokens = {token for token in re.split(r"[^a-z0-9]+", normalized) if token}
    return bool(tokens & MOCK_TOKENS)


def _is_reference_field(field: str) -> bool:
    return field.endswith("_ref") or field.endswith("_uri") or field.endswith("_url")


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if not stripped:
        return True
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def _parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def _is_git_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA40_RE.fullmatch(value))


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


def _non_empty_string_list(value: Any) -> TypeGuard[list[str]]:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def _positive_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value




def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _is_status_key(value: str) -> bool:
    return value == "status" or value.endswith("_status") or value == "evidence_status"


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "external_provider_evidence_accepted_by_official_bhs",
        "helper_claims_legal_approval_authentication",
        "helper_claims_live_smoke_success",
        "helper_claims_secret_manager_authentication",
        "independent_review_accepted",
        "local_shape_validation_can_raise_official_bhs",
        "phase26_bhs_100_claimed",
        "production_live_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "reviewer_approves_official_bhs",
        "score_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "official_bhs_score_claimed",
        "official_score",
        "phase26_score",
        "production_live_score",
    }


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    subject = _mapping(payload.get("review_subject"))
    credentials = _mapping(payload.get("credential_secret_refs"))
    legal = _mapping(payload.get("legal_residency_baa_approval"))
    corpus = _mapping(payload.get("no_phi_corpus"))
    smoke = _mapping(payload.get("reviewed_live_smoke_evidence"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    reviewer = _mapping(payload.get("reviewer_approval_refs"))
    return ExternalProviderCurrentHeadSmokeClosureAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(TEMPLATE_SCHEMA_VERSION),
        packet_schema_version=(PACKET_SCHEMA_VERSION),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        current_head_smoke_closure_refs_complete=refs_complete,
        current_head_sha=_text(subject.get("current_head_sha")),
        reviewed_commit_range=_text(subject.get("reviewed_commit_range")),
        provider_id=_text(credentials.get("provider_id")),
        provider_region=_text(legal.get("provider_region")),
        secret_manager_ref=_text(credentials.get("secret_manager_ref")),
        no_phi_corpus_ref=_text(corpus.get("corpus_ref")),
        smoke_result_ref=_text(smoke.get("smoke_result_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_id=_text(reviewer.get("reviewer_id")),
        official_bhs_score=0,
        phase26_score_context=(CURRENT_PHASE26_SCORE_CONTEXT),
        claimable_100=False,
        claimable_bhs_100=False,
        helper_verifies_artifact_existence=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=missing,
        rejected=rejected,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This PHASE-26 external provider current-HEAD smoke closure packet is "
        "a template only. It is not secret-store proof, legal approval, "
        "live-smoke proof, independent review, official score proof, or "
        "BHS 100 proof."
    ),
    "brutal_honesty_kit": {
        "name": BRUTAL_HONESTY_KIT_NAME,
        "version": BRUTAL_HONESTY_KIT_VERSION,
    },
    "review_subject": {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "<current-branch>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "generated_at": "<iso-8601-timestamp>",
        "current_commit_ref": "<current-commit-ref>",
        "reviewed_range_ref": "<reviewed-range-ref>",
        "acceptance_scope": "PHASE-26 current-HEAD external provider smoke closure",
        "binding_status": "template_required",
    },
    "credential_secret_refs": {
        "status": "template_required",
        "provider_id": "<external-provider-id>",
        "provider_contract_ref": "<reviewed-provider-contract-ref>",
        "provider_contract_sha256": "<sha256-of-provider-contract>",
        "secret_manager_ref": "<reviewed-secret-manager-ref>",
        "secret_manager_sha256": "<sha256-of-secret-manager-ref>",
        "credential_reference_name": "<secret-manager-reference-name>",
        "credential_scope_ref": "<reviewed-credential-scope-ref>",
        "credential_scope_sha256": "<sha256-of-credential-scope>",
        "credential_rotation_policy_ref": "<credential-rotation-policy-ref>",
        "credential_rotation_policy_sha256": (
            "<sha256-of-credential-rotation-policy>"
        ),
        "secret_scan_ref": "<reviewed-secret-scan-ref>",
        "secret_scan_sha256": "<sha256-of-secret-scan>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "credentials_are_secret_managed": True,
        "no_plaintext_secret_values": True,
        "plaintext_secret_observed": False,
    },
    "legal_residency_baa_approval": {
        "status": "template_required",
        "legal_approval_ref": "<reviewed-legal-approval-ref>",
        "legal_approval_sha256": "<sha256-of-legal-approval>",
        "residency_approval_ref": "<reviewed-residency-approval-ref>",
        "residency_approval_sha256": "<sha256-of-residency-approval>",
        "baa_or_equivalent_ref": "<reviewed-baa-or-equivalent-ref>",
        "baa_or_equivalent_sha256": "<sha256-of-baa-or-equivalent>",
        "data_processing_terms_ref": "<reviewed-data-processing-terms-ref>",
        "data_processing_terms_sha256": "<sha256-of-data-processing-terms>",
        "provider_region": "<approved-provider-region>",
        "approved_residency_regions": ["<approved-region>"],
        "approval_scope": "baa_or_equivalent",
        "approval_current_as_of": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "legal_approved": True,
        "residency_approved": True,
        "baa_or_equivalent_approved": True,
    },
    "zero_retention_no_training_terms": {
        "status": "template_required",
        "zero_retention_terms_ref": "<reviewed-zero-retention-terms-ref>",
        "zero_retention_terms_sha256": "<sha256-of-zero-retention-terms>",
        "no_training_terms_ref": "<reviewed-no-training-terms-ref>",
        "no_training_terms_sha256": "<sha256-of-no-training-terms>",
        "provider_policy_ref": "<reviewed-provider-policy-ref>",
        "provider_policy_sha256": "<sha256-of-provider-policy>",
        "terms_current_as_of": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "zero_retention_enabled": True,
        "training_disabled": True,
        "data_used_for_training": False,
        "retention_window_hours": 0,
        "provider_logs_disabled": True,
    },
    "no_phi_corpus": {
        "status": "template_required",
        "corpus_ref": "<reviewed-no-phi-corpus-ref>",
        "corpus_sha256": "<sha256-of-no-phi-corpus>",
        "corpus_card_ref": "<reviewed-corpus-card-ref>",
        "corpus_card_sha256": "<sha256-of-corpus-card>",
        "deidentification_review_ref": "<reviewed-deidentification-review-ref>",
        "deidentification_review_sha256": "<sha256-of-deidentification-review>",
        "corpus_classification": "approved_internal_non_phi",
        "corpus_approved_at": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "allowed_for_external_provider_smoke": True,
        "contains_phi": False,
        "contains_pii": False,
        "uses_real_customer_data": False,
    },
    "reviewed_live_smoke_evidence": {
        "status": "template_required",
        "provider_id": "<external-provider-id>",
        "model_id": "<approved-provider-model-id>",
        "smoke_result_ref": "<reviewed-live-smoke-result-ref>",
        "smoke_result_sha256": "<sha256-of-live-smoke-result>",
        "request_artifact_ref": "<reviewed-redacted-request-artifact-ref>",
        "request_artifact_sha256": "<sha256-of-request-artifact>",
        "response_artifact_ref": "<reviewed-redacted-response-artifact-ref>",
        "response_artifact_sha256": "<sha256-of-response-artifact>",
        "command_transcript_ref": "<reviewed-command-transcript-ref>",
        "command_transcript_sha256": "<sha256-of-command-transcript>",
        "provider_status_ref": "<reviewed-provider-status-ref>",
        "provider_status_sha256": "<sha256-of-provider-status>",
        "request_response_binding_ref": "<request-response-binding-ref>",
        "request_response_binding_sha256": "<sha256-of-request-response-binding>",
        "redaction_review_ref": "<redaction-review-ref>",
        "redaction_review_sha256": "<sha256-of-redaction-review>",
        "reviewer_ref": "<live-smoke-reviewer-ref>",
        "reviewer_sha256": "<sha256-of-live-smoke-reviewer-record>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "executed_at": "<iso-8601-timestamp>",
        "live_request_executed": True,
        "mock_provider_used": False,
        "request_response_artifacts_reviewed": True,
        "corpus_bound_to_no_phi_review": True,
        "plaintext_secret_observed": False,
    },
    "current_commit_binding": {
        "status": "template_required",
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "<current-branch>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "current_commit_ref": "<current-commit-ref>",
        "reviewed_range_ref": "<reviewed-range-ref>",
        "git_status_ref": "<reviewed-git-status-ref>",
        "git_status_sha256": "<sha256-of-git-status>",
        "diffstat_ref": "<reviewed-diffstat-ref>",
        "diffstat_sha256": "<sha256-of-diffstat>",
        "branch_tip_checked_at": "<iso-8601-timestamp>",
        "range_head_matches_current_head": True,
    },
    "aggregate_ledger_refs": {
        "status": "template_required",
        "aggregate_breakdown_ref": "<reviewed-aggregate-breakdown-ref>",
        "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
        "aggregate_review_ref": "<reviewed-aggregate-review-ref>",
        "aggregate_review_sha256": "<sha256-of-aggregate-review>",
        "bhs_ledger_ref": "<reviewed-bhs-ledger-ref>",
        "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
        "phase26_ledger_entry_ref": "<reviewed-phase26-ledger-entry-ref>",
        "phase26_ledger_entry_sha256": "<sha256-of-phase26-ledger-entry>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "reviewed_at": "<iso-8601-timestamp>",
        "refs_bind_current_commit": True,
        "aggregate_claims_claimable_100": False,
    },
    "pr_check_refs": {
        "status": "template_required",
        "pr_ref": "<current-pr-ref>",
        "branch_ref": "<current-branch-ref>",
        "head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "hosted_ci_check_ref": "<hosted-ci-check-ref>",
        "hosted_ci_check_sha256": "<sha256-of-hosted-ci-check>",
        "focused_pytest_ref": "<focused-pytest-result-ref>",
        "focused_pytest_sha256": "<sha256-of-focused-pytest-result>",
        "ruff_check_ref": "<ruff-check-result-ref>",
        "ruff_check_sha256": "<sha256-of-ruff-check-result>",
        "py_compile_ref": "<py-compile-result-ref>",
        "py_compile_sha256": "<sha256-of-py-compile-result>",
        "json_validation_ref": "<json-validation-result-ref>",
        "json_validation_sha256": "<sha256-of-json-validation-result>",
        "checks_bind_current_commit": True,
        "required_checks_passed": True,
    },
    "reviewer_approval_refs": {
        "status": "template_required",
        "reviewer_id": "<independent-reviewer-id>",
        "implementer_id": "<implementer-id>",
        "reviewer_identity_ref": "<reviewer-identity-ref>",
        "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
        "reviewer_authority_ref": "<reviewer-authority-ref>",
        "reviewer_authority_sha256": "<sha256-of-reviewer-authority>",
        "reviewer_independence_ref": "<reviewer-independence-ref>",
        "reviewer_independence_sha256": "<sha256-of-reviewer-independence>",
        "reviewer_separation_ref": "<reviewer-separation-ref>",
        "reviewer_separation_sha256": "<sha256-of-reviewer-separation>",
        "approval_ref": "<reviewer-approval-ref>",
        "approval_sha256": "<sha256-of-reviewer-approval>",
        "authority_current_as_of": "<iso-8601-timestamp>",
        "reviewed_at": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "independent": True,
        "no_self_review": True,
        "reviewer_accepts_shape_only": True,
        "reviewer_approves_official_bhs": False,
    },
    "freshness_policy": {
        "generated_at": "<iso-8601-timestamp>",
        "max_artifact_age_hours": 24,
        "max_review_age_hours": 72,
        "oldest_provider_artifact_at": "<iso-8601-timestamp>",
        "newest_provider_artifact_at": "<iso-8601-timestamp>",
        "current_head_checked_at": "<iso-8601-timestamp>",
        "stale_after": "<iso-8601-timestamp>",
        "all_provider_refs_within_window": True,
        "all_review_refs_within_window": True,
    },
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "phase26_score_context": CURRENT_PHASE26_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase26_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_claims_secret_manager_authentication": False,
        "helper_claims_legal_approval_authentication": False,
        "helper_claims_live_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "external_provider_evidence_accepted_by_official_bhs": False,
        "independent_review_accepted": False,
    },
    "remaining_blockers": list(BHS_100_BLOCKERS),
}
