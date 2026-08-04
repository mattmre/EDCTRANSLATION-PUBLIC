"""PHASE-40 rollout, rollback, backup, and restore acceptance packet checks.

This module validates a non-evidence template and the local shape of supplied
PHASE-40 rollout evidence packets. It never reads kubeconfig files, contacts a
cluster, runs kubectl, restores data, authenticates reviewers, or moves official
BHS scores. Passing this helper only means the packet shape is ready for real
external review.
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


PHASE_ID = "PHASE-40"
TEMPLATE_ARTIFACT_TYPE = "phase40_rollout_backup_restore_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase40_rollout_backup_restore_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase40.rollout_backup_restore_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase40.rollout_backup_restore_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_rollout_backup_restore_acceptance_shape_only"

REQUIRED_SECTIONS = (
    "cluster_identity",
    "rollout_evidence",
    "in_cluster_smoke",
    "rollback_proof",
    "backup_recovery_point",
    "restore_drill",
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
    "cluster_identity": (
        "status",
        "environment",
        "kube_context",
        "kubeconfig_ref",
        "kubeconfig_sha256",
        "kubeconfig_content_sha256",
        "cluster_uid_ref",
        "cluster_uid_sha256",
        "cluster_server_ref",
        "cluster_server_sha256",
        "approved_external_cluster",
        "cluster_identity_reviewed",
        "reviewed_by",
        "reviewed_at",
    ),
    "rollout_evidence": (
        "status",
        "namespace",
        "deployment_name",
        "rollout_revision",
        "rollout_status_ref",
        "rollout_status_sha256",
        "manifest_ref",
        "manifest_sha256",
        "image_digest",
        "observed_generation",
        "desired_replicas",
        "ready_replicas",
        "rollout_reviewed",
    ),
    "in_cluster_smoke": (
        "status",
        "smoke_result_ref",
        "smoke_result_sha256",
        "smoke_pod_ref",
        "smoke_pod_sha256",
        "service_endpoint_ref",
        "service_endpoint_sha256",
        "non_mock_dataset_ref",
        "non_mock_dataset_sha256",
        "ran_inside_cluster",
        "exit_code",
        "smoke_reviewed",
    ),
    "rollback_proof": (
        "status",
        "rollback_plan_ref",
        "rollback_plan_sha256",
        "rollback_command_ref",
        "rollback_command_sha256",
        "pre_rollback_revision",
        "post_rollback_revision",
        "rollback_status_ref",
        "rollback_status_sha256",
        "rollback_verified",
        "rollback_reviewed",
    ),
    "backup_recovery_point": (
        "status",
        "backup_ref",
        "backup_sha256",
        "backup_tool",
        "recovery_point_id",
        "recovery_point_time",
        "storage_backend_ref",
        "storage_backend_sha256",
        "backup_completed",
        "backup_verified",
        "backup_reviewed",
    ),
    "restore_drill": (
        "status",
        "restore_artifact_ref",
        "restore_artifact_sha256",
        "restore_target_cluster_ref",
        "restore_target_cluster_sha256",
        "restored_revision",
        "restore_command_ref",
        "restore_command_sha256",
        "restore_completed",
        "smoke_after_restore_ref",
        "smoke_after_restore_sha256",
        "smoke_after_restore_passed",
        "restore_reviewed",
    ),
    "command_transcripts_digests": ("status", "commands"),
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
        "reviewed_at",
    ),
    "reviewer_approval": (
        "status",
        "reviewer_id",
        "independent_reviewer",
        "reviewer_not_author",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "approval_ref",
        "approval_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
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
COMMAND_ITEM_FIELDS = (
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
REQUIRED_COMMAND_NAMES = (
    "cluster_identity_capture",
    "rollout_status_capture",
    "in_cluster_smoke",
    "rollback_capture",
    "backup_capture",
    "restore_drill",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval",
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
LOCAL_OR_DEV_TOKENS = frozenset(
    {
        "dev",
        "development",
        "docker-desktop",
        "kind",
        "local",
        "localhost",
        "microk8s",
        "minikube",
        "mock",
        "test",
    }
)
PRODUCTION_OR_LIVE_TOKENS = frozenset({"live", "prod", "production"})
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
SECRET_BEARING_KEYS = frozenset(
    {
        "client-certificate-data",
        "client-key-data",
        "kubeconfig_content",
        "kubeconfig_yaml",
        "password",
        "raw_kubeconfig",
        "secret",
        "token",
        "user_token",
    }
)
SECRET_BEARING_VALUE_MARKERS = (
    "client-certificate-data:",
    "client-key-data:",
    "clusters:",
    "contexts:",
    "current-context:",
    "kind: config",
    "token:",
    "users:",
)
BHS_100_BLOCKERS = (
    "real external kubeconfig and cluster identity artifacts must be reviewed",
    "rollout, smoke, rollback, backup, and restore transcripts must be retained",
    "restore drill and recovery-point artifacts must be externally reviewed",
    "aggregate, ledger, PR, check, and reviewer refs must be current and retained",
    "independent manual score artifact must accept the evidence as BHS complete",
    "strict BHS run must close production/live gates before any BHS 100 claim",
)
_FULL_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_SHA256_RE = re.compile(r"^(sha256:)?[0-9a-fA-F]{64}$")


@dataclass(frozen=True)
class Phase40RolloutBackupRestoreAcceptanceResult:
    template_shape_valid: bool
    packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: tuple[str, ...]
    required_command_names: tuple[str, ...]
    missing: tuple[str, ...]
    rejected: tuple[str, ...]
    current_commit_sha: str
    current_commit_range: str
    cluster_context: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_approval_ref: str
    official_bhs_score: int = 0
    claimable_100: bool = False
    claimable_bhs_100: bool = False
    local_shape_validation_can_raise_official_bhs: bool = False
    helper_shells_out: bool = False
    helper_reads_kubeconfig: bool = False
    helper_contacts_cluster: bool = False
    helper_authenticates_reviewers: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["remaining_blockers_for_bhs_100"] = list(BHS_100_BLOCKERS)
        return data


def phase40_rollout_backup_restore_acceptance_packet_blockers() -> list[str]:
    """Return remaining blockers that local shape validation cannot close."""

    return list(BHS_100_BLOCKERS)


def phase40_rollout_backup_restore_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-40 acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_command_names": list(REQUIRED_COMMAND_NAMES),
        "shells_out": False,
        "reads_kubeconfig": False,
        "contacts_cluster": False,
        "restores_data": False,
        "authenticates_reviewers": False,
        "rejects_templates_as_evidence": True,
        "rejects_local_or_dev_cluster_contexts": True,
        "rejects_secret_bearing_kubeconfig_content": True,
        "rejects_production_or_live_claims": True,
        "rejects_official_bhs_claims": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase40_rollout_backup_restore_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh PHASE-40 non-evidence template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_phase40_rollout_backup_restore_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-40 non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase40_rollout_backup_restore_acceptance_packet_template(payload)


def validate_phase40_rollout_backup_restore_acceptance_packet_template(
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate the non-evidence template shape."""

    return validate_phase40_rollout_backup_restore_acceptance_packet(payload)


