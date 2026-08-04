"""PHASE-32 Ansible deployment check acceptance packet validation.

This module validates a non-evidence template and local-only packet shape for
reviewed ``ansible-playbook --check --diff`` deployment automation artifacts.
It does not run Ansible, connect to clusters, dereference evidence, authenticate
reviewers, or make production/live evidence or BHS 100 claimable.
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


PHASE_ID = "PHASE-32"
TEMPLATE_ARTIFACT_TYPE = "phase32_ansible_deployment_check_acceptance_template"
PACKET_ARTIFACT_TYPE = "phase32_ansible_deployment_check_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase32.ansible_deployment_check_template.v1"
PACKET_SCHEMA_VERSION = "phase32.ansible_deployment_check_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_ansible_deployment_check_shape_only"

DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS = frozenset(
    {
        "evidence://phase32/approved-staging-cluster-context.json",
        "evidence://phase32/approved-preprod-cluster-context.json",
    }
)
REQUIRED_SECTIONS = (
    "ansible_check_diff_artifact",
    "approved_cluster_context",
    "inventory_vars_redaction",
    "post_deploy_evidence_refs",
    "command_transcripts_digests",
    "current_commit_range",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval",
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
    "ansible_check_diff_artifact": (
        "status",
        "playbook_ref",
        "playbook_sha256",
        "check_diff_artifact_ref",
        "check_diff_artifact_sha256",
        "command_ref",
        "command_sha256",
        "transcript_ref",
        "transcript_sha256",
        "command_line",
        "expected_exit_code",
        "actual_exit_code",
        "changed_count_reviewed",
        "failed_count",
        "unreachable_count",
        "check_mode",
        "diff_mode",
        "reviewed",
    ),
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
    "inventory_vars_redaction": (
        "status",
        "inventory_ref",
        "inventory_sha256",
        "vars_ref",
        "vars_sha256",
        "redaction_report_ref",
        "redaction_report_sha256",
        "redacted",
        "contains_secret_values",
        "secret_like_keys_found",
        "reviewed",
    ),
    "post_deploy_evidence_refs": (
        "status",
        "smoke_ref",
        "smoke_sha256",
        "rollout_status_ref",
        "rollout_status_sha256",
        "deployment_summary_ref",
        "deployment_summary_sha256",
        "rollback_plan_ref",
        "rollback_plan_sha256",
        "evidence_reviewed",
    ),
    "command_transcripts_digests": ("status", "items"),
    "current_commit_range": (
        "status",
        "current_head_sha",
        "current_commit_range",
        "repository_remote_ref",
        "git_status_ref",
        "git_status_sha256",
        "range_review_ref",
        "range_review_sha256",
        "range_includes_current_commit",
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
        "strict_bhs_run_ref",
        "refs_bind_current_commit",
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
        "checks_reviewed",
        "review_ref",
        "reviewed_at",
    ),
    "reviewer_approval": (
        "status",
        "reviewer_id",
        "independent_reviewer",
        "no_self_review",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "approval_ref",
        "approval_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
        "approved_for_local_shape_only",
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
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "aggregate_ledger_review",
        "ansible_check_diff",
        "approved_cluster_context_review",
        "current_commit_range_review",
        "inventory_vars_redaction_review",
        "post_deploy_evidence_review",
        "pr_check_review",
        "reviewer_approval",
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
        "codex-worker-phase32",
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
SECRET_KEY_TOKENS = frozenset(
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
SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_values",
        "no_secret_values_found",
        "secret_like_keys_found",
    }
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|local|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"kind|mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)
HEX_40 = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
HEX_64 = re.compile(r"^(sha256:)?[0-9a-f]{64}$", re.IGNORECASE)

BHS_100_BLOCKERS = (
    "Local PHASE-32 Ansible deployment check validation is shape-only and "
    "cannot raise official BHS.",
    "A real reviewed ansible-playbook --check --diff artifact is required.",
    "Approved cluster context and cluster identity evidence must be reviewed.",
    "Inventory and vars redaction evidence must prove no secret-bearing values.",
    "Post-deploy smoke, rollout status, deployment summary, and rollback refs "
    "must be reviewed.",
    "Command transcripts, SHA-256 digests, HEAD/range, aggregate/ledger refs, "
    "PR/check refs, and independent reviewer approval must bind the same commit.",
    "Independent review must remain nonclaiming until real production/live "
    "evidence is reviewed.",
)


@dataclass(frozen=True)
class Phase32AnsibleDeploymentCheckAcceptancePacketResult:
    """Structured result for PHASE-32 Ansible packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    ansible_deployment_check_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    missing: list[str]
    rejected: list[str]
    current_commit_sha: str
    current_commit_range: str
    cluster_context_ref: str
    inventory_ref: str
    vars_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_approval_ref: str
    helper_runs_ansible: bool
    helper_authenticates_reviewers: bool
    helper_claims_production_or_live_evidence: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase32_ansible_deployment_check_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-32 Ansible deployment check contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "ansible_deployment_check_acceptance_packet_shape_validation",
        "shells_out": False,
        "runs_ansible": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "default_approved_cluster_context_refs": sorted(
            DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS
        ),
        "rejects_templates_as_evidence": True,
        "rejects_local_dev_cluster_contexts": True,
        "rejects_unapproved_cluster_context_refs": True,
        "rejects_secret_bearing_inventory_values": True,
        "rejects_production_or_live_claims": True,
        "rejects_official_bhs_claims": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase32_ansible_deployment_check_acceptance_packet_blockers()
        ),
    }


