"""PHASE-22 current-head model cache provenance closure lane.

This module validates a stricter local acceptance packet for PHASE-22 model
cache provenance closure. It is fail-closed for current HEAD/range binding,
freshness, approved-manifest refs, reproduced-cache refs, license-chain refs,
model digest/provenance refs, runtime-load smoke refs, aggregate/ledger refs,
PR/check refs, reviewer approval refs, placeholders, local/mock refs,
secret-like data, and BHS 100 overclaims.

The validator does not dereference artifacts, authenticate reviewers, reproduce
the cache, update score files, update ledgers, or make PHASE-22 claimable.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-22"
CURRENT_PHASE22_SCORE_CONTEXT = 82
MAX_EVIDENCE_AGE_DAYS = 14

TEMPLATE_ARTIFACT_TYPE = (
    "phase22_model_cache_current_head_provenance_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase22_model_cache_current_head_provenance_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase22.model_cache_current_head_provenance_closure_acceptance_packet_"
    "template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase22.model_cache_current_head_provenance_closure_acceptance_packet.v1"
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "generated_at",
    "template_notice",
    "brutal_honesty_kit",
    "subject",
    "approved_model_cache_manifest",
    "reproduced_cache_evidence",
    "approved_license_chain",
    "model_digest_provenance",
    "runtime_load_smoke_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval",
    "redaction_scan",
    "closure_guardrails",
    "remaining_blockers",
)
REQUIRED_BHK_FIELDS = ("name", "version")
REQUIRED_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "phase_id",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "packet_scope",
    "model_cache_scope",
)
REQUIRED_MANIFEST_FIELDS = (
    "status",
    "manifest_ref",
    "manifest_sha256",
    "manifest_version",
    "artifact_count",
    "artifact_digest_manifest_ref",
    "artifact_digest_manifest_sha256",
    "manifest_review_ref",
    "manifest_review_sha256",
    "approved_at",
    "reviewed_head_sha",
    "reviewed_commit_range",
)
REQUIRED_REPRODUCTION_FIELDS = (
    "status",
    "reproduction_run_ref",
    "reproduction_run_sha256",
    "fresh_checkout_ref",
    "fresh_checkout_sha256",
    "regenerated_hashes_ref",
    "regenerated_hashes_sha256",
    "cache_boundary_ref",
    "cache_boundary_sha256",
    "reproduction_command_ref",
    "reproduction_command_sha256",
    "reproduced_from_clean_checkout",
    "hashes_match_manifest",
    "reproduced_at",
    "reviewed_head_sha",
    "reviewed_commit_range",
)
REQUIRED_LICENSE_FIELDS = (
    "status",
    "license_chain_ref",
    "license_chain_sha256",
    "acquisition_evidence_ref",
    "acquisition_evidence_sha256",
    "license_review_ref",
    "license_review_sha256",
    "approved_licenses",
    "rejected_licenses",
    "reviewer_approved",
    "approved_at",
    "reviewed_head_sha",
    "reviewed_commit_range",
)
REQUIRED_PROVENANCE_FIELDS = (
    "status",
    "model_id",
    "source_model_id",
    "revision",
    "weights_sha256",
    "provenance_ref",
    "provenance_sha256",
    "sbom_ref",
    "sbom_sha256",
    "slsa_provenance_ref",
    "slsa_provenance_sha256",
    "intoto_attestation_ref",
    "intoto_attestation_sha256",
    "digest_review_ref",
    "digest_review_sha256",
    "captured_at",
    "reviewed_head_sha",
    "reviewed_commit_range",
)
REQUIRED_RUNTIME_FIELDS = (
    "status",
    "smoke_result_ref",
    "smoke_result_sha256",
    "runtime_config_ref",
    "runtime_config_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "loaded_model_id",
    "loaded_weights_sha256",
    "model_loaded",
    "response_bound_to_model_digest",
    "mock_provider_used",
    "smoke_completed_at",
    "reviewed_head_sha",
    "reviewed_commit_range",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_recompute_ref",
    "aggregate_recompute_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "phase22_ledger_entry_ref",
    "phase22_ledger_entry_sha256",
    "reviewed_head_sha",
    "reviewed_commit_range",
    "refs_bind_current_commit",
    "generated_at",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "pr_head_sha",
    "branch_ref",
    "required_checks_ref",
    "required_checks_sha256",
    "hosted_checks_ref",
    "hosted_checks_sha256",
    "focused_test_result_ref",
    "focused_test_result_sha256",
    "strict_bhk_gate_ref",
    "strict_bhk_gate_sha256",
    "checked_at",
    "reviewed_commit_range",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "approval_ref",
    "approval_sha256",
    "review_notes_ref",
    "review_notes_sha256",
    "reviewed_at",
    "independent_reviewer",
    "reviewer_not_author",
    "authority_scope",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
)
REQUIRED_REDACTION_SCAN_FIELDS = (
    "status",
    "scan_ref",
    "scan_sha256",
    "scan_completed_at",
    "findings",
    "redacted_values_only",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "phase22_claimable_100",
    "production_or_live_bhs_claimed",
    "helper_verifies_artifact_existence",
    "helper_verifies_digest_contents",
    "helper_reproduces_model_cache",
    "references_verified_by_helper",
    "local_shape_only",
    "local_shape_validation_can_raise_official_bhs",
    "no_scorecard_update",
    "no_aggregate_update",
    "no_ledger_update",
)

SECTION_FIELDS = {
    "subject": REQUIRED_SUBJECT_FIELDS,
    "approved_model_cache_manifest": REQUIRED_MANIFEST_FIELDS,
    "reproduced_cache_evidence": REQUIRED_REPRODUCTION_FIELDS,
    "approved_license_chain": REQUIRED_LICENSE_FIELDS,
    "model_digest_provenance": REQUIRED_PROVENANCE_FIELDS,
    "runtime_load_smoke_refs": REQUIRED_RUNTIME_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "reviewer_approval": REQUIRED_REVIEWER_FIELDS,
    "redaction_scan": REQUIRED_REDACTION_SCAN_FIELDS,
    "closure_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

PACKET_STATUS_VALUES = frozenset(
    {
        "aggregate_ledger_refs_supplied",
        "approved_license_chain_refs_supplied",
        "approved_manifest_refs_supplied",
        "current_head_provenance_closure_refs_supplied",
        "focused_checks_refs_supplied",
        "local_shape_only_not_official",
        "model_digest_provenance_refs_supplied",
        "pending_external_validation",
        "pr_check_refs_supplied",
        "redaction_scan_refs_supplied",
        "reproduced_cache_refs_supplied",
        "reviewer_approval_refs_supplied",
        "runtime_load_smoke_refs_supplied",
    }
)
TEMPLATE_STATUS_VALUES = frozenset(
    {
        "missing_real_evidence",
        "template_non_evidence",
        "template_required",
    }
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "api_key",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "credentials",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "session_token",
        "token",
    }
)
CLAIMING_STATUS_VALUES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "production_complete",
        "ready",
        "ready_for_bhs_100",
        "ready_for_claim",
        "reviewed-pass",
        "score100",
        "validated",
    }
)
PLACEHOLDER_PATTERN = re.compile(
    r"(<[^>]+>|path-to|sha256-of|placeholder|replace[-_ ]?me|todo|tbd)",
    re.IGNORECASE,
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|127\.0\.0\.1|::1|0\.0\.0\.0|local|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake|"
    r"tmp|test|tests|template|evidence-templates)($|[/\\_.:@-])",
    re.IGNORECASE,
)
VALID_REF_PATTERN = re.compile(
    r"^(https|s3|gs|az|oci|artifact|evidence)://[^\s<>]+$",
    re.IGNORECASE,
)
SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")
GIT_SHA_PATTERN = re.compile(r"^[a-f0-9]{40}$")
SECRET_VALUE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{12,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._-]{12,}", re.IGNORECASE),
)
OVERCLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(BHS\s*100\s*(is|now|ready|claimable)|claimable\s*100\s*(true|"
    r"achieved|ready)|production\s+complete|official\s+BHS\s*score\s*100|"
    r"score\s*100\s*/\s*100)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "PHASE-22 current-head provenance closure validation is local shape-only.",
    "A real approved model cache manifest must be externally authenticated "
    "with model artifact digests.",
    "A clean-checkout cache reproduction run must be externally authenticated "
    "with regenerated hashes matching the approved manifest.",
    "The approved license chain must be externally reviewed against acquisition "
    "evidence for each model artifact.",
    "Model digest, SBOM, SLSA, and in-toto provenance refs must be externally "
    "authenticated.",
    "Runtime load smoke refs must prove the current approved model digest loaded "
    "without a mock provider.",
    "Aggregate/ledger refs, PR/check refs, reviewer approval, redaction scan, "
    "and current HEAD/range binding must be externally reviewed.",
    "This helper makes no scorecard, aggregate, ledger, production/live, or "
    "claimable BHS 100 update.",
)


@dataclass(frozen=True)
class Phase22ModelCacheCurrentHeadProvenanceClosureAcceptanceResult:
    """Structured result for PHASE-22 current-head provenance closure checks."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    current_head_provenance_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    approved_manifest_ref: str
    reproduction_run_ref: str
    license_chain_ref: str
    provenance_ref: str
    runtime_smoke_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    redaction_scan_ref: str
    validated_sections: list[str]
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_claims_official_bhs_movement: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase22_model_cache_current_head_provenance_closure_acceptance_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-22 current-head provenance closure contract."""

    return {
        "phase": PHASE_ID,
        "current_phase22_score_context": CURRENT_PHASE22_SCORE_CONTEXT,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "max_evidence_age_days": MAX_EVIDENCE_AGE_DAYS,
        "required_sections": list(SECTION_FIELDS),
        "requires_approved_model_cache_manifest": True,
        "requires_reproduced_cache_evidence": True,
        "requires_approved_license_chain": True,
        "requires_model_digest_and_provenance": True,
        "requires_runtime_load_smoke_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_reviewer_approval": True,
        "requires_current_head_binding": True,
        "rejects_templates_as_evidence": True,
        "rejects_stale_data": True,
        "rejects_placeholders": True,
        "rejects_local_mock_dev_refs": True,
        "rejects_secret_like_keys": True,
        "rejects_secret_like_values": True,
        "rejects_bhs_100_overclaims": True,
        "helper_verifies_artifact_existence": False,
        "helper_verifies_digest_contents": False,
        "helper_reproduces_model_cache": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_without_external_authentication": 0,
        "claimable_100_without_external_authentication": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase22_model_cache_current_head_provenance_closure_acceptance_blockers()
        ),
    }


def phase22_model_cache_current_head_provenance_closure_acceptance_blockers() -> (
    list[str]
):
    """Return blockers left after local current-head closure validation."""

    return list(BHS_100_BLOCKERS)


def model_cache_current_head_provenance_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return the checked-in PHASE-22 current-head closure non-evidence template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": "template_non_evidence",
        "generated_at": "<capture-timestamp>",
        "template_notice": (
            "This file is a template only. It is not model cache proof, "
            "license approval proof, runtime smoke proof, reviewer proof, "
            "or claimable BHS 100 evidence."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "subject": {
            "repository": "EDC_TRANSLATION",
            "branch": "<reviewed-branch>",
            "phase_id": PHASE_ID,
            "current_head_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
            "generated_at": "<capture-timestamp>",
            "packet_scope": "template_required",
            "model_cache_scope": "requires_real_current_head_provenance_closure",
        },
        "approved_model_cache_manifest": {
            "status": "template_required",
            "manifest_ref": "<reviewed-approved-model-cache-manifest-ref>",
            "manifest_sha256": "<sha256-of-model-cache-manifest>",
            "manifest_version": "<approved-manifest-version>",
            "artifact_count": "<integer-greater-than-or-equal-to-1>",
            "artifact_digest_manifest_ref": "<reviewed-artifact-digests-ref>",
            "artifact_digest_manifest_sha256": "<sha256-of-artifact-digests>",
            "manifest_review_ref": "<reviewed-manifest-approval-ref>",
            "manifest_review_sha256": "<sha256-of-manifest-approval>",
            "approved_at": "<approval-timestamp>",
            "reviewed_head_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "reproduced_cache_evidence": {
            "status": "template_required",
            "reproduction_run_ref": "<reviewed-cache-reproduction-run-ref>",
            "reproduction_run_sha256": "<sha256-of-cache-reproduction-run>",
            "fresh_checkout_ref": "<reviewed-fresh-checkout-proof-ref>",
            "fresh_checkout_sha256": "<sha256-of-fresh-checkout-proof>",
            "regenerated_hashes_ref": "<reviewed-regenerated-hashes-ref>",
            "regenerated_hashes_sha256": "<sha256-of-regenerated-hashes>",
            "cache_boundary_ref": "<reviewed-cache-boundary-ref>",
            "cache_boundary_sha256": "<sha256-of-cache-boundary>",
            "reproduction_command_ref": "<reviewed-reproduction-command-ref>",
            "reproduction_command_sha256": "<sha256-of-reproduction-command>",
            "reproduced_from_clean_checkout": "<true-after-real-review>",
            "hashes_match_manifest": "<true-after-real-review>",
            "reproduced_at": "<reproduction-timestamp>",
            "reviewed_head_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "approved_license_chain": {
            "status": "template_required",
            "license_chain_ref": "<reviewed-license-chain-ref>",
            "license_chain_sha256": "<sha256-of-license-chain>",
            "acquisition_evidence_ref": "<reviewed-acquisition-evidence-ref>",
            "acquisition_evidence_sha256": "<sha256-of-acquisition-evidence>",
            "license_review_ref": "<reviewed-license-approval-ref>",
            "license_review_sha256": "<sha256-of-license-approval>",
            "approved_licenses": ["<approved-license-id>"],
            "rejected_licenses": [],
            "reviewer_approved": "<true-after-real-review>",
            "approved_at": "<approval-timestamp>",
            "reviewed_head_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "model_digest_provenance": {
            "status": "template_required",
            "model_id": "<approved-model-id>",
            "source_model_id": "<source-model-id>",
            "revision": "<source-model-revision>",
            "weights_sha256": "<sha256-of-model-weights>",
            "provenance_ref": "<reviewed-model-provenance-ref>",
            "provenance_sha256": "<sha256-of-model-provenance>",
            "sbom_ref": "<reviewed-model-sbom-ref>",
            "sbom_sha256": "<sha256-of-model-sbom>",
            "slsa_provenance_ref": "<reviewed-slsa-provenance-ref>",
            "slsa_provenance_sha256": "<sha256-of-slsa-provenance>",
            "intoto_attestation_ref": "<reviewed-intoto-attestation-ref>",
            "intoto_attestation_sha256": "<sha256-of-intoto-attestation>",
            "digest_review_ref": "<reviewed-digest-review-ref>",
            "digest_review_sha256": "<sha256-of-digest-review>",
            "captured_at": "<capture-timestamp>",
            "reviewed_head_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "runtime_load_smoke_refs": {
            "status": "template_required",
            "smoke_result_ref": "<reviewed-runtime-load-smoke-result-ref>",
            "smoke_result_sha256": "<sha256-of-runtime-load-smoke-result>",
            "runtime_config_ref": "<reviewed-runtime-config-ref>",
            "runtime_config_sha256": "<sha256-of-runtime-config>",
            "command_transcript_ref": "<reviewed-command-transcript-ref>",
            "command_transcript_sha256": "<sha256-of-command-transcript>",
            "loaded_model_id": "<approved-model-id>",
            "loaded_weights_sha256": "<sha256-of-loaded-model-weights>",
            "model_loaded": "<true-after-real-review>",
            "response_bound_to_model_digest": "<true-after-real-review>",
            "mock_provider_used": "<false-after-real-review>",
            "smoke_completed_at": "<smoke-timestamp>",
            "reviewed_head_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "aggregate_ledger_refs": {
            "status": "template_required",
            "aggregate_breakdown_ref": "<reviewed-aggregate-breakdown-ref>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
            "aggregate_recompute_ref": "<reviewed-aggregate-recompute-ref>",
            "aggregate_recompute_sha256": "<sha256-of-aggregate-recompute>",
            "bhs_ledger_ref": "<reviewed-bhs-ledger-ref>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
            "phase22_ledger_entry_ref": "<reviewed-phase22-ledger-entry-ref>",
            "phase22_ledger_entry_sha256": "<sha256-of-phase22-ledger-entry>",
            "reviewed_head_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
            "refs_bind_current_commit": "<true-after-real-review>",
            "generated_at": "<capture-timestamp>",
        },
        "pr_check_refs": {
            "status": "template_required",
            "pr_ref": "<reviewed-pr-ref>",
            "pr_head_sha": "<reviewed-pr-head-sha>",
            "branch_ref": "<reviewed-branch-ref>",
            "required_checks_ref": "<reviewed-required-checks-ref>",
            "required_checks_sha256": "<sha256-of-required-checks>",
            "hosted_checks_ref": "<reviewed-hosted-checks-ref>",
            "hosted_checks_sha256": "<sha256-of-hosted-checks>",
            "focused_test_result_ref": "<reviewed-focused-test-result-ref>",
            "focused_test_result_sha256": "<sha256-of-focused-test-result>",
            "strict_bhk_gate_ref": "<reviewed-strict-bhk-gate-ref>",
            "strict_bhk_gate_sha256": "<sha256-of-strict-bhk-gate>",
            "checked_at": "<check-timestamp>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "reviewer_approval": {
            "status": "template_required",
            "reviewer_id": "<independent-reviewer-id>",
            "candidate_implementer_id": "<candidate-implementer-id>",
            "reviewer_identity_ref": "<reviewed-reviewer-identity-ref>",
            "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
            "reviewer_independence_ref": "<reviewed-reviewer-independence-ref>",
            "reviewer_independence_sha256": "<sha256-of-reviewer-independence>",
            "approval_ref": "<reviewed-model-cache-approval-ref>",
            "approval_sha256": "<sha256-of-model-cache-approval>",
            "review_notes_ref": "<reviewed-review-notes-ref>",
            "review_notes_sha256": "<sha256-of-review-notes>",
            "reviewed_at": "<review-timestamp>",
            "independent_reviewer": "<true-after-real-review>",
            "reviewer_not_author": "<true-after-real-review>",
            "authority_scope": "PHASE-22 model cache provenance closure",
            "decision_claims_official_bhs": False,
            "decision_claims_claimable_100": False,
        },
        "redaction_scan": {
            "status": "template_required",
            "scan_ref": "<reviewed-redaction-scan-ref>",
            "scan_sha256": "<sha256-of-redaction-scan>",
            "scan_completed_at": "<scan-timestamp>",
            "findings": [],
            "redacted_values_only": "<true-after-real-review>",
        },
        "closure_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase22_claimable_100": False,
            "production_or_live_bhs_claimed": False,
            "helper_verifies_artifact_existence": False,
            "helper_verifies_digest_contents": False,
            "helper_reproduces_model_cache": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "local_shape_validation_can_raise_official_bhs": False,
            "no_scorecard_update": True,
            "no_aggregate_update": True,
            "no_ledger_update": True,
        },
        "remaining_blockers": list(BHS_100_BLOCKERS),
    }


def load_model_cache_current_head_provenance_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-22 current-head closure template."""

    return validate_model_cache_current_head_provenance_closure_acceptance_packet_template(
        _load_json_object(path)
    )


