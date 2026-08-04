"""PHASE-32 current-HEAD Ansible deployment closure packet validation.

This module adds a disjoint, local-only acceptance lane for PHASE-32 Ansible
deployment automation closure at the current HEAD. It wraps the existing
deployment check packet shape, then adds Ansible runtime refs, freshness and
redaction controls, placeholder and secret-like value rejection, current
commit/range binding, and explicit overclaim guardrails.

The validator does not run Ansible, contact Kubernetes, dereference evidence,
authenticate reviewers, update ledgers, update scorecards, or make BHS 100
claimable.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.ansible_deployment_check_acceptance_packet import (
    DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS,
    PACKET_ARTIFACT_TYPE as _DEPLOYMENT_PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS as _DEPLOYMENT_PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION as _DEPLOYMENT_PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE as _DEPLOYMENT_TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_EVIDENCE_STATUS,
    TEMPLATE_SCHEMA_VERSION as _DEPLOYMENT_TEMPLATE_SCHEMA_VERSION,
    phase32_ansible_deployment_check_acceptance_packet_blockers,
    phase32_ansible_deployment_check_acceptance_packet_contract,
    phase32_ansible_deployment_check_acceptance_packet_template,
    validate_phase32_ansible_deployment_check_acceptance_packet,
    validate_phase32_ansible_deployment_check_acceptance_packet_template,
)
from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-32"
TEMPLATE_ARTIFACT_TYPE = (
    "phase32_ansible_current_head_deployment_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase32_ansible_current_head_deployment_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase32.ansible_current_head_deployment_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase32.ansible_current_head_deployment_closure_acceptance_packet.v1"
)
PACKET_EVIDENCE_STATUS = (
    "local_ansible_current_head_deployment_closure_shape_only"
)

TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "ansible-current-head-deployment-closure-acceptance-packet.template.json"
)
MAX_EVIDENCE_AGE = timedelta(hours=48)

REQUIRED_CLOSURE_TOP_LEVEL_FIELDS = (
    "freshness_checked_at",
    "ansible_runtime",
    "redaction_scan",
    "closure_decision",
)
REQUIRED_ANSIBLE_RUNTIME_FIELDS = (
    "status",
    "runtime_kind",
    "control_machine_ref",
    "control_machine_sha256",
    "ansible_version_ref",
    "ansible_version_sha256",
    "collections_ref",
    "collections_sha256",
    "python_version_ref",
    "python_version_sha256",
    "command_ref",
    "command_sha256",
    "transcript_ref",
    "transcript_sha256",
    "ansible_playbook_on_path",
    "kubernetes_core_collection_present",
    "runtime_reviewed",
    "current_head_sha",
    "current_commit_range",
    "captured_at",
)
REQUIRED_REDACTION_SCAN_FIELDS = (
    "status",
    "scan_ref",
    "scan_sha256",
    "contains_secret_like_values",
    "reviewed",
    "captured_at",
)
REQUIRED_CLOSURE_DECISION_FIELDS = (
    "status",
    "closure_claim",
    "current_head_sha",
    "current_commit_range",
    "deployment_check_packet_ref",
    "deployment_check_packet_sha256",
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
    "ansible_runtime_reviewed",
    "check_diff_artifact_reviewed",
    "approved_cluster_context_reviewed",
    "inventory_vars_redacted",
    "post_deploy_evidence_reviewed",
    "command_transcripts_reviewed",
    "aggregate_ledger_refs_reviewed",
    "pr_check_refs_reviewed",
    "current_head_bound",
    "stale_data_rejected",
    "placeholder_refs_rejected",
    "secret_like_values_rejected",
    "overclaim_rejected",
    "decided_at",
)
REQUIRED_CLOSURE_CONTROLS = (
    "ansible_runtime",
    "reviewed_ansible_playbook_check_diff_artifact",
    "approved_cluster_context",
    "inventory_vars_redaction",
    "post_deploy_evidence_refs",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval",
    "current_commit_range_binding",
    "stale_data_rejection",
    "placeholder_ref_rejection",
    "secret_like_value_rejection",
    "overclaim_rejection",
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {"local_shape_reviewed", "reviewed_refs_supplied", "shape_only_refs_supplied"}
)
CLOSURE_DECISION_STATUSES = frozenset(
    {
        "blocked-reviewed",
        "external-review-ready-shape-only",
        "not-claimable-reviewed",
    }
)
APPROVED_ANSIBLE_RUNTIME_KINDS = frozenset(
    {"approved_ansible_control_machine", "approved_ci_ansible_control_machine"}
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "candidate",
        "codex-worker-phase32",
        "implementer",
        "reviewer",
        "same-agent",
        "self",
        "self-review",
        "tbd",
        "todo",
        "unknown",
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
        "validated",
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
        "plaintext_secret",
        "private_key",
        "refresh_token",
        "secret",
        "secret_value",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_like_values",
        "contains_secret_values",
        "fail_closed_on_secret_like_values",
        "no_secret_values_found",
        "rejects_secret_like_values",
        "secret_like_keys_found",
        "secret_like_values_rejected",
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
HEX_40 = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)

BHS_100_BLOCKERS = (
    *phase32_ansible_deployment_check_acceptance_packet_blockers(),
    "Current-HEAD Ansible deployment closure validation is local shape-only "
    "and cannot raise official BHS.",
    "Approved Ansible control-machine runtime proof, reviewed version output, "
    "collection inventory, command transcript, and SHA-256 digests must be "
    "externally reviewed.",
    "Freshness, redaction scan, placeholder rejection, secret-like value "
    "rejection, current commit/range binding, aggregate/ledger refs, PR/check "
    "refs, and independent reviewer approval must all bind the same current "
    "HEAD before PHASE-32 can be scored as closed.",
)

_VALUE_REPLACEMENTS = {
    _DEPLOYMENT_TEMPLATE_ARTIFACT_TYPE: TEMPLATE_ARTIFACT_TYPE,
    _DEPLOYMENT_PACKET_ARTIFACT_TYPE: PACKET_ARTIFACT_TYPE,
    _DEPLOYMENT_TEMPLATE_SCHEMA_VERSION: TEMPLATE_SCHEMA_VERSION,
    _DEPLOYMENT_PACKET_SCHEMA_VERSION: PACKET_SCHEMA_VERSION,
    _DEPLOYMENT_PACKET_EVIDENCE_STATUS: PACKET_EVIDENCE_STATUS,
    "ansible_deployment_check_acceptance_packet": (
        "ansible_current_head_deployment_closure_acceptance_packet"
    ),
    "Ansible deployment check acceptance packet": (
        "Ansible current-HEAD deployment closure acceptance packet"
    ),
}


def phase32_ansible_current_head_deployment_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the nonclaiming PHASE-32 current-HEAD closure contract."""

    contract = deepcopy(phase32_ansible_deployment_check_acceptance_packet_contract())
    contract.update(
        {
            "phase": PHASE_ID,
            "scope": (
                "ansible_current_head_deployment_closure_acceptance_packet_"
                "shape_validation"
            ),
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
            "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
            "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
            "required_base_sections": list(REQUIRED_SECTIONS),
            "required_closure_controls": list(REQUIRED_CLOSURE_CONTROLS),
            "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
            "requires_ansible_runtime_refs": True,
            "requires_reviewed_ansible_playbook_check_diff": True,
            "requires_approved_cluster_context": True,
            "requires_inventory_vars_redaction": True,
            "requires_post_deploy_evidence_refs": True,
            "requires_command_transcripts_digests": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_reviewer_approval": True,
            "requires_current_head_and_range": True,
            "requires_freshness_checked_at": True,
            "requires_redaction_scan_refs": True,
            "rejects_stale_data": True,
            "rejects_placeholders": True,
            "rejects_secret_like_values": True,
            "rejects_official_bhs_or_bhs100_overclaims": True,
            "runs_ansible": False,
            "contacts_cluster": False,
            "dereferences_artifacts": False,
            "authenticates_reviewers": False,
            "updates_scorecard": False,
            "updates_aggregate_or_ledger": False,
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "local_shape_validation_can_raise_official_bhs": False,
            "remaining_blockers_for_bhs_100": (
                phase32_ansible_current_head_deployment_closure_acceptance_packet_blockers()
            ),
        }
    )
    return contract


