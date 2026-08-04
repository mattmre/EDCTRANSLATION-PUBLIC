"""PHASE-33 ArgoCD/GitOps runtime sync packet validation.

This module validates a local, typed packet shape for ArgoCD runtime sync
evidence. It does not call ArgoCD, Kubernetes, GitHub, reviewers, or BHS
ledgers, and it cannot make official BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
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


PHASE_ID = "PHASE-33"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 72
TEMPLATE_ARTIFACT_TYPE = "phase33_gitops_runtime_sync_packet_template"
PACKET_ARTIFACT_TYPE = "phase33_gitops_runtime_sync_packet"
TEMPLATE_SCHEMA_VERSION = "phase33.gitops_runtime_sync_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase33.gitops_runtime_sync_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_runtime_sync_packet_shape_only"
MAX_RUNTIME_PACKET_AGE_DAYS = 3
MAX_RUNTIME_PACKET_FUTURE_SKEW_MINUTES = 5

REQUIRED_APPLICATION_NAMES = (
    "edc-translation-platform",
    "edc-translation-operators",
    "edc-translation-staging",
    "edc-translation-prod",
)
REQUIRED_EVIDENCE_FAMILIES = (
    "application_status",
    "sync_status",
    "health_status",
    "diff",
    "history",
    "rollback_revision",
    "approved_cluster_context",
)
DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS = frozenset(
    {
        "evidence://phase33/approved-staging-cluster-context.json",
        "evidence://phase33/approved-production-cluster-context.json",
    }
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "aggregate_ledger_binding",
        "application_status",
        "approved_cluster_identity",
        "current_commit_range_binding",
        "diff",
        "git_source_revision",
        "health_status",
        "history",
        "independent_review",
        "pr_checks",
        "redaction_scan",
        "rollback_revision",
        "sync_status",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "freshness_checked_at",
    "brutal_honesty_kit",
    "runtime_subject",
    "cluster_identity_refs",
    "git_source_revision_refs",
    "current_commit_range_refs",
    "application_status_refs",
    "sync_status_refs",
    "health_status_refs",
    "diff_refs",
    "history_refs",
    "rollback_revision_refs",
    "pr_check_refs",
    "aggregate_ledger_refs",
    "command_transcripts_digests",
    "redaction_scan_refs",
    "independent_reviewer_refs",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_RUNTIME_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "environment",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)
REQUIRED_CLUSTER_IDENTITY_FIELDS = (
    "status",
    "environment",
    "approved_context",
    "cluster_context_ref",
    "cluster_context_sha256",
    "cluster_uid_ref",
    "cluster_uid_sha256",
    "argocd_namespace_ref",
    "argocd_namespace_sha256",
    "target_cluster_ref",
    "target_cluster_sha256",
    "context_approval_ref",
    "context_approval_sha256",
    "captured_at",
)
REQUIRED_GIT_SOURCE_FIELDS = (
    "status",
    "source_repo_url",
    "source_target_revision",
    "observed_git_revision",
    "git_source_revision_ref",
    "git_source_revision_sha256",
    "application_source_ref",
    "application_source_sha256",
    "revision_review_ref",
    "revision_review_sha256",
    "current_head_sha",
    "captured_at",
)
REQUIRED_COMMIT_RANGE_FIELDS = (
    "status",
    "current_head_sha",
    "current_commit_range",
    "repository_remote_ref",
    "git_status_ref",
    "git_status_sha256",
    "evidence_bundle_ref",
    "evidence_bundle_sha256",
    "range_review_ref",
    "captured_at",
)
REQUIRED_APPLICATION_STATUS_ITEM_FIELDS = (
    "application_name",
    "application_namespace",
    "application_status_ref",
    "application_status_sha256",
    "application_metadata_ref",
    "application_metadata_sha256",
    "observed_revision",
    "destination_namespace",
    "captured_at",
)
REQUIRED_SYNC_STATUS_ITEM_FIELDS = (
    "application_name",
    "sync_status_ref",
    "sync_status_sha256",
    "sync_operation_ref",
    "sync_operation_sha256",
    "sync_result_ref",
    "sync_result_sha256",
    "captured_at",
)
REQUIRED_HEALTH_STATUS_ITEM_FIELDS = (
    "application_name",
    "health_status_ref",
    "health_status_sha256",
    "resource_health_tree_ref",
    "resource_health_tree_sha256",
    "captured_at",
)
REQUIRED_DIFF_ITEM_FIELDS = (
    "application_name",
    "diff_ref",
    "diff_sha256",
    "diff_summary_ref",
    "diff_summary_sha256",
    "compared_revision",
    "diff_command_ref",
    "diff_command_sha256",
    "captured_at",
)
REQUIRED_HISTORY_ITEM_FIELDS = (
    "application_name",
    "history_ref",
    "history_sha256",
    "history_id_ref",
    "history_id_sha256",
    "operation_state_ref",
    "operation_state_sha256",
    "deployed_revision",
    "captured_at",
)
REQUIRED_ROLLBACK_ITEM_FIELDS = (
    "application_name",
    "rollback_revision_ref",
    "rollback_revision_sha256",
    "rollback_plan_ref",
    "rollback_plan_sha256",
    "rollback_history_ref",
    "rollback_history_sha256",
    "rollback_target_revision",
    "rollback_procedure_ref",
    "rollback_procedure_sha256",
    "captured_at",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "pr_body_validation_ref",
    "strict_bhk_gate_check_ref",
    "review_ref",
    "captured_at",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_integrity_ref",
    "ledger_integrity_sha256",
    "phase_scorecard_ref",
    "strict_bhs_run_ref",
    "aggregate_claims_official_bhs",
    "aggregate_claims_claimable_100",
    "captured_at",
)
REQUIRED_COMMAND_ITEM_FIELDS = (
    "name",
    "command_ref",
    "command_sha256",
    "transcript_ref",
    "transcript_sha256",
    "digest_algorithm",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "captured_at",
)
REQUIRED_REDACTION_SCAN_FIELDS = (
    "status",
    "redaction_scan_ref",
    "redaction_scan_sha256",
    "scanned_refs",
    "scan_result",
    "no_secret_like_keys_found",
    "scanner_version",
    "scanned_at",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_independence_ref",
    "reviewer_separation_ref",
    "review_artifact_ref",
    "review_artifact_sha256",
    "review_transcript_ref",
    "review_transcript_sha256",
    "disproof_attempt_ref",
    "reviewed_at",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_or_live_evidence_claimed",
    "helper_authenticates_reviewed_runtime_evidence",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "template_is_not_evidence",
    "reject_template_as_evidence",
    "reject_placeholders_as_evidence",
    "reject_stale_runtime_timestamps",
    "reject_local_mock_dev_refs",
    "reject_unapproved_cluster_context_refs",
    "require_independent_review",
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {
        "cluster_refs_supplied",
        "digest_refs_supplied",
        "external_review_pending",
        "real_ref_supplied",
        "redaction_refs_supplied",
        "reviewer_refs_supplied",
        "runtime_refs_supplied",
        "shape_only_refs_supplied",
        "transcript_digest_refs_supplied",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "complete",
        "healthy",
        "passed",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "success",
        "synced",
        "validated",
    }
)
REDACTION_CLEAN_RESULTS = frozenset({"clean", "no-secrets-found", "reviewed-clean"})
LOCAL_DEV_ENVIRONMENTS = frozenset(
    {"dev", "development", "kind", "local", "localhost", "mock", "test"}
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "candidate",
        "codex-worker-phase33",
        "implementer",
        "self",
        "self-audit",
        "self-review",
        "same-agent",
        "tbd",
        "todo",
    }
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "auth_token",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "id_token",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset({"no_secret_like_keys_found"})

LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|local|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)
CLAIMING_TEXT_PATTERN = re.compile(
    r"\b(synced|healthy|passed|score[-_ ]?100|bhs[-_ ]?100|claimable)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "Local PHASE-33 runtime sync packet validation is shape-only and cannot "
    "raise official BHS.",
    "Reviewed ArgoCD Application status refs are required for every expected "
    "Application.",
    "Reviewed sync status and health status refs are required for every "
    "expected Application.",
    "Reviewed ArgoCD diff refs are required to show runtime desired/live "
    "comparison.",
    "Reviewed ArgoCD history refs are required for deployed revision history.",
    "Reviewed rollback revision refs and rollback procedure refs are required.",
    "Approved cluster/context identity refs are required and must not be local, "
    "mock, or dev proofs.",
    "Git source revision, current commit/range, PR/check, aggregate/ledger, "
    "command transcript, digest, redaction, and independent reviewer refs must "
    "be externally reviewed.",
    "Official BHS and 100-point claim status remain blocked until real "
    "reviewed ArgoCD runtime evidence exists.",
)


@dataclass(frozen=True)
class Phase33GitOpsRuntimeSyncPacketResult:
    """Structured result for PHASE-33 runtime sync packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_runtime_refs_complete: bool
    validated_evidence_families: list[str]
    missing: list[str]
    rejected: list[str]
    current_commit_sha: str
    current_commit_range: str
    freshness_checked_at: str
    cluster_context_ref: str
    git_source_revision_ref: str
    application_status_ref: str
    sync_status_ref: str
    health_status_ref: str
    diff_ref: str
    history_ref: str
    rollback_revision_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    redaction_scan_ref: str
    independent_reviewer_ref: str
    command_transcript_names: list[str]
    helper_claims_production_or_live_evidence: bool
    helper_authenticates_reviewed_runtime_evidence: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase33_gitops_runtime_sync_packet_contract() -> dict[str, Any]:
    """Return the PHASE-33 ArgoCD runtime sync packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "max_runtime_packet_age_days": MAX_RUNTIME_PACKET_AGE_DAYS,
        "max_runtime_packet_future_skew_minutes": (
            MAX_RUNTIME_PACKET_FUTURE_SKEW_MINUTES
        ),
        "scope": "gitops_runtime_sync_packet_shape_validation",
        "shells_out": False,
        "runs_argocd_or_kubectl": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "required_applications": list(REQUIRED_APPLICATION_NAMES),
        "required_evidence_families": list(REQUIRED_EVIDENCE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "requires_freshness_checked_at": True,
        "default_approved_cluster_context_refs": sorted(
            DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS
        ),
        "requires_application_status_refs": True,
        "requires_sync_status_refs": True,
        "requires_health_status_refs": True,
        "requires_diff_refs": True,
        "requires_history_refs": True,
        "requires_rollback_revision_refs": True,
        "requires_approved_cluster_context_identity_refs": True,
        "requires_git_source_revision_refs": True,
        "requires_current_commit_range_refs": True,
        "requires_pr_check_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_command_transcripts_digests": True,
        "requires_redaction_scan_refs": True,
        "requires_independent_reviewer_refs": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_fake_synced_healthy_passed_score100_claimable_language": True,
        "rejects_local_mock_dev_refs_as_final_cluster_proof": True,
        "rejects_unapproved_cluster_context_refs": True,
        "rejects_missing_status_diff_history_rollback_families": True,
        "rejects_invalid_digests": True,
        "rejects_stale_commit_or_range": True,
        "rejects_stale_runtime_timestamps": True,
        "rejects_secret_like_keys": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_bhs_without_real_reviewed_argocd_runtime_evidence": 0,
        "claimable_100_without_real_reviewed_argocd_runtime_evidence": False,
        "remaining_blockers_for_bhs_100": (
            phase33_gitops_runtime_sync_packet_blockers()
        ),
    }


def load_phase33_gitops_runtime_sync_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-33 runtime sync packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase33_gitops_runtime_sync_packet_template(payload)


def validate_phase33_gitops_runtime_sync_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in PHASE-33 runtime sync template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
        approved_cluster_context_refs=(
            DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS
        ),
    )


def validate_phase33_gitops_runtime_sync_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase33",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-33 runtime sync packet shape.

    A valid result means local refs are complete enough for external review.
    It does not prove the artifacts are authentic or sufficient for official
    BHS movement.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=(
            DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS
            if approved_cluster_context_refs is None
            else frozenset(approved_cluster_context_refs)
        ),
    )


def phase33_gitops_runtime_sync_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase33",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-33 runtime sync packet."""

    result = validate_phase33_gitops_runtime_sync_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )
    return {
        "phase": PHASE_ID,
        "status": "runtime_refs_supplied_for_external_review"
        if result["packet_shape_valid"]
        else "blocked",
        "supplied_runtime_refs_complete": result["supplied_runtime_refs_complete"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "runtime_sync_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase33_gitops_runtime_sync_packet_blockers()
        ),
    }


