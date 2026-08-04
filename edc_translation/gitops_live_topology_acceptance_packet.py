"""PHASE-33 ArgoCD/GitOps live topology acceptance packet validation.

This module validates a non-evidence template and the local shape of supplied
PHASE-33 ArgoCD/GitOps topology acceptance packets. It does not call ArgoCD,
Kubernetes, GitHub, reviewers, aggregate ledgers, or BHS scoring services, and
it cannot make production/live evidence or BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-33"
TEMPLATE_ARTIFACT_TYPE = "phase33_gitops_live_topology_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase33_gitops_live_topology_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase33.gitops_live_topology_acceptance_template.v1"
PACKET_SCHEMA_VERSION = "phase33.gitops_live_topology_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_gitops_topology_acceptance_shape_only"

REQUIRED_APPLICATION_NAMES = (
    "edc-translation-platform",
    "edc-translation-operators",
    "edc-translation-staging",
    "edc-translation-prod",
)
DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS = frozenset(
    {
        "evidence://phase33/approved-staging-cluster-context.json",
        "evidence://phase33/approved-preprod-cluster-context.json",
    }
)

REQUIRED_SECTIONS = (
    "topology_inventory",
    "application_status",
    "sync_health",
    "diff_history_rollback",
    "approved_cluster_context",
    "current_commit_range",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_acceptance",
    "nonclaimable_boundaries",
)
REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "environment",
    "current_commit_sha",
    "current_commit_range",
    "captured_at",
    "sections",
    "claimability_guardrails",
    "remaining_blockers",
)
SECTION_REQUIRED_FIELDS = {
    "topology_inventory": (
        "status",
        "topology_ref",
        "topology_sha256",
        "argocd_applications_ref",
        "argocd_applications_sha256",
        "required_application_names",
        "application_names_reviewed",
        "topology_reviewed",
        "reviewed_at",
        "reviewed_by",
    ),
    "application_status": ("status", "items"),
    "sync_health": ("status", "items"),
    "diff_history_rollback": ("status", "items"),
    "approved_cluster_context": (
        "status",
        "environment",
        "approved_context",
        "cluster_context_ref",
        "cluster_context_sha256",
        "cluster_uid_ref",
        "cluster_uid_sha256",
        "context_approval_ref",
        "context_approval_sha256",
        "context_reviewed",
        "reviewed_at",
    ),
    "current_commit_range": (
        "status",
        "current_head_sha",
        "current_commit_range",
        "repository_remote_ref",
        "git_status_ref",
        "git_status_sha256",
        "range_includes_current_commit",
        "range_review_ref",
        "reviewed_at",
    ),
    "aggregate_ledger_refs": (
        "status",
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "bhs_ledger_ref",
        "bhs_ledger_sha256",
        "ledger_entry_ref",
        "phase_scorecard_ref",
        "aggregate_reviewed",
        "ledger_reviewed",
        "reviewed_at",
    ),
    "pr_check_refs": (
        "status",
        "pr_ref",
        "pr_head_sha",
        "required_checks_ref",
        "required_checks_sha256",
        "check_suite_conclusion",
        "checks_passed",
        "review_ref",
        "reviewed_at",
    ),
    "reviewer_acceptance": (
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
    ),
    "nonclaimable_boundaries": (
        "official_bhs_score",
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "shape_only_validation",
        "template_is_not_evidence",
        "statement",
    ),
}
APPLICATION_STATUS_ITEM_FIELDS = (
    "application_name",
    "application_namespace",
    "destination_namespace",
    "application_status_ref",
    "application_status_sha256",
    "application_metadata_ref",
    "application_metadata_sha256",
    "observed_revision",
    "sync_status",
    "health_status",
    "reviewed",
)
SYNC_HEALTH_ITEM_FIELDS = (
    "application_name",
    "sync_status",
    "health_status",
    "sync_status_ref",
    "sync_status_sha256",
    "health_status_ref",
    "health_status_sha256",
    "operation_state_ref",
    "operation_state_sha256",
    "reviewed",
)
DIFF_HISTORY_ROLLBACK_ITEM_FIELDS = (
    "application_name",
    "diff_ref",
    "diff_sha256",
    "diff_review_ref",
    "diff_review_sha256",
    "history_ref",
    "history_sha256",
    "deployed_revision",
    "rollback_revision",
    "rollback_revision_ref",
    "rollback_revision_sha256",
    "rollback_procedure_ref",
    "rollback_procedure_sha256",
    "reviewed",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "aggregate_ledger_review",
        "application_status_review",
        "approved_cluster_context_review",
        "current_commit_range_review",
        "diff_history_rollback_review",
        "pr_check_review",
        "reviewer_acceptance",
        "sync_health_review",
        "topology_inventory_review",
    }
)
TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {"local_shape_reviewed", "reviewed_refs_supplied", "shape_only_refs_supplied"}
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
        "live_validated",
        "passed",
        "production_validated",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "validated",
    }
)
LOCAL_OR_DEV_ENVIRONMENTS = frozenset(
    {"dev", "development", "kind", "local", "localhost", "mock", "test"}
)
PRODUCTION_OR_LIVE_ENVIRONMENTS = frozenset({"live", "prod", "production"})
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "candidate",
        "codex-worker-phase33",
        "implementer",
        "reviewer",
        "self",
        "self-review",
        "same-agent",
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
        "authorization",
        "bearer",
        "client_secret",
        "credential",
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
    r"kind|mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)
HEX_40 = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
HEX_64 = re.compile(r"^(sha256:)?[0-9a-f]{64}$", re.IGNORECASE)

BHS_100_BLOCKERS = (
    "Local PHASE-33 topology acceptance validation is shape-only and cannot "
    "raise official BHS.",
    "Reviewed ArgoCD Application status artifacts are required for every "
    "expected Application.",
    "Reviewed sync and health artifacts are required for every expected "
    "Application.",
    "Reviewed diff, history, rollback revision, and rollback procedure "
    "artifacts are required.",
    "Approved cluster/context identity evidence must be externally reviewed.",
    "Current HEAD/range, aggregate/ledger refs, PR/check refs, and reviewer "
    "acceptance must bind the same commit range.",
    "Independent review and score artifacts must remain nonclaiming until real "
    "production/live evidence is reviewed.",
)


@dataclass(frozen=True)
class Phase33GitOpsLiveTopologyAcceptancePacketResult:
    """Structured result for PHASE-33 topology acceptance packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    topology_acceptance_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    missing: list[str]
    rejected: list[str]
    current_commit_sha: str
    current_commit_range: str
    cluster_context_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_acceptance_ref: str
    helper_claims_production_or_live_evidence: bool
    helper_authenticates_reviewers: bool
    helper_authenticates_argocd: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase33_gitops_live_topology_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-33 GitOps topology acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "gitops_live_topology_acceptance_packet_shape_validation",
        "shells_out": False,
        "runs_argocd_or_kubectl": False,
        "authenticates_reviewers": False,
        "authenticates_argocd": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "required_applications": list(REQUIRED_APPLICATION_NAMES),
        "required_sections": list(REQUIRED_SECTIONS),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "default_approved_cluster_context_refs": sorted(
            DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS
        ),
        "rejects_templates_as_evidence": True,
        "rejects_production_or_live_claims": True,
        "rejects_official_bhs_claims": True,
        "rejects_local_mock_dev_refs": True,
        "rejects_unapproved_cluster_context_refs": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase33_gitops_live_topology_acceptance_packet_blockers()
        ),
    }