def validate_model_cache_current_head_provenance_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in PHASE-22 current-head closure template."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
        current_time=None,
    )


def validate_model_cache_current_head_provenance_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase22",
    current_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-22 current-head closure packet.

    A valid result only means the local packet shape is internally complete,
    fresh, and bound to the supplied commit context. This helper always keeps
    official BHS score and claimability at zero/false.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        current_time=current_time,
    )


def phase22_model_cache_current_head_provenance_closure_acceptance_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase22",
    current_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Return a nonclaiming summary for the PHASE-22 current-head lane."""

    result = validate_model_cache_current_head_provenance_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        current_time=current_time,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "current_head_provenance_closure_refs_supplied"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "current_head_provenance_closure_refs_complete": result[
            "current_head_provenance_closure_refs_complete"
        ],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "validation": result,
        "remaining_blockers_for_bhs_100": (
            phase22_model_cache_current_head_provenance_closure_acceptance_blockers()
        ),
    }


def _load_json_object(path: str | Path) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    current_time: datetime | str | None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            refs_complete=False,
            packet={},
            missing=[],
            rejected=[
                "PHASE-22 current-head provenance closure acceptance packet "
                "must be a JSON object"
            ],
            scope=f"phase22_current_head_provenance_closure_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)
    _validate_required_sections(payload, missing)

    if mode == "template":
        _validate_template_statuses(payload, rejected)
        valid = not missing and not rejected
        return _result(
            template_shape_valid=valid,
            packet_shape_valid=False,
            refs_complete=False,
            packet=payload,
            missing=missing,
            rejected=rejected,
            scope="phase22_current_head_provenance_closure_template_validation",
        )

    now = _coerce_current_time(current_time)
    _reject_recursive_placeholders(payload, rejected=rejected)
    _reject_recursive_secret_like_data(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)

    _validate_subject(
        _mapping(payload.get("subject")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        rejected=rejected,
    )
    manifest_complete = _validate_manifest(
        _mapping(payload.get("approved_model_cache_manifest")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        rejected=rejected,
    )
    reproduction_complete = _validate_reproduction(
        _mapping(payload.get("reproduced_cache_evidence")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        rejected=rejected,
    )
    license_complete = _validate_license_chain(
        _mapping(payload.get("approved_license_chain")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        rejected=rejected,
    )
    provenance_complete = _validate_provenance(
        _mapping(payload.get("model_digest_provenance")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        rejected=rejected,
    )
    runtime_complete = _validate_runtime_smoke(
        _mapping(payload.get("runtime_load_smoke_refs")),
        provenance=_mapping(payload.get("model_digest_provenance")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger(
        _mapping(payload.get("aggregate_ledger_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        rejected=rejected,
    )
    pr_complete = _validate_pr_checks(
        _mapping(payload.get("pr_check_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        rejected=rejected,
    )
    reviewer_complete = _validate_reviewer_approval(
        _mapping(payload.get("reviewer_approval")),
        implementer_id=implementer_id,
        current_time=now,
        rejected=rejected,
    )
    redaction_complete = _validate_redaction_scan(
        _mapping(payload.get("redaction_scan")),
        current_time=now,
        rejected=rejected,
    )
    _validate_guardrails(_mapping(payload.get("closure_guardrails")), rejected)
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)
    _validate_top_level_generated_at(payload.get("generated_at"), now, rejected)

    refs_complete = all(
        (
            manifest_complete,
            reproduction_complete,
            license_complete,
            provenance_complete,
            runtime_complete,
            aggregate_complete,
            pr_complete,
            reviewer_complete,
            redaction_complete,
        )
    )
    valid = refs_complete and not missing and not rejected
    return _result(
        template_shape_valid=False,
        packet_shape_valid=valid,
        refs_complete=refs_complete,
        packet=payload,
        missing=missing,
        rejected=rejected,
        scope="phase22_current_head_provenance_closure_packet_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields("", payload, REQUIRED_TOP_LEVEL_FIELDS, missing)
    expected_artifact = (
        TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    )
    expected_schema = (
        TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    )
    expected_template_only = mode == "template"

    if payload.get("artifact_type") != expected_artifact:
        if mode == "packet" and payload.get("template_only") is True:
            rejected.append(
                "current-head provenance closure acceptance packet template "
                "must not be used as evidence"
            )
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        expected = "true" if expected_template_only else "false"
        rejected.append(f"template_only must be {expected}")

    evidence_status = payload.get("evidence_status")
    if mode == "template":
        if evidence_status != "template_non_evidence":
            rejected.append("evidence_status must be template_non_evidence")
        return
    if evidence_status not in PACKET_STATUS_VALUES:
        rejected.append("evidence_status is not an accepted fail-closed status")


def _validate_bhk(
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields("brutal_honesty_kit", section, REQUIRED_BHK_FIELDS, missing)
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_required_sections(payload: Mapping[str, Any], missing: list[str]) -> None:
    for section_name, fields in SECTION_FIELDS.items():
        section = payload.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(section_name)
            continue
        _require_fields(section_name, section, fields, missing)


def _validate_template_statuses(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not path.endswith(".status") and path != "evidence_status":
            continue
        if isinstance(value, str) and value not in TEMPLATE_STATUS_VALUES:
            rejected.append(
                f"{path} must be one of {', '.join(sorted(TEMPLATE_STATUS_VALUES))}"
            )


def _validate_subject(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    rejected: list[str],
) -> None:
    if section.get("phase_id") != PHASE_ID:
        rejected.append("subject.phase_id must be PHASE-22")
    _validate_commit_values(
        "subject",
        section.get("current_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "subject.generated_at",
        section.get("generated_at"),
        current_time=current_time,
        rejected=rejected,
    )


def _validate_manifest(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "approved_model_cache_manifest"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        ("manifest_ref", "artifact_digest_manifest_ref", "manifest_review_ref"),
        rejected,
    )
    artifact_count = section.get("artifact_count")
    if not isinstance(artifact_count, int) or artifact_count < 1:
        rejected.append(
            "approved_model_cache_manifest.artifact_count must be an integer >= 1"
        )
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "approved_model_cache_manifest.approved_at",
        section.get("approved_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        ("manifest_ref", "artifact_digest_manifest_ref", "manifest_review_ref"),
    )


def _validate_reproduction(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "reproduced_cache_evidence"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "reproduction_run_ref",
            "fresh_checkout_ref",
            "regenerated_hashes_ref",
            "cache_boundary_ref",
            "reproduction_command_ref",
        ),
        rejected,
    )
    _validate_true(
        "reproduced_cache_evidence.reproduced_from_clean_checkout",
        section.get("reproduced_from_clean_checkout"),
        rejected,
    )
    _validate_true(
        "reproduced_cache_evidence.hashes_match_manifest",
        section.get("hashes_match_manifest"),
        rejected,
    )
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "reproduced_cache_evidence.reproduced_at",
        section.get("reproduced_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        (
            "reproduction_run_ref",
            "fresh_checkout_ref",
            "regenerated_hashes_ref",
            "cache_boundary_ref",
            "reproduction_command_ref",
        ),
    )


def _validate_license_chain(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "approved_license_chain"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        ("license_chain_ref", "acquisition_evidence_ref", "license_review_ref"),
        rejected,
    )
    if not _is_non_empty_string_list(section.get("approved_licenses")):
        rejected.append(
            "approved_license_chain.approved_licenses must be a non-empty list"
        )
    if _string_list(section.get("rejected_licenses")):
        rejected.append("approved_license_chain.rejected_licenses must be empty")
    _validate_true(
        "approved_license_chain.reviewer_approved",
        section.get("reviewer_approved"),
        rejected,
    )
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "approved_license_chain.approved_at",
        section.get("approved_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        ("license_chain_ref", "acquisition_evidence_ref", "license_review_ref"),
    )


def _validate_provenance(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "model_digest_provenance"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "provenance_ref",
            "sbom_ref",
            "slsa_provenance_ref",
            "intoto_attestation_ref",
            "digest_review_ref",
        ),
        rejected,
    )
    _validate_sha256(prefix, "weights_sha256", section.get("weights_sha256"), rejected)
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "model_digest_provenance.captured_at",
        section.get("captured_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        (
            "provenance_ref",
            "sbom_ref",
            "slsa_provenance_ref",
            "intoto_attestation_ref",
            "digest_review_ref",
        ),
    )


def _validate_runtime_smoke(
    section: Mapping[str, Any],
    *,
    provenance: Mapping[str, Any],
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "runtime_load_smoke_refs"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        ("smoke_result_ref", "runtime_config_ref", "command_transcript_ref"),
        rejected,
    )
    _validate_sha256(
        prefix,
        "loaded_weights_sha256",
        section.get("loaded_weights_sha256"),
        rejected,
    )
    if section.get("loaded_model_id") != provenance.get("model_id"):
        rejected.append("runtime_load_smoke_refs.loaded_model_id must match model_id")
    if section.get("loaded_weights_sha256") != provenance.get("weights_sha256"):
        rejected.append(
            "runtime_load_smoke_refs.loaded_weights_sha256 must match weights_sha256"
        )
    _validate_true(
        "runtime_load_smoke_refs.model_loaded",
        section.get("model_loaded"),
        rejected,
    )
    _validate_true(
        "runtime_load_smoke_refs.response_bound_to_model_digest",
        section.get("response_bound_to_model_digest"),
        rejected,
    )
    if section.get("mock_provider_used") is not False:
        rejected.append("runtime_load_smoke_refs.mock_provider_used must be false")
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "runtime_load_smoke_refs.smoke_completed_at",
        section.get("smoke_completed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        ("smoke_result_ref", "runtime_config_ref", "command_transcript_ref"),
    )


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_refs"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "aggregate_breakdown_ref",
            "aggregate_recompute_ref",
            "bhs_ledger_ref",
            "phase22_ledger_entry_ref",
        ),
        rejected,
    )
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_true(
        "aggregate_ledger_refs.refs_bind_current_commit",
        section.get("refs_bind_current_commit"),
        rejected,
    )
    _validate_fresh_timestamp(
        "aggregate_ledger_refs.generated_at",
        section.get("generated_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        (
            "aggregate_breakdown_ref",
            "aggregate_recompute_ref",
            "bhs_ledger_ref",
            "phase22_ledger_entry_ref",
        ),
    )


def _validate_pr_checks(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "pr_check_refs"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "required_checks_ref",
            "hosted_checks_ref",
            "focused_test_result_ref",
            "strict_bhk_gate_ref",
        ),
        rejected,
    )
    if not _is_real_ref(section.get("pr_ref")):
        rejected.append("pr_check_refs.pr_ref must reference a real current artifact")
    if _has_placeholder_or_local_ref(section.get("branch_ref")):
        rejected.append("pr_check_refs.branch_ref must not reference local/mock/dev data")
    pr_head_sha = section.get("pr_head_sha")
    if not isinstance(pr_head_sha, str) or not GIT_SHA_PATTERN.fullmatch(pr_head_sha):
        rejected.append("pr_check_refs.pr_head_sha must be a 40-character hex SHA")
    elif pr_head_sha != current_commit_sha:
        rejected.append("pr_check_refs.pr_head_sha does not match current HEAD")
    reviewed_range = section.get("reviewed_commit_range")
    if reviewed_range != current_commit_range:
        rejected.append("pr_check_refs.reviewed_commit_range does not match reviewed range")
    _validate_fresh_timestamp(
        "pr_check_refs.checked_at",
        section.get("checked_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        (
            "required_checks_ref",
            "hosted_checks_ref",
            "focused_test_result_ref",
            "strict_bhk_gate_ref",
        ),
    ) and _is_real_ref(section.get("pr_ref"))


def _validate_reviewer_approval(
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "reviewer_approval"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "reviewer_identity_ref",
            "reviewer_independence_ref",
            "approval_ref",
            "review_notes_ref",
        ),
        rejected,
    )
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if not reviewer_id:
        rejected.append("reviewer_approval.reviewer_id must be supplied")
    if reviewer_id and candidate_id and reviewer_id == candidate_id:
        rejected.append(
            "reviewer_approval.reviewer_id must not match candidate_implementer_id"
        )
    if reviewer_id and implementer_id and reviewer_id == implementer_id:
        rejected.append("reviewer_approval.reviewer_id must not match implementer_id")
    _validate_true(
        "reviewer_approval.independent_reviewer",
        section.get("independent_reviewer"),
        rejected,
    )
    _validate_true(
        "reviewer_approval.reviewer_not_author",
        section.get("reviewer_not_author"),
        rejected,
    )
    if "phase-22" not in str(section.get("authority_scope", "")).lower():
        rejected.append("reviewer_approval.authority_scope must include PHASE-22")
    _validate_false(
        "reviewer_approval.decision_claims_official_bhs",
        section.get("decision_claims_official_bhs"),
        rejected,
    )
    _validate_false(
        "reviewer_approval.decision_claims_claimable_100",
        section.get("decision_claims_claimable_100"),
        rejected,
    )
    _validate_fresh_timestamp(
        "reviewer_approval.reviewed_at",
        section.get("reviewed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        (
            "reviewer_identity_ref",
            "reviewer_independence_ref",
            "approval_ref",
            "review_notes_ref",
        ),
    )


def _validate_redaction_scan(
    section: Mapping[str, Any],
    *,
    current_time: datetime,
    rejected: list[str],
) -> bool:
    prefix = "redaction_scan"
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(prefix, section, ("scan_ref",), rejected)
    _validate_fresh_timestamp(
        "redaction_scan.scan_completed_at",
        section.get("scan_completed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    if _string_list(section.get("findings")):
        rejected.append("redaction_scan.findings must be empty")
    if section.get("redacted_values_only") is not True:
        rejected.append("redaction_scan.redacted_values_only must be true")
    return _section_refs_complete(section, ("scan_ref",))


def _validate_guardrails(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append("closure_guardrails.official_bhs_score must be null or 0")
    for field in (
        "claimable_100",
        "phase22_claimable_100",
        "production_or_live_bhs_claimed",
        "helper_verifies_artifact_existence",
        "helper_verifies_digest_contents",
        "helper_reproduces_model_cache",
        "references_verified_by_helper",
        "local_shape_validation_can_raise_official_bhs",
    ):
        _validate_false(f"closure_guardrails.{field}", section.get(field), rejected)
    for field in (
        "local_shape_only",
        "no_scorecard_update",
        "no_aggregate_update",
        "no_ledger_update",
    ):
        if section.get(field) is not True:
            rejected.append(f"closure_guardrails.{field} must be true")


def _validate_remaining_blockers(value: Any, rejected: list[str]) -> None:
    blockers = _string_list(value)
    if not blockers:
        rejected.append("remaining_blockers must document external blockers")
        return
    if not any("external" in blocker.lower() for blocker in blockers):
        rejected.append("remaining_blockers must include external review limits")


def _validate_top_level_generated_at(
    value: Any,
    current_time: datetime,
    rejected: list[str],
) -> None:
    _validate_fresh_timestamp(
        "generated_at",
        value,
        current_time=current_time,
        rejected=rejected,
    )


def _require_fields(
    prefix: str,
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    missing: list[str],
) -> None:
    for field in fields:
        value = section.get(field)
        if field in {"findings", "rejected_licenses"} and value == []:
            continue
        if field in {
            "claimable_100",
            "decision_claims_claimable_100",
            "decision_claims_official_bhs",
            "helper_reproduces_model_cache",
            "helper_verifies_artifact_existence",
            "helper_verifies_digest_contents",
            "local_shape_validation_can_raise_official_bhs",
            "phase22_claimable_100",
            "production_or_live_bhs_claimed",
            "references_verified_by_helper",
        } and value is False:
            continue
        if field == "official_bhs_score" and value in (0, None):
            continue
        if value is None or value == "" or value == []:
            path = f"{prefix}.{field}" if prefix else field
            missing.append(path)


def _validate_status(prefix: str, value: Any, rejected: list[str]) -> None:
    status = str(value).strip()
    if status in CLAIMING_STATUS_VALUES:
        rejected.append(f"{prefix}.status must not claim approval or completion")
    if status and status not in PACKET_STATUS_VALUES:
        rejected.append(f"{prefix}.status is not an accepted fail-closed status")


def _validate_ref_digest_section(
    prefix: str,
    section: Mapping[str, Any],
    ref_fields: tuple[str, ...],
    rejected: list[str],
) -> None:
    for ref_field in ref_fields:
        digest_field = f"{ref_field.removesuffix('_ref')}_sha256"
        if not _is_real_ref(section.get(ref_field)):
            rejected.append(f"{prefix}.{ref_field} must reference a real current artifact")
        _validate_sha256(prefix, digest_field, section.get(digest_field), rejected)


def _validate_commit_values(
    prefix: str,
    head_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head = str(head_sha).strip()
    reviewed_range = str(commit_range).strip()
    if not GIT_SHA_PATTERN.fullmatch(head):
        rejected.append(f"{prefix}.current_head_sha must be a 40-character hex SHA")
    if current_commit_sha and head != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if ".." not in reviewed_range:
        rejected.append(f"{prefix}.reviewed_commit_range must contain '..'")
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match reviewed range")


def _validate_fresh_timestamp(
    path: str,
    value: Any,
    *,
    current_time: datetime,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if parsed > current_time + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
        return
    if current_time - parsed > timedelta(days=MAX_EVIDENCE_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-22 current-head closure")


def _validate_sha256(
    prefix: str,
    field: str,
    value: Any,
    rejected: list[str],
) -> None:
    digest = str(value).strip()
    if not SHA256_PATTERN.fullmatch(digest):
        rejected.append(f"{prefix}.{field} must be a 64-character hex SHA-256")


def _validate_true(path: str, value: Any, rejected: list[str]) -> None:
    if value is not True:
        rejected.append(f"{path} must be true")


def _validate_false(path: str, value: Any, rejected: list[str]) -> None:
    if value is not False:
        rejected.append(f"{path} must be false")


def _section_refs_complete(section: Mapping[str, Any], ref_fields: tuple[str, ...]) -> bool:
    for ref_field in ref_fields:
        digest_field = f"{ref_field.removesuffix('_ref')}_sha256"
        if not _is_real_ref(section.get(ref_field)):
            return False
        if not SHA256_PATTERN.fullmatch(str(section.get(digest_field, "")).strip()):
            return False
    return True


def _is_real_ref(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    ref = value.strip()
    if not ref or _has_placeholder_or_local_ref(ref):
        return False
    return VALID_REF_PATTERN.fullmatch(ref) is not None


def _has_placeholder_or_local_ref(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    text = value.strip()
    return (
        not text
        or PLACEHOLDER_PATTERN.search(text) is not None
        or LOCAL_DEV_REF_PATTERN.search(text) is not None
    )


def _reject_recursive_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_recursive_placeholders(
                nested,
                rejected=rejected,
                path=child_path,
            )
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if isinstance(value, str) and PLACEHOLDER_PATTERN.search(value):
        rejected.append(f"{path} must not contain placeholders")


def _reject_recursive_secret_like_data(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.lower()
            if any(secret_key in lowered for secret_key in FORBIDDEN_SECRET_KEYS):
                rejected.append(f"{child_path} must not appear in closure packet data")
            _reject_recursive_secret_like_data(
                nested,
                rejected=rejected,
                path=child_path,
            )
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_secret_like_data(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            if pattern.search(value):
                rejected.append(f"{path} must not contain secret-like values")
                return


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.lower()
            if lowered in {"claimable_100", "claimable_bhs_100"} and nested is True:
                rejected.append(f"{child_path} must not overclaim BHS 100")
            if lowered in {"official_bhs_score", "official_score"} and nested == 100:
                rejected.append(f"{child_path} must not overclaim current repo BHS 100")
            if lowered == "production_complete" and nested is True:
                rejected.append(f"{child_path} must not claim production completion")
            _reject_recursive_overclaims(nested, rejected=rejected, path=child_path)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if isinstance(value, str):
        text = value.strip()
        lowered = text.lower()
        if lowered in CLAIMING_STATUS_VALUES:
            rejected.append(f"{path} must not claim approval, completion, or BHS 100")
        elif OVERCLAIM_LANGUAGE_PATTERN.search(text):
            rejected.append(f"{path} must not contain BHS 100 overclaim language")


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _coerce_current_time(value: datetime | str | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    parsed = _parse_timestamp(value)
    if parsed is None:
        return datetime.now(UTC)
    return parsed




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _is_non_empty_string_list(value: Any) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def _walk(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    entries: list[tuple[str, Any]] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{prefix}.{key}" if prefix else str(key)
            entries.extend(_walk(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            entries.extend(_walk(child, f"{prefix}[{index}]"))
    else:
        entries.append((prefix, value))
    return entries


def _validated_sections(payload: Mapping[str, Any]) -> list[str]:
    return [
        section
        for section, fields in SECTION_FIELDS.items()
        if isinstance(payload.get(section), Mapping)
        and all(field in payload[section] for field in fields)
    ]


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    refs_complete: bool,
    packet: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    scope: str,
) -> dict[str, Any]:
    subject = _mapping(packet.get("subject"))
    manifest = _mapping(packet.get("approved_model_cache_manifest"))
    reproduction = _mapping(packet.get("reproduced_cache_evidence"))
    license_chain = _mapping(packet.get("approved_license_chain"))
    provenance = _mapping(packet.get("model_digest_provenance"))
    runtime = _mapping(packet.get("runtime_load_smoke_refs"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    reviewer = _mapping(packet.get("reviewer_approval"))
    redaction = _mapping(packet.get("redaction_scan"))

    return Phase22ModelCacheCurrentHeadProvenanceClosureAcceptanceResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(TEMPLATE_SCHEMA_VERSION),
        packet_schema_version=(PACKET_SCHEMA_VERSION),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        current_head_provenance_closure_refs_complete=refs_complete,
        current_head_sha=str(subject.get("current_head_sha", "")),
        reviewed_commit_range=str(subject.get("reviewed_commit_range", "")),
        approved_manifest_ref=str(manifest.get("manifest_ref", "")),
        reproduction_run_ref=str(reproduction.get("reproduction_run_ref", "")),
        license_chain_ref=str(license_chain.get("license_chain_ref", "")),
        provenance_ref=str(provenance.get("provenance_ref", "")),
        runtime_smoke_ref=str(runtime.get("smoke_result_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        reviewer_id=str(reviewer.get("reviewer_id", "")),
        redaction_scan_ref=str(redaction.get("scan_ref", "")),
        validated_sections=_validated_sections(packet),
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        helper_claims_official_bhs_movement=False,
        local_shape_validation_can_raise_official_bhs=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()