def phase40_rollout_backup_restore_acceptance_packet_summary(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Return a compact nonclaiming PHASE-40 summary."""

    result = validate_phase40_rollout_backup_restore_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "rollout_backup_restore_refs_shape_supplied"
            if result["packet_shape_valid"]
            else "rollout_backup_restore_refs_incomplete"
        ),
        "shape_only_valid": result["shape_only_valid"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "production_or_live_evidence_claimed": False,
        "missing": result["missing"],
        "rejected": result["rejected"],
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def validate_phase40_rollout_backup_restore_acceptance_packet(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate PHASE-40 template or local packet shape.

    The validator is intentionally structural. It verifies required references,
    commit binding, digest shape, nonclaiming guardrails, cluster context
    boundaries, and raw kubeconfig rejection. It does not dereference evidence.
    """

    missing: list[str] = []
    rejected: list[str] = []
    if not isinstance(payload, Mapping):
        return _result(missing=["payload"], rejected=["payload must be a mapping"])

    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "payload", missing)
    sections = _mapping(payload.get("sections"))
    if not sections:
        missing.append("sections")

    for section_name in REQUIRED_SECTIONS:
        section = _mapping(sections.get(section_name))
        if not section:
            missing.append(f"sections.{section_name}")
            continue
        _require_fields(
            section,
            SECTION_REQUIRED_FIELDS[section_name],
            f"sections.{section_name}",
            missing,
        )

    is_template = _is_template_payload(payload)
    if is_template:
        _validate_template_payload(payload, sections, rejected)
    else:
        _validate_packet_payload(
            payload,
            sections,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
            rejected=rejected,
            missing=missing,
        )

    template_shape_valid = is_template and not missing and not rejected
    packet_shape_valid = not is_template and not missing and not rejected
    return _result(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        missing=missing,
        rejected=rejected,
        payload=payload,
        sections=sections,
    )