def phase33_gitops_live_topology_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-33 topology acceptance template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase33_gitops_live_topology_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-33 topology acceptance template JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase33_gitops_live_topology_acceptance_packet_template(payload)


def load_phase33_gitops_live_topology_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-33 topology acceptance packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase33_gitops_live_topology_acceptance_packet(payload, **kwargs)


def validate_phase33_gitops_live_topology_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in PHASE-33 topology template as non-evidence."""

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


def validate_phase33_gitops_live_topology_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase33",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-33 topology acceptance packet shape.

    A valid result means the local packet shape is complete enough for external
    review. It does not prove ArgoCD artifacts are real, production/live, or
    sufficient for official BHS score movement.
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


def phase33_gitops_live_topology_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase33",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-33 topology packet."""

    if payload is None:
        payload = {}
    result = validate_phase33_gitops_live_topology_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "topology_refs_supplied_for_external_review"
            if result["shape_only_valid"]
            else "topology_refs_incomplete_or_rejected"
        ),
        "shape_only_valid": result["shape_only_valid"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing": result["missing"],
        "rejected": result["rejected"],
        "remaining_blockers_for_bhs_100": (
            phase33_gitops_live_topology_acceptance_packet_blockers()
        ),
    }


def phase33_gitops_live_topology_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until reviewed external PHASE-33 evidence exists."""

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
    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            template_shape_valid=False,
            packet_shape_valid=False,
            missing=[],
            rejected=["PHASE-33 topology acceptance packet must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections = _validate_required_shape(payload, missing)
    _reject_secret_like_keys(payload, rejected)
    _validate_bhk(payload, rejected)

    if _text(payload.get("phase_id")) != PHASE_ID:
        rejected.append("phase_id must be PHASE-33")

    if mode == "template":
        _validate_template_payload(payload, missing, rejected)
        return _result(
            payload=payload,
            template_shape_valid=not missing and not rejected,
            packet_shape_valid=False,
            missing=missing,
            rejected=rejected,
            validated_sections=validated_sections,
        )

    _validate_packet_payload(
        payload,
        missing,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )
    packet_shape_valid = not missing and not rejected
    return _result(
        payload=payload,
        template_shape_valid=False,
        packet_shape_valid=packet_shape_valid,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def _validate_required_shape(
    payload: Mapping[str, Any], missing: list[str]
) -> list[str]:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload:
            missing.append(field)

    sections = _mapping(payload.get("sections"))
    validated_sections: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = _mapping(sections.get(section_name))
        if not section:
            missing.append(f"sections.{section_name}")
            continue
        section_missing = False
        for field in SECTION_REQUIRED_FIELDS[section_name]:
            if field not in section:
                missing.append(f"sections.{section_name}.{field}")
                section_missing = True
        if not section_missing:
            validated_sections.append(section_name)
    return validated_sections


def _validate_template_payload(
    payload: Mapping[str, Any], missing: list[str], rejected: list[str]
) -> None:
    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true for templates")
    if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    if _is_blank(payload.get("template_notice")):
        missing.append("template_notice")

    for section_name, section in _mapping(payload.get("sections")).items():
        status = _text(_mapping(section).get("status"))
        if status and status not in TEMPLATE_STATUSES:
            rejected.append(f"sections.{section_name}.status must be template-only")


def _validate_packet_payload(
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    approved_cluster_context_refs: frozenset[str],
) -> None:
    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "GitOps live topology template must not be used as packet evidence"
        )
    if payload.get("template_only") is True:
        rejected.append("template_only must be false for supplied packets")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in supplied packets")
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")

    _validate_environment("environment", payload.get("environment"), rejected)
    _validate_claimability_guardrails(payload, rejected)
    _validate_current_refs(
        "top-level",
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )

    sections = _mapping(payload.get("sections"))
    _validate_section_statuses(sections, rejected)
    _validate_topology_inventory(sections, rejected)
    _validate_application_items(
        sections,
        "application_status",
        APPLICATION_STATUS_ITEM_FIELDS,
        missing,
        rejected,
        current_commit_sha=current_commit_sha,
    )
    _validate_application_items(
        sections,
        "sync_health",
        SYNC_HEALTH_ITEM_FIELDS,
        missing,
        rejected,
        current_commit_sha=current_commit_sha,
    )
    _validate_application_items(
        sections,
        "diff_history_rollback",
        DIFF_HISTORY_ROLLBACK_ITEM_FIELDS,
        missing,
        rejected,
        current_commit_sha=current_commit_sha,
    )
    _validate_approved_cluster_context(
        sections,
        rejected,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )
    _validate_current_commit_range_section(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_aggregate_ledger_refs(sections, rejected)
    _validate_pr_check_refs(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
    )
    _validate_reviewer_acceptance(
        sections,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    _validate_nonclaimable_boundaries(sections, rejected)


def _validate_section_statuses(
    sections: Mapping[str, Any], rejected: list[str]
) -> None:
    for section_name in REQUIRED_SECTIONS:
        section = _mapping(sections.get(section_name))
        status = _text(section.get("status"))
        if not status:
            continue
        if status in CLAIMING_STATUSES:
            rejected.append(f"sections.{section_name}.status must not claim closure")
        if section_name != "nonclaimable_boundaries" and status not in PACKET_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be a local shape status"
            )


def _validate_topology_inventory(
    sections: Mapping[str, Any], rejected: list[str]
) -> None:
    section = _mapping(sections.get("topology_inventory"))
    _validate_ref("sections.topology_inventory.topology_ref", section, rejected)
    _validate_ref(
        "sections.topology_inventory.argocd_applications_ref", section, rejected
    )
    _validate_digest(
        "sections.topology_inventory.topology_sha256",
        section.get("topology_sha256"),
        rejected,
    )
    _validate_digest(
        "sections.topology_inventory.argocd_applications_sha256",
        section.get("argocd_applications_sha256"),
        rejected,
    )
    if set(_sequence(section.get("required_application_names"))) != set(
        REQUIRED_APPLICATION_NAMES
    ):
        rejected.append(
            "sections.topology_inventory.required_application_names must match"
        )
    if set(_sequence(section.get("application_names_reviewed"))) != set(
        REQUIRED_APPLICATION_NAMES
    ):
        rejected.append(
            "sections.topology_inventory.application_names_reviewed must match"
        )
    _require_true(
        section,
        "topology_reviewed",
        "sections.topology_inventory.topology_reviewed",
        rejected,
    )


def _validate_application_items(
    sections: Mapping[str, Any],
    section_name: str,
    required_fields: tuple[str, ...],
    missing: list[str],
    rejected: list[str],
    *,
    current_commit_sha: str,
) -> None:
    section = _mapping(sections.get(section_name))
    items = section.get("items")
    if not isinstance(items, list) or not items:
        missing.append(f"sections.{section_name}.items")
        return

    names_seen: set[str] = set()
    for index, item_value in enumerate(items):
        path = f"sections.{section_name}.items[{index}]"
        item = _mapping(item_value)
        for field in required_fields:
            if field not in item:
                missing.append(f"{path}.{field}")
        app_name = _text(item.get("application_name"))
        if app_name:
            names_seen.add(app_name)
        if app_name not in REQUIRED_APPLICATION_NAMES:
            rejected.append(f"{path}.application_name must be a required Application")
        _validate_item_refs_and_digests(path, item, rejected)
        _require_true(item, "reviewed", f"{path}.reviewed", rejected)
        if "observed_revision" in item:
            _validate_commit(path, "observed_revision", item, rejected)
            _match_current_head(path, "observed_revision", item, current_commit_sha, rejected)
        if "deployed_revision" in item:
            _validate_commit(path, "deployed_revision", item, rejected)
            _match_current_head(path, "deployed_revision", item, current_commit_sha, rejected)
        if "rollback_revision" in item:
            _validate_commit(path, "rollback_revision", item, rejected)

    for required_name in REQUIRED_APPLICATION_NAMES:
        if required_name not in names_seen:
            missing.append(f"sections.{section_name}.application.{required_name}")


def _validate_approved_cluster_context(
    sections: Mapping[str, Any],
    rejected: list[str],
    *,
    approved_cluster_context_refs: frozenset[str],
) -> None:
    section = _mapping(sections.get("approved_cluster_context"))
    _validate_environment(
        "sections.approved_cluster_context.environment",
        section.get("environment"),
        rejected,
    )
    _require_true(
        section,
        "approved_context",
        "sections.approved_cluster_context.approved_context",
        rejected,
    )
    _require_true(
        section,
        "context_reviewed",
        "sections.approved_cluster_context.context_reviewed",
        rejected,
    )
    cluster_context_ref = _text(section.get("cluster_context_ref"))
    if cluster_context_ref not in approved_cluster_context_refs:
        rejected.append(
            "sections.approved_cluster_context.cluster_context_ref must be approved"
        )
    _validate_item_refs_and_digests(
        "sections.approved_cluster_context", section, rejected
    )


def _validate_current_commit_range_section(
    sections: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> None:
    section = _mapping(sections.get("current_commit_range"))
    _validate_current_refs(
        "sections.current_commit_range",
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _require_true(
        section,
        "range_includes_current_commit",
        "sections.current_commit_range.range_includes_current_commit",
        rejected,
    )
    _validate_item_refs_and_digests(
        "sections.current_commit_range", section, rejected
    )


def _validate_aggregate_ledger_refs(
    sections: Mapping[str, Any], rejected: list[str]
) -> None:
    section = _mapping(sections.get("aggregate_ledger_refs"))
    _require_true(
        section,
        "aggregate_reviewed",
        "sections.aggregate_ledger_refs.aggregate_reviewed",
        rejected,
    )
    _require_true(
        section,
        "ledger_reviewed",
        "sections.aggregate_ledger_refs.ledger_reviewed",
        rejected,
    )
    _validate_item_refs_and_digests(
        "sections.aggregate_ledger_refs", section, rejected
    )


def _validate_pr_check_refs(
    sections: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str,
) -> None:
    section = _mapping(sections.get("pr_check_refs"))
    if _text(section.get("pr_head_sha")) != current_commit_sha:
        rejected.append("sections.pr_check_refs.pr_head_sha does not match current HEAD")
    if _text(section.get("check_suite_conclusion")) != "success":
        rejected.append("sections.pr_check_refs.check_suite_conclusion must be success")
    _require_true(
        section,
        "checks_passed",
        "sections.pr_check_refs.checks_passed",
        rejected,
    )
    _validate_item_refs_and_digests("sections.pr_check_refs", section, rejected)


def _validate_reviewer_acceptance(
    sections: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
) -> None:
    section = _mapping(sections.get("reviewer_acceptance"))
    reviewer_id = _text(section.get("reviewer_id")).casefold()
    if reviewer_id in BLOCKED_REVIEWER_IDS or reviewer_id == implementer_id.casefold():
        rejected.append("sections.reviewer_acceptance.reviewer_id must be independent")
    _require_true(
        section,
        "independent_reviewer",
        "sections.reviewer_acceptance.independent_reviewer",
        rejected,
    )
    _require_true(
        section,
        "no_self_review",
        "sections.reviewer_acceptance.no_self_review",
        rejected,
    )
    _require_true(
        section,
        "accepted_for_local_shape_only",
        "sections.reviewer_acceptance.accepted_for_local_shape_only",
        rejected,
    )
    _require_true(
        section,
        "blockers_acknowledged",
        "sections.reviewer_acceptance.blockers_acknowledged",
        rejected,
    )
    if _text(section.get("reviewed_commit_sha")) != current_commit_sha:
        rejected.append(
            "sections.reviewer_acceptance.reviewed_commit_sha does not match current HEAD"
        )
    if _text(section.get("reviewed_commit_range")) != current_commit_range:
        rejected.append(
            "sections.reviewer_acceptance.reviewed_commit_range does not match current range"
        )
    _validate_item_refs_and_digests(
        "sections.reviewer_acceptance", section, rejected
    )


def _validate_nonclaimable_boundaries(
    sections: Mapping[str, Any], rejected: list[str]
) -> None:
    section = _mapping(sections.get("nonclaimable_boundaries"))
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(
            "sections.nonclaimable_boundaries.official_bhs_score must be 0"
        )
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
    ):
        if section.get(field) is not False:
            rejected.append(f"sections.nonclaimable_boundaries.{field} must be false")
    for field in ("shape_only_validation", "template_is_not_evidence"):
        if section.get(field) is not True:
            rejected.append(f"sections.nonclaimable_boundaries.{field} must be true")


def _validate_claimability_guardrails(
    payload: Mapping[str, Any], rejected: list[str]
) -> None:
    evidence_status = _text(payload.get("evidence_status")).casefold()
    if evidence_status in CLAIMING_STATUSES:
        rejected.append("evidence_status must not claim production/live/BHS closure")

    if payload.get("official_bhs_score") not in (None, 0):
        rejected.append("official_bhs_score must be null or 0")
    for field in ("claimable_100", "claimable_bhs_100"):
        if payload.get(field) is True:
            rejected.append(f"{field} must not be true")
    if payload.get("production_or_live_evidence_claimed") is True:
        rejected.append("production_or_live_evidence_claimed must not be true")

    guardrails = _mapping(payload.get("claimability_guardrails"))
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "local_shape_validation_can_raise_official_bhs",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("local_shape_validation_only", "template_is_not_evidence"):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_current_refs(
    path: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head_field = (
        "current_commit_sha"
        if "current_commit_sha" in section
        else "current_head_sha"
    )
    if current_commit_sha and _text(section.get(head_field)) != current_commit_sha:
        rejected.append(f"{path}.{head_field} does not match current HEAD")
    if current_commit_range and _text(section.get("current_commit_range")) != current_commit_range:
        rejected.append(f"{path}.current_commit_range does not match current range")
    if _text(section.get(head_field)):
        _validate_commit(path, head_field, section, rejected)


def _validate_bhk(payload: Mapping[str, Any], rejected: list[str]) -> None:
    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_environment(path: str, value: Any, rejected: list[str]) -> None:
    environment = _text(value).casefold()
    if environment in LOCAL_OR_DEV_ENVIRONMENTS:
        rejected.append(f"{path} must not be local, dev, mock, or test")
    if environment in PRODUCTION_OR_LIVE_ENVIRONMENTS:
        rejected.append(f"{path} must not claim production or live evidence")


def _validate_item_refs_and_digests(
    prefix: str, item: Mapping[str, Any], rejected: list[str]
) -> None:
    for key, value in item.items():
        path = f"{prefix}.{key}"
        if key.endswith("_ref") or key == "pr_ref":
            _validate_ref(path, {key: value}, rejected)
        elif key.endswith("_sha256"):
            _validate_digest(path, value, rejected)


def _validate_ref(
    path: str, section: Mapping[str, Any], rejected: list[str]
) -> None:
    field = path.rsplit(".", 1)[-1]
    value = _text(section.get(field))
    if _is_blank(value):
        return
    lowered = value.casefold()
    if (
        value.startswith("<")
        or value.endswith(">")
        or "template://" in lowered
        or ".template.json" in lowered
        or "docs/evidence-templates" in lowered
        or "placeholder" in lowered
    ):
        rejected.append(f"{path} must be a real reviewed artifact ref")
    if LOCAL_DEV_REF_PATTERN.search(value):
        rejected.append(f"{path} must not reference local, mock, dev, or fixture proof")


def _validate_digest(path: str, value: Any, rejected: list[str]) -> None:
    digest = _text(value)
    if not digest or digest.startswith("<"):
        return
    if not HEX_64.match(digest):
        rejected.append(f"{path} must be a 64-character hex SHA-256")


def _validate_commit(
    prefix: str, field: str, section: Mapping[str, Any], rejected: list[str]
) -> None:
    value = _text(section.get(field))
    if value and not HEX_40.match(value):
        rejected.append(f"{prefix}.{field} must be a 40-character git SHA")


def _match_current_head(
    prefix: str,
    field: str,
    section: Mapping[str, Any],
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    if current_commit_sha and _text(section.get(field)) != current_commit_sha:
        rejected.append(f"{prefix}.{field} does not match current HEAD")


def _require_true(
    section: Mapping[str, Any], field: str, path: str, rejected: list[str]
) -> None:
    if section.get(field) is not True:
        rejected.append(f"{path} must be true")


def _reject_secret_like_keys(value: Any, rejected: list[str], prefix: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            key_text = str(key).casefold()
            if key_text not in SECRET_SAFE_KEYS:
                for token in FORBIDDEN_SECRET_KEY_TOKENS:
                    if token in key_text:
                        rejected.append(f"{path} must not contain secret-like metadata")
                        break
            _reject_secret_like_keys(nested, rejected, path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected, f"{prefix}[{index}]")


def _result(
    *,
    payload: Mapping[str, Any],
    template_shape_valid: bool,
    packet_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    cluster = _mapping(sections.get("approved_cluster_context"))
    aggregate = _mapping(sections.get("aggregate_ledger_refs"))
    pr_checks = _mapping(sections.get("pr_check_refs"))
    reviewer = _mapping(sections.get("reviewer_acceptance"))
    shape_only_valid = packet_shape_valid
    summary = {
        "phase": PHASE_ID,
        "shape_only_validation": True,
        "shape_only_valid": shape_only_valid,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "local_shape_validation_can_raise_official_bhs": False,
    }
    return Phase33GitOpsLiveTopologyAcceptancePacketResult(
        phase=PHASE_ID,
        scope="gitops_live_topology_acceptance_packet_shape_validation",
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        packet_schema_version=(
            PACKET_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        topology_acceptance_packet_shape_valid=packet_shape_valid,
        shape_only_valid=shape_only_valid,
        validated_sections=validated_sections,
        missing=missing,
        rejected=rejected,
        current_commit_sha=_text(payload.get("current_commit_sha")),
        current_commit_range=_text(payload.get("current_commit_range")),
        cluster_context_ref=_text(cluster.get("cluster_context_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_acceptance_ref=_text(reviewer.get("acceptance_ref")),
        helper_claims_production_or_live_evidence=False,
        helper_authenticates_reviewers=False,
        helper_authenticates_argocd=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        summary=summary,
        remaining_blockers_for_bhs_100=(
            phase33_gitops_live_topology_acceptance_packet_blockers()
        ),
    ).to_dict()




def _sequence(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [_text(item) for item in value]


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _is_blank(value: Any) -> bool:
    return _text(value) == ""


def _template_item(application_name: str) -> dict[str, Any]:
    return {
        "application_name": application_name,
        "application_namespace": "argocd",
        "destination_namespace": "<destination-namespace>",
        "application_status_ref": "<path-to-reviewed-application-status-artifact>",
        "application_status_sha256": "<sha256-of-application-status-artifact>",
        "application_metadata_ref": "<path-to-reviewed-application-metadata>",
        "application_metadata_sha256": "<sha256-of-application-metadata>",
        "observed_revision": "<current-head-sha>",
        "sync_status": "<reviewed-sync-status>",
        "health_status": "<reviewed-health-status>",
        "reviewed": False,
    }


def _template_sync_item(application_name: str) -> dict[str, Any]:
    return {
        "application_name": application_name,
        "sync_status": "<reviewed-sync-status>",
        "health_status": "<reviewed-health-status>",
        "sync_status_ref": "<path-to-reviewed-sync-status-artifact>",
        "sync_status_sha256": "<sha256-of-sync-status-artifact>",
        "health_status_ref": "<path-to-reviewed-health-status-artifact>",
        "health_status_sha256": "<sha256-of-health-status-artifact>",
        "operation_state_ref": "<path-to-reviewed-operation-state-artifact>",
        "operation_state_sha256": "<sha256-of-operation-state-artifact>",
        "reviewed": False,
    }


def _template_diff_item(application_name: str) -> dict[str, Any]:
    return {
        "application_name": application_name,
        "diff_ref": "<path-to-reviewed-diff-artifact>",
        "diff_sha256": "<sha256-of-diff-artifact>",
        "diff_review_ref": "<path-to-reviewed-diff-review>",
        "diff_review_sha256": "<sha256-of-diff-review>",
        "history_ref": "<path-to-reviewed-history-artifact>",
        "history_sha256": "<sha256-of-history-artifact>",
        "deployed_revision": "<current-head-sha>",
        "rollback_revision": "<reviewed-rollback-revision-sha>",
        "rollback_revision_ref": "<path-to-reviewed-rollback-revision-artifact>",
        "rollback_revision_sha256": "<sha256-of-rollback-revision-artifact>",
        "rollback_procedure_ref": "<path-to-reviewed-rollback-procedure>",
        "rollback_procedure_sha256": "<sha256-of-rollback-procedure>",
        "reviewed": False,
    }


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This template is not ArgoCD topology evidence, production/live proof, "
        "independent review proof, official BHS proof, or claimable BHS 100 proof."
    ),
    "brutal_honesty_kit": {
        "name": BRUTAL_HONESTY_KIT_NAME,
        "version": BRUTAL_HONESTY_KIT_VERSION,
    },
    "environment": "<approved-staging-or-preprod-environment>",
    "current_commit_sha": "<current-head-sha>",
    "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
    "captured_at": "<iso-8601-timestamp>",
    "sections": {
        "topology_inventory": {
            "status": "template_required",
            "topology_ref": "<path-to-reviewed-argocd-topology-artifact>",
            "topology_sha256": "<sha256-of-argocd-topology-artifact>",
            "argocd_applications_ref": "<path-to-reviewed-application-list>",
            "argocd_applications_sha256": "<sha256-of-application-list>",
            "required_application_names": list(REQUIRED_APPLICATION_NAMES),
            "application_names_reviewed": list(REQUIRED_APPLICATION_NAMES),
            "topology_reviewed": False,
            "reviewed_at": "<iso-8601-timestamp>",
            "reviewed_by": "<independent-reviewer-id>",
        },
        "application_status": {
            "status": "missing_real_evidence",
            "items": [
                _template_item(application_name)
                for application_name in REQUIRED_APPLICATION_NAMES
            ],
        },
        "sync_health": {
            "status": "missing_real_evidence",
            "items": [
                _template_sync_item(application_name)
                for application_name in REQUIRED_APPLICATION_NAMES
            ],
        },
        "diff_history_rollback": {
            "status": "missing_real_evidence",
            "items": [
                _template_diff_item(application_name)
                for application_name in REQUIRED_APPLICATION_NAMES
            ],
        },
        "approved_cluster_context": {
            "status": "template_required",
            "environment": "<approved-staging-or-preprod-environment>",
            "approved_context": False,
            "cluster_context_ref": "<path-to-approved-cluster-context-artifact>",
            "cluster_context_sha256": "<sha256-of-cluster-context-artifact>",
            "cluster_uid_ref": "<path-to-reviewed-cluster-uid-artifact>",
            "cluster_uid_sha256": "<sha256-of-cluster-uid-artifact>",
            "context_approval_ref": "<path-to-cluster-context-approval>",
            "context_approval_sha256": "<sha256-of-cluster-context-approval>",
            "context_reviewed": False,
            "reviewed_at": "<iso-8601-timestamp>",
        },
        "current_commit_range": {
            "status": "template_required",
            "current_head_sha": "<current-head-sha>",
            "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
            "repository_remote_ref": "<repository-remote-ref>",
            "git_status_ref": "<path-to-git-status-transcript>",
            "git_status_sha256": "<sha256-of-git-status-transcript>",
            "range_includes_current_commit": False,
            "range_review_ref": "<path-to-current-range-review>",
            "reviewed_at": "<iso-8601-timestamp>",
        },
        "aggregate_ledger_refs": {
            "status": "template_required",
            "aggregate_breakdown_ref": "<path-to-aggregate-breakdown>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
            "bhs_ledger_ref": "<path-to-bhs-ledger>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
            "ledger_entry_ref": "<path-to-ledger-entry>",
            "phase_scorecard_ref": "<path-to-phase-scorecard>",
            "aggregate_reviewed": False,
            "ledger_reviewed": False,
            "reviewed_at": "<iso-8601-timestamp>",
        },
        "pr_check_refs": {
            "status": "template_required",
            "pr_ref": "<pull-request-ref>",
            "pr_head_sha": "<current-head-sha>",
            "required_checks_ref": "<path-to-required-checks-artifact>",
            "required_checks_sha256": "<sha256-of-required-checks-artifact>",
            "check_suite_conclusion": "<success-or-blocked>",
            "checks_passed": False,
            "review_ref": "<path-to-pr-check-review>",
            "reviewed_at": "<iso-8601-timestamp>",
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
        "nonclaimable_boundaries": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "production_or_live_evidence_claimed": False,
            "shape_only_validation": True,
            "template_is_not_evidence": True,
            "statement": (
                "Template and local shape validation cannot claim production/live "
                "evidence, official BHS score movement, or BHS 100."
            ),
        },
    },
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_not_evidence": True,
    },
    "remaining_blockers": list(BHS_100_BLOCKERS),
}
