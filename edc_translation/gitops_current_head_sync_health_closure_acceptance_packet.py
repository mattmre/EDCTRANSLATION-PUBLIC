"""PHASE-33 current-HEAD ArgoCD sync/health closure packet validation.

This module adds a disjoint, local-only closure lane for PHASE-33
ArgoCD/GitOps topology evidence at the current HEAD. It delegates the core
Application status, sync, health, diff, history, rollback, cluster,
aggregate/ledger, PR/check, transcript, redaction, and reviewer-ref shape to
the runtime sync packet validator, then adds current-head closure controls for
reviewed ArgoCD runtime proof, reviewer acceptance, freshness, placeholder
rejection, mock/non-runtime rejection, and overclaim rejection.

The validator does not call ArgoCD, kubectl, GitHub, reviewers, aggregate
ledgers, scorecards, or BHS scoring services, and it cannot make BHS 100
claimable.
"""

from __future__ import annotations

import json
import re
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
from edc_translation.gitops_runtime_sync_packet import (
    DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS,
    MAX_RUNTIME_PACKET_AGE_DAYS,
    MAX_RUNTIME_PACKET_FUTURE_SKEW_MINUTES,
    PACKET_ARTIFACT_TYPE as _RUNTIME_PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS as _RUNTIME_PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION as _RUNTIME_PACKET_SCHEMA_VERSION,
    REQUIRED_APPLICATION_NAMES,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    TEMPLATE_ARTIFACT_TYPE as _RUNTIME_TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_EVIDENCE_STATUS,
    TEMPLATE_SCHEMA_VERSION as _RUNTIME_TEMPLATE_SCHEMA_VERSION,
    phase33_gitops_runtime_sync_packet_blockers,
    phase33_gitops_runtime_sync_packet_contract,
    validate_phase33_gitops_runtime_sync_packet,
    validate_phase33_gitops_runtime_sync_packet_template,
)


PHASE_ID = "PHASE-33"
TEMPLATE_ARTIFACT_TYPE = (
    "phase33_gitops_current_head_sync_health_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase33_gitops_current_head_sync_health_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase33.gitops_current_head_sync_health_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase33.gitops_current_head_sync_health_closure_acceptance_packet.v1"
)
PACKET_EVIDENCE_STATUS = (
    "local_gitops_current_head_sync_health_closure_shape_only"
)
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "gitops-current-head-sync-health-closure-acceptance-packet.template.json"
)
RUNTIME_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "gitops-runtime-sync-packet.template.json"
)

MAX_EVIDENCE_AGE = timedelta(days=MAX_RUNTIME_PACKET_AGE_DAYS)

