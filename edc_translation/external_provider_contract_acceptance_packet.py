"""PHASE-26 external provider contract acceptance packet validation.

This module validates a local-only PHASE-26 packet shape for external provider
smoke-gate evidence. It does not dereference artifacts, authenticate reviewers,
inspect provider accounts, execute live requests, verify legal authority, or
raise official BHS.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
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
    "phase26_external_provider_contract_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase26_external_provider_contract_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase26.external_provider_contract_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase26.external_provider_contract_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_external_provider_contract_shape_only"

ACCEPTED_REVIEW_STATUSES = frozenset(
    {
        "pending_external_validation",
        "reviewed_provider_contract_shape_only",
        "reviewer_approval_refs_supplied",
    }
)
ACCEPTED_CORPUS_CLASSIFICATIONS = frozenset(
    {
        "approved_internal_non_phi",
        "approved_public_non_phi",
        "synthetic_non_phi",
    }
)
ACCEPTED_APPROVAL_SCOPES = frozenset(
    {
        "baa_or_equivalent",
        "data_processing_addendum",
        "jurisdictional_residency_approval",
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
        "passed",
        "production_validated",
        "ready_for_claim",
        "score100",
        "score_100",
        "validated",
    }
)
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
        "credential",
        "credential_value",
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
ALLOWED_SECRET_REF_KEYS = frozenset(
    {
        "credential_reference_name",
        "credential_scope_ref",
        "credential_scope_sha256",
        "credentials_are_secret_managed",
        "no_plaintext_secret_values",
        "secret_manager_ref",
        "secret_manager_sha256",
    }
)
SECRET_VALUE_MARKERS = (
    "-----begin ",
    "akia",
    "api_key=",
    "bearer ",
    "client_secret=",
    "ghp_",
    "password=",
    "sk-",
    "xoxb-",
)
PLACEHOLDER_MARKERS = ("<", ">", "placeholder", "tbd", "todo")
TEMPLATE_REF_MARKERS = ("docs/evidence-templates/", ".template.json")
LOCAL_OR_MOCK_REF_MARKERS = (
    "127.0.0.1",
    "dev/",
    "dev-",
    "file://",
    "localhost",
    "mock://",
    "/tmp/",
)
MOCK_TEXT_MARKERS = ("fixture", "mock", "sample-only")
OVERCLAIM_TEXT_MARKERS = (
    "accepted as live proof",
    "bhs 100",
    "claimable_100=true",
    "official bhs 100",
    "official-bhs-100",
    "production validated",
)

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
    "legal_residency_approval",
    "zero_retention_no_training_terms",
    "no_phi_corpus",
    "live_smoke_evidence_refs",
    "current_commit_binding",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval",
    "acceptance_rules",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "generated_at",
    "acceptance_scope",
)
REQUIRED_CREDENTIAL_FIELDS = (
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
    "credentials_are_secret_managed",
    "no_plaintext_secret_values",
    "review_status",
)
REQUIRED_LEGAL_FIELDS = (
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
    "legal_approved",
    "residency_approved",
    "baa_or_equivalent_approved",
    "review_status",
)
REQUIRED_ZERO_RETENTION_FIELDS = (
    "zero_retention_terms_ref",
    "zero_retention_terms_sha256",
    "no_training_terms_ref",
    "no_training_terms_sha256",
    "provider_policy_ref",
    "provider_policy_sha256",
    "zero_retention_enabled",
    "training_disabled",
    "data_used_for_training",
    "retention_window_hours",
    "provider_logs_disabled",
    "review_status",
)
REQUIRED_CORPUS_FIELDS = (
    "corpus_ref",
    "corpus_sha256",
    "corpus_card_ref",
    "corpus_card_sha256",
    "corpus_classification",
    "deidentification_review_ref",
    "deidentification_review_sha256",
    "allowed_for_external_provider_smoke",
    "contains_phi",
    "contains_pii",
    "uses_real_customer_data",
    "review_status",
)
REQUIRED_LIVE_SMOKE_FIELDS = (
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
    "current_commit_sha",
    "reviewed_commit_range",
    "live_request_executed",
    "mock_provider_used",
    "plaintext_secret_observed",
    "corpus_bound_to_no_phi_review",
    "review_status",
)
REQUIRED_COMMIT_FIELDS = (
    "repository",
    "branch",
    "commit_sha",
    "commit_range",
    "git_status_ref",
    "git_status_sha256",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "phase26_ledger_entry_ref",
    "phase26_ledger_entry_sha256",
    "refs_bind_current_commit",
    "current_commit_sha",
    "reviewed_commit_range",
    "aggregate_claims_claimable_100",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "pr_head_sha",
    "required_checks_ref",
    "required_checks_sha256",
    "hosted_checks_ref",
    "hosted_checks_sha256",
    "focused_test_result_ref",
    "focused_test_result_sha256",
    "checks_bind_current_commit",
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "approval_ref",
    "approval_sha256",
    "review_notes_ref",
    "review_notes_sha256",
    "reviewed_at",
    "review_status",
    "independent_reviewer",
    "reviewer_not_author",
    "reviewer_accepts_shape_only",
)
REQUIRED_ACCEPTANCE_RULE_FIELDS = (
    "requires_secret_managed_credentials_ref",
    "requires_legal_residency_baa_or_equivalent_approval",
    "requires_zero_retention_and_no_training_terms",
    "requires_no_phi_corpus",
    "requires_live_smoke_evidence_refs",
    "requires_current_head_and_range",
    "requires_aggregate_ledger_refs",
    "requires_pr_check_refs",
    "requires_independent_reviewer_approval",
    "requires_nonclaiming_guardrails",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "phase26_claimable_100",
    "production_or_live_bhs_claimed",
    "helper_verifies_artifact_existence",
    "references_verified_by_helper",
    "local_shape_only",
    "template_is_evidence",
    "external_provider_contract_reviewed_live",
    "official_score_authority_attached",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "credential_secret_refs": REQUIRED_CREDENTIAL_FIELDS,
    "legal_residency_approval": REQUIRED_LEGAL_FIELDS,
    "zero_retention_no_training_terms": REQUIRED_ZERO_RETENTION_FIELDS,
    "no_phi_corpus": REQUIRED_CORPUS_FIELDS,
    "live_smoke_evidence_refs": REQUIRED_LIVE_SMOKE_FIELDS,
    "current_commit_binding": REQUIRED_COMMIT_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "reviewer_approval": REQUIRED_REVIEWER_FIELDS,
    "acceptance_rules": REQUIRED_ACCEPTANCE_RULE_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

BHS_100_BLOCKERS = (
    "PHASE-26 external provider validation is local shape-only.",
    "Real external-provider credentials must remain secret-managed and be "
    "reviewed without plaintext values.",
    "Legal, residency, BAA or equivalent, zero-retention, and no-training "
    "provider terms must be independently approved.",
    "A no-PHI corpus and live-smoke request/response evidence must be reviewed "
    "against current HEAD and range.",
    "Aggregate, ledger, PR/check, and reviewer refs must be accepted by the "
    "official review path before any BHS 100 claim.",
    "Official BHS remains 0 and claimable_100 remains false in this helper.",
)

SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
GIT_SHA_RE = re.compile(r"^[a-f0-9]{40}$")


@dataclass(frozen=True)
class ExternalProviderContractAcceptancePacketResult:
    """Structured PHASE-26 external provider packet validation result."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    credential_refs_complete: bool
    legal_terms_refs_complete: bool
    no_phi_corpus_shape_valid: bool
    live_smoke_refs_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    provider_id: str
    provider_region: str
    smoke_result_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def external_provider_contract_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-26 packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "accepted_packet_evidence_status": PACKET_EVIDENCE_STATUS,
        "requires_secret_managed_credentials_ref": True,
        "requires_legal_residency_baa_or_equivalent_approval": True,
        "requires_zero_retention_and_no_training_terms": True,
        "requires_no_phi_corpus": True,
        "requires_live_smoke_evidence_refs": True,
        "requires_current_head_and_range": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_reviewer_approval": True,
        "rejects_template_as_evidence": True,
        "rejects_plaintext_secrets": True,
        "rejects_phi_corpus_claims": True,
        "rejects_official_bhs_or_claimable_100_overclaims": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase26_external_provider_contract_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local shape validation."""

    return list(BHS_100_BLOCKERS)


def external_provider_contract_acceptance_packet_template() -> dict[str, Any]:
    """Return the checked-in PHASE-26 non-evidence packet template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "template_notice": (
            "This template is not evidence. It does not prove secret handling, "
            "legal approval, zero retention, no-training terms, no-PHI corpus, "
            "live-smoke execution, reviewer approval, or BHS 100."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "review_subject": {
            "repository": "EDC_TRANSLATION",
            "branch": "<reviewed-branch>",
            "generated_at": "<capture-timestamp>",
            "acceptance_scope": (
                "PHASE-26 external provider contract smoke-gate shape"
            ),
        },
        "credential_secret_refs": {
            "provider_id": "<external-provider-id>",
            "provider_contract_ref": "<reviewed-provider-contract-ref>",
            "provider_contract_sha256": "<sha256-of-provider-contract>",
            "secret_manager_ref": "<reviewed-secret-manager-ref>",
            "secret_manager_sha256": "<sha256-of-secret-manager-ref>",
            "credential_reference_name": "<secret-manager-reference-name>",
            "credential_scope_ref": "<reviewed-credential-scope-ref>",
            "credential_scope_sha256": "<sha256-of-credential-scope>",
            "credential_rotation_policy_ref": (
                "<reviewed-credential-rotation-policy-ref>"
            ),
            "credential_rotation_policy_sha256": (
                "<sha256-of-credential-rotation-policy>"
            ),
            "credentials_are_secret_managed": True,
            "no_plaintext_secret_values": True,
            "review_status": "template_required",
        },
        "legal_residency_approval": {
            "legal_approval_ref": "<reviewed-legal-approval-ref>",
            "legal_approval_sha256": "<sha256-of-legal-approval>",
            "residency_approval_ref": "<reviewed-residency-approval-ref>",
            "residency_approval_sha256": "<sha256-of-residency-approval>",
            "baa_or_equivalent_ref": "<reviewed-baa-or-equivalent-ref>",
            "baa_or_equivalent_sha256": "<sha256-of-baa-or-equivalent>",
            "data_processing_terms_ref": "<reviewed-data-processing-terms-ref>",
            "data_processing_terms_sha256": (
                "<sha256-of-data-processing-terms>"
            ),
            "provider_region": "<approved-provider-region>",
            "approved_residency_regions": ["<approved-region>"],
            "approval_scope": "baa_or_equivalent",
            "legal_approved": True,
            "residency_approved": True,
            "baa_or_equivalent_approved": True,
            "review_status": "template_required",
        },
        "zero_retention_no_training_terms": {
            "zero_retention_terms_ref": "<reviewed-zero-retention-terms-ref>",
            "zero_retention_terms_sha256": (
                "<sha256-of-zero-retention-terms>"
            ),
            "no_training_terms_ref": "<reviewed-no-training-terms-ref>",
            "no_training_terms_sha256": "<sha256-of-no-training-terms>",
            "provider_policy_ref": "<reviewed-provider-policy-ref>",
            "provider_policy_sha256": "<sha256-of-provider-policy>",
            "zero_retention_enabled": True,
            "training_disabled": True,
            "data_used_for_training": False,
            "retention_window_hours": 0,
            "provider_logs_disabled": True,
            "review_status": "template_required",
        },
        "no_phi_corpus": {
            "corpus_ref": "<reviewed-no-phi-corpus-ref>",
            "corpus_sha256": "<sha256-of-no-phi-corpus>",
            "corpus_card_ref": "<reviewed-corpus-card-ref>",
            "corpus_card_sha256": "<sha256-of-corpus-card>",
            "corpus_classification": "approved_internal_non_phi",
            "deidentification_review_ref": (
                "<reviewed-deidentification-review-ref>"
            ),
            "deidentification_review_sha256": (
                "<sha256-of-deidentification-review>"
            ),
            "allowed_for_external_provider_smoke": True,
            "contains_phi": False,
            "contains_pii": False,
            "uses_real_customer_data": False,
            "review_status": "template_required",
        },
        "live_smoke_evidence_refs": {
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
            "request_response_binding_ref": (
                "<reviewed-request-response-binding-ref>"
            ),
            "request_response_binding_sha256": (
                "<sha256-of-request-response-binding>"
            ),
            "current_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
            "live_request_executed": True,
            "mock_provider_used": False,
            "plaintext_secret_observed": False,
            "corpus_bound_to_no_phi_review": True,
            "review_status": "template_required",
        },
        "current_commit_binding": {
            "repository": "EDC_TRANSLATION",
            "branch": "<reviewed-branch>",
            "commit_sha": "<current-commit-sha>",
            "commit_range": "<base-sha>..<current-commit-sha>",
            "git_status_ref": "<reviewed-git-status-ref>",
            "git_status_sha256": "<sha256-of-git-status>",
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "<reviewed-aggregate-breakdown-ref>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
            "bhs_ledger_ref": "<reviewed-bhs-ledger-ref>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
            "phase26_ledger_entry_ref": "<reviewed-phase26-ledger-entry-ref>",
            "phase26_ledger_entry_sha256": "<sha256-of-phase26-ledger-entry>",
            "refs_bind_current_commit": True,
            "current_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
            "aggregate_claims_claimable_100": False,
        },
        "pr_check_refs": {
            "pr_ref": "<reviewed-pr-ref>",
            "pr_head_sha": "<reviewed-pr-head-sha>",
            "required_checks_ref": "<reviewed-required-checks-ref>",
            "required_checks_sha256": "<sha256-of-required-checks>",
            "hosted_checks_ref": "<reviewed-hosted-checks-ref>",
            "hosted_checks_sha256": "<sha256-of-hosted-checks>",
            "focused_test_result_ref": "<reviewed-focused-test-result-ref>",
            "focused_test_result_sha256": "<sha256-of-focused-test-result>",
            "checks_bind_current_commit": True,
        },
        "reviewer_approval": {
            "reviewer_id": "<independent-reviewer-id>",
            "reviewer_identity_ref": "<reviewed-reviewer-identity-ref>",
            "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
            "approval_ref": "<reviewed-provider-contract-approval-ref>",
            "approval_sha256": "<sha256-of-provider-contract-approval>",
            "review_notes_ref": "<reviewed-review-notes-ref>",
            "review_notes_sha256": "<sha256-of-review-notes>",
            "reviewed_at": "<review-timestamp>",
            "review_status": "template_required",
            "independent_reviewer": True,
            "reviewer_not_author": True,
            "reviewer_accepts_shape_only": True,
        },
        "acceptance_rules": {
            "requires_secret_managed_credentials_ref": True,
            "requires_legal_residency_baa_or_equivalent_approval": True,
            "requires_zero_retention_and_no_training_terms": True,
            "requires_no_phi_corpus": True,
            "requires_live_smoke_evidence_refs": True,
            "requires_current_head_and_range": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_reviewer_approval": True,
            "requires_nonclaiming_guardrails": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase26_claimable_100": False,
            "production_or_live_bhs_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "template_is_evidence": False,
            "external_provider_contract_reviewed_live": False,
            "official_score_authority_attached": False,
        },
        "remaining_blockers": list(BHS_100_BLOCKERS),
    }