def _validate_template_payload(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template artifact_type must be the PHASE-40 template type")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append("template schema_version must be the PHASE-40 template schema")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("template phase_id must be PHASE-40")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true for templates")
    if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
        rejected.append("template evidence_status must be template_non_evidence")
    _validate_bhk(payload.get("brutal_honesty_kit"), "brutal_honesty_kit", rejected)
    for section_name in REQUIRED_SECTIONS:
        section = _mapping(sections.get(section_name))
        status = _text(section.get("status"))
        if status and status not in TEMPLATE_STATUSES:
            rejected.append(f"sections.{section_name}.status must be non-evidence")


def _validate_packet_payload(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    implementer_id: str | None,
    rejected: list[str],
    missing: list[str],
) -> None:
    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("rollout backup restore template must not be packet evidence")
    if payload.get("schema_version") == TEMPLATE_SCHEMA_VERSION:
        rejected.append("template schema must not be used as packet evidence")
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("artifact_type must be the PHASE-40 packet type")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("schema_version must be the PHASE-40 packet schema")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-40")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in packet evidence")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append("evidence_status must be local shape-only PHASE-40 status")
    _validate_bhk(payload.get("brutal_honesty_kit"), "brutal_honesty_kit", rejected)
    _reject_claiming_top_level(payload, rejected)
    _reject_secret_bearing_kubeconfig(payload, rejected=rejected)

    environment = _text(payload.get("environment"))
    if _contains_any_token(environment, PRODUCTION_OR_LIVE_TOKENS):
        rejected.append("environment must not claim production or live evidence")
    if _contains_any_token(environment, LOCAL_OR_DEV_TOKENS):
        rejected.append("environment must not be local, dev, mock, kind, or test")

    for section_name in REQUIRED_SECTIONS:
        section = _mapping(sections.get(section_name))
        if not section:
            continue
        _validate_packet_section_status(section_name, section, rejected)
        _validate_refs_and_digests(section, rejected, path=f"sections.{section_name}")

    _validate_cluster_identity(_mapping(sections.get("cluster_identity")), rejected)
    _validate_rollout_evidence(_mapping(sections.get("rollout_evidence")), rejected)
    _validate_in_cluster_smoke(_mapping(sections.get("in_cluster_smoke")), rejected)
    _validate_rollback_proof(_mapping(sections.get("rollback_proof")), rejected)
    _validate_backup(_mapping(sections.get("backup_recovery_point")), rejected)
    _validate_restore_drill(_mapping(sections.get("restore_drill")), rejected)
    _validate_commands(
        _mapping(sections.get("command_transcripts_digests")),
        missing=missing,
        rejected=rejected,
    )
    _validate_current_commit(
        payload,
        _mapping(sections.get("current_commit_range")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate_ledger(
        _mapping(sections.get("aggregate_ledger_refs")),
        rejected,
    )
    _validate_pr_checks(
        _mapping(sections.get("pr_check_refs")),
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_reviewer_approval(
        _mapping(sections.get("reviewer_approval")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    _validate_nonclaimable_boundaries(
        _mapping(sections.get("nonclaimable_boundaries")),
        rejected,
    )
    _validate_guardrails(_mapping(payload.get("claimability_guardrails")), rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)


def _validate_packet_section_status(
    section_name: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    status = _text(section.get("status"))
    if section_name == "nonclaimable_boundaries" and not status:
        return
    if status not in PACKET_STATUSES:
        rejected.append(f"sections.{section_name}.status must be local shape reviewed")


def _validate_cluster_identity(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    environment = _text(section.get("environment"))
    kube_context = _text(section.get("kube_context"))
    if _contains_any_token(environment, LOCAL_OR_DEV_TOKENS):
        rejected.append("sections.cluster_identity.environment must not be local/dev")
    if _contains_any_token(environment, PRODUCTION_OR_LIVE_TOKENS):
        rejected.append("sections.cluster_identity.environment must not claim prod/live")
    if _contains_any_token(kube_context, LOCAL_OR_DEV_TOKENS):
        rejected.append("sections.cluster_identity.kube_context must be external")
    if section.get("approved_external_cluster") is not True:
        rejected.append(
            "sections.cluster_identity.approved_external_cluster must be true"
        )
    if section.get("cluster_identity_reviewed") is not True:
        rejected.append(
            "sections.cluster_identity.cluster_identity_reviewed must be true"
        )
    if _text(section.get("reviewed_by")).casefold() in BLOCKED_REVIEWER_IDS:
        rejected.append("sections.cluster_identity.reviewed_by must be independent")


def _validate_rollout_evidence(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _validate_digest_ref("sections.rollout_evidence.image_digest", section.get("image_digest"), rejected)
    desired = _int_or_none(section.get("desired_replicas"))
    ready = _int_or_none(section.get("ready_replicas"))
    if desired is None or desired < 1:
        rejected.append("sections.rollout_evidence.desired_replicas must be positive")
    if ready is None or ready < 1:
        rejected.append("sections.rollout_evidence.ready_replicas must be positive")
    if desired is not None and ready is not None and ready != desired:
        rejected.append("sections.rollout_evidence.ready_replicas must match desired")
    if section.get("rollout_reviewed") is not True:
        rejected.append("sections.rollout_evidence.rollout_reviewed must be true")


def _validate_in_cluster_smoke(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("ran_inside_cluster") is not True:
        rejected.append("sections.in_cluster_smoke.ran_inside_cluster must be true")
    if _int_or_none(section.get("exit_code")) != 0:
        rejected.append("sections.in_cluster_smoke.exit_code must be 0")
    if section.get("smoke_reviewed") is not True:
        rejected.append("sections.in_cluster_smoke.smoke_reviewed must be true")


def _validate_rollback_proof(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    pre_revision = _text(section.get("pre_rollback_revision"))
    post_revision = _text(section.get("post_rollback_revision"))
    if pre_revision and post_revision and pre_revision == post_revision:
        rejected.append("sections.rollback_proof rollback revisions must differ")
    if section.get("rollback_verified") is not True:
        rejected.append("sections.rollback_proof.rollback_verified must be true")
    if section.get("rollback_reviewed") is not True:
        rejected.append("sections.rollback_proof.rollback_reviewed must be true")


def _validate_backup(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("backup_completed") is not True:
        rejected.append("sections.backup_recovery_point.backup_completed must be true")
    if section.get("backup_verified") is not True:
        rejected.append("sections.backup_recovery_point.backup_verified must be true")
    if section.get("backup_reviewed") is not True:
        rejected.append("sections.backup_recovery_point.backup_reviewed must be true")


def _validate_restore_drill(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("restore_completed") is not True:
        rejected.append("sections.restore_drill.restore_completed must be true")
    if section.get("smoke_after_restore_passed") is not True:
        rejected.append("sections.restore_drill.smoke_after_restore_passed must be true")
    if section.get("restore_reviewed") is not True:
        rejected.append("sections.restore_drill.restore_reviewed must be true")


def _validate_commands(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    commands = section.get("commands")
    if not isinstance(commands, list):
        missing.append("sections.command_transcripts_digests.commands")
        return
    seen: set[str] = set()
    for index, command in enumerate(commands):
        path = f"sections.command_transcripts_digests.commands[{index}]"
        if not isinstance(command, Mapping):
            rejected.append(f"{path} must be a mapping")
            continue
        _require_fields(command, COMMAND_ITEM_FIELDS, path, missing)
        name = _text(command.get("name"))
        if name:
            seen.add(name)
        if _int_or_none(command.get("expected_exit_code")) != 0:
            rejected.append(f"{path}.expected_exit_code must be 0")
        if _int_or_none(command.get("actual_exit_code")) != 0:
            rejected.append(f"{path}.actual_exit_code must be 0")
        if command.get("redacted") is not True:
            rejected.append(f"{path}.redacted must be true")
        if _text(command.get("digest_algorithm")).casefold() != "sha256":
            rejected.append(f"{path}.digest_algorithm must be sha256")
    for required in REQUIRED_COMMAND_NAMES:
        if required not in seen:
            missing.append(f"sections.command_transcripts_digests.commands.{required}")


def _validate_current_commit(
    payload: Mapping[str, Any],
    section: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    rejected: list[str],
) -> None:
    payload_sha = _text(payload.get("current_commit_sha"))
    payload_range = _text(payload.get("current_commit_range"))
    section_sha = _text(section.get("current_head_sha"))
    section_range = _text(section.get("current_commit_range"))
    if payload_sha and not _is_full_sha(payload_sha):
        rejected.append("current_commit_sha must be a full 40-char SHA")
    if current_commit_sha:
        for path, value in (
            ("current_commit_sha", payload_sha),
            ("sections.current_commit_range.current_head_sha", section_sha),
        ):
            if value and value != current_commit_sha:
                rejected.append(f"{path} does not match current revision")
    if current_commit_range:
        for path, value in (
            ("current_commit_range", payload_range),
            ("sections.current_commit_range.current_commit_range", section_range),
        ):
            if value and value != current_commit_range:
                rejected.append(f"{path} does not match reviewed range")
    if section.get("range_includes_current_commit") is not True:
        rejected.append(
            "sections.current_commit_range.range_includes_current_commit must be true"
        )


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("aggregate_reviewed") is not True:
        rejected.append("sections.aggregate_ledger_refs.aggregate_reviewed must be true")
    if section.get("ledger_reviewed") is not True:
        rejected.append("sections.aggregate_ledger_refs.ledger_reviewed must be true")


def _validate_pr_checks(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    rejected: list[str],
) -> None:
    if current_commit_sha and _text(section.get("pr_head_sha")) != current_commit_sha:
        rejected.append("sections.pr_check_refs.pr_head_sha does not match current revision")
    if section.get("checks_passed") is not True:
        rejected.append("sections.pr_check_refs.checks_passed must be true")


def _validate_reviewer_approval(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    implementer_id: str | None,
    rejected: list[str],
) -> None:
    reviewer_id = _text(section.get("reviewer_id")).casefold()
    if reviewer_id in BLOCKED_REVIEWER_IDS:
        rejected.append("sections.reviewer_approval.reviewer_id must be independent")
    if implementer_id and reviewer_id == implementer_id.casefold():
        rejected.append("sections.reviewer_approval.reviewer_id must not be author")
    if section.get("independent_reviewer") is not True:
        rejected.append("sections.reviewer_approval.independent_reviewer must be true")
    if section.get("reviewer_not_author") is not True:
        rejected.append("sections.reviewer_approval.reviewer_not_author must be true")
    if section.get("blockers_acknowledged") is not True:
        rejected.append("sections.reviewer_approval.blockers_acknowledged must be true")
    if current_commit_sha and _text(section.get("reviewed_commit_sha")) != current_commit_sha:
        rejected.append(
            "sections.reviewer_approval.reviewed_commit_sha does not match current revision"
        )
    if (
        current_commit_range
        and _text(section.get("reviewed_commit_range")) != current_commit_range
    ):
        rejected.append(
            "sections.reviewer_approval.reviewed_commit_range does not match reviewed range"
        )


def _validate_nonclaimable_boundaries(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if _int_or_none(section.get("official_bhs_score")) not in (None, 0):
        rejected.append("sections.nonclaimable_boundaries.official_bhs_score must be 0")
    for key in ("claimable_100", "claimable_bhs_100"):
        if section.get(key) is not False:
            rejected.append(f"sections.nonclaimable_boundaries.{key} must be false")
    if section.get("production_or_live_evidence_claimed") is not False:
        rejected.append(
            "sections.nonclaimable_boundaries.production_or_live_evidence_claimed "
            "must be false"
        )
    if section.get("shape_only_validation") is not True:
        rejected.append(
            "sections.nonclaimable_boundaries.shape_only_validation must be true"
        )
    if section.get("template_is_not_evidence") is not True:
        rejected.append(
            "sections.nonclaimable_boundaries.template_is_not_evidence must be true"
        )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if _int_or_none(guardrails.get("official_bhs_score")) not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for key in ("claimable_100", "claimable_bhs_100", "phase40_claimable_100"):
        if guardrails.get(key) is not False:
            rejected.append(f"claimability_guardrails.{key} must be false")
    if guardrails.get("production_or_live_evidence_claimed") is not False:
        rejected.append(
            "claimability_guardrails.production_or_live_evidence_claimed must be false"
        )
    if guardrails.get("local_shape_validation_only") is not True:
        rejected.append("claimability_guardrails.local_shape_validation_only must be true")
    if guardrails.get("local_shape_validation_can_raise_official_bhs") is not False:
        rejected.append(
            "claimability_guardrails.local_shape_validation_can_raise_official_bhs "
            "must be false"
        )
    if guardrails.get("template_is_not_evidence") is not True:
        rejected.append("claimability_guardrails.template_is_not_evidence must be true")


def _validate_refs_and_digests(
    value: Any,
    rejected: list[str],
    *,
    path: str,
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}"
            lowered = str(key).casefold()
            if lowered.endswith("_ref") or lowered.endswith("_refs"):
                _validate_ref(nested_path, nested, rejected)
            elif lowered.endswith("_sha256"):
                _validate_sha256(nested_path, nested, rejected)
            else:
                _validate_refs_and_digests(nested, rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_refs_and_digests(nested, rejected, path=f"{path}[{index}]")


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = _text(value)
    if _is_placeholder(text):
        rejected.append(f"{path} must not be placeholder evidence")
        return
    lowered = text.casefold()
    if "evidence-templates" in lowered or lowered.endswith(".template.json"):
        rejected.append(f"{path} must not reference template evidence")
    if lowered.startswith(("file://", "local://", "template://")):
        rejected.append(f"{path} must not reference local or template evidence")
    if "localhost" in lowered or "127.0.0.1" in lowered:
        rejected.append(f"{path} must not reference localhost")


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    text = _text(value)
    if not _SHA256_RE.fullmatch(text):
        rejected.append(f"{path} must be SHA-256")


def _validate_digest_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = _text(value)
    if not text.startswith("sha256:"):
        rejected.append(f"{path} must be sha256:<64 hex chars>")
        return
    _validate_sha256(path, text, rejected)


def _validate_bhk(value: Any, path: str, rejected: list[str]) -> None:
    metadata = _mapping(value)
    if metadata.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"{path}.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if metadata.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(f"{path}.version must be {BRUTAL_HONESTY_KIT_VERSION}")


def _reject_claiming_top_level(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if _int_or_none(payload.get("official_bhs_score")) not in (None, 0):
        rejected.append("official_bhs_score must be null or 0")
    for key in ("claimable_100", "claimable_bhs_100"):
        if payload.get(key) is True:
            rejected.append(f"{key} must not be true")
    if payload.get("production_or_live_evidence_claimed") is True:
        rejected.append("production_or_live_evidence_claimed must not be true")
    status = _text(payload.get("evidence_status")).casefold()
    if status in CLAIMING_STATUSES:
        rejected.append("evidence_status must not claim production/live/BHS closure")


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
            lowered_key = key_text.casefold()
            if lowered_key.endswith("claimable_100") and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if _is_score_key(lowered_key) and _int_or_none(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                lowered_key.endswith(("status", "result"))
                and _text(nested).casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not use claiming language")
            if isinstance(nested, str) and _claims_bhs_100(nested):
                rejected.append(f"{nested_path} must not claim BHS 100")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_bearing_kubeconfig(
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
            if lowered_key in SECRET_BEARING_KEYS:
                rejected.append(
                    f"{nested_path} must not contain raw or secret kubeconfig material"
                )
            _reject_secret_bearing_kubeconfig(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_bearing_kubeconfig(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered_value = value.casefold()
        if any(marker in lowered_value for marker in SECRET_BEARING_VALUE_MARKERS):
            rejected.append(
                f"{path} must not contain raw or secret kubeconfig material"
            )


def _require_fields(
    data: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in data or _is_blank(data.get(field)):
            missing.append(f"{prefix}.{field}")


def _result(
    *,
    template_shape_valid: bool = False,
    packet_shape_valid: bool = False,
    missing: list[str],
    rejected: list[str],
    payload: Mapping[str, Any] | None = None,
    sections: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    payload = payload or {}
    sections = sections or {}
    return Phase40RolloutBackupRestoreAcceptanceResult(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        shape_only_valid=packet_shape_valid,
        validated_sections=tuple(REQUIRED_SECTIONS),
        required_command_names=tuple(REQUIRED_COMMAND_NAMES),
        missing=tuple(dict.fromkeys(missing)),
        rejected=tuple(dict.fromkeys(rejected)),
        current_commit_sha=_text(payload.get("current_commit_sha")),
        current_commit_range=_text(payload.get("current_commit_range")),
        cluster_context=_text(
            _mapping(sections.get("cluster_identity")).get("kube_context")
        ),
        aggregate_breakdown_ref=_text(
            _mapping(sections.get("aggregate_ledger_refs")).get(
                "aggregate_breakdown_ref"
            )
        ),
        bhs_ledger_ref=_text(
            _mapping(sections.get("aggregate_ledger_refs")).get("bhs_ledger_ref")
        ),
        pr_ref=_text(_mapping(sections.get("pr_check_refs")).get("pr_ref")),
        reviewer_approval_ref=_text(
            _mapping(sections.get("reviewer_approval")).get("approval_ref")
        ),
    ).as_dict()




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


def _is_full_sha(value: str) -> bool:
    return bool(_FULL_SHA_RE.fullmatch(value))


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _contains_any_token(value: str, tokens: frozenset[str]) -> bool:
    lowered = value.casefold()
    return any(token in lowered for token in tokens)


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
    is_negative = "cannot" in lowered or "not " in lowered or "never" in lowered
    return not is_negative and ("bhs 100" in lowered or "score100" in lowered)


def _template_section(section_name: str) -> dict[str, Any]:
    section = {"status": "template_required"}
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        section.setdefault(field, _template_value_for(field))
    return section


def _template_value_for(field: str) -> Any:
    if field in {
        "approved_external_cluster",
        "cluster_identity_reviewed",
        "rollout_reviewed",
        "ran_inside_cluster",
        "smoke_reviewed",
        "rollback_verified",
        "rollback_reviewed",
        "backup_completed",
        "backup_verified",
        "backup_reviewed",
        "restore_completed",
        "smoke_after_restore_passed",
        "restore_reviewed",
        "range_includes_current_commit",
        "aggregate_reviewed",
        "ledger_reviewed",
        "checks_passed",
        "independent_reviewer",
        "reviewer_not_author",
        "blockers_acknowledged",
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
    }:
        return False
    if field in {"shape_only_validation", "template_is_not_evidence"}:
        return True
    if field in {"official_bhs_score", "exit_code"}:
        return 0
    if field in {"desired_replicas", "ready_replicas", "observed_generation"}:
        return 0
    if field == "commands":
        return [_template_command(name) for name in REQUIRED_COMMAND_NAMES]
    if field == "image_digest":
        return "<sha256:image-digest>"
    return f"<{field.replace('_', '-')}>"


def _template_command(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "command_ref": f"<path-to-{name}-command>",
        "command_sha256": "<sha256-of-command>",
        "transcript_ref": f"<path-to-{name}-transcript>",
        "transcript_sha256": "<sha256-of-transcript>",
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": False,
    }


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This template is not rollout, smoke, rollback, backup, restore, "
        "cluster, production/live, official BHS, or BHS 100 evidence."
    ),
    "brutal_honesty_kit": {
        "name": BRUTAL_HONESTY_KIT_NAME,
        "version": BRUTAL_HONESTY_KIT_VERSION,
    },
    "environment": "<approved-external-staging-or-preprod-cluster>",
    "current_commit_sha": "<current-head-sha>",
    "current_commit_range": "<reviewed-base-sha>..<current-head-sha>",
    "captured_at": "<iso-8601-timestamp>",
    "sections": {
        section_name: _template_section(section_name)
        for section_name in REQUIRED_SECTIONS
    },
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase40_claimable_100": False,
        "production_or_live_evidence_claimed": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_not_evidence": True,
    },
    "remaining_blockers": list(BHS_100_BLOCKERS),
}