def phase33_gitops_runtime_sync_packet_blockers() -> list[str]:
    """Return blockers that remain until reviewed ArgoCD evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    approved_cluster_context_refs: frozenset[str],
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_families: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_runtime_refs_complete=False,
            payload={},
            missing=[],
            rejected=["PHASE-33 GitOps runtime sync packet must be a JSON object"],
            validated_evidence_families=[],
            scope=f"phase33_gitops_runtime_sync_packet_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    freshness_checked_at = _validate_freshness_checked_at(
        payload,
        mode=mode,
        rejected=rejected,
    )
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)
    _validate_runtime_subject(
        _mapping(payload.get("runtime_subject")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    cluster_complete = _validate_cluster_identity_refs(
        _mapping(payload.get("cluster_identity_refs")),
        mode=mode,
        approved_cluster_context_refs=approved_cluster_context_refs,
        missing=missing,
        rejected=rejected,
    )
    git_source_complete = _validate_git_source_revision_refs(
        _mapping(payload.get("git_source_revision_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        missing=missing,
        rejected=rejected,
    )
    commit_complete = _validate_current_commit_range_refs(
        _mapping(payload.get("current_commit_range_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    app_complete = _validate_application_item_section(
        "application_status_refs",
        _mapping(payload.get("application_status_refs")),
        REQUIRED_APPLICATION_STATUS_ITEM_FIELDS,
        ("application_status_ref", "application_metadata_ref"),
        ("application_status_sha256", "application_metadata_sha256"),
        mode=mode,
        current_commit_sha=current_commit_sha,
        revision_fields=("observed_revision",),
        missing=missing,
        rejected=rejected,
    )
    sync_complete = _validate_application_item_section(
        "sync_status_refs",
        _mapping(payload.get("sync_status_refs")),
        REQUIRED_SYNC_STATUS_ITEM_FIELDS,
        ("sync_status_ref", "sync_operation_ref", "sync_result_ref"),
        ("sync_status_sha256", "sync_operation_sha256", "sync_result_sha256"),
        mode=mode,
        current_commit_sha=current_commit_sha,
        revision_fields=(),
        missing=missing,
        rejected=rejected,
    )
    health_complete = _validate_application_item_section(
        "health_status_refs",
        _mapping(payload.get("health_status_refs")),
        REQUIRED_HEALTH_STATUS_ITEM_FIELDS,
        ("health_status_ref", "resource_health_tree_ref"),
        ("health_status_sha256", "resource_health_tree_sha256"),
        mode=mode,
        current_commit_sha=current_commit_sha,
        revision_fields=(),
        missing=missing,
        rejected=rejected,
    )
    diff_complete = _validate_application_item_section(
        "diff_refs",
        _mapping(payload.get("diff_refs")),
        REQUIRED_DIFF_ITEM_FIELDS,
        ("diff_ref", "diff_summary_ref", "diff_command_ref"),
        ("diff_sha256", "diff_summary_sha256", "diff_command_sha256"),
        mode=mode,
        current_commit_sha=current_commit_sha,
        revision_fields=("compared_revision",),
        missing=missing,
        rejected=rejected,
    )
    history_complete = _validate_application_item_section(
        "history_refs",
        _mapping(payload.get("history_refs")),
        REQUIRED_HISTORY_ITEM_FIELDS,
        ("history_ref", "history_id_ref", "operation_state_ref"),
        ("history_sha256", "history_id_sha256", "operation_state_sha256"),
        mode=mode,
        current_commit_sha=current_commit_sha,
        revision_fields=("deployed_revision",),
        missing=missing,
        rejected=rejected,
    )
    rollback_complete = _validate_application_item_section(
        "rollback_revision_refs",
        _mapping(payload.get("rollback_revision_refs")),
        REQUIRED_ROLLBACK_ITEM_FIELDS,
        (
            "rollback_revision_ref",
            "rollback_plan_ref",
            "rollback_history_ref",
            "rollback_procedure_ref",
        ),
        (
            "rollback_revision_sha256",
            "rollback_plan_sha256",
            "rollback_history_sha256",
            "rollback_procedure_sha256",
        ),
        mode=mode,
        current_commit_sha=current_commit_sha,
        revision_fields=(),
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_ref_digest_section(
        "pr_check_refs",
        _mapping(payload.get("pr_check_refs")),
        REQUIRED_PR_CHECK_FIELDS,
        (
            "pr_ref",
            "hosted_ci_check_ref",
            "pr_body_validation_ref",
            "strict_bhk_gate_check_ref",
            "review_ref",
        ),
        ("hosted_ci_check_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    commands_complete = _validate_command_transcripts_digests(
        _mapping(payload.get("command_transcripts_digests")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    redaction_complete = _validate_redaction_scan_refs(
        _mapping(payload.get("redaction_scan_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    reviewer_complete = _validate_independent_reviewer_refs(
        _mapping(payload.get("independent_reviewer_refs")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_claimability_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    complete_family_checks = {
        "application_status": app_complete,
        "sync_status": sync_complete,
        "health_status": health_complete,
        "diff": diff_complete,
        "history": history_complete,
        "rollback_revision": rollback_complete,
        "approved_cluster_context": cluster_complete,
    }
    validated_families.extend(
        family for family, complete in complete_family_checks.items() if complete
    )

    if mode == "packet":
        for family in REQUIRED_EVIDENCE_FAMILIES:
            if family not in validated_families:
                missing.append(f"evidence_family.{family}")

    _reject_recursive_overclaims(
        payload,
        real_packet_mode=mode == "packet",
        rejected=rejected,
    )
    if mode == "packet":
        _reject_stale_runtime_timestamps(
            payload,
            checked_at=freshness_checked_at,
            rejected=rejected,
        )
    _reject_secret_like_keys(payload, rejected=rejected)

    supplied_runtime_refs_complete = all(
        (
            cluster_complete,
            git_source_complete,
            commit_complete,
            app_complete,
            sync_complete,
            health_complete,
            diff_complete,
            history_complete,
            rollback_complete,
            pr_complete,
            aggregate_complete,
            commands_complete,
            redaction_complete,
            reviewer_complete,
        )
    )
    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected

    return _result(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_runtime_refs_complete=supplied_runtime_refs_complete
        and packet_shape_valid,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_evidence_families=validated_families,
        scope=f"phase33_gitops_runtime_sync_packet_{mode}_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    template_only = payload.get("template_only") is True
    packet_mode = payload.get("template_only") is False

    if mode == "template":
        if not template_only:
            rejected.append("template_only must be true for the template")
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        if _is_blank(payload.get("template_notice")):
            missing.append("template_notice")
    else:
        if template_only or payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
            rejected.append(
                "GitOps runtime sync packet template must not be used as evidence"
            )
        if not packet_mode:
            rejected.append("template_only must be false for supplied runtime packets")
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied runtime packets")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")


def _validate_bhk(kit: Mapping[str, Any], *, rejected: list[str]) -> None:
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_freshness_checked_at(
    payload: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> datetime | None:
    if mode == "template":
        return None
    checked_at = _parse_timestamp(str(payload.get("freshness_checked_at", "")))
    if not checked_at:
        rejected.append("freshness_checked_at must be ISO-8601")
        return None
    return _aware_utc(checked_at)


def _validate_runtime_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_RUNTIME_SUBJECT_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"runtime_subject.{field}")

    _validate_status_like_text(
        "runtime_subject.binding_status",
        section.get("binding_status"),
        rejected=rejected,
    )

    if mode == "template":
        return

    environment = str(section.get("environment", "")).strip().casefold()
    if environment in LOCAL_DEV_ENVIRONMENTS:
        rejected.append("runtime_subject.environment must not be local, dev, mock, or test")
    _validate_commit_binding_fields(
        "runtime_subject",
        str(section.get("current_head_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if not _parse_timestamp(str(section.get("generated_at", ""))):
        rejected.append("runtime_subject.generated_at must be ISO-8601")


def _validate_cluster_identity_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    approved_cluster_context_refs: frozenset[str],
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "cluster_identity_refs",
        section,
        REQUIRED_CLUSTER_IDENTITY_FIELDS,
        (
            "cluster_context_ref",
            "cluster_uid_ref",
            "argocd_namespace_ref",
            "target_cluster_ref",
            "context_approval_ref",
        ),
        (
            "cluster_context_sha256",
            "cluster_uid_sha256",
            "argocd_namespace_sha256",
            "target_cluster_sha256",
            "context_approval_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    environment = str(section.get("environment", "")).strip().casefold()
    if environment in LOCAL_DEV_ENVIRONMENTS:
        rejected.append("cluster_identity_refs.environment must not be local, dev, mock, or test")
    if section.get("approved_context") is not True:
        rejected.append("cluster_identity_refs.approved_context must be true")
        complete = False
    cluster_context_ref = str(section.get("cluster_context_ref", "")).strip()
    if cluster_context_ref not in approved_cluster_context_refs:
        rejected.append(
            "cluster_identity_refs.cluster_context_ref must be in approved "
            "cluster context refs"
        )
        complete = False
    return complete


def _validate_git_source_revision_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "git_source_revision_refs",
        section,
        REQUIRED_GIT_SOURCE_FIELDS,
        ("git_source_revision_ref", "application_source_ref", "revision_review_ref"),
        (
            "git_source_revision_sha256",
            "application_source_sha256",
            "revision_review_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    source_repo_url = str(section.get("source_repo_url", "")).strip()
    if _is_placeholder_or_tbd(source_repo_url):
        rejected.append("git_source_revision_refs.source_repo_url must be real")
    if _is_local_or_mock_ref(source_repo_url):
        rejected.append(
            "git_source_revision_refs.source_repo_url must not reference local, "
            "mock, dev, fixture, sample, or fake evidence"
        )
    for field in ("observed_git_revision", "current_head_sha"):
        revision = str(section.get(field, "")).strip()
        if not _is_full_sha(revision):
            rejected.append(f"git_source_revision_refs.{field} must be a 40-character hex SHA")
        elif current_commit_sha and revision != current_commit_sha:
            rejected.append(f"git_source_revision_refs.{field} does not match current HEAD")
    return complete


def _validate_current_commit_range_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "current_commit_range_refs",
        section,
        REQUIRED_COMMIT_RANGE_FIELDS,
        (
            "repository_remote_ref",
            "git_status_ref",
            "evidence_bundle_ref",
            "range_review_ref",
        ),
        ("git_status_sha256", "evidence_bundle_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        _validate_commit_binding_fields(
            "current_commit_range_refs",
            str(section.get("current_head_sha", "")),
            str(section.get("current_commit_range", "")),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    return complete


def _validate_application_item_section(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    ref_fields: tuple[str, ...],
    digest_fields: tuple[str, ...],
    *,
    mode: str,
    current_commit_sha: str,
    revision_fields: tuple[str, ...],
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    if _is_blank(section.get("status")):
        missing.append(f"{prefix}.status")
        complete = False
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)

    items = section.get("items")
    if not isinstance(items, list) or not items:
        rejected.append(f"{prefix}.items must be a non-empty list")
        return False

    seen: set[str] = set()
    separately_validated_fields = set(ref_fields) | set(digest_fields)
    for index, item in enumerate(items):
        item_prefix = f"{prefix}.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{item_prefix} must be a JSON object")
            complete = False
            continue
        for field in required_fields:
            if field not in separately_validated_fields and _is_blank(item.get(field)):
                missing.append(f"{item_prefix}.{field}")
                complete = False
        app_name = str(item.get("application_name", "")).strip()
        if app_name:
            seen.add(app_name)
        for field in ref_fields:
            if not _validate_ref(
                item_prefix,
                field,
                item.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ):
                complete = False
        for field in digest_fields:
            if not _validate_digest(
                item_prefix,
                field,
                item.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ):
                complete = False
        if mode == "packet":
            if app_name not in REQUIRED_APPLICATION_NAMES:
                rejected.append(f"{item_prefix}.application_name is not expected")
            for field in revision_fields:
                revision = str(item.get(field, "")).strip()
                if not _is_full_sha(revision):
                    rejected.append(f"{item_prefix}.{field} must be a 40-character hex SHA")
                elif current_commit_sha and revision != current_commit_sha:
                    rejected.append(f"{item_prefix}.{field} does not match current HEAD")
            rollback_revision = item.get("rollback_target_revision")
            if rollback_revision is not None and not _is_full_sha(str(rollback_revision)):
                rejected.append(
                    f"{item_prefix}.rollback_target_revision must be a 40-character hex SHA"
                )
            if not _parse_timestamp(str(item.get("captured_at", ""))):
                rejected.append(f"{item_prefix}.captured_at must be ISO-8601")

    if mode == "packet":
        for app_name in sorted(set(REQUIRED_APPLICATION_NAMES) - seen):
            missing.append(f"{prefix}.items.{app_name}")
            complete = False
    return complete


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "aggregate_ledger_refs",
        section,
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        (
            "aggregate_breakdown_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "phase_scorecard_ref",
            "strict_bhs_run_ref",
        ),
        (
            "aggregate_breakdown_sha256",
            "bhs_ledger_sha256",
            "ledger_integrity_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if section.get("aggregate_claims_official_bhs") is not False:
        rejected.append("aggregate_ledger_refs.aggregate_claims_official_bhs must be false")
    if section.get("aggregate_claims_claimable_100") is not False:
        rejected.append("aggregate_ledger_refs.aggregate_claims_claimable_100 must be false")
    return complete


def _validate_command_transcripts_digests(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    if _is_blank(section.get("status")):
        missing.append("command_transcripts_digests.status")
        complete = False
    _validate_status(
        "command_transcripts_digests",
        section.get("status"),
        mode=mode,
        rejected=rejected,
    )
    items = section.get("items")
    if not isinstance(items, list) or not items:
        rejected.append("command_transcripts_digests.items must be a non-empty list")
        return False

    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"command_transcripts_digests.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be a JSON object")
            complete = False
            continue
        for field in REQUIRED_COMMAND_ITEM_FIELDS:
            if field not in item or (
                field not in {"expected_exit_code", "actual_exit_code"}
                and _is_blank(item.get(field))
            ):
                missing.append(f"{prefix}.{field}")
                complete = False
        name = str(item.get("name", "")).strip()
        if name:
            seen.add(name)
        for ref_field in ("command_ref", "transcript_ref"):
            if not _validate_ref(
                prefix,
                ref_field,
                item.get(ref_field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ):
                complete = False
        for digest_field in ("command_sha256", "transcript_sha256"):
            if not _validate_digest(
                prefix,
                digest_field,
                item.get(digest_field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ):
                complete = False
        if mode == "packet":
            if name not in REQUIRED_COMMAND_NAMES:
                rejected.append(f"{prefix}.name is not a required command transcript")
            if str(item.get("digest_algorithm", "")).strip().casefold() != "sha256":
                rejected.append(f"{prefix}.digest_algorithm must be sha256")
            expected = _int_value(item.get("expected_exit_code"))
            actual = _int_value(item.get("actual_exit_code"))
            if expected is None:
                rejected.append(f"{prefix}.expected_exit_code must be an integer")
            if actual is None:
                rejected.append(f"{prefix}.actual_exit_code must be an integer")
            if expected is not None and actual is not None and expected != actual:
                rejected.append(f"{prefix}.actual_exit_code must equal expected_exit_code")
            if item.get("redacted") is not True:
                rejected.append(f"{prefix}.redacted must be true")
            if not _parse_timestamp(str(item.get("captured_at", ""))):
                rejected.append(f"{prefix}.captured_at must be ISO-8601")

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"command_transcripts_digests.items.{required_name}")
        complete = False
    return complete


def _validate_redaction_scan_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "redaction_scan_refs",
        section,
        REQUIRED_REDACTION_SCAN_FIELDS,
        ("redaction_scan_ref",),
        ("redaction_scan_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        scanned_refs = section.get("scanned_refs")
        if not isinstance(scanned_refs, list) or not scanned_refs:
            rejected.append("redaction_scan_refs.scanned_refs must be a non-empty list")
            complete = False
        else:
            for index, ref in enumerate(scanned_refs):
                if not _validate_ref(
                    "redaction_scan_refs",
                    f"scanned_refs[{index}]",
                    ref,
                    mode=mode,
                    missing=missing,
                    rejected=rejected,
                ):
                    complete = False
        if str(section.get("scan_result", "")).strip() not in REDACTION_CLEAN_RESULTS:
            rejected.append("redaction_scan_refs.scan_result must be clean")
        if section.get("no_secret_like_keys_found") is not True:
            rejected.append("redaction_scan_refs.no_secret_like_keys_found must be true")
        if not _parse_timestamp(str(section.get("scanned_at", ""))):
            rejected.append("redaction_scan_refs.scanned_at must be ISO-8601")
    return complete


def _validate_independent_reviewer_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "independent_reviewer_refs",
        section,
        REQUIRED_REVIEWER_FIELDS,
        (
            "reviewer_identity_ref",
            "reviewer_independence_ref",
            "reviewer_separation_ref",
            "review_artifact_ref",
            "review_transcript_ref",
            "disproof_attempt_ref",
        ),
        ("review_artifact_sha256", "review_transcript_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if _is_placeholder_or_tbd(reviewer_id):
        rejected.append("independent_reviewer_refs.reviewer_id must identify a reviewer")
    if _is_placeholder_or_tbd(candidate_id):
        rejected.append(
            "independent_reviewer_refs.candidate_implementer_id must identify the candidate"
        )
    if reviewer_id.casefold() in BLOCKED_REVIEWER_IDS:
        rejected.append("independent_reviewer_refs.reviewer_id must not be self-review")
    if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append("independent_reviewer_refs.reviewer_id must not match implementer_id")
    if reviewer_id and candidate_id and reviewer_id.casefold() == candidate_id.casefold():
        rejected.append(
            "independent_reviewer_refs.reviewer_id must not match candidate_implementer_id"
        )
    if not _parse_timestamp(str(section.get("reviewed_at", ""))):
        rejected.append("independent_reviewer_refs.reviewed_at must be ISO-8601")
    return complete


def _validate_ref_digest_section(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    ref_fields: tuple[str, ...],
    digest_fields: tuple[str, ...],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    separately_validated_fields = set(ref_fields) | set(digest_fields)
    for field in required_fields:
        if field not in separately_validated_fields and _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
            complete = False

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    for field in ref_fields:
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            complete = False
    for field in digest_fields:
        if not _validate_digest(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            complete = False
    if mode == "packet":
        for field in required_fields:
            if field.endswith("_at") and not _parse_timestamp(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{field} must be ISO-8601")
    return complete


def _validate_status(
    prefix: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> None:
    status = str(value or "").strip()
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_STATUSES
    if status and status not in allowed:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed)}")
    _validate_status_like_text(f"{prefix}.status", status, rejected=rejected)


def _validate_status_like_text(path: str, value: Any, *, rejected: list[str]) -> None:
    if _is_claiming_status(value):
        rejected.append(
            f"{path} must not claim synced, healthy, passed, score100, or claimability"
        )


def _validate_ref(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    ref = str(value or "").strip()
    path = f"{prefix}.{field}"
    if not ref:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(ref):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if _is_placeholder_or_tbd(ref):
        rejected.append(f"{path} must reference a real current artifact")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template as evidence")
        return False
    if _is_local_or_mock_ref(ref):
        rejected.append(
            f"{path} must not reference local, localhost, mock, dev, fixture, "
            "sample, or fake evidence"
        )
        return False
    return True


def _validate_digest(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    digest = str(value or "").strip()
    path = f"{prefix}.{field}"
    if not digest:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(digest):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if not _is_sha256(digest):
        rejected.append(f"{path} must be a 64-character hex SHA-256")
        return False
    return True


def _validate_claimability_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_GUARDRAIL_FIELDS:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "helper_authenticates_reviewed_runtime_evidence",
        "local_shape_validation_can_raise_official_bhs",
    )
    true_fields = (
        "local_shape_validation_only",
        "template_is_not_evidence",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_local_mock_dev_refs",
        "reject_unapproved_cluster_context_refs",
        "require_independent_review",
    )
    if guardrails.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in false_fields:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in true_fields:
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


def _validate_commit_binding_fields(
    prefix: str,
    commit_sha: str,
    commit_range: str,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit_sha = commit_sha.strip()
    commit_range = commit_range.strip()
    if not _is_full_sha(commit_sha):
        rejected.append(f"{prefix}.current_head_sha must be a 40-character hex SHA")
    elif current_commit_sha and commit_sha != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if ".." not in commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range must contain '..'")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match current range")
    if commit_sha and commit_range and commit_sha not in commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range must bind current_head_sha")


def _reject_recursive_overclaims(
    value: Any,
    *,
    real_packet_mode: bool,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in _score_claim_keys() and _int_value(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (lowered.endswith("status") or lowered.endswith("result")) and (
                _is_claiming_status(nested)
            ):
                rejected.append(
                    f"{nested_path} must not claim synced, healthy, passed, "
                    "score100, or claimability"
                )
            if isinstance(nested, str):
                if real_packet_mode and _is_placeholder_or_tbd(nested):
                    rejected.append(f"{nested_path} must not be a placeholder")
                if real_packet_mode and _is_template_ref(nested):
                    rejected.append(f"{nested_path} must not reference template evidence")
                if real_packet_mode and _should_scan_claim_language(lowered):
                    if CLAIMING_TEXT_PATTERN.search(nested):
                        rejected.append(
                            f"{nested_path} must not contain fake synced, healthy, "
                            "passed, score100, BHS 100, or claimable language"
                        )
            _reject_recursive_overclaims(
                nested,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_stale_runtime_timestamps(
    value: Any,
    *,
    checked_at: datetime | None,
    rejected: list[str],
    path: str = "",
) -> None:
    if checked_at is None:
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered != "freshness_checked_at" and lowered.endswith("_at"):
                parsed = _parse_timestamp(str(nested))
                if not parsed:
                    rejected.append(f"{nested_path} must be ISO-8601 for freshness")
                else:
                    _reject_stale_timestamp(
                        nested_path,
                        parsed,
                        checked_at=checked_at,
                        rejected=rejected,
                    )
            _reject_stale_runtime_timestamps(
                nested,
                checked_at=checked_at,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_stale_runtime_timestamps(
                nested,
                checked_at=checked_at,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_stale_timestamp(
    path: str,
    timestamp: datetime,
    *,
    checked_at: datetime,
    rejected: list[str],
) -> None:
    observed = _aware_utc(timestamp)
    if observed > checked_at + timedelta(minutes=MAX_RUNTIME_PACKET_FUTURE_SKEW_MINUTES):
        rejected.append(f"{path} must not be later than freshness_checked_at")
    if checked_at - observed > timedelta(days=MAX_RUNTIME_PACKET_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-33 runtime sync packet")


def _reject_secret_like_keys(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered not in SECRET_SAFE_KEYS and any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
                rejected.append(f"{nested_path} must not contain secret-like metadata")
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_runtime_refs_complete: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_evidence_families: list[str],
    scope: str,
) -> dict[str, Any]:
    runtime_subject = _mapping(payload.get("runtime_subject"))
    commit = _mapping(payload.get("current_commit_range_refs"))
    cluster = _mapping(payload.get("cluster_identity_refs"))
    git_source = _mapping(payload.get("git_source_revision_refs"))
    application_status = _first_item(payload.get("application_status_refs"))
    sync_status = _first_item(payload.get("sync_status_refs"))
    health_status = _first_item(payload.get("health_status_refs"))
    diff = _first_item(payload.get("diff_refs"))
    history = _first_item(payload.get("history_refs"))
    rollback = _first_item(payload.get("rollback_revision_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    redaction = _mapping(payload.get("redaction_scan_refs"))
    reviewer = _mapping(payload.get("independent_reviewer_refs"))
    summary = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "reason": (
            "local shape validation only; real reviewed ArgoCD runtime sync "
            "evidence is still required"
        ),
    }
    return Phase33GitOpsRuntimeSyncPacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        packet_schema_version=(
            PACKET_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_runtime_refs_complete=supplied_runtime_refs_complete,
        validated_evidence_families=validated_evidence_families,
        missing=missing,
        rejected=rejected,
        current_commit_sha=str(
            commit.get("current_head_sha")
            or runtime_subject.get("current_head_sha", "")
        ),
        current_commit_range=str(
            commit.get("current_commit_range")
            or runtime_subject.get("reviewed_commit_range", "")
        ),
        freshness_checked_at=str(payload.get("freshness_checked_at", "")),
        cluster_context_ref=str(cluster.get("cluster_context_ref", "")),
        git_source_revision_ref=str(git_source.get("git_source_revision_ref", "")),
        application_status_ref=str(application_status.get("application_status_ref", "")),
        sync_status_ref=str(sync_status.get("sync_status_ref", "")),
        health_status_ref=str(health_status.get("health_status_ref", "")),
        diff_ref=str(diff.get("diff_ref", "")),
        history_ref=str(history.get("history_ref", "")),
        rollback_revision_ref=str(rollback.get("rollback_revision_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        redaction_scan_ref=str(redaction.get("redaction_scan_ref", "")),
        independent_reviewer_ref=str(reviewer.get("review_artifact_ref", "")),
        command_transcript_names=_command_names(
            payload.get("command_transcripts_digests")
        ),
        helper_claims_production_or_live_evidence=False,
        helper_authenticates_reviewed_runtime_evidence=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        summary=summary,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




def _first_item(value: Any) -> Mapping[str, Any]:
    section = _mapping(value)
    items = section.get("items")
    if isinstance(items, list) and items and isinstance(items[0], Mapping):
        return items[0]
    return {}


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _command_names(value: Any) -> list[str]:
    section = _mapping(value)
    items = section.get("items")
    if not isinstance(items, list):
        return []
    names = []
    for item in items:
        if isinstance(item, Mapping):
            name = str(item.get("name", "")).strip()
            if name:
                names.append(name)
    return names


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


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_placeholder(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    if text.startswith("<") and text.endswith(">"):
        return True
    return any(
        marker in lowered
        for marker in (
            "missing_real_evidence",
            "placeholder",
            "path-to-",
            "template_required",
            "todo",
            "tbd",
        )
    )


def _is_placeholder_or_tbd(value: str) -> bool:
    lowered = value.strip().casefold()
    return _is_placeholder(value) or lowered in {"", "tbd", "todo", "unknown"}


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template.json" in lowered
        or ".template." in lowered
        or "docs/evidence-templates" in lowered
        or lowered.startswith("template://")
        or lowered in {"template_non_evidence", "template_placeholder"}
    )


def _is_local_or_mock_ref(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    if lowered.startswith(("dev://", "local://", "mock://", "file://")):
        return True
    if LOCAL_DEV_REF_PATTERN.search(text):
        return True
    parsed = urlparse(text)
    if parsed.scheme in {"http", "https"}:
        host = (parsed.hostname or "").casefold()
        return host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or host.endswith(
            ".local"
        )
    return False


def _is_sha256(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    if len(stripped) != 64:
        return False
    try:
        int(stripped, 16)
    except ValueError:
        return False
    return True


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) != 40:
        return False
    try:
        int(stripped, 16)
    except ValueError:
        return False
    return True


def _parse_timestamp(value: str) -> datetime | None:
    normalized = value.strip()
    if not normalized:
        return None
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in CLAIMING_STATUSES


def _should_scan_claim_language(key: str) -> bool:
    return any(
        marker in key
        for marker in (
            "claim_language",
            "health",
            "readiness",
            "review_statement",
            "statement",
            "summary",
            "sync",
        )
    )


def _boolean_claim_keys() -> set[str]:
    return {
        "aggregate_claims_claimable_100",
        "aggregate_claims_official_bhs",
        "claimable_100",
        "claimable_bhs_100",
        "helper_authenticates_reviewed_runtime_evidence",
        "helper_claims_production_or_live_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "production_or_live_evidence_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "phase33_score_claimed",
        "production_live_score",
    }