def phase32_ansible_current_head_deployment_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return a fresh non-evidence PHASE-32 current-HEAD closure template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase32_ansible_current_head_deployment_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-32 current-HEAD closure template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase32_ansible_current_head_deployment_closure_acceptance_packet_template(
        payload
    )


def load_phase32_ansible_current_head_deployment_closure_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase32",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-32 current-HEAD closure packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase32_ansible_current_head_deployment_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )


def validate_phase32_ansible_current_head_deployment_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as non-evidence."""

    normalized = _normalize_for_deployment_check_validator(payload)
    result = validate_phase32_ansible_deployment_check_acceptance_packet_template(
        normalized
    )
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


def validate_phase32_ansible_current_head_deployment_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase32",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-32 current-HEAD deployment closure packet.

    A valid result means the local packet has the required structure for
    external review. This function does not run Ansible, inspect a cluster,
    authenticate reviewers, update shared score/ledger files, or raise
    official BHS.
    """

    normalized = _normalize_for_deployment_check_validator(payload)
    result = validate_phase32_ansible_deployment_check_acceptance_packet(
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


def phase32_ansible_current_head_deployment_closure_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase32",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-32 closure packet."""

    if payload is None:
        payload = {}
    result = validate_phase32_ansible_current_head_deployment_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "current_head_deployment_closure_refs_supplied_for_external_review"
            if result["current_head_deployment_closure_packet_shape_valid"]
            else "current_head_deployment_closure_refs_incomplete_or_rejected"
        ),
        "shape_only_valid": result["shape_only_valid"],
        "current_head_closure_refs_complete": result[
            "current_head_closure_refs_complete"
        ],
        "ansible_runtime_ref": result["ansible_runtime_ref"],
        "ansible_version_ref": result["ansible_version_ref"],
        "redaction_scan_ref": result["redaction_scan_ref"],
        "closure_decision_ref": result["closure_decision_ref"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing": result["missing"],
        "rejected": result["rejected"],
        "remaining_blockers_for_bhs_100": (
            phase32_ansible_current_head_deployment_closure_acceptance_packet_blockers()
        ),
    }