REQUIRED_CLOSURE_TOP_LEVEL_FIELDS = (
    "freshness_checked_at",
    "argocd_runtime",
    "reviewer_acceptance",
    "closure_decision",
)
REQUIRED_ARGOCD_RUNTIME_FIELDS = (
    "status",
    "runtime_kind",
    "argocd_server_ref",
    "argocd_server_sha256",
    "argocd_version_ref",
    "argocd_version_sha256",
    "argocd_cli_version_ref",
    "argocd_cli_version_sha256",
    "argocd_namespace_ref",
    "argocd_namespace_sha256",
    "command_ref",
    "command_sha256",
    "transcript_ref",
    "transcript_sha256",
    "argocd_cli_on_path",
    "runtime_authenticated",
    "runtime_reviewed",
    "non_mock_runtime",
    "mock_runtime",
    "current_head_sha",
    "current_commit_range",
    "captured_at",
)
REQUIRED_REVIEWER_ACCEPTANCE_FIELDS = (
    "status",
    "reviewer_id",
    "independent_reviewer",
    "no_self_review",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "acceptance_ref",
    "acceptance_sha256",
    "score_artifact_ref",
    "score_artifact_sha256",
    "accepted_for_local_shape_only",
    "blockers_acknowledged",
    "reviewed_at",
)
REQUIRED_CLOSURE_DECISION_FIELDS = (
    "status",
    "closure_claim",
    "current_head_sha",
    "current_commit_range",
    "runtime_sync_packet_ref",
    "runtime_sync_packet_sha256",
    "blockers_targeted",
    "unresolved_blockers",
    "accepted_unresolved_blockers",
    "reviewer_id",
    "independent_reviewer",
    "no_self_review",
    "approval_ref",
    "approval_sha256",
    "decision_ref",
    "decision_sha256",
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "argocd_runtime_reviewed",
    "application_status_reviewed",
    "sync_status_reviewed",
    "health_status_reviewed",
    "diff_reviewed",
    "history_reviewed",
    "rollback_revision_reviewed",
    "approved_cluster_context_reviewed",
    "aggregate_ledger_refs_reviewed",
    "pr_check_refs_reviewed",
    "reviewer_acceptance_reviewed",
    "current_head_bound",
    "stale_data_rejected",
    "placeholder_refs_rejected",
    "mock_non_runtime_evidence_rejected",
    "overclaim_rejected",
    "decided_at",
)
REQUIRED_CLOSURE_CONTROLS = (
    "argocd_runtime",
    "application_status",
    "sync_status",
    "health_status",
    "diff",
    "history",
    "rollback_revision",
    "approved_cluster_context",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_acceptance",
    "current_commit_range_binding",
    "stale_data_rejection",
    "placeholder_ref_rejection",
    "mock_non_runtime_evidence_rejection",
    "overclaim_rejection",
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {
        "external_review_pending",
        "local_shape_reviewed",
        "real_ref_supplied",
        "reviewed_refs_supplied",
        "runtime_refs_supplied",
        "shape_only_refs_supplied",
    }
)
CLOSURE_DECISION_STATUSES = frozenset(
    {
        "blocked-reviewed",
        "external-review-ready-shape-only",
        "not-claimable-reviewed",
    }
)
APPROVED_ARGOCD_RUNTIME_KINDS = frozenset(
    {"approved_argocd_runtime", "approved_ci_argocd_runtime"}
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "closed",
        "complete",
        "healthy",
        "passed",
        "production_validated",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "success",
        "synced",
        "validated",
    }
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "candidate",
        "codex-worker-phase33",
        "implementer",
        "reviewer",
        "same-agent",
        "self",
        "self-audit",
        "self-review",
        "tbd",
        "todo",
        "unknown",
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
SECRET_VALUE_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(password|passwd|pwd)\s*[:=]\s*\S+",
        r"\b(api[_-]?key|secret|token)\s*[:=]\s*[A-Za-z0-9_./+=-]{8,}",
        r"\bauthorization\s*[:=]\s*bearer\s+[A-Za-z0-9._~+/=-]{16,}",
        r"\bbearer\s+[A-Za-z0-9._~+/=-]{16,}",
        r"\bsk-[A-Za-z0-9]{20,}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"REDACTED_TEST_MARKER",
    )
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|local|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"kind|mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)
HEX_40 = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)

BHS_100_BLOCKERS = (
    *phase33_gitops_runtime_sync_packet_blockers(),
    "Current-HEAD PHASE-33 sync/health closure validation is local shape-only "
    "and cannot raise official BHS.",
    "Reviewed ArgoCD runtime identity, version, namespace, command, transcript, "
    "and digest refs must come from a non-mock approved runtime.",
    "Independent reviewer acceptance must bind the same current HEAD/range and "
    "acknowledge the unresolved PHASE-33 blockers.",
    "Closure decisions must remain nonclaiming and must bind ArgoCD status, "
    "sync, health, diff, history, rollback, approved cluster context, "
    "aggregate/ledger, PR/check, and reviewer acceptance refs to current HEAD.",
)
_VALUE_REPLACEMENTS = {
    _RUNTIME_TEMPLATE_ARTIFACT_TYPE: TEMPLATE_ARTIFACT_TYPE,
    _RUNTIME_PACKET_ARTIFACT_TYPE: PACKET_ARTIFACT_TYPE,
    _RUNTIME_TEMPLATE_SCHEMA_VERSION: TEMPLATE_SCHEMA_VERSION,
    _RUNTIME_PACKET_SCHEMA_VERSION: PACKET_SCHEMA_VERSION,
    _RUNTIME_PACKET_EVIDENCE_STATUS: PACKET_EVIDENCE_STATUS,
    "gitops_runtime_sync_packet": (
        "gitops_current_head_sync_health_closure_acceptance_packet"
    ),
    "GitOps runtime sync packet": (
        "GitOps current-HEAD sync/health closure acceptance packet"
    ),
}

__all__ = [
    "APPROVED_ARGOCD_RUNTIME_KINDS",
    "DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS",
    "MAX_EVIDENCE_AGE",
    "PACKET_ARTIFACT_TYPE",
    "PACKET_EVIDENCE_STATUS",
    "PACKET_SCHEMA_VERSION",
    "PHASE_ID",
    "REQUIRED_APPLICATION_NAMES",
    "REQUIRED_CLOSURE_CONTROLS",
    "REQUIRED_COMMAND_NAMES",
    "REQUIRED_EVIDENCE_FAMILIES",
    "TEMPLATE_ARTIFACT_TYPE",
    "TEMPLATE_EVIDENCE_STATUS",
    "TEMPLATE_SCHEMA_VERSION",
    "load_phase33_gitops_current_head_sync_health_closure_acceptance_packet",
    "load_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template",
    "phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers",
    "phase33_gitops_current_head_sync_health_closure_acceptance_packet_contract",
    "phase33_gitops_current_head_sync_health_closure_acceptance_packet_summary",
    "phase33_gitops_current_head_sync_health_closure_acceptance_packet_template",
    "validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet",
    "validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template",
]


