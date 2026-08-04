"""PHASE-40 current-HEAD rollout cluster drill closure packet validation.

This module adds a local-only, fail-closed acceptance lane for PHASE-40
rollout, smoke, rollback, backup, restore, and cluster identity closure at the
current HEAD. It wraps the existing rollout backup/restore acceptance packet
shape, then adds current-head closure decision controls, freshness checks,
placeholder rejection, and explicit nonclaiming guardrails.

The validator does not read kubeconfig files, run kubectl or helm, contact a
cluster, restore data, dereference evidence, authenticate reviewers, update
scorecards or ledgers, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)
from edc_translation.rollout_backup_restore_acceptance_packet import (
    PACKET_ARTIFACT_TYPE as _BASE_PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS as _BASE_PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION as _BASE_PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE as _BASE_TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_EVIDENCE_STATUS,
    TEMPLATE_SCHEMA_VERSION as _BASE_TEMPLATE_SCHEMA_VERSION,
    phase40_rollout_backup_restore_acceptance_packet_blockers,
    phase40_rollout_backup_restore_acceptance_packet_contract,
    phase40_rollout_backup_restore_acceptance_packet_template,
    validate_phase40_rollout_backup_restore_acceptance_packet,
    validate_phase40_rollout_backup_restore_acceptance_packet_template,
)


PHASE_ID = "PHASE-40"
TEMPLATE_ARTIFACT_TYPE = (
    "phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase40_rollout_current_head_cluster_drill_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase40.rollout_current_head_cluster_drill_closure_acceptance_packet_"
    "template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase40.rollout_current_head_cluster_drill_closure_acceptance_packet.v1"
)
PACKET_EVIDENCE_STATUS = (
    "local_rollout_current_head_cluster_drill_closure_shape_only"
)

TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "rollout-current-head-cluster-drill-closure-acceptance-packet.template.json"
)
MAX_EVIDENCE_AGE = timedelta(hours=48)

REQUIRED_CLOSURE_TOP_LEVEL_FIELDS = (
    "freshness_checked_at",
    "closure_decision",
)
REQUIRED_CLOSURE_DECISION_FIELDS = (
    "status",
    "closure_claim",
    "current_head_sha",
    "current_commit_range",
    "rollout_backup_restore_packet_ref",
    "rollout_backup_restore_packet_sha256",
    "blockers_targeted",
    "unresolved_blockers",
    "accepted_unresolved_blockers",
    "reviewer_id",
    "independent_reviewer",
    "reviewer_not_author",
    "approval_ref",
    "approval_sha256",
    "decision_ref",
    "decision_sha256",
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "external_cluster_identity_reviewed",
    "rollout_status_reviewed",
    "in_cluster_smoke_reviewed",
    "rollback_proof_reviewed",
    "backup_recovery_point_reviewed",
    "restore_drill_reviewed",
    "command_transcripts_reviewed",
    "aggregate_ledger_refs_reviewed",
    "pr_check_refs_reviewed",
    "current_head_bound",
    "stale_data_rejected",
    "placeholder_refs_rejected",
    "overclaim_rejected",
    "decided_at",
)
REQUIRED_CLOSURE_CONTROLS = (
    "external_cluster_identity",
    "rollout_status",
    "in_cluster_smoke",
    "rollback_proof",
    "backup_recovery_point",
    "restore_drill",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval",
    "current_commit_range_binding",
    "stale_data_rejection",
    "placeholder_ref_rejection",
    "overclaim_rejection",
)
REQUIRED_TRUE_CLOSURE_FLAGS = (
    "external_cluster_identity_reviewed",
    "rollout_status_reviewed",
    "in_cluster_smoke_reviewed",
    "rollback_proof_reviewed",
    "backup_recovery_point_reviewed",
    "restore_drill_reviewed",
    "command_transcripts_reviewed",
    "aggregate_ledger_refs_reviewed",
    "pr_check_refs_reviewed",
    "current_head_bound",
    "stale_data_rejected",
    "placeholder_refs_rejected",
    "overclaim_rejected",
)
ALLOW_EMPTY_CLOSURE_LIST_FIELDS = frozenset(
    {"unresolved_blockers", "accepted_unresolved_blockers"}
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
CLOSURE_DECISION_STATUSES = frozenset(
    {
        "blocked-reviewed",
        "external-review-ready-shape-only",
        "not-claimable-reviewed",
    }
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "codex-worker-phase40",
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
        "live_validated",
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
HEX_40 = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
SHA256_RE = re.compile(r"^(sha256:)?[0-9a-f]{64}$", re.IGNORECASE)

BHS_100_BLOCKERS = (
    *phase40_rollout_backup_restore_acceptance_packet_blockers(),
    "Current-HEAD rollout cluster drill closure validation is local "
    "shape-only and cannot raise official BHS.",
    "Reviewed external cluster, rollout, smoke, rollback, backup, recovery "
    "point, restore drill, aggregate, ledger, PR, check, and reviewer refs "
    "must be retained and externally accepted before BHS 100.",
)


def phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the fail-closed current-HEAD PHASE-40 closure contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "base_contract": phase40_rollout_backup_restore_acceptance_packet_contract(),
        "required_base_sections": list(REQUIRED_SECTIONS),
        "required_command_names": list(REQUIRED_COMMAND_NAMES),
        "required_closure_controls": list(REQUIRED_CLOSURE_CONTROLS),
        "requires_external_cluster_identity": True,
        "requires_rollout_status": True,
        "requires_in_cluster_smoke": True,
        "requires_rollback_proof": True,
        "requires_backup_recovery_point": True,
        "requires_restore_drill": True,
        "requires_command_transcripts_digests": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_reviewer_approval": True,
        "requires_current_head_and_range": True,
        "rejects_stale_data": True,
        "rejects_placeholders": True,
        "rejects_official_bhs_or_bhs100_overclaims": True,
        "reads_kubeconfig": False,
        "runs_kubectl": False,
        "runs_helm": False,
        "contacts_cluster": False,
        "restores_data": False,
        "dereferences_artifacts": False,
        "authenticates_reviewers": False,
        "updates_scorecard": False,
        "updates_aggregate_or_ledger": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until reviewed PHASE-40 closure evidence exists."""

    return list(BHS_100_BLOCKERS)


def phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return a fresh non-evidence PHASE-40 current-HEAD closure template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-40 current-HEAD closure template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return (
        validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template(
            payload
        )
    )


def load_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase40",
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-40 current-HEAD closure packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a PHASE-40 current-HEAD closure template as non-evidence."""

    normalized = _normalize_for_base_validator(payload)
    result = validate_phase40_rollout_backup_restore_acceptance_packet_template(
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


def validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase40",
) -> dict[str, Any]:
    """Validate a supplied PHASE-40 current-HEAD closure packet.

    A valid result means the local packet has the required structure for
    external review. It does not prove the referenced artifacts, contact a
    cluster, update shared score files, or raise official BHS.
    """

    normalized = _normalize_for_base_validator(payload)
    result = validate_phase40_rollout_backup_restore_acceptance_packet(
        normalized,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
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


def phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase40",
) -> dict[str, Any]:
    """Return a compact, fail-closed PHASE-40 current-HEAD closure summary."""

    if payload is None:
        payload = {}
    result = validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "current_head_cluster_drill_closure_refs_supplied_for_external_review"
            if result["current_head_cluster_drill_closure_packet_shape_valid"]
            else "current_head_cluster_drill_closure_refs_incomplete_or_rejected"
        ),
        "shape_only_valid": result["shape_only_valid"],
        "current_head_closure_refs_complete": result[
            "current_head_closure_refs_complete"
        ],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "closure_decision_ref": result["closure_decision_ref"],
        "aggregate_breakdown_ref": result["aggregate_breakdown_ref"],
        "bhs_ledger_ref": result["bhs_ledger_ref"],
        "pr_ref": result["pr_ref"],
        "missing": result["missing"],
        "rejected": result["rejected"],
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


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
        missing.append("payload")
        rejected.append("payload must be a mapping")
        return

    _require_fields(
        payload,
        REQUIRED_CLOSURE_TOP_LEVEL_FIELDS,
        "payload",
        missing,
    )
    if mode == "template":
        _validate_template_payload(payload, rejected)
        return

    _validate_packet_payload(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )


def _validate_template_payload(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template artifact_type must be the PHASE-40 closure type")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append("template schema_version must be the PHASE-40 closure schema")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("template phase_id must be PHASE-40")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true for closure templates")
    if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
        rejected.append("template evidence_status must be template_non_evidence")
    _validate_bhk(payload.get("brutal_honesty_kit"), "brutal_honesty_kit", rejected)

    decision = _mapping(payload.get("closure_decision"))
    status = _text(decision.get("status"))
    if status and status not in TEMPLATE_STATUSES:
        rejected.append("closure_decision.status must be non-evidence")


def _validate_packet_payload(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("closure template must not be packet evidence")
    if payload.get("schema_version") == TEMPLATE_SCHEMA_VERSION:
        rejected.append("closure template schema must not be used as packet evidence")
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("artifact_type must be the PHASE-40 current-head closure type")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("schema_version must be the PHASE-40 current-head closure schema")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-40")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied closure packets")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in closure packet evidence")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append("evidence_status must be local current-head closure shape-only")
    _validate_bhk(payload.get("brutal_honesty_kit"), "brutal_honesty_kit", rejected)

    freshness = _validate_freshness(payload, rejected)
    _reject_placeholders(payload, rejected=rejected)
    _reject_overclaims(payload, rejected=rejected)
    _validate_closure_decision(
        _mapping(payload.get("closure_decision")),
        freshness=freshness,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )


def _validate_closure_decision(
    section: Mapping[str, Any],
    *,
    freshness: datetime | None,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(
        section,
        tuple(
            field
            for field in REQUIRED_CLOSURE_DECISION_FIELDS
            if field not in ALLOW_EMPTY_CLOSURE_LIST_FIELDS
        ),
        "closure_decision",
        missing,
    )
    for field in ALLOW_EMPTY_CLOSURE_LIST_FIELDS:
        if field not in section:
            missing.append(f"closure_decision.{field}")
    _validate_ref_digest_fields(section, "closure_decision", rejected)

    status = _text(section.get("status"))
    if status not in CLOSURE_DECISION_STATUSES:
        rejected.append(
            "closure_decision.status must be a nonclaiming reviewed closure status"
        )
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append("closure_decision.status must not use claiming language")
    if section.get("closure_claim") != "not_claimable":
        rejected.append("closure_decision.closure_claim must be not_claimable")

    _validate_head_range(
        section,
        "closure_decision",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if freshness is not None:
        _validate_timestamp_field(
            "closure_decision.decided_at",
            section.get("decided_at"),
            freshness=freshness,
            rejected=rejected,
        )

    blockers = section.get("blockers_targeted")
    if not isinstance(blockers, list):
        missing.append("closure_decision.blockers_targeted")
        blockers = []
    blocker_set = {str(item) for item in blockers}
    for target in REQUIRED_CLOSURE_CONTROLS:
        if target not in blocker_set:
            missing.append(f"closure_decision.blockers_targeted.{target}")

    if section.get("unresolved_blockers") not in ([], ()):
        rejected.append("closure_decision.unresolved_blockers must be empty")
    if section.get("accepted_unresolved_blockers") not in ([], ()):
        rejected.append("closure_decision.accepted_unresolved_blockers must be empty")

    reviewer_id = _text(section.get("reviewer_id")).casefold()
    if reviewer_id in BLOCKED_REVIEWER_IDS:
        rejected.append("closure_decision.reviewer_id must be independent")
    if implementer_id and reviewer_id == implementer_id.casefold():
        rejected.append("closure_decision.reviewer_id must not match implementer_id")
    if section.get("independent_reviewer") is not True:
        rejected.append("closure_decision.independent_reviewer must be true")
    if section.get("reviewer_not_author") is not True:
        rejected.append("closure_decision.reviewer_not_author must be true")

    if _int_or_none(section.get("official_bhs_score")) not in (None, 0):
        rejected.append("closure_decision.official_bhs_score must be 0")
    for key in ("claimable_100", "claimable_bhs_100"):
        if section.get(key) is not False:
            rejected.append(f"closure_decision.{key} must be false")
    for field in REQUIRED_TRUE_CLOSURE_FLAGS:
        if section.get(field) is not True:
            rejected.append(f"closure_decision.{field} must be true")


def _validate_freshness(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> datetime | None:
    freshness = _parse_timestamp(_text(payload.get("freshness_checked_at")))
    if freshness is None:
        rejected.append("freshness_checked_at must be ISO-8601")
        return None

    for path, value in _iter_timestamp_fields(payload):
        _validate_timestamp_field(
            path,
            value,
            freshness=freshness,
            rejected=rejected,
        )
    return freshness


def _validate_timestamp_field(
    path: str,
    value: Any,
    *,
    freshness: datetime,
    rejected: list[str],
) -> None:
    timestamp = _parse_timestamp(_text(value))
    if timestamp is None:
        rejected.append(f"{path} must be ISO-8601")
        return
    if timestamp > freshness:
        rejected.append(f"{path} must not be later than freshness_checked_at")
    if freshness - timestamp > MAX_EVIDENCE_AGE:
        rejected.append(f"{path} is stale for PHASE-40 current-head closure")


def _iter_timestamp_fields(
    value: Any,
    *,
    path: str = "",
) -> list[tuple[str, Any]]:
    timestamp_fields: list[tuple[str, Any]] = []
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if key_text in {
                "captured_at",
                "decided_at",
                "recovery_point_time",
                "reviewed_at",
            }:
                timestamp_fields.append((nested_path, nested))
            else:
                timestamp_fields.extend(_iter_timestamp_fields(nested, path=nested_path))
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            timestamp_fields.extend(
                _iter_timestamp_fields(nested, path=f"{path}[{index}]")
            )
    return timestamp_fields


def _validate_head_range(
    section: Mapping[str, Any],
    path: str,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head = _text(section.get("current_head_sha"))
    commit_range = _text(section.get("current_commit_range"))
    if head and not HEX_40.fullmatch(head):
        rejected.append(f"{path}.current_head_sha must be a 40-character git SHA")
    if current_commit_sha and head != current_commit_sha:
        rejected.append(f"{path}.current_head_sha does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{path}.current_commit_range does not match reviewed range")


def _validate_ref_digest_fields(
    value: Any,
    path: str,
    rejected: list[str],
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}"
            lowered = key_text.casefold()
            if lowered.endswith("_ref") or lowered.endswith("_refs"):
                _validate_ref(nested_path, nested, rejected)
            elif lowered.endswith("_sha256"):
                _validate_sha256(nested_path, nested, rejected)
            else:
                _validate_ref_digest_fields(nested, nested_path, rejected)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_ref_digest_fields(nested, f"{path}[{index}]", rejected)


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = _text(value)
    if _is_placeholder(text):
        rejected.append(f"{path} must be a real reviewed artifact ref")
        return
    lowered = text.casefold()
    if "evidence-templates" in lowered or lowered.endswith(".template.json"):
        rejected.append(f"{path} must not reference template evidence")
    if lowered.startswith(("file://", "local://", "template://")):
        rejected.append(f"{path} must not reference local or template evidence")
    if "localhost" in lowered or "127.0.0.1" in lowered:
        rejected.append(f"{path} must not reference localhost")


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    if not SHA256_RE.fullmatch(_text(value)):
        rejected.append(f"{path} must be SHA-256")


def _reject_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            _reject_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_placeholders(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not contain placeholders")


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
            lowered_key = key_text.casefold()
            if lowered_key.endswith("claimable_100") and nested is True:
                rejected.append(f"{nested_path} must be false")
            if _is_score_key(lowered_key) and _int_or_none(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                lowered_key.endswith(("status", "result"))
                and _text(nested).casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not use claiming language")
            if isinstance(nested, str) and _claims_bhs_100(nested):
                rejected.append(f"{nested_path} must not claim BHS 100")
            _reject_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")


def _normalize_for_base_validator(payload: Any) -> Any:
    if not isinstance(payload, Mapping):
        return payload

    normalized = deepcopy(dict(payload))
    if _is_template_payload(payload):
        normalized.update(
            {
                "artifact_type": _BASE_TEMPLATE_ARTIFACT_TYPE,
                "schema_version": _BASE_TEMPLATE_SCHEMA_VERSION,
                "evidence_status": TEMPLATE_EVIDENCE_STATUS,
                "template_only": True,
            }
        )
    else:
        normalized.update(
            {
                "artifact_type": _BASE_PACKET_ARTIFACT_TYPE,
                "schema_version": _BASE_PACKET_SCHEMA_VERSION,
                "evidence_status": _BASE_PACKET_EVIDENCE_STATUS,
                "template_only": False,
            }
        )
        normalized.pop("template_notice", None)
    return normalized


def _finalize_result(
    result: Mapping[str, Any],
    payload: Any,
    *,
    scope_suffix: str,
    closure_missing: list[str],
    closure_rejected: list[str],
) -> dict[str, Any]:
    missing = _dedupe([*result.get("missing", []), *closure_missing])
    rejected = _dedupe([*result.get("rejected", []), *closure_rejected])
    is_template = isinstance(payload, Mapping) and _is_template_payload(payload)
    base_template_valid = bool(result.get("template_shape_valid"))
    base_packet_valid = bool(result.get("packet_shape_valid"))
    closure_controls_valid = not closure_missing and not closure_rejected
    packet_shape_valid = (
        not is_template and base_packet_valid and closure_controls_valid
    )
    template_shape_valid = is_template and base_template_valid and closure_controls_valid
    closure_decision = _mapping(payload.get("closure_decision")) if isinstance(
        payload, Mapping
    ) else {}

    return {
        "phase": PHASE_ID,
        "scope": (
            "phase40_rollout_current_head_cluster_drill_closure_"
            f"acceptance_packet_{scope_suffix}"
        ),
        "template_shape_valid": template_shape_valid,
        "rollout_backup_restore_packet_shape_valid": base_packet_valid,
        "current_head_cluster_drill_closure_packet_shape_valid": packet_shape_valid,
        "shape_only_valid": packet_shape_valid,
        "current_head_closure_refs_complete": packet_shape_valid,
        "current_head_closure_controls_valid": closure_controls_valid,
        "validated_closure_controls": (
            list(REQUIRED_CLOSURE_CONTROLS) if closure_controls_valid else []
        ),
        "required_base_sections": list(REQUIRED_SECTIONS),
        "required_command_names": list(REQUIRED_COMMAND_NAMES),
        "required_closure_controls": list(REQUIRED_CLOSURE_CONTROLS),
        "missing": missing,
        "rejected": rejected,
        "current_commit_sha": _text(payload.get("current_commit_sha"))
        if isinstance(payload, Mapping)
        else "",
        "current_commit_range": _text(payload.get("current_commit_range"))
        if isinstance(payload, Mapping)
        else "",
        "cluster_context": _text(result.get("cluster_context")),
        "aggregate_breakdown_ref": _text(result.get("aggregate_breakdown_ref")),
        "bhs_ledger_ref": _text(result.get("bhs_ledger_ref")),
        "pr_ref": _text(result.get("pr_ref")),
        "reviewer_approval_ref": _text(result.get("reviewer_approval_ref")),
        "closure_decision_ref": _text(closure_decision.get("decision_ref")),
        "freshness_checked_at": _text(payload.get("freshness_checked_at"))
        if isinstance(payload, Mapping)
        else "",
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_reads_kubeconfig": False,
        "helper_runs_kubectl": False,
        "helper_runs_helm": False,
        "helper_contacts_cluster": False,
        "helper_restores_data": False,
        "helper_dereferences_artifacts": False,
        "helper_authenticates_reviewers": False,
        "helper_updates_scorecard": False,
        "helper_updates_aggregate_or_ledger": False,
        "helper_claims_production_or_live_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _validate_bhk(value: Any, path: str, rejected: list[str]) -> None:
    metadata = _mapping(value)
    if metadata.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"{path}.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if metadata.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(f"{path}.version must be {BRUTAL_HONESTY_KIT_VERSION}")


def _require_fields(
    data: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in data or _is_blank(data.get(field)):
            missing.append(f"{prefix}.{field}")


def _parse_timestamp(value: str) -> datetime | None:
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)




def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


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


def _is_template_payload(payload: Mapping[str, Any]) -> bool:
    return (
        payload.get("template_only") is True
        or payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("schema_version") == TEMPLATE_SCHEMA_VERSION
    )


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    return (
        not stripped
        or (stripped.startswith("<") and stripped.endswith(">"))
        or lowered in {"placeholder", "sample", "tbd", "todo"}
    )


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _is_score_key(key: str) -> bool:
    return key in {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase40_bhs_score",
        "phase40_score_claimed",
    } or key.endswith("_score")


def _claims_bhs_100(value: str) -> bool:
    lowered = value.casefold()
    is_negative = (
        "cannot" in lowered
        or "not " in lowered
        or "not_" in lowered
        or "never" in lowered
        or "nonclaimable" in lowered
        or "nonclaiming" in lowered
    )
    return not is_negative and ("bhs 100" in lowered or "score100" in lowered)


def _dedupe(items: list[Any]) -> list[str]:
    return list(dict.fromkeys(str(item) for item in items))


def _build_template_packet() -> dict[str, Any]:
    packet = phase40_rollout_backup_restore_acceptance_packet_template()
    packet.update(
        {
            "artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "schema_version": TEMPLATE_SCHEMA_VERSION,
            "evidence_status": TEMPLATE_EVIDENCE_STATUS,
            "template_notice": (
                "This PHASE-40 current-HEAD rollout cluster drill closure "
                "packet is a template only. It is not cluster, rollout, "
                "smoke, rollback, backup, restore, official score, or BHS "
                "100 proof."
            ),
            "freshness_checked_at": "<iso-8601-freshness-check-timestamp>",
            "closure_decision": {
                "status": "template_required",
                "closure_claim": "not_claimable",
                "current_head_sha": "<current-head-sha>",
                "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
                "rollout_backup_restore_packet_ref": (
                    "<path-to-reviewed-rollout-backup-restore-packet>"
                ),
                "rollout_backup_restore_packet_sha256": (
                    "<sha256-of-rollout-backup-restore-packet>"
                ),
                "blockers_targeted": list(REQUIRED_CLOSURE_CONTROLS),
                "unresolved_blockers": [
                    "real reviewed PHASE-40 closure evidence is not attached "
                    "to this template"
                ],
                "accepted_unresolved_blockers": [],
                "reviewer_id": "<independent-reviewer-id>",
                "independent_reviewer": False,
                "reviewer_not_author": False,
                "approval_ref": "<path-to-reviewer-approval-artifact>",
                "approval_sha256": "<sha256-of-reviewer-approval-artifact>",
                "decision_ref": "<path-to-nonclaiming-closure-decision>",
                "decision_sha256": "<sha256-of-nonclaiming-closure-decision>",
                "official_bhs_score": 0,
                "claimable_100": False,
                "claimable_bhs_100": False,
                "external_cluster_identity_reviewed": False,
                "rollout_status_reviewed": False,
                "in_cluster_smoke_reviewed": False,
                "rollback_proof_reviewed": False,
                "backup_recovery_point_reviewed": False,
                "restore_drill_reviewed": False,
                "command_transcripts_reviewed": False,
                "aggregate_ledger_refs_reviewed": False,
                "pr_check_refs_reviewed": False,
                "current_head_bound": False,
                "stale_data_rejected": False,
                "placeholder_refs_rejected": False,
                "overclaim_rejected": False,
                "decided_at": "<iso-8601-timestamp>",
            },
        }
    )
    packet["claimability_guardrails"][
        "local_shape_validation_can_raise_official_bhs"
    ] = False
    packet["remaining_blockers"] = list(BHS_100_BLOCKERS)
    return packet


_TEMPLATE_PACKET = _build_template_packet()