def load_external_provider_contract_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_external_provider_contract_acceptance_packet_template(payload)


def validate_external_provider_contract_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the PHASE-26 external provider template shape."""

    return _validate(payload, mode="template")


def validate_external_provider_contract_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-26 external provider packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def external_provider_contract_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Return a compact nonclaiming PHASE-26 packet summary."""

    result = validate_external_provider_contract_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_external_provider_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "credential_refs_complete": result["credential_refs_complete"],
        "legal_terms_refs_complete": result["legal_terms_refs_complete"],
        "no_phi_corpus_shape_valid": result["no_phi_corpus_shape_valid"],
        "live_smoke_refs_complete": result["live_smoke_refs_complete"],
        "reviewed_commit_sha": result["reviewed_commit_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "provider_id": result["provider_id"],
        "official_bhs_score": 0,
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
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase26_external_provider_contract_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            missing=[],
            rejected=[
                "PHASE-26 external provider acceptance packet must be a JSON object"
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
        section = _section(
            payload,
            section_name,
            missing=missing,
            rejected=rejected,
        )
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing=missing)

    if mode == "packet":
        _reject_plaintext_secrets(payload, rejected=rejected)
        _reject_placeholders_and_template_refs(payload, rejected=rejected)
        _reject_overclaim_text(payload, rejected=rejected)
        _validate_review_subject(
            sections.get("review_subject", {}),
            rejected=rejected,
        )
        _validate_credentials(
            sections.get("credential_secret_refs", {}),
            rejected=rejected,
        )
        _validate_legal_approval(
            sections.get("legal_residency_approval", {}),
            rejected=rejected,
        )
        _validate_zero_retention_terms(
            sections.get("zero_retention_no_training_terms", {}),
            rejected=rejected,
        )
        _validate_no_phi_corpus(
            sections.get("no_phi_corpus", {}),
            rejected=rejected,
        )
        _validate_live_smoke_refs(
            sections.get("live_smoke_evidence_refs", {}),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_current_commit_binding(
            sections.get("current_commit_binding", {}),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_aggregate_ledger(
            sections.get("aggregate_ledger_refs", {}),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_pr_checks(
            sections.get("pr_check_refs", {}),
            current_commit_sha=current_commit_sha,
            rejected=rejected,
        )
        _validate_reviewer(
            sections.get("reviewer_approval", {}),
            rejected=rejected,
        )
        _validate_acceptance_rules(
            sections.get("acceptance_rules", {}),
            rejected=rejected,
        )
        _validate_guardrails(
            sections.get("claimability_guardrails", {}),
            rejected=rejected,
        )
        _validate_ref_fields(sections, rejected=rejected)
        _validate_digest_fields(sections, rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase26_external_provider_contract_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        missing=_dedupe(missing),
        rejected=_dedupe(rejected),
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing=missing)
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append("template artifact_type is incorrect")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append("template schema_version is incorrect")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for template")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        return

    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "external provider acceptance packet template must not be used as evidence"
        )
    if payload.get("template_only") is True:
        rejected.append(
            "external provider acceptance packet template must not be used as evidence"
        )
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("packet artifact_type is incorrect")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("packet schema_version is incorrect")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packet")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
    if _text(payload.get("evidence_status")).lower() in CLAIMING_STATUSES:
        rejected.append("evidence_status must not be claiming")


def _validate_bhk(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(section, ("name", "version"), "brutal_honesty_kit", missing=missing)
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match installed BHK")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must match installed BHK")


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _validate_timestamp(section, "generated_at", "review_subject", rejected=rejected)


def _validate_credentials(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(
        section,
        "credentials_are_secret_managed",
        "credential_secret_refs",
        rejected,
    )
    _require_true(
        section,
        "no_plaintext_secret_values",
        "credential_secret_refs",
        rejected,
    )
    _require_review_status(section, "credential_secret_refs", rejected)


def _validate_legal_approval(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(section, "legal_approved", "legal_residency_approval", rejected)
    _require_true(
        section,
        "residency_approved",
        "legal_residency_approval",
        rejected,
    )
    _require_true(
        section,
        "baa_or_equivalent_approved",
        "legal_residency_approval",
        rejected,
    )
    regions = section.get("approved_residency_regions")
    if not _non_empty_string_list(regions):
        rejected.append(
            "legal_residency_approval.approved_residency_regions must be non-empty"
        )
    elif _text(section.get("provider_region")) not in regions:
        rejected.append(
            "legal_residency_approval.provider_region must be approved"
        )
    if section.get("approval_scope") not in ACCEPTED_APPROVAL_SCOPES:
        rejected.append(
            "legal_residency_approval.approval_scope must be an accepted scope"
        )
    _require_review_status(section, "legal_residency_approval", rejected)


def _validate_zero_retention_terms(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(
        section,
        "zero_retention_enabled",
        "zero_retention_no_training_terms",
        rejected,
    )
    _require_true(
        section,
        "training_disabled",
        "zero_retention_no_training_terms",
        rejected,
    )
    _require_false(
        section,
        "data_used_for_training",
        "zero_retention_no_training_terms",
        rejected,
    )
    _require_true(
        section,
        "provider_logs_disabled",
        "zero_retention_no_training_terms",
        rejected,
    )
    if section.get("retention_window_hours") != 0:
        rejected.append(
            "zero_retention_no_training_terms.retention_window_hours must be 0"
        )
    _require_review_status(section, "zero_retention_no_training_terms", rejected)


def _validate_no_phi_corpus(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("corpus_classification") not in ACCEPTED_CORPUS_CLASSIFICATIONS:
        rejected.append("no_phi_corpus.corpus_classification must be non-PHI")
    _require_true(
        section,
        "allowed_for_external_provider_smoke",
        "no_phi_corpus",
        rejected,
    )
    _require_false(section, "contains_phi", "no_phi_corpus", rejected)
    _require_false(section, "contains_pii", "no_phi_corpus", rejected)
    _require_false(section, "uses_real_customer_data", "no_phi_corpus", rejected)
    _require_review_status(section, "no_phi_corpus", rejected)


def _validate_live_smoke_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_head_range(
        section,
        section_name="live_smoke_evidence_refs",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _require_true(
        section,
        "live_request_executed",
        "live_smoke_evidence_refs",
        rejected,
    )
    _require_false(
        section,
        "mock_provider_used",
        "live_smoke_evidence_refs",
        rejected,
    )
    _require_false(
        section,
        "plaintext_secret_observed",
        "live_smoke_evidence_refs",
        rejected,
    )
    _require_true(
        section,
        "corpus_bound_to_no_phi_review",
        "live_smoke_evidence_refs",
        rejected,
    )
    _require_review_status(section, "live_smoke_evidence_refs", rejected)


def _validate_current_commit_binding(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit_sha = _text(section.get("commit_sha"))
    commit_range = _text(section.get("commit_range"))
    if not GIT_SHA_RE.fullmatch(commit_sha):
        rejected.append("current_commit_binding.commit_sha must be a 40-char SHA")
    if ".." not in commit_range:
        rejected.append("current_commit_binding.commit_range must be <base>..<head>")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("current_commit_binding.commit_sha does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(
            "current_commit_binding.commit_range does not match reviewed range"
        )


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _require_true(
        section,
        "refs_bind_current_commit",
        "aggregate_ledger_refs",
        rejected,
    )
    _require_false(
        section,
        "aggregate_claims_claimable_100",
        "aggregate_ledger_refs",
        rejected,
    )
    _validate_head_range(
        section,
        section_name="aggregate_ledger_refs",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_pr_checks(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    if section.get("pr_head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.pr_head_sha does not match current HEAD")
    _require_true(section, "checks_bind_current_commit", "pr_check_refs", rejected)


def _validate_reviewer(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_review_status(section, "reviewer_approval", rejected)
    _require_true(
        section,
        "independent_reviewer",
        "reviewer_approval",
        rejected,
    )
    _require_true(section, "reviewer_not_author", "reviewer_approval", rejected)
    _require_true(
        section,
        "reviewer_accepts_shape_only",
        "reviewer_approval",
        rejected,
    )
    _validate_timestamp(section, "reviewed_at", "reviewer_approval", rejected=rejected)


def _validate_acceptance_rules(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in REQUIRED_ACCEPTANCE_RULE_FIELDS:
        _require_true(section, field, "acceptance_rules", rejected)


def _validate_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "phase26_claimable_100",
        "production_or_live_bhs_claimed",
        "helper_verifies_artifact_existence",
        "references_verified_by_helper",
        "template_is_evidence",
        "external_provider_contract_reviewed_live",
        "official_score_authority_attached",
    ):
        _require_false(section, field, "claimability_guardrails", rejected)
    _require_true(section, "local_shape_only", "claimability_guardrails", rejected)


def _reject_plaintext_secrets(payload: Any, *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        key = path.rsplit(".", 1)[-1].lower()
        allowed_secret_ref_key = key in ALLOWED_SECRET_REF_KEYS
        if not allowed_secret_ref_key and (
            key in FORBIDDEN_SECRET_KEYS
            or key.endswith(
                ("_api_key", "_password", "_secret_key", "_secret_value", "_token")
            )
        ):
            rejected.append(f"{path} must not contain plaintext secret keys")
        if isinstance(value, str):
            lowered = value.lower()
            if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
                rejected.append(f"{path} must not contain plaintext secret values")


def _reject_placeholders_and_template_refs(
    payload: Any,
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        lowered = value.lower()
        if _is_reference_field(path):
            if any(marker in lowered for marker in TEMPLATE_REF_MARKERS):
                rejected.append(f"{path} must not reference a template")
            if any(marker in lowered for marker in LOCAL_OR_MOCK_REF_MARKERS):
                rejected.append(f"{path} must not reference local/mock/dev proof")
            if not _has_ref_scheme(value):
                rejected.append(f"{path} must be a structured evidence ref or URL")
        if _is_placeholder(value):
            rejected.append(f"{path} must not be a placeholder in supplied packet")
        normalized = lowered.replace("non-mock", "nonruntime").replace(
            "non_mock",
            "nonruntime",
        )
        if any(marker in normalized for marker in MOCK_TEXT_MARKERS):
            rejected.append(f"{path} must not contain mock, fixture, or sample proof")


def _reject_overclaim_text(payload: Any, *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        if path.startswith("remaining_blockers"):
            continue
        if isinstance(value, bool) and value:
            lowered_path = path.lower()
            if "claimable" in lowered_path or "production_or_live" in lowered_path:
                rejected.append(f"{path} must not claim BHS 100 or production/live")
        if "official_bhs_score" in path.lower() and value != 0:
            rejected.append(f"{path} must be 0")
        if not isinstance(value, str):
            continue
        lowered = value.lower().strip()
        if lowered in CLAIMING_STATUSES:
            rejected.append(f"{path} must not claim ready/approved/score100")
        if any(marker in lowered for marker in OVERCLAIM_TEXT_MARKERS):
            rejected.append(f"{path} contains official/live/claimable overclaim text")
        if path.endswith("evidence_status") and (
            "official" in lowered or "production" in lowered
        ):
            rejected.append(f"{path} must not claim official/production evidence")


def _validate_ref_fields(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, section in sections.items():
        for field, value in section.items():
            if _is_reference_field(field) and value and not _has_ref_scheme(_text(value)):
                rejected.append(
                    f"{section_name}.{field} must be a structured evidence ref or URL"
                )


def _validate_digest_fields(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, section in sections.items():
        for field, value in section.items():
            if field.endswith("_sha256") and not _is_sha256(value):
                rejected.append(f"{section_name}.{field} must be SHA-256")


def _validate_head_range(
    section: Mapping[str, Any],
    *,
    section_name: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if section.get("current_commit_sha") != current_commit_sha:
        rejected.append(f"{section_name}.current_commit_sha does not match current HEAD")
    if section.get("reviewed_commit_range") != current_commit_range:
        rejected.append(f"{section_name}.reviewed_commit_range does not match range")


def _validate_timestamp(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    *,
    rejected: list[str],
) -> None:
    value = _text(section.get(field))
    if not value:
        return
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        rejected.append(f"{section_name}.{field} must be ISO-8601")


def _require_review_status(
    section: Mapping[str, Any],
    section_name: str,
    rejected: list[str],
) -> None:
    if section.get("review_status") not in ACCEPTED_REVIEW_STATUSES:
        rejected.append(f"{section_name}.review_status must be nonclaiming")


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




def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def _has_ref_scheme(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"artifact", "evidence", "https", "review", "s3"}


def _is_reference_field(path: str) -> bool:
    if path.startswith("requires_") or ".requires_" in path:
        return False
    return path.endswith("_ref") or path.endswith("_url") or path.endswith("_uri")


def _is_placeholder(value: str) -> bool:
    lowered = value.lower().strip()
    if not lowered:
        return True
    if lowered.startswith("<") and lowered.endswith(">"):
        return True
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def _non_empty_string_list(value: Any) -> TypeGuard[list[str]]:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def _walk(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{prefix}.{key}" if prefix else str(key)
            items.extend(_walk(child, child_path))
        return items
    if isinstance(value, list):
        for index, child in enumerate(value):
            child_path = f"{prefix}[{index}]"
            items.extend(_walk(child, child_path))
        return items
    return [(prefix, value)]


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _section_complete(
    payload: Mapping[str, Any],
    section_name: str,
    fields: tuple[str, ...],
) -> bool:
    section = payload.get(section_name)
    return isinstance(section, Mapping) and all(field in section for field in fields)


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    credentials = _mapping(payload.get("credential_secret_refs"))
    legal = _mapping(payload.get("legal_residency_approval"))
    corpus = _mapping(payload.get("no_phi_corpus"))
    smoke = _mapping(payload.get("live_smoke_evidence_refs"))
    commit = _mapping(payload.get("current_commit_binding"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    reviewer = _mapping(payload.get("reviewer_approval"))

    return ExternalProviderContractAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        **{
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
        },
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        credential_refs_complete=_section_complete(
            payload,
            "credential_secret_refs",
            REQUIRED_CREDENTIAL_FIELDS,
        ),
        legal_terms_refs_complete=_section_complete(
            payload,
            "legal_residency_approval",
            REQUIRED_LEGAL_FIELDS,
        )
        and _section_complete(
            payload,
            "zero_retention_no_training_terms",
            REQUIRED_ZERO_RETENTION_FIELDS,
        ),
        no_phi_corpus_shape_valid=_section_complete(
            payload,
            "no_phi_corpus",
            REQUIRED_CORPUS_FIELDS,
        )
        and corpus.get("contains_phi") is False,
        live_smoke_refs_complete=_section_complete(
            payload,
            "live_smoke_evidence_refs",
            REQUIRED_LIVE_SMOKE_FIELDS,
        ),
        reviewed_commit_sha=_text(commit.get("commit_sha")),
        reviewed_commit_range=_text(commit.get("commit_range")),
        provider_id=_text(credentials.get("provider_id")),
        provider_region=_text(legal.get("provider_region")),
        smoke_result_ref=_text(smoke.get("smoke_result_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_id=_text(reviewer.get("reviewer_id")),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=missing,
        rejected=rejected,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()