def phase33_gitops_current_head_sync_health_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the nonclaiming PHASE-33 current-HEAD closure contract."""

    contract = deepcopy(phase33_gitops_runtime_sync_packet_contract())
    contract.update(
        {
            "phase": PHASE_ID,
            "scope": (
                "gitops_current_head_sync_health_closure_acceptance_packet_"
                "shape_validation"
            ),
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
            "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
            "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
            "required_applications": list(REQUIRED_APPLICATION_NAMES),
            "required_evidence_families": list(REQUIRED_EVIDENCE_FAMILIES),
            "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
            "required_closure_controls": list(REQUIRED_CLOSURE_CONTROLS),
            "requires_argocd_runtime_refs": True,
            "requires_application_status_refs": True,
            "requires_sync_status_refs": True,
            "requires_health_status_refs": True,
            "requires_diff_history_rollback_refs": True,
            "requires_approved_cluster_context": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_reviewer_acceptance": True,
            "requires_current_head_and_range": True,
            "requires_freshness_checked_at": True,
            "rejects_stale_data": True,
            "rejects_placeholders": True,
            "rejects_mock_or_non_runtime_evidence": True,
            "rejects_official_bhs_or_bhs100_overclaims": True,
            "runs_argocd_or_kubectl": False,
            "contacts_cluster": False,
            "dereferences_artifacts": False,
            "authenticates_argocd": False,
            "authenticates_reviewers": False,
            "updates_scorecard": False,
            "updates_aggregate_or_ledger": False,
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "local_shape_validation_can_raise_official_bhs": False,
            "remaining_blockers_for_bhs_100": (
                phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers()
            ),
        }
    )
    return contract


def phase33_gitops_current_head_sync_health_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return a fresh non-evidence PHASE-33 current-HEAD closure template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-33 current-HEAD closure template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return (
        validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template(
            payload
        )
    )


def load_phase33_gitops_current_head_sync_health_closure_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase33",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-33 current-HEAD closure packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )


def validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as non-evidence."""

    normalized = _normalize_for_runtime_sync_validator(payload)
    result = validate_phase33_gitops_runtime_sync_packet_template(normalized)
    closure_missing: list[str] = []
    closure_rejected: list[str] = []
    _validate_closure_additions(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
        missing=closure_missing,
        rejected=closure_rejected,
    )
    return _finalize_result(
        result,
        payload,
        scope_suffix="template_validation",
        closure_missing=closure_missing,
        closure_rejected=closure_rejected,
    )


def validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase33",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-33 current-HEAD closure packet shape.

    A valid result means the packet has the required local structure for
    external review. This function does not run ArgoCD or kubectl, dereference
    artifacts, authenticate reviewers, update ledgers, update scorecards, or
    raise official BHS.
    """

    normalized = _normalize_for_runtime_sync_validator(payload)
    result = validate_phase33_gitops_runtime_sync_packet(
        normalized,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=(
            DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS
            if approved_cluster_context_refs is None
            else frozenset(approved_cluster_context_refs)
        ),
    )
    closure_missing: list[str] = []
    closure_rejected: list[str] = []
    _validate_closure_additions(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=closure_missing,
        rejected=closure_rejected,
    )
    return _finalize_result(
        result,
        payload,
        scope_suffix="packet_validation",
        closure_missing=closure_missing,
        closure_rejected=closure_rejected,
    )


def phase33_gitops_current_head_sync_health_closure_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase33",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-33 current-HEAD closure packet."""

    if payload is None:
        payload = {}
    result = validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "current_head_sync_health_closure_refs_supplied_for_external_review"
            if result["current_head_sync_health_closure_packet_shape_valid"]
            else "current_head_sync_health_closure_refs_incomplete_or_rejected"
        ),
        "shape_only_valid": result["shape_only_valid"],
        "current_head_closure_refs_complete": result[
            "current_head_closure_refs_complete"
        ],
        "validated_evidence_families": result["validated_evidence_families"],
        "validated_closure_controls": result["validated_closure_controls"],
        "argocd_runtime_ref": result["argocd_runtime_ref"],
        "argocd_version_ref": result["argocd_version_ref"],
        "reviewer_acceptance_ref": result["reviewer_acceptance_ref"],
        "closure_decision_ref": result["closure_decision_ref"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing": result["missing"],
        "rejected": result["rejected"],
        "remaining_blockers_for_bhs_100": (
            phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers()
        ),
    }


def phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until reviewed external PHASE-33 evidence exists."""

    return list(BHS_100_BLOCKERS)


def _normalize_for_runtime_sync_validator(payload: Any) -> Any:
    if not isinstance(payload, Mapping):
        return payload

    normalized: dict[str, Any] = dict(deepcopy(payload))
    value_map = {
        TEMPLATE_ARTIFACT_TYPE: _RUNTIME_TEMPLATE_ARTIFACT_TYPE,
        PACKET_ARTIFACT_TYPE: _RUNTIME_PACKET_ARTIFACT_TYPE,
        TEMPLATE_SCHEMA_VERSION: _RUNTIME_TEMPLATE_SCHEMA_VERSION,
        PACKET_SCHEMA_VERSION: _RUNTIME_PACKET_SCHEMA_VERSION,
        PACKET_EVIDENCE_STATUS: _RUNTIME_PACKET_EVIDENCE_STATUS,
    }
    for field in ("artifact_type", "schema_version", "evidence_status"):
        value = normalized.get(field)
        if value in value_map:
            normalized[field] = value_map[value]
    for closure_field in ("argocd_runtime", "reviewer_acceptance", "closure_decision"):
        normalized.pop(closure_field, None)
    return normalized


def _validate_closure_additions(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(payload, Mapping):
        return

    for field in REQUIRED_CLOSURE_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    freshness_checked_at = _validate_freshness(
        payload,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_argocd_runtime(
        _mapping(payload.get("argocd_runtime")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer_acceptance(
        _mapping(payload.get("reviewer_acceptance")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_closure_decision(
        _mapping(payload.get("closure_decision")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )

    if mode == "packet":
        _reject_stale_timestamps(
            {
                "argocd_runtime": payload.get("argocd_runtime"),
                "reviewer_acceptance": payload.get("reviewer_acceptance"),
                "closure_decision": payload.get("closure_decision"),
            },
            checked_at=freshness_checked_at,
            rejected=rejected,
        )
        _reject_placeholders(payload, rejected=rejected)
        _reject_secret_like_content(
            {
                "argocd_runtime": payload.get("argocd_runtime"),
                "reviewer_acceptance": payload.get("reviewer_acceptance"),
                "closure_decision": payload.get("closure_decision"),
            },
            rejected=rejected,
        )
        _reject_overclaims(payload, rejected=rejected)


def _validate_freshness(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> datetime | None:
    value = payload.get("freshness_checked_at")
    if _is_blank(value):
        missing.append("freshness_checked_at")
        return None

    if mode == "template":
        if not _is_placeholder(str(value)):
            rejected.append("freshness_checked_at must be a placeholder in the template")
        return None

    checked_at = _parse_timestamp(str(value))
    if checked_at is None:
        rejected.append("freshness_checked_at must be ISO-8601")
        return None
    return _as_utc(checked_at)


def _validate_argocd_runtime(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(section, REQUIRED_ARGOCD_RUNTIME_FIELDS, "argocd_runtime", missing)
    _validate_status(
        "argocd_runtime.status",
        section.get("status"),
        mode=mode,
        allowed_packet_statuses=PACKET_STATUSES,
        rejected=rejected,
    )
    _validate_ref_digest_fields(
        section,
        "argocd_runtime",
        (
            "argocd_server_ref",
            "argocd_version_ref",
            "argocd_cli_version_ref",
            "argocd_namespace_ref",
            "command_ref",
            "transcript_ref",
        ),
        (
            "argocd_server_sha256",
            "argocd_version_sha256",
            "argocd_cli_version_sha256",
            "argocd_namespace_sha256",
            "command_sha256",
            "transcript_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return

    if section.get("runtime_kind") not in APPROVED_ARGOCD_RUNTIME_KINDS:
        rejected.append(
            "argocd_runtime.runtime_kind must identify an approved ArgoCD runtime"
        )
    for field in (
        "argocd_cli_on_path",
        "runtime_authenticated",
        "runtime_reviewed",
        "non_mock_runtime",
    ):
        if section.get(field) is not True:
            rejected.append(f"argocd_runtime.{field} must be true")
    if section.get("mock_runtime") is not False:
        rejected.append("argocd_runtime.mock_runtime must be false")
    _validate_current_binding(
        "argocd_runtime",
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if not _parse_timestamp(str(section.get("captured_at", ""))):
        rejected.append("argocd_runtime.captured_at must be ISO-8601")


def _validate_reviewer_acceptance(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(
        section,
        REQUIRED_REVIEWER_ACCEPTANCE_FIELDS,
        "reviewer_acceptance",
        missing,
    )
    _validate_status(
        "reviewer_acceptance.status",
        section.get("status"),
        mode=mode,
        allowed_packet_statuses=PACKET_STATUSES,
        rejected=rejected,
    )
    _validate_ref_digest_fields(
        section,
        "reviewer_acceptance",
        ("acceptance_ref", "score_artifact_ref"),
        ("acceptance_sha256", "score_artifact_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return

    _validate_reviewer_id(
        "reviewer_acceptance",
        section,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    _validate_review_binding(
        "reviewer_acceptance",
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    for field in (
        "independent_reviewer",
        "no_self_review",
        "accepted_for_local_shape_only",
        "blockers_acknowledged",
    ):
        if section.get(field) is not True:
            rejected.append(f"reviewer_acceptance.{field} must be true")
    if not _parse_timestamp(str(section.get("reviewed_at", ""))):
        rejected.append("reviewer_acceptance.reviewed_at must be ISO-8601")


def _validate_closure_decision(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(
        section,
        REQUIRED_CLOSURE_DECISION_FIELDS,
        "closure_decision",
        missing,
    )
    _validate_ref_digest_fields(
        section,
        "closure_decision",
        ("runtime_sync_packet_ref", "approval_ref", "decision_ref"),
        ("runtime_sync_packet_sha256", "approval_sha256", "decision_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )

    if mode == "template":
        _validate_status(
            "closure_decision.status",
            section.get("status"),
            mode=mode,
            allowed_packet_statuses=CLOSURE_DECISION_STATUSES,
            rejected=rejected,
        )
        return

    status = str(section.get("status", "")).strip()
    if status not in CLOSURE_DECISION_STATUSES:
        rejected.append(
            f"closure_decision.status must be one of {sorted(CLOSURE_DECISION_STATUSES)}"
        )
    if _is_claiming_status(status):
        rejected.append("closure_decision.status must not use claiming language")
    if section.get("closure_claim") != "not_claimable":
        rejected.append("closure_decision.closure_claim must be not_claimable")
    _validate_current_binding(
        "closure_decision",
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_blocker_targets(section, missing=missing)
    _validate_reviewer_id(
        "closure_decision",
        section,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    _validate_closure_booleans(section, rejected=rejected)
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append("closure_decision.official_bhs_score must be 0")
    for field in ("claimable_100", "claimable_bhs_100"):
        if section.get(field) is not False:
            rejected.append(f"closure_decision.{field} must be false")
    if section.get("accepted_unresolved_blockers") not in ([], None):
        rejected.append("closure_decision.accepted_unresolved_blockers must be empty")
    if not _parse_timestamp(str(section.get("decided_at", ""))):
        rejected.append("closure_decision.decided_at must be ISO-8601")


def _validate_blocker_targets(
    section: Mapping[str, Any],
    *,
    missing: list[str],
) -> None:
    targets = section.get("blockers_targeted")
    if not isinstance(targets, list):
        missing.append("closure_decision.blockers_targeted")
        return
    seen = {str(item) for item in targets}
    for target in REQUIRED_CLOSURE_CONTROLS:
        if target not in seen:
            missing.append(f"closure_decision.blockers_targeted.{target}")


def _validate_reviewer_id(
    prefix: str,
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    rejected: list[str],
) -> None:
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    lowered = reviewer_id.casefold()
    if not reviewer_id or lowered in BLOCKED_REVIEWER_IDS:
        rejected.append(f"{prefix}.reviewer_id must identify an independent reviewer")
    if implementer_id and lowered == implementer_id.casefold():
        rejected.append(f"{prefix}.reviewer_id must not match implementer_id")
    for field in ("independent_reviewer", "no_self_review"):
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")


def _validate_closure_booleans(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in (
        "argocd_runtime_reviewed",
        "application_status_reviewed",
        "sync_status_reviewed",
        "health_status_reviewed",
        "diff_reviewed",
        "history_reviewed",
        "rollback_revision_reviewed",
        "approved_cluster_context_reviewed",
        "aggregate_ledger_refs_reviewed",
        "pr_check_refs_reviewed",
        "reviewer_acceptance_reviewed",
        "current_head_bound",
        "stale_data_rejected",
        "placeholder_refs_rejected",
        "mock_non_runtime_evidence_rejected",
        "overclaim_rejected",
    ):
        if section.get(field) is not True:
            rejected.append(f"closure_decision.{field} must be true")


def _validate_status(
    path: str,
    value: Any,
    *,
    mode: str,
    allowed_packet_statuses: frozenset[str],
    rejected: list[str],
) -> None:
    status = str(value or "").strip()
    if not status:
        return
    if mode == "template":
        if status not in TEMPLATE_STATUSES:
            rejected.append(f"{path} must be a template-only status")
        return
    if status not in allowed_packet_statuses:
        rejected.append(f"{path} must be a nonclaiming reviewed status")
    if _is_claiming_status(status):
        rejected.append(f"{path} must not use claiming language")


def _validate_ref_digest_fields(
    section: Mapping[str, Any],
    prefix: str,
    ref_fields: tuple[str, ...],
    digest_fields: tuple[str, ...],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ref_fields:
        _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        )
    for field in digest_fields:
        _validate_digest(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        )


def _validate_current_binding(
    path: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head = str(section.get("current_head_sha", "")).strip()
    commit_range = str(section.get("current_commit_range", "")).strip()
    if head and not HEX_40.match(head):
        rejected.append(f"{path}.current_head_sha must be a 40-character git SHA")
    if current_commit_sha and head != current_commit_sha:
        rejected.append(f"{path}.current_head_sha does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{path}.current_commit_range does not match current range")
    if commit_range and ".." not in commit_range:
        rejected.append(f"{path}.current_commit_range must contain '..'")
    if current_commit_sha and commit_range and current_commit_sha not in commit_range:
        rejected.append(f"{path}.current_commit_range must include current HEAD")


def _validate_review_binding(
    path: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head = str(section.get("reviewed_commit_sha", "")).strip()
    commit_range = str(section.get("reviewed_commit_range", "")).strip()
    if head and not HEX_40.match(head):
        rejected.append(f"{path}.reviewed_commit_sha must be a 40-character git SHA")
    if current_commit_sha and head != current_commit_sha:
        rejected.append(f"{path}.reviewed_commit_sha does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{path}.reviewed_commit_range does not match current range")
    if commit_range and ".." not in commit_range:
        rejected.append(f"{path}.reviewed_commit_range must contain '..'")
    if current_commit_sha and commit_range and current_commit_sha not in commit_range:
        rejected.append(f"{path}.reviewed_commit_range must include current HEAD")


def _reject_stale_timestamps(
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
                timestamp = _parse_timestamp(str(nested))
                if timestamp is None:
                    _add_unique(
                        rejected,
                        f"{nested_path} must be ISO-8601 for freshness",
                    )
                else:
                    _reject_stale_timestamp(
                        nested_path,
                        timestamp,
                        checked_at=checked_at,
                        rejected=rejected,
                    )
            _reject_stale_timestamps(
                nested,
                checked_at=checked_at,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_stale_timestamps(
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
    observed = _as_utc(timestamp)
    checked = _as_utc(checked_at)
    if observed > checked + timedelta(minutes=MAX_RUNTIME_PACKET_FUTURE_SKEW_MINUTES):
        _add_unique(rejected, f"{path} must not be later than freshness_checked_at")
    elif checked - observed > MAX_EVIDENCE_AGE:
        _add_unique(
            rejected,
            f"{path} is stale for PHASE-33 current-HEAD GitOps closure",
        )


def _reject_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if any(
        marker in path
        for marker in ("blockers_targeted", "remaining_blockers", "unresolved_blockers")
    ):
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_placeholders(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder_or_tbd(value):
        _add_unique(rejected, f"{path} must not contain placeholders or TBD values")


def _reject_secret_like_content(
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
            if any(token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS):
                _add_unique(
                    rejected,
                    f"{nested_path} must not contain secret-like metadata",
                )
            _reject_secret_like_content(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_content(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            if pattern.search(value):
                _add_unique(
                    rejected,
                    f"{path} must not contain raw credentials or secret-like values",
                )
                break


def _reject_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if any(
        marker in path
        for marker in ("blockers_targeted", "remaining_blockers", "unresolved_blockers")
    ):
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered.endswith("claimable_100") and nested is True:
                _add_unique(rejected, f"{nested_path} must be false")
            if lowered.endswith("official_bhs_score") and nested not in (None, 0):
                _add_unique(rejected, f"{nested_path} must be 0")
            if lowered == "production_or_live_evidence_claimed" and nested is True:
                _add_unique(rejected, f"{nested_path} must be false")
            if (
                lowered.endswith(("status", "result", "claim"))
                and _is_claiming_status(nested)
            ):
                _add_unique(rejected, f"{nested_path} must not use claiming language")
            _reject_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if (
            "claimable 100" in lowered
            or "bhs 100 claimable" in lowered
            or "score 100" in lowered
        ):
            _add_unique(rejected, f"{path} must not claim BHS 100 or claimability")


def _finalize_result(
    result: Mapping[str, Any],
    payload: Any,
    *,
    scope_suffix: str,
    closure_missing: list[str],
    closure_rejected: list[str],
) -> dict[str, Any]:
    massaged = _massage_result(result, scope_suffix=scope_suffix)
    base_packet_shape_valid = bool(result.get("packet_shape_valid"))
    missing = _dedupe([*massaged.get("missing", []), *closure_missing])
    rejected = _dedupe([*massaged.get("rejected", []), *closure_rejected])
    no_findings = not missing and not rejected
    closure_controls_valid = not closure_missing and not closure_rejected

    if scope_suffix == "template_validation":
        template_shape_valid = bool(result.get("template_shape_valid")) and no_findings
        current_head_shape_valid = False
    else:
        template_shape_valid = False
        current_head_shape_valid = base_packet_shape_valid and no_findings

    argocd_runtime = (
        _mapping(payload.get("argocd_runtime")) if isinstance(payload, Mapping) else {}
    )
    reviewer_acceptance = (
        _mapping(payload.get("reviewer_acceptance"))
        if isinstance(payload, Mapping)
        else {}
    )
    closure_decision = (
        _mapping(payload.get("closure_decision"))
        if isinstance(payload, Mapping)
        else {}
    )

    massaged.update(
        {
            "missing": missing,
            "rejected": rejected,
            "template_shape_valid": template_shape_valid,
            "runtime_sync_packet_shape_valid": base_packet_shape_valid,
            "current_head_sync_health_closure_packet_shape_valid": (
                current_head_shape_valid
            ),
            "packet_shape_valid": current_head_shape_valid,
            "shape_only_valid": current_head_shape_valid,
            "current_head_closure_refs_complete": current_head_shape_valid,
            "current_head_closure_controls_valid": closure_controls_valid,
            "validated_closure_controls": (
                list(REQUIRED_CLOSURE_CONTROLS) if closure_controls_valid else []
            ),
            "freshness_checked_at": (
                str(payload.get("freshness_checked_at", ""))
                if isinstance(payload, Mapping)
                else ""
            ),
            "argocd_runtime_ref": str(argocd_runtime.get("argocd_server_ref", "")),
            "argocd_version_ref": str(argocd_runtime.get("argocd_version_ref", "")),
            "reviewer_acceptance_ref": str(
                reviewer_acceptance.get("acceptance_ref", "")
            ),
            "closure_decision_ref": str(closure_decision.get("decision_ref", "")),
            "remaining_blockers_for_bhs_100": (
                phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers()
            ),
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "helper_runs_argocd_or_kubectl": False,
            "helper_contacts_cluster": False,
            "helper_dereferences_artifacts": False,
            "helper_authenticates_argocd": False,
            "helper_authenticates_reviewers": False,
            "helper_updates_scorecard": False,
            "helper_updates_aggregate_or_ledger": False,
            "helper_claims_production_or_live_evidence": False,
            "local_shape_validation_can_raise_official_bhs": False,
        }
    )
    summary = massaged.get("summary")
    if isinstance(summary, dict):
        summary.update(
            {
                "official_bhs_score": 0,
                "claimable_100": False,
                "claimable_bhs_100": False,
                "reason": (
                    "local shape validation only; real reviewed current-HEAD "
                    "ArgoCD sync/health closure evidence is still required"
                ),
            }
        )
    return massaged


def _massage_result(result: Mapping[str, Any], *, scope_suffix: str) -> dict[str, Any]:
    massaged = _replace_values(deepcopy(dict(result)))
    massaged.update(
        {
            "scope": (
                "phase33_gitops_current_head_sync_health_closure_"
                f"acceptance_packet_{scope_suffix}"
            ),
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "helper_runs_argocd_or_kubectl": False,
            "helper_contacts_cluster": False,
            "helper_dereferences_artifacts": False,
            "helper_authenticates_argocd": False,
            "helper_authenticates_reviewers": False,
            "helper_updates_scorecard": False,
            "helper_updates_aggregate_or_ledger": False,
            "helper_claims_production_or_live_evidence": False,
            "local_shape_validation_can_raise_official_bhs": False,
        }
    )
    return massaged


def _replace_values(value: Any) -> Any:
    if isinstance(value, str):
        replaced = value
        for old, new in _VALUE_REPLACEMENTS.items():
            replaced = replaced.replace(old, new)
        return replaced
    if isinstance(value, list):
        return [_replace_values(item) for item in value]
    if isinstance(value, dict):
        return {key: _replace_values(item) for key, item in value.items()}
    return value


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
        rejected.append(f"{path} must reference a real reviewed artifact ref")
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


def _build_template_packet() -> dict[str, Any]:
    packet = json.loads(RUNTIME_TEMPLATE_PATH.read_text(encoding="utf-8"))
    packet.update(
        {
            "artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "schema_version": TEMPLATE_SCHEMA_VERSION,
            "evidence_status": TEMPLATE_EVIDENCE_STATUS,
            "template_notice": (
                "This PHASE-33 current-HEAD ArgoCD sync/health closure packet "
                "is a template only. It is not ArgoCD runtime proof, cluster "
                "proof, reviewer acceptance, official BHS proof, or claimable "
                "BHS 100 proof."
            ),
            "argocd_runtime": {
                "status": "template_required",
                "runtime_kind": "<approved-argocd-runtime-kind>",
                "argocd_server_ref": "<path-to-reviewed-argocd-server-identity>",
                "argocd_server_sha256": "<sha256-of-argocd-server-identity>",
                "argocd_version_ref": "<path-to-reviewed-argocd-version-output>",
                "argocd_version_sha256": "<sha256-of-argocd-version-output>",
                "argocd_cli_version_ref": "<path-to-reviewed-argocd-cli-version>",
                "argocd_cli_version_sha256": "<sha256-of-argocd-cli-version>",
                "argocd_namespace_ref": "<path-to-reviewed-argocd-namespace>",
                "argocd_namespace_sha256": "<sha256-of-argocd-namespace>",
                "command_ref": "<path-to-redacted-argocd-command-record>",
                "command_sha256": "<sha256-of-argocd-command-record>",
                "transcript_ref": "<path-to-redacted-argocd-transcript>",
                "transcript_sha256": "<sha256-of-argocd-transcript>",
                "argocd_cli_on_path": False,
                "runtime_authenticated": False,
                "runtime_reviewed": False,
                "non_mock_runtime": False,
                "mock_runtime": False,
                "current_head_sha": "<current-head-sha>",
                "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
                "captured_at": "<iso-8601-timestamp>",
            },
            "reviewer_acceptance": {
                "status": "template_required",
                "reviewer_id": "<independent-reviewer-id>",
                "independent_reviewer": False,
                "no_self_review": False,
                "reviewed_commit_sha": "<current-head-sha>",
                "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
                "acceptance_ref": "<path-to-reviewer-acceptance-artifact>",
                "acceptance_sha256": "<sha256-of-reviewer-acceptance-artifact>",
                "score_artifact_ref": "<path-to-nonclaiming-score-artifact>",
                "score_artifact_sha256": "<sha256-of-score-artifact>",
                "accepted_for_local_shape_only": False,
                "blockers_acknowledged": False,
                "reviewed_at": "<iso-8601-timestamp>",
            },
            "closure_decision": {
                "status": "template_required",
                "closure_claim": "not_claimable",
                "current_head_sha": "<current-head-sha>",
                "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
                "runtime_sync_packet_ref": "<path-to-reviewed-runtime-sync-packet>",
                "runtime_sync_packet_sha256": "<sha256-of-runtime-sync-packet>",
                "blockers_targeted": list(REQUIRED_CLOSURE_CONTROLS),
                "unresolved_blockers": list(BHS_100_BLOCKERS),
                "accepted_unresolved_blockers": [],
                "reviewer_id": "<independent-reviewer-id>",
                "independent_reviewer": False,
                "no_self_review": False,
                "approval_ref": "<path-to-independent-reviewer-approval>",
                "approval_sha256": "<sha256-of-independent-reviewer-approval>",
                "decision_ref": "<path-to-nonclaiming-closure-decision>",
                "decision_sha256": "<sha256-of-nonclaiming-closure-decision>",
                "official_bhs_score": 0,
                "claimable_100": False,
                "claimable_bhs_100": False,
                "argocd_runtime_reviewed": False,
                "application_status_reviewed": False,
                "sync_status_reviewed": False,
                "health_status_reviewed": False,
                "diff_reviewed": False,
                "history_reviewed": False,
                "rollback_revision_reviewed": False,
                "approved_cluster_context_reviewed": False,
                "aggregate_ledger_refs_reviewed": False,
                "pr_check_refs_reviewed": False,
                "reviewer_acceptance_reviewed": False,
                "current_head_bound": False,
                "stale_data_rejected": False,
                "placeholder_refs_rejected": False,
                "mock_non_runtime_evidence_rejected": False,
                "overclaim_rejected": False,
                "decided_at": "<iso-8601-timestamp>",
            },
            "remaining_blockers": list(BHS_100_BLOCKERS),
        }
    )
    packet["claimability_guardrails"].update(
        {
            "current_head_closure_claimed": False,
            "fail_closed_on_stale_data": True,
            "fail_closed_on_placeholders": True,
            "fail_closed_on_mock_non_runtime_evidence": True,
            "fail_closed_on_overclaim": True,
            "no_scorecard_update": True,
            "no_aggregate_update": True,
            "no_ledger_update": True,
        }
    )
    return packet


def _require_fields(
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in section:
            missing.append(f"{prefix}.{field}")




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
    return _is_placeholder(value) or lowered in {"", "n/a", "na", "tbd", "todo", "unknown"}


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


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in CLAIMING_STATUSES


def _dedupe(values: list[Any]) -> list[str]:
    deduped: list[str] = []
    for value in values:
        text = str(value)
        if text not in deduped:
            deduped.append(text)
    return deduped


def _add_unique(values: list[str], value: str) -> None:
    if value not in values:
        values.append(value)


_TEMPLATE_PACKET = _build_template_packet()