def phase32_ansible_deployment_check_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-32 Ansible packet template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase32_ansible_deployment_check_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-32 Ansible template JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase32_ansible_deployment_check_acceptance_packet_template(
        payload
    )


def load_phase32_ansible_deployment_check_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-32 Ansible packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase32_ansible_deployment_check_acceptance_packet(
        payload,
        **kwargs,
    )


def validate_phase32_ansible_deployment_check_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in PHASE-32 template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
        **{"approved_cluster_context_refs": DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS},
    )


def validate_phase32_ansible_deployment_check_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase32",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-32 Ansible acceptance packet shape.

    A valid result means references are complete enough for external review. It
    does not prove the artifacts are real, reviewed, production/live, or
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


def phase32_ansible_deployment_check_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase32",
    approved_cluster_context_refs: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-32 Ansible packet."""

    if payload is None:
        payload = {}
    result = validate_phase32_ansible_deployment_check_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        approved_cluster_context_refs=approved_cluster_context_refs,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "ansible_check_refs_supplied_for_external_review"
            if result["shape_only_valid"]
            else "ansible_check_refs_incomplete_or_rejected"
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
            phase32_ansible_deployment_check_acceptance_packet_blockers()
        ),
    }


def phase32_ansible_deployment_check_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until reviewed external PHASE-32 evidence exists."""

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
            rejected=["PHASE-32 Ansible acceptance packet must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections = _validate_required_shape(payload, missing)
    _validate_bhk(payload, rejected)

    if _text(payload.get("phase_id")) != PHASE_ID:
        rejected.append("phase_id must be PHASE-32")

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
    payload: Mapping[str, Any],
    missing: list[str],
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
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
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
        rejected.append("Ansible deployment check template must not be packet evidence")
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed on supplied packets")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")

    _validate_environment("environment", payload.get("environment"), rejected)
    _validate_current_refs(
        "top-level",
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_claimability_guardrails(payload, rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _validate_refs_and_digests(payload, rejected)

    sections = _mapping(payload.get("sections"))
    _validate_ansible_check_diff_artifact(sections, rejected)
    _validate_approved_cluster_context(
        sections,
        approved_cluster_context_refs=approved_cluster_context_refs,
        rejected=rejected,
    )
    _validate_inventory_vars_redaction(sections, rejected)
    _validate_post_deploy_evidence(sections, rejected)
    _validate_command_transcripts(sections, missing, rejected)
    _validate_current_commit_section(
        sections,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(sections, rejected)
    _validate_pr_check_refs(
        sections,
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_reviewer_approval(
        sections,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    _validate_nonclaimable_boundaries(sections, rejected)


def _validate_ansible_check_diff_artifact(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("ansible_check_diff_artifact"))
    _validate_packet_status(
        "sections.ansible_check_diff_artifact.status",
        section.get("status"),
        rejected,
    )
    command_line = _text(section.get("command_line"))
    for token in ("ansible-playbook", "--check", "--diff"):
        if token not in command_line:
            rejected.append(
                "sections.ansible_check_diff_artifact.command_line "
                f"must include {token}"
            )
    if section.get("expected_exit_code") != section.get("actual_exit_code"):
        rejected.append(
            "sections.ansible_check_diff_artifact.actual_exit_code must equal "
            "expected_exit_code"
        )
    if section.get("failed_count") != 0:
        rejected.append("sections.ansible_check_diff_artifact.failed_count must be 0")
    if section.get("unreachable_count") != 0:
        rejected.append(
            "sections.ansible_check_diff_artifact.unreachable_count must be 0"
        )
    for field in ("changed_count_reviewed", "check_mode", "diff_mode", "reviewed"):
        _require_true(
            section,
            field,
            f"sections.ansible_check_diff_artifact.{field}",
            rejected,
        )


def _validate_approved_cluster_context(
    sections: Mapping[str, Any],
    *,
    approved_cluster_context_refs: frozenset[str],
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("approved_cluster_context"))
    _validate_packet_status(
        "sections.approved_cluster_context.status",
        section.get("status"),
        rejected,
    )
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
    cluster_ref = _text(section.get("cluster_context_ref"))
    if cluster_ref and cluster_ref not in approved_cluster_context_refs:
        rejected.append(
            "sections.approved_cluster_context.cluster_context_ref must be approved"
        )


def _validate_inventory_vars_redaction(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("inventory_vars_redaction"))
    _validate_packet_status(
        "sections.inventory_vars_redaction.status",
        section.get("status"),
        rejected,
    )
    _require_true(
        section,
        "redacted",
        "sections.inventory_vars_redaction.redacted",
        rejected,
    )
    _require_true(
        section,
        "reviewed",
        "sections.inventory_vars_redaction.reviewed",
        rejected,
    )
    if section.get("contains_secret_values") is not False:
        rejected.append(
            "sections.inventory_vars_redaction.contains_secret_values must be false"
        )
    secret_like_keys = section.get("secret_like_keys_found")
    if secret_like_keys not in ([], None):
        rejected.append(
            "sections.inventory_vars_redaction.secret_like_keys_found must be empty"
        )
    _reject_secret_bearing_inventory_values(
        section,
        rejected=rejected,
        path="sections.inventory_vars_redaction",
    )


def _validate_post_deploy_evidence(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("post_deploy_evidence_refs"))
    _validate_packet_status(
        "sections.post_deploy_evidence_refs.status",
        section.get("status"),
        rejected,
    )
    _require_true(
        section,
        "evidence_reviewed",
        "sections.post_deploy_evidence_refs.evidence_reviewed",
        rejected,
    )


def _validate_command_transcripts(
    sections: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("command_transcripts_digests"))
    _validate_packet_status(
        "sections.command_transcripts_digests.status",
        section.get("status"),
        rejected,
    )
    items = section.get("items")
    if not isinstance(items, list) or not items:
        missing.append("sections.command_transcripts_digests.items")
        return

    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"sections.command_transcripts_digests.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be an object")
            continue
        for field in REQUIRED_COMMAND_ITEM_FIELDS:
            if field not in item:
                missing.append(f"{prefix}.{field}")
        name = _text(item.get("name"))
        seen.add(name)
        if item.get("digest_algorithm") != "sha256":
            rejected.append(f"{prefix}.digest_algorithm must be sha256")
        if item.get("expected_exit_code") != item.get("actual_exit_code"):
            rejected.append(f"{prefix}.actual_exit_code must equal expected_exit_code")
        if item.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
    for required_name in sorted(REQUIRED_COMMAND_NAMES):
        if required_name not in seen:
            missing.append(f"sections.command_transcripts_digests.items.{required_name}")


def _validate_current_commit_section(
    sections: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("current_commit_range"))
    _validate_packet_status(
        "sections.current_commit_range.status",
        section.get("status"),
        rejected,
    )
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


def _validate_aggregate_ledger_refs(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("aggregate_ledger_refs"))
    _validate_packet_status(
        "sections.aggregate_ledger_refs.status",
        section.get("status"),
        rejected,
    )
    _require_true(
        section,
        "refs_bind_current_commit",
        "sections.aggregate_ledger_refs.refs_bind_current_commit",
        rejected,
    )


def _validate_pr_check_refs(
    sections: Mapping[str, Any],
    *,
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("pr_check_refs"))
    _validate_packet_status(
        "sections.pr_check_refs.status",
        section.get("status"),
        rejected,
    )
    if current_commit_sha and _text(section.get("pr_head_sha")) != current_commit_sha:
        rejected.append("sections.pr_check_refs.pr_head_sha does not match current HEAD")
    _validate_commit("sections.pr_check_refs", "pr_head_sha", section, rejected)
    if section.get("checks_passed") is not True:
        rejected.append("sections.pr_check_refs.checks_passed must be true")
    if section.get("checks_reviewed") is not True:
        rejected.append("sections.pr_check_refs.checks_reviewed must be true")


def _validate_reviewer_approval(
    sections: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("reviewer_approval"))
    _validate_packet_status(
        "sections.reviewer_approval.status",
        section.get("status"),
        rejected,
    )
    reviewer_id = _text(section.get("reviewer_id")).casefold()
    if reviewer_id in BLOCKED_REVIEWER_IDS:
        rejected.append(
            "sections.reviewer_approval.reviewer_id must identify an independent "
            "reviewer"
        )
    if implementer_id and reviewer_id == implementer_id.casefold():
        rejected.append("sections.reviewer_approval.reviewer_id must be independent")
    for field in (
        "independent_reviewer",
        "no_self_review",
        "approved_for_local_shape_only",
        "blockers_acknowledged",
    ):
        _require_true(
            section,
            field,
            f"sections.reviewer_approval.{field}",
            rejected,
        )
    if _text(section.get("reviewed_commit_sha")) != current_commit_sha:
        rejected.append(
            "sections.reviewer_approval.reviewed_commit_sha does not match "
            "current HEAD"
        )
    if _text(section.get("reviewed_commit_range")) != current_commit_range:
        rejected.append(
            "sections.reviewer_approval.reviewed_commit_range does not match "
            "current range"
        )
    _validate_commit("sections.reviewer_approval", "reviewed_commit_sha", section, rejected)


def _validate_nonclaimable_boundaries(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _mapping(sections.get("nonclaimable_boundaries"))
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append("sections.nonclaimable_boundaries.official_bhs_score must be 0")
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
    payload: Mapping[str, Any],
    rejected: list[str],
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
    head_field = "current_commit_sha"
    if "current_head_sha" in section:
        head_field = "current_head_sha"
    if current_commit_sha and _text(section.get(head_field)) != current_commit_sha:
        rejected.append(f"{path}.{head_field} does not match current HEAD")
    if current_commit_range and _text(section.get("current_commit_range")) != current_commit_range:
        rejected.append(f"{path}.current_commit_range does not match current range")
    _validate_commit(path, head_field, section, rejected)
    commit_range = _text(section.get("current_commit_range"))
    if commit_range and ".." not in commit_range:
        rejected.append(f"{path}.current_commit_range must contain '..'")
    if current_commit_sha and commit_range and current_commit_sha not in commit_range:
        rejected.append(f"{path}.current_commit_range must include current HEAD")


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


def _validate_packet_status(path: str, value: Any, rejected: list[str]) -> None:
    status = _text(value)
    if status and status not in PACKET_STATUSES:
        rejected.append(f"{path} must be a local shape reviewed status")


def _validate_refs_and_digests(value: Any, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered.endswith("_ref") or lowered == "pr_ref":
                _validate_ref(nested_path, nested, rejected)
            elif lowered.endswith("_sha256") or lowered == "sha256":
                _validate_digest(nested_path, nested, rejected)
            _validate_refs_and_digests(nested, rejected, nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_refs_and_digests(nested, rejected, f"{path}[{index}]")


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = _text(value)
    if _is_blank(text):
        return
    lowered = text.casefold()
    if (
        text.startswith("<")
        or text.endswith(">")
        or "template://" in lowered
        or ".template.json" in lowered
        or "docs/evidence-templates" in lowered
        or "placeholder" in lowered
    ):
        rejected.append(f"{path} must be a real reviewed artifact ref")
    if LOCAL_DEV_REF_PATTERN.search(text):
        rejected.append(f"{path} must not reference local, mock, dev, or fixture proof")


def _validate_digest(path: str, value: Any, rejected: list[str]) -> None:
    digest = _text(value)
    if not digest or digest.startswith("<"):
        return
    if not HEX_64.match(digest):
        rejected.append(f"{path} must be a 64-character hex SHA-256")


def _validate_commit(
    prefix: str,
    field: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    value = _text(section.get(field))
    if value and not HEX_40.match(value):
        rejected.append(f"{prefix}.{field} must be a 40-character git SHA")


def _reject_secret_bearing_inventory_values(
    value: Any,
    *,
    rejected: list[str],
    path: str,
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}"
            lowered = key_text.casefold()
            key_suggests_secret = (
                lowered not in SECRET_SAFE_KEYS
                and any(token in lowered for token in SECRET_KEY_TOKENS)
            )
            if key_suggests_secret and not _is_redacted_value(nested):
                rejected.append(f"{nested_path} must be redacted or absent")
            _reject_secret_bearing_inventory_values(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_bearing_inventory_values(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _is_redacted_value(value: Any) -> bool:
    if value in (None, "", [], {}):
        return True
    if isinstance(value, str):
        return value.strip().casefold() in {
            "<redacted>",
            "redacted",
            "[redacted]",
            "***redacted***",
        }
    return False


def _reject_recursive_overclaims(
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
                rejected.append(f"{nested_path} must not be true")
            if lowered.endswith("official_bhs_score") and nested not in (None, 0):
                rejected.append(f"{nested_path} must be 0")
            if lowered == "production_or_live_evidence_claimed" and nested is True:
                rejected.append(f"{nested_path} must be false")
            if (
                (lowered.endswith("status") or lowered.endswith("result"))
                and _text(nested).casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not use claiming language")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _require_true(
    section: Mapping[str, Any],
    field: str,
    path: str,
    rejected: list[str],
) -> None:
    if section.get(field) is not True:
        rejected.append(f"{path} must be true")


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
    inventory = _mapping(sections.get("inventory_vars_redaction"))
    aggregate = _mapping(sections.get("aggregate_ledger_refs"))
    pr_checks = _mapping(sections.get("pr_check_refs"))
    reviewer = _mapping(sections.get("reviewer_approval"))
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
    return Phase32AnsibleDeploymentCheckAcceptancePacketResult(
        phase=PHASE_ID,
        scope="ansible_deployment_check_acceptance_packet_shape_validation",
        **{
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
        },
        template_shape_valid=template_shape_valid,
        ansible_deployment_check_packet_shape_valid=packet_shape_valid,
        shape_only_valid=shape_only_valid,
        validated_sections=validated_sections,
        missing=missing,
        rejected=rejected,
        current_commit_sha=_text(payload.get("current_commit_sha")),
        current_commit_range=_text(payload.get("current_commit_range")),
        cluster_context_ref=_text(cluster.get("cluster_context_ref")),
        inventory_ref=_text(inventory.get("inventory_ref")),
        vars_ref=_text(inventory.get("vars_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_approval_ref=_text(reviewer.get("approval_ref")),
        helper_runs_ansible=False,
        helper_authenticates_reviewers=False,
        helper_claims_production_or_live_evidence=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        summary=summary,
        remaining_blockers_for_bhs_100=(
            phase32_ansible_deployment_check_acceptance_packet_blockers()
        ),
    ).to_dict()




def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _is_blank(value: Any) -> bool:
    return _text(value) == ""


def _template_command_item(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "command_ref": "<path-to-redacted-command-record>",
        "command_sha256": "<sha256-of-command-record>",
        "transcript_ref": "<path-to-redacted-command-transcript>",
        "transcript_sha256": "<sha256-of-command-transcript>",
        "digest_algorithm": "sha256",
        "expected_exit_code": "<expected-exit-code>",
        "actual_exit_code": "<actual-exit-code>",
        "redacted": False,
    }


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This template is not Ansible, cluster, deployment, reviewer, official "
        "BHS, production/live, or BHS 100 evidence."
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
        "ansible_check_diff_artifact": {
            "status": "template_required",
            "playbook_ref": "<path-to-reviewed-playbook>",
            "playbook_sha256": "<sha256-of-playbook>",
            "check_diff_artifact_ref": "<path-to-ansible-check-diff-artifact>",
            "check_diff_artifact_sha256": "<sha256-of-check-diff-artifact>",
            "command_ref": "<path-to-redacted-ansible-command-record>",
            "command_sha256": "<sha256-of-ansible-command-record>",
            "transcript_ref": "<path-to-redacted-ansible-transcript>",
            "transcript_sha256": "<sha256-of-ansible-transcript>",
            "command_line": "ansible-playbook <site.yml> --check --diff",
            "expected_exit_code": "<expected-exit-code>",
            "actual_exit_code": "<actual-exit-code>",
            "changed_count_reviewed": False,
            "failed_count": "<failed-count>",
            "unreachable_count": "<unreachable-count>",
            "check_mode": False,
            "diff_mode": False,
            "reviewed": False,
        },
        "approved_cluster_context": {
            "status": "template_required",
            "environment": "<approved-staging-or-preprod-environment>",
            "approved_context": False,
            "cluster_context_ref": "<path-to-approved-cluster-context-artifact>",
            "cluster_context_sha256": "<sha256-of-cluster-context-artifact>",
            "cluster_uid_ref": "<path-to-reviewed-cluster-uid-artifact>",
            "cluster_uid_sha256": "<sha256-of-cluster-uid-artifact>",
            "context_approval_ref": "<path-to-context-approval>",
            "context_approval_sha256": "<sha256-of-context-approval>",
            "context_reviewed": False,
            "reviewed_at": "<iso-8601-timestamp>",
        },
        "inventory_vars_redaction": {
            "status": "template_required",
            "inventory_ref": "<path-to-redacted-inventory-artifact>",
            "inventory_sha256": "<sha256-of-redacted-inventory>",
            "vars_ref": "<path-to-redacted-vars-artifact>",
            "vars_sha256": "<sha256-of-redacted-vars>",
            "redaction_report_ref": "<path-to-redaction-report>",
            "redaction_report_sha256": "<sha256-of-redaction-report>",
            "redacted": False,
            "contains_secret_values": False,
            "secret_like_keys_found": [],
            "reviewed": False,
        },
        "post_deploy_evidence_refs": {
            "status": "template_required",
            "smoke_ref": "<path-to-post-deploy-smoke-artifact>",
            "smoke_sha256": "<sha256-of-post-deploy-smoke-artifact>",
            "rollout_status_ref": "<path-to-rollout-status-artifact>",
            "rollout_status_sha256": "<sha256-of-rollout-status-artifact>",
            "deployment_summary_ref": "<path-to-deployment-summary>",
            "deployment_summary_sha256": "<sha256-of-deployment-summary>",
            "rollback_plan_ref": "<path-to-rollback-plan>",
            "rollback_plan_sha256": "<sha256-of-rollback-plan>",
            "evidence_reviewed": False,
        },
        "command_transcripts_digests": {
            "status": "missing_real_evidence",
            "items": [
                _template_command_item(name)
                for name in sorted(REQUIRED_COMMAND_NAMES)
            ],
        },
        "current_commit_range": {
            "status": "template_required",
            "current_head_sha": "<current-head-sha>",
            "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
            "repository_remote_ref": "<repository-remote-ref>",
            "git_status_ref": "<path-to-git-status-transcript>",
            "git_status_sha256": "<sha256-of-git-status-transcript>",
            "range_review_ref": "<path-to-current-range-review>",
            "range_review_sha256": "<sha256-of-current-range-review>",
            "range_includes_current_commit": False,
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
            "strict_bhs_run_ref": "<path-to-strict-bhs-run-artifact>",
            "refs_bind_current_commit": False,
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
            "checks_reviewed": False,
            "review_ref": "<path-to-pr-check-review>",
            "reviewed_at": "<iso-8601-timestamp>",
        },
        "reviewer_approval": {
            "status": "template_required",
            "reviewer_id": "<independent-reviewer-id>",
            "independent_reviewer": False,
            "no_self_review": False,
            "reviewed_commit_sha": "<current-head-sha>",
            "reviewed_commit_range": "<reviewed-base-sha>..<current-head-sha>",
            "approval_ref": "<path-to-reviewer-approval-artifact>",
            "approval_sha256": "<sha256-of-reviewer-approval-artifact>",
            "score_artifact_ref": "<path-to-nonclaiming-score-artifact>",
            "score_artifact_sha256": "<sha256-of-score-artifact>",
            "approved_for_local_shape_only": False,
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