def phase32_ansible_current_head_deployment_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until reviewed PHASE-32 closure evidence exists."""

    return list(BHS_100_BLOCKERS)


def _normalize_for_deployment_check_validator(payload: Any) -> Any:
    if not isinstance(payload, Mapping):
        return payload

    normalized = dict(payload)
    value_map = {
        TEMPLATE_ARTIFACT_TYPE: _DEPLOYMENT_TEMPLATE_ARTIFACT_TYPE,
        PACKET_ARTIFACT_TYPE: _DEPLOYMENT_PACKET_ARTIFACT_TYPE,
        TEMPLATE_SCHEMA_VERSION: _DEPLOYMENT_TEMPLATE_SCHEMA_VERSION,
        PACKET_SCHEMA_VERSION: _DEPLOYMENT_PACKET_SCHEMA_VERSION,
        PACKET_EVIDENCE_STATUS: _DEPLOYMENT_PACKET_EVIDENCE_STATUS,
    }
    for field in ("artifact_type", "schema_version", "evidence_status"):
        value = normalized.get(field)
        if value in value_map:
            normalized[field] = value_map[value]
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

    _validate_freshness(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_ansible_runtime(
        _mapping(payload.get("ansible_runtime")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_redaction_scan(
        _mapping(payload.get("redaction_scan")),
        mode=mode,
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
        _reject_placeholders(payload, rejected=rejected)
        _reject_secret_like_content(payload, rejected=rejected)
        _reject_overclaims(payload, rejected=rejected)


def _validate_freshness(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    value = payload.get("freshness_checked_at")
    if _is_blank(value):
        missing.append("freshness_checked_at")
        return

    if mode == "template":
        if not _is_placeholder(str(value)):
            rejected.append("freshness_checked_at must be a placeholder in the template")
        return

    checked_at = _parse_timestamp(str(value))
    if checked_at is None:
        rejected.append("freshness_checked_at must be ISO-8601")
        return
    _reject_stale_timestamps(payload, checked_at=checked_at, rejected=rejected)


def _validate_ansible_runtime(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(section, REQUIRED_ANSIBLE_RUNTIME_FIELDS, "ansible_runtime", missing)
    _validate_status(
        "ansible_runtime.status",
        section.get("status"),
        mode=mode,
        allowed_packet_statuses=PACKET_STATUSES,
        rejected=rejected,
    )
    if mode == "template":
        _validate_template_ref_digest_fields(section, "ansible_runtime", rejected)
        return

    if section.get("runtime_kind") not in APPROVED_ANSIBLE_RUNTIME_KINDS:
        rejected.append(
            "ansible_runtime.runtime_kind must identify an approved Ansible control machine"
        )
    for field in (
        "ansible_playbook_on_path",
        "kubernetes_core_collection_present",
        "runtime_reviewed",
    ):
        if section.get(field) is not True:
            rejected.append(f"ansible_runtime.{field} must be true")
    _validate_current_binding(
        "ansible_runtime",
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if not _parse_timestamp(str(section.get("captured_at", ""))):
        rejected.append("ansible_runtime.captured_at must be ISO-8601")


def _validate_redaction_scan(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(section, REQUIRED_REDACTION_SCAN_FIELDS, "redaction_scan", missing)
    _validate_status(
        "redaction_scan.status",
        section.get("status"),
        mode=mode,
        allowed_packet_statuses=PACKET_STATUSES,
        rejected=rejected,
    )
    if mode == "template":
        _validate_template_ref_digest_fields(section, "redaction_scan", rejected)
        return

    if section.get("contains_secret_like_values") is not False:
        rejected.append("redaction_scan.contains_secret_like_values must be false")
    if section.get("reviewed") is not True:
        rejected.append("redaction_scan.reviewed must be true")
    if not _parse_timestamp(str(section.get("captured_at", ""))):
        rejected.append("redaction_scan.captured_at must be ISO-8601")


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
    if mode == "template":
        _validate_status(
            "closure_decision.status",
            section.get("status"),
            mode=mode,
            allowed_packet_statuses=CLOSURE_DECISION_STATUSES,
            rejected=rejected,
        )
        _validate_template_ref_digest_fields(section, "closure_decision", rejected)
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
    _validate_reviewer(section, implementer_id=implementer_id, rejected=rejected)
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


def _validate_reviewer(
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    rejected: list[str],
) -> None:
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    lowered = reviewer_id.casefold()
    if not reviewer_id or lowered in BLOCKED_REVIEWER_IDS:
        rejected.append("closure_decision.reviewer_id must identify an independent reviewer")
    if implementer_id and lowered == implementer_id.casefold():
        rejected.append("closure_decision.reviewer_id must not match implementer_id")
    for field in ("independent_reviewer", "no_self_review"):
        if section.get(field) is not True:
            rejected.append(f"closure_decision.{field} must be true")


def _validate_closure_booleans(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in (
        "ansible_runtime_reviewed",
        "check_diff_artifact_reviewed",
        "approved_cluster_context_reviewed",
        "inventory_vars_redacted",
        "post_deploy_evidence_reviewed",
        "command_transcripts_reviewed",
        "aggregate_ledger_refs_reviewed",
        "pr_check_refs_reviewed",
        "current_head_bound",
        "stale_data_rejected",
        "placeholder_refs_rejected",
        "secret_like_values_rejected",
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


def _validate_template_ref_digest_fields(
    section: Mapping[str, Any],
    prefix: str,
    rejected: list[str],
) -> None:
    for key, value in section.items():
        key_text = str(key)
        if key_text.endswith("_ref") or key_text.endswith("_sha256"):
            text = str(value or "")
            if not _is_placeholder(text):
                rejected.append(f"{prefix}.{key_text} must be a placeholder in the template")


def _reject_stale_timestamps(
    value: Any,
    *,
    checked_at: datetime,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered != "freshness_checked_at" and lowered.endswith("_at"):
                timestamp = _parse_timestamp(str(nested))
                if timestamp is None:
                    rejected.append(f"{nested_path} must be ISO-8601 for freshness")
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
    if observed > checked:
        rejected.append(f"{path} must not be later than freshness_checked_at")
    elif checked - observed > MAX_EVIDENCE_AGE:
        rejected.append(
            f"{path} is stale for PHASE-32 current-HEAD deployment closure"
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
            _reject_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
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
            if lowered not in SECRET_SAFE_KEYS and any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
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
                (lowered.endswith("status") or lowered.endswith("result"))
                and _is_claiming_status(nested)
            ):
                _add_unique(rejected, f"{nested_path} must not use claiming language")
            _reject_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if "claimable 100" in lowered or "bhs 100 claimable" in lowered:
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
    missing = _dedupe([*massaged.get("missing", []), *closure_missing])
    rejected = _dedupe([*massaged.get("rejected", []), *closure_rejected])
    no_findings = not missing and not rejected
    closure_controls_valid = not closure_missing and not closure_rejected

    if scope_suffix == "template_validation":
        template_shape_valid = bool(massaged.get("template_shape_valid")) and no_findings
        current_head_shape_valid = False
    else:
        template_shape_valid = False
        current_head_shape_valid = (
            bool(massaged.get("ansible_deployment_check_packet_shape_valid"))
            and no_findings
        )

    ansible_runtime = _mapping(payload.get("ansible_runtime")) if isinstance(payload, Mapping) else {}
    redaction_scan = _mapping(payload.get("redaction_scan")) if isinstance(payload, Mapping) else {}
    closure_decision = _mapping(payload.get("closure_decision")) if isinstance(payload, Mapping) else {}

    massaged.update(
        {
            "missing": missing,
            "rejected": rejected,
            "template_shape_valid": template_shape_valid,
            "current_head_deployment_closure_packet_shape_valid": (
                current_head_shape_valid
            ),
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
            "ansible_runtime_ref": str(ansible_runtime.get("control_machine_ref", "")),
            "ansible_version_ref": str(ansible_runtime.get("ansible_version_ref", "")),
            "redaction_scan_ref": str(redaction_scan.get("scan_ref", "")),
            "closure_decision_ref": str(closure_decision.get("decision_ref", "")),
            "remaining_blockers_for_bhs_100": (
                phase32_ansible_current_head_deployment_closure_acceptance_packet_blockers()
            ),
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "helper_runs_ansible": False,
            "helper_contacts_cluster": False,
            "helper_dereferences_artifacts": False,
            "helper_authenticates_reviewers": False,
            "helper_updates_scorecard": False,
            "helper_updates_aggregate_or_ledger": False,
            "helper_claims_production_or_live_evidence": False,
            "local_shape_validation_can_raise_official_bhs": False,
        }
    )
    if scope_suffix != "template_validation":
        massaged["ansible_deployment_check_packet_shape_valid"] = (
            bool(massaged.get("ansible_deployment_check_packet_shape_valid"))
            and no_findings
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
                    "Ansible deployment closure evidence is still required"
                ),
            }
        )
    return massaged


def _massage_result(result: Mapping[str, Any], *, scope_suffix: str) -> dict[str, Any]:
    massaged = _replace_values(deepcopy(dict(result)))
    massaged.update(
        {
            "scope": (
                "phase32_ansible_current_head_deployment_closure_"
                f"acceptance_packet_{scope_suffix}"
            ),
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "helper_runs_ansible": False,
            "helper_contacts_cluster": False,
            "helper_dereferences_artifacts": False,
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


def _build_template_packet() -> dict[str, Any]:
    packet = phase32_ansible_deployment_check_acceptance_packet_template()
    packet.update(
        {
            "artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "schema_version": TEMPLATE_SCHEMA_VERSION,
            "evidence_status": TEMPLATE_EVIDENCE_STATUS,
            "template_notice": (
                "This PHASE-32 current-HEAD Ansible deployment closure packet "
                "is a template only. It is not Ansible runtime proof, cluster "
                "proof, deployment proof, official score proof, or BHS 100 proof."
            ),
            "freshness_checked_at": "<iso-8601-freshness-check-timestamp>",
            "ansible_runtime": {
                "status": "template_required",
                "runtime_kind": "<approved-ansible-control-machine-kind>",
                "control_machine_ref": "<path-to-control-machine-runtime-proof>",
                "control_machine_sha256": "<sha256-of-control-machine-runtime-proof>",
                "ansible_version_ref": "<path-to-ansible-playbook-version-output>",
                "ansible_version_sha256": "<sha256-of-ansible-version-output>",
                "collections_ref": "<path-to-ansible-collections-list>",
                "collections_sha256": "<sha256-of-ansible-collections-list>",
                "python_version_ref": "<path-to-control-machine-python-version>",
                "python_version_sha256": "<sha256-of-python-version-output>",
                "command_ref": "<path-to-runtime-command-record>",
                "command_sha256": "<sha256-of-runtime-command-record>",
                "transcript_ref": "<path-to-runtime-transcript>",
                "transcript_sha256": "<sha256-of-runtime-transcript>",
                "ansible_playbook_on_path": False,
                "kubernetes_core_collection_present": False,
                "runtime_reviewed": False,
                "current_head_sha": "<current-head-sha>",
                "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
                "captured_at": "<iso-8601-timestamp>",
            },
            "redaction_scan": {
                "status": "template_required",
                "scan_ref": "<path-to-redaction-scan-artifact>",
                "scan_sha256": "<sha256-of-redaction-scan-artifact>",
                "contains_secret_like_values": False,
                "reviewed": False,
                "captured_at": "<iso-8601-timestamp>",
            },
            "closure_decision": {
                "status": "template_required",
                "closure_claim": "not_claimable",
                "current_head_sha": "<current-head-sha>",
                "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
                "deployment_check_packet_ref": "<path-to-reviewed-deployment-check-packet>",
                "deployment_check_packet_sha256": "<sha256-of-deployment-check-packet>",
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
                "ansible_runtime_reviewed": False,
                "check_diff_artifact_reviewed": False,
                "approved_cluster_context_reviewed": False,
                "inventory_vars_redacted": False,
                "post_deploy_evidence_reviewed": False,
                "command_transcripts_reviewed": False,
                "aggregate_ledger_refs_reviewed": False,
                "pr_check_refs_reviewed": False,
                "current_head_bound": False,
                "stale_data_rejected": False,
                "placeholder_refs_rejected": False,
                "secret_like_values_rejected": False,
                "overclaim_rejected": False,
                "decided_at": "<iso-8601-timestamp>",
            },
            "remaining_blockers": list(BHS_100_BLOCKERS),
        }
    )
    packet["claimability_guardrails"].update(
        {
            "current_head_closure_claimed": False,
            "fail_closed_on_missing_ansible_runtime": True,
            "fail_closed_on_stale_data": True,
            "fail_closed_on_placeholders": True,
            "fail_closed_on_secret_like_values": True,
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
    return any(marker in lowered for marker in ("placeholder", "path-to-", "todo", "tbd"))


def _is_placeholder_or_tbd(value: str) -> bool:
    lowered = value.strip().casefold()
    return _is_placeholder(value) or lowered in {"", "n/a", "na", "tbd", "todo", "unknown"}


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
