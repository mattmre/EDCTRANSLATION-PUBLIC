"""PHASE-24 current-HEAD GPU scheduling closure packet validation.

This module validates a local JSON shape for PHASE-24 GPU/runtime scheduling
closure evidence. It is intentionally fail-closed and nonclaiming: it does not
query Kubernetes, run runtime smoke tests, dereference artifacts, authenticate
reviewers, update ledgers, or raise official BHS.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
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


PHASE_ID = "PHASE-24"
TEMPLATE_ARTIFACT_TYPE = (
    "phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase24.gpu_runtime_current_head_scheduling_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase24.gpu_runtime_current_head_scheduling_closure_acceptance_packet.v1"
)

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "shape_only_not_official"
CURRENT_PHASE24_SCORE_CONTEXT = 82
LOCAL_RUNTIME_KIND = "local_openai_compatible_gpu"
GPU_RESOURCE_NAME = "nvidia.com/gpu"

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "approved_worker_pod",
    "gpu_operator_device_plugin_status",
    "node_allocatable_gpu_proof",
    "runtime_smoke_artifact",
    "model_gpu_provenance",
    "command_transcript_digest_refs",
    "strict_bhs_run_linkage",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_review_refs",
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
    "binding_status",
)
REQUIRED_APPROVED_WORKER_FIELDS = (
    "status",
    "namespace",
    "pod_name",
    "pod_uid_ref",
    "pod_uid_sha256",
    "workload_ref",
    "workload_sha256",
    "service_account_ref",
    "service_account_sha256",
    "scheduler_event_ref",
    "scheduler_event_sha256",
    "node_name",
    "node_name_ref",
    "node_name_sha256",
    "gpu_request_count",
    "gpu_limit_count",
    "approved_worker_pod",
    "scheduled",
    "ready",
    "restart_count",
    "current_head_sha",
    "reviewed_commit_range",
    "observed_at",
    "reviewed_transcript_ref",
    "reviewed_transcript_sha256",
)
REQUIRED_GPU_OPERATOR_FIELDS = (
    "status",
    "gpu_operator_status_ref",
    "gpu_operator_status_sha256",
    "device_plugin_daemonset_ref",
    "device_plugin_daemonset_sha256",
    "device_plugin_pods_ref",
    "device_plugin_pods_sha256",
    "driver_status_ref",
    "driver_status_sha256",
    "nvidia_smi_ref",
    "nvidia_smi_sha256",
    "operator_ready",
    "device_plugin_ready",
    "driver_ready",
    "healthy_gpu_node_count",
    "current_head_sha",
    "reviewed_commit_range",
    "observed_at",
)
REQUIRED_NODE_ALLOCATABLE_FIELDS = (
    "status",
    "node_allocatable_ref",
    "node_allocatable_sha256",
    "node_capacity_ref",
    "node_capacity_sha256",
    "kubelet_describe_ref",
    "kubelet_describe_sha256",
    "approved_node_pool_ref",
    "approved_node_pool_sha256",
    "resource_name",
    "requested_gpu_count",
    "allocatable_gpu_count",
    "capacity_gpu_count",
    "allocatable_covers_request",
    "no_cpu_fallback",
    "current_head_sha",
    "reviewed_commit_range",
    "observed_at",
)
REQUIRED_RUNTIME_SMOKE_FIELDS = (
    "status",
    "runtime_kind",
    "provider_id",
    "endpoint_identity_ref",
    "endpoint_identity_sha256",
    "smoke_artifact_ref",
    "smoke_artifact_sha256",
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "normalized_response_sha256",
    "runtime_version_ref",
    "runtime_version_sha256",
    "model_id",
    "exit_code",
    "non_mock_runtime",
    "mock_runtime",
    "live_request_executed",
    "gpu_execution_observed",
    "cpu_only",
    "current_head_sha",
    "reviewed_commit_range",
    "executed_at",
)
REQUIRED_MODEL_PROVENANCE_FIELDS = (
    "status",
    "model_id",
    "model_identity_ref",
    "model_identity_sha256",
    "model_provenance_ref",
    "model_provenance_sha256",
    "model_digest_ref",
    "model_digest_sha256",
    "model_license_ref",
    "model_license_sha256",
    "gpu_inventory_ref",
    "gpu_inventory_sha256",
    "gpu_profile_ref",
    "gpu_profile_sha256",
    "gpu_driver_runtime_ref",
    "gpu_driver_runtime_sha256",
    "cuda_runtime_ref",
    "cuda_runtime_sha256",
    "approved_model",
    "approved_gpu_profile",
    "no_fixture_model_id",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
)
REQUIRED_COMMAND_FIELDS = (
    "status",
    "scheduling_command_ref",
    "scheduling_command_sha256",
    "scheduling_transcript_ref",
    "scheduling_transcript_sha256",
    "gpu_status_command_ref",
    "gpu_status_command_sha256",
    "gpu_status_transcript_ref",
    "gpu_status_transcript_sha256",
    "runtime_smoke_command_ref",
    "runtime_smoke_command_sha256",
    "runtime_smoke_transcript_ref",
    "runtime_smoke_transcript_sha256",
    "digest_manifest_ref",
    "digest_manifest_sha256",
    "redaction_review_ref",
    "redaction_review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
    "command_digest_matches_artifacts",
    "transcripts_redacted",
)
REQUIRED_STRICT_BHS_FIELDS = (
    "status",
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "result_ref",
    "result_sha256",
    "command_ref",
    "command_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "evidence_artifact_refs",
    "includes_gpu_scheduling_artifact",
    "includes_runtime_smoke_artifact",
    "exit_code",
    "phase24_score",
    "official_bhs_score",
    "claimable_100",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_review_ref",
    "aggregate_review_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_delta_ref",
    "ledger_delta_sha256",
    "refs_bind_current_commit",
    "current_head_sha",
    "reviewed_commit_range",
    "reviewed_at",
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
REQUIRED_REVIEW_FIELDS = (
    "status",
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "authority_current_as_of",
    "reviewed_at",
    "current_head_sha",
    "reviewed_commit_range",
    "implementer_id",
    "independent",
    "no_self_review",
    "reviewer_accepts_shape_only",
)
REQUIRED_FRESHNESS_FIELDS = (
    "generated_at",
    "max_artifact_age_hours",
    "max_review_age_hours",
    "oldest_runtime_observed_at",
    "newest_runtime_observed_at",
    "current_head_checked_at",
    "stale_after",
    "all_runtime_refs_within_window",
    "all_review_refs_within_window",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "phase24_score_context",
    "claimable_100",
    "claimable_bhs_100",
    "phase24_bhs_100_claimed",
    "production_or_live_bhs_claimed",
    "helper_claims_scheduled_worker_pod_success",
    "helper_claims_gpu_operator_ready",
    "helper_claims_runtime_smoke_success",
    "helper_verifies_artifact_existence",
    "local_shape_validation_can_raise_official_bhs",
    "template_is_evidence",
    "independent_review_accepted",
    "real_runtime_evidence_accepted_by_official_bhs",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "approved_worker_pod": REQUIRED_APPROVED_WORKER_FIELDS,
    "gpu_operator_device_plugin_status": REQUIRED_GPU_OPERATOR_FIELDS,
    "node_allocatable_gpu_proof": REQUIRED_NODE_ALLOCATABLE_FIELDS,
    "runtime_smoke_artifact": REQUIRED_RUNTIME_SMOKE_FIELDS,
    "model_gpu_provenance": REQUIRED_MODEL_PROVENANCE_FIELDS,
    "command_transcript_digest_refs": REQUIRED_COMMAND_FIELDS,
    "strict_bhs_run_linkage": REQUIRED_STRICT_BHS_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "independent_review_refs": REQUIRED_REVIEW_FIELDS,
    "freshness_policy": REQUIRED_FRESHNESS_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

HEAD_RANGE_FIELDS_BY_SECTION = {
    "review_subject": ("current_head_sha", "reviewed_commit_range"),
    "approved_worker_pod": ("current_head_sha", "reviewed_commit_range"),
    "gpu_operator_device_plugin_status": (
        "current_head_sha",
        "reviewed_commit_range",
    ),
    "node_allocatable_gpu_proof": ("current_head_sha", "reviewed_commit_range"),
    "runtime_smoke_artifact": ("current_head_sha", "reviewed_commit_range"),
    "model_gpu_provenance": ("current_head_sha", "reviewed_commit_range"),
    "command_transcript_digest_refs": (
        "current_head_sha",
        "reviewed_commit_range",
    ),
    "strict_bhs_run_linkage": ("current_head_sha", "reviewed_commit_range"),
    "aggregate_ledger_refs": ("current_head_sha", "reviewed_commit_range"),
    "pr_check_refs": ("head_sha", "reviewed_commit_range"),
    "independent_review_refs": ("current_head_sha", "reviewed_commit_range"),
}

TIMESTAMP_FIELDS_BY_SECTION = {
    "review_subject": ("generated_at",),
    "approved_worker_pod": ("observed_at",),
    "gpu_operator_device_plugin_status": ("observed_at",),
    "node_allocatable_gpu_proof": ("observed_at",),
    "runtime_smoke_artifact": ("executed_at",),
    "model_gpu_provenance": ("captured_at",),
    "command_transcript_digest_refs": ("captured_at",),
    "aggregate_ledger_refs": ("reviewed_at",),
    "independent_review_refs": ("authority_current_as_of", "reviewed_at"),
    "freshness_policy": (
        "generated_at",
        "oldest_runtime_observed_at",
        "newest_runtime_observed_at",
        "current_head_checked_at",
        "stale_after",
    ),
}

TEMPLATE_STATUSES = frozenset(
    {"template_required", "missing_real_evidence", "placeholder_non_evidence"}
)
PACKET_STATUSES = frozenset(
    {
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
        "current",
        "healthy",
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
MOCK_TOKENS = frozenset({"fake", "fixture", "mock", "sample", "stub"})
STALE_STATUS_VALUES = frozenset({"expired", "outdated", "stale", "stale_data"})
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "apikey",
        "auth_token",
        "authorization",
        "bearer",
        "bearer_token",
        "client_secret",
        "cookie",
        "credential",
        "credentials",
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
SECRET_SAFE_KEYS = frozenset({"contains_secret_values", "secret_scan_ref"})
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
    "PHASE-24 current-HEAD scheduling closure validation is local shape-only.",
    "A real scheduled approved worker pod must be captured from an approved "
    "cluster and bound to the current HEAD/range.",
    "GPU operator, NVIDIA device plugin, driver, and node allocatable "
    "nvidia.com/gpu proof must be reviewed from live cluster output.",
    "A non-mock runtime smoke must prove GPU execution with model and GPU "
    "provenance, reviewed command transcripts, and SHA-256 digests.",
    "Aggregate breakdown, BHS ledger, PR/check, and strict bhs-run refs must "
    "bind to the same current HEAD/range and remain fresh.",
    "Independent reviewer identity, authority, independence, separation, and "
    "no-self-review refs must be externally authenticated.",
    "This helper cannot claim production/live proof, official BHS movement, "
    "or BHS 100.",
)

REMAINING_BLOCKER_ACKS = (
    ("scheduled", "scheduled worker pod"),
    ("operator", "GPU operator/device plugin"),
    ("allocatable", "node allocatable GPU"),
    ("runtime smoke", "non-mock runtime smoke"),
    ("provenance", "model/GPU provenance"),
    ("transcript", "command transcripts/digests"),
    ("aggregate", "aggregate refs"),
    ("ledger", "ledger refs"),
    ("pr", "PR/check refs"),
    ("check", "PR/check refs"),
    ("independent review", "independent review"),
    ("official bhs", "official BHS nonclaiming boundary"),
)


@dataclass(frozen=True)
class GpuRuntimeCurrentHeadSchedulingClosureAcceptancePacketResult:
    """Structured fail-closed result for PHASE-24 current-HEAD closure."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    current_head_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    scheduled_worker_pod_ref: str
    runtime_smoke_ref: str
    model_provenance_ref: str
    strict_bhs_run_manifest_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    phase24_score_context: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_verifies_artifact_existence: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-24 current-HEAD scheduling closure packet contract."""

    return {
        "phase": PHASE_ID,
        "scope": "gpu_runtime_current_head_scheduling_closure_shape_validation",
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
        "requires_real_scheduled_approved_worker_pod": True,
        "requires_gpu_operator_device_plugin_status": True,
        "requires_node_allocatable_gpu_proof": True,
        "requires_non_mock_runtime_smoke": True,
        "requires_model_gpu_provenance": True,
        "requires_reviewed_command_transcripts_and_digests": True,
        "requires_current_head_and_range": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_review": True,
        "requires_fresh_runtime_and_review_refs": True,
        "rejects_templates_as_evidence": True,
        "rejects_placeholders": True,
        "rejects_stale_data": True,
        "rejects_mock_runtime_or_cpu_fallback": True,
        "rejects_secret_like_values": True,
        "rejects_official_bhs_or_bhs100_overclaims": True,
        "runs_kubernetes": False,
        "runs_runtime_smoke": False,
        "dereferences_artifacts": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "phase24_score_context": CURRENT_PHASE24_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_blockers()
        ),
    }


def gpu_runtime_current_head_scheduling_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Alias for callers that prefer non-phase-prefixed helper names."""

    return (
        phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_contract()
    )


def phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until real PHASE-24 closure evidence exists."""

    return list(BHS_100_BLOCKERS)


def gpu_runtime_current_head_scheduling_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return a fresh non-evidence PHASE-24 current-HEAD closure template."""

    return deepcopy(_TEMPLATE_PACKET)


def phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Alias for phase-prefixed callers."""

    return gpu_runtime_current_head_scheduling_closure_acceptance_packet_template()


def load_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template(
        payload
    )


def validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the PHASE-24 non-evidence template shape."""

    return _validate(payload, mode="template")


def validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-24 current-HEAD closure packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Compatibility alias for PHASE-24 current-HEAD closure validation."""

    return validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Return a compact nonclaiming summary for a supplied packet."""

    result = validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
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
        "current_head_closure_refs_complete": result[
            "current_head_closure_refs_complete"
        ],
        "current_head_sha": result["current_head_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "scheduled_worker_pod_ref": result["scheduled_worker_pod_ref"],
        "runtime_smoke_ref": result["runtime_smoke_ref"],
        "model_provenance_ref": result["model_provenance_ref"],
        "strict_bhs_run_manifest_ref": result["strict_bhs_run_manifest_ref"],
        "aggregate_breakdown_ref": result["aggregate_breakdown_ref"],
        "bhs_ledger_ref": result["bhs_ledger_ref"],
        "pr_ref": result["pr_ref"],
        "reviewer_id": result["reviewer_id"],
        "official_bhs_score": 0,
        "phase24_score_context": CURRENT_PHASE24_SCORE_CONTEXT,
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
            scope=f"phase24_gpu_runtime_current_head_scheduling_closure_{mode}",
            template_shape_valid=False,
            packet_shape_valid=False,
            refs_complete=False,
            missing=[],
            rejected=[
                "PHASE-24 current-HEAD scheduling closure packet must be an object"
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
        _validate_status(section, section_name, mode=mode, rejected=rejected)

    if mode == "packet":
        _validate_current_head_bindings(
            sections,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_refs_and_digests(payload, rejected=rejected)
        _validate_timestamps(sections, rejected=rejected)
        _validate_scheduled_worker(
            sections.get("approved_worker_pod", {}),
            rejected=rejected,
        )
        _validate_gpu_operator(
            sections.get("gpu_operator_device_plugin_status", {}),
            rejected=rejected,
        )
        _validate_node_allocatable(
            sections.get("node_allocatable_gpu_proof", {}),
            rejected=rejected,
        )
        _validate_runtime_smoke(
            sections.get("runtime_smoke_artifact", {}),
            rejected=rejected,
        )
        _validate_model_gpu_provenance(
            sections.get("model_gpu_provenance", {}),
            rejected=rejected,
        )
        _validate_command_transcripts(
            sections.get("command_transcript_digest_refs", {}),
            rejected=rejected,
        )
        _validate_strict_bhs_run(
            sections.get("strict_bhs_run_linkage", {}),
            scheduled_worker_ref=_text(
                _mapping(sections.get("approved_worker_pod")).get(
                    "reviewed_transcript_ref"
                )
            ),
            runtime_smoke_ref=_text(
                _mapping(sections.get("runtime_smoke_artifact")).get(
                    "smoke_artifact_ref"
                )
            ),
            rejected=rejected,
        )
        _validate_aggregate_ledger(
            sections.get("aggregate_ledger_refs", {}),
            rejected=rejected,
        )
        _validate_pr_check_refs(
            sections.get("pr_check_refs", {}),
            current_commit_sha=current_commit_sha,
            rejected=rejected,
        )
        _validate_independent_review(
            sections.get("independent_review_refs", {}),
            implementer_id=implementer_id,
            rejected=rejected,
        )
        _validate_freshness_policy(sections, rejected=rejected)
        _validate_claimability_guardrails(
            sections.get("claimability_guardrails", {}),
            rejected=rejected,
        )
        _reject_placeholders(payload, rejected=rejected)
        _reject_stale_status_values(payload, rejected=rejected)

    _validate_remaining_blockers(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_metadata(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase24_gpu_runtime_current_head_scheduling_closure_{mode}",
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        refs_complete=mode == "packet" and valid,
        missing=missing,
        rejected=rejected,
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "packet", missing=missing)
    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for templates")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif mode == "packet":
        if payload.get("template_only") is True:
            rejected.append(
                "PHASE-24 current-HEAD scheduling closure template must not be used as evidence"
            )
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("template_only") is not False:
            rejected.append("template_only must be false for supplied packets")
        if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
    else:
        rejected.append("validation mode must be template or packet")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") not in (True, False):
        rejected.append("template_only must be a boolean")

    blockers = payload.get("remaining_blockers")
    if not _string_list(blockers):
        rejected.append("remaining_blockers must list blockers before PHASE-24 closure")


def _validate_bhk(
    bhk: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not bhk:
        missing.append("brutal_honesty_kit")
        return
    if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match Brutal Honesty Kit")
    if bhk.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_status(
    section: Mapping[str, Any],
    section_name: str,
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if "status" not in section:
        return
    status = _text(section.get("status")).strip()
    if mode == "template":
        if status not in TEMPLATE_STATUSES:
            rejected.append(f"{section_name}.status must be a template status")
        return
    if mode == "packet" and status not in PACKET_STATUSES:
        rejected.append(f"{section_name}.status must be a nonclaiming packet status")


def _validate_current_head_bindings(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    for section_name, (head_field, range_field) in HEAD_RANGE_FIELDS_BY_SECTION.items():
        section = sections.get(section_name, {})
        head = _text(section.get(head_field)).strip()
        reviewed_range = _text(section.get(range_field)).strip()
        if not _is_git_sha(head):
            rejected.append(f"{section_name}.{head_field} must be a 40-char SHA")
        if current_commit_sha and head != current_commit_sha:
            rejected.append(f"{section_name}.{head_field} does not match current HEAD")
        if ".." not in reviewed_range:
            rejected.append(f"{section_name}.{range_field} must be a commit range")
        elif _range_head(reviewed_range) != head:
            rejected.append(f"{section_name}.{range_field} must end at current HEAD")
        if current_commit_range and reviewed_range != current_commit_range:
            rejected.append(
                f"{section_name}.{range_field} does not match reviewed range"
            )


def _validate_refs_and_digests(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        field = path.rsplit(".", maxsplit=1)[-1]
        if field.endswith("_sha256") or field == "normalized_response_sha256":
            if not _is_sha256(value):
                rejected.append(f"{path} must be SHA-256")
        if field.endswith("_ref"):
            if not isinstance(value, str) or not value.strip():
                rejected.append(f"{path} must be a non-empty ref")
                continue
            reason = _disallowed_ref_reason(value)
            if reason:
                rejected.append(f"{path} {reason}")
            elif not _has_ref_scheme(value):
                rejected.append(f"{path} must use an accepted evidence ref scheme")


def _validate_timestamps(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, fields in TIMESTAMP_FIELDS_BY_SECTION.items():
        section = sections.get(section_name, {})
        for field in fields:
            value = _text(section.get(field)).strip()
            if not value:
                rejected.append(f"{section_name}.{field} must be populated")
                continue
            if _parse_iso(value) is None:
                rejected.append(f"{section_name}.{field} must be ISO-8601")


def _validate_scheduled_worker(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in ("namespace", "pod_name", "node_name"):
        if _is_blank(section.get(field)):
            rejected.append(f"approved_worker_pod.{field} must be non-empty")
    _require_true(section, "approved_worker_pod", "approved_worker_pod", rejected)
    _require_true(section, "scheduled", "approved_worker_pod", rejected)
    _require_true(section, "ready", "approved_worker_pod", rejected)
    _require_int_at_least(
        section,
        "gpu_request_count",
        1,
        "approved_worker_pod",
        rejected=rejected,
    )
    _require_int_at_least(
        section,
        "gpu_limit_count",
        1,
        "approved_worker_pod",
        rejected=rejected,
    )
    restart_count = section.get("restart_count")
    if not isinstance(restart_count, int) or isinstance(restart_count, bool):
        rejected.append("approved_worker_pod.restart_count must be an integer")
    elif restart_count < 0:
        rejected.append("approved_worker_pod.restart_count must be non-negative")


def _validate_gpu_operator(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(
        section,
        "operator_ready",
        "gpu_operator_device_plugin_status",
        rejected,
    )
    _require_true(
        section,
        "device_plugin_ready",
        "gpu_operator_device_plugin_status",
        rejected,
    )
    _require_true(
        section,
        "driver_ready",
        "gpu_operator_device_plugin_status",
        rejected,
    )
    _require_int_at_least(
        section,
        "healthy_gpu_node_count",
        1,
        "gpu_operator_device_plugin_status",
        rejected=rejected,
    )


def _validate_node_allocatable(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("resource_name") != GPU_RESOURCE_NAME:
        rejected.append(f"node_allocatable_gpu_proof.resource_name must be {GPU_RESOURCE_NAME}")
    for field in ("requested_gpu_count", "allocatable_gpu_count", "capacity_gpu_count"):
        _require_int_at_least(
            section,
            field,
            1,
            "node_allocatable_gpu_proof",
            rejected=rejected,
        )
    requested = section.get("requested_gpu_count")
    allocatable = section.get("allocatable_gpu_count")
    capacity = section.get("capacity_gpu_count")
    if isinstance(requested, int) and isinstance(allocatable, int):
        if allocatable < requested:
            rejected.append(
                "node_allocatable_gpu_proof.allocatable_gpu_count must cover requested_gpu_count"
            )
    if isinstance(capacity, int) and isinstance(allocatable, int):
        if capacity < allocatable:
            rejected.append(
                "node_allocatable_gpu_proof.capacity_gpu_count must be >= allocatable_gpu_count"
            )
    _require_true(
        section,
        "allocatable_covers_request",
        "node_allocatable_gpu_proof",
        rejected,
    )
    _require_true(section, "no_cpu_fallback", "node_allocatable_gpu_proof", rejected)


def _validate_runtime_smoke(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("runtime_kind") != LOCAL_RUNTIME_KIND:
        rejected.append(f"runtime_smoke_artifact.runtime_kind must be {LOCAL_RUNTIME_KIND}")
    if _contains_mock_token(_text(section.get("provider_id"))):
        rejected.append("runtime_smoke_artifact.provider_id must not be mock/fake")
    if _contains_mock_token(_text(section.get("model_id"))):
        rejected.append("runtime_smoke_artifact.model_id must not be mock/fake/fixture")
    if section.get("exit_code") != 0:
        rejected.append("runtime_smoke_artifact.exit_code must be 0")
    _require_true(section, "non_mock_runtime", "runtime_smoke_artifact", rejected)
    _require_false(section, "mock_runtime", "runtime_smoke_artifact", rejected)
    _require_true(section, "live_request_executed", "runtime_smoke_artifact", rejected)
    _require_true(section, "gpu_execution_observed", "runtime_smoke_artifact", rejected)
    _require_false(section, "cpu_only", "runtime_smoke_artifact", rejected)


def _validate_model_gpu_provenance(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    model_id = _text(section.get("model_id")).strip()
    if not model_id:
        rejected.append("model_gpu_provenance.model_id must identify a model")
    if _contains_mock_token(model_id):
        rejected.append("model_gpu_provenance.model_id must not be mock/fake/fixture")
    _require_true(section, "approved_model", "model_gpu_provenance", rejected)
    _require_true(section, "approved_gpu_profile", "model_gpu_provenance", rejected)
    _require_true(section, "no_fixture_model_id", "model_gpu_provenance", rejected)


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(
        section,
        "command_digest_matches_artifacts",
        "command_transcript_digest_refs",
        rejected,
    )
    _require_true(
        section,
        "transcripts_redacted",
        "command_transcript_digest_refs",
        rejected,
    )


def _validate_strict_bhs_run(
    section: Mapping[str, Any],
    *,
    scheduled_worker_ref: str,
    runtime_smoke_ref: str,
    rejected: list[str],
) -> None:
    _require_true(section, "strict_mode", "strict_bhs_run_linkage", rejected)
    _require_true(
        section,
        "includes_gpu_scheduling_artifact",
        "strict_bhs_run_linkage",
        rejected,
    )
    _require_true(
        section,
        "includes_runtime_smoke_artifact",
        "strict_bhs_run_linkage",
        rejected,
    )
    if section.get("exit_code") != 1:
        rejected.append("strict_bhs_run_linkage.exit_code must remain blocked at 1")
    if section.get("phase24_score") != CURRENT_PHASE24_SCORE_CONTEXT:
        rejected.append(
            "strict_bhs_run_linkage.phase24_score must match current PHASE-24 score context"
        )
    if section.get("official_bhs_score") != 0:
        rejected.append("strict_bhs_run_linkage.official_bhs_score must be 0")
    if section.get("claimable_100") is not False:
        rejected.append("strict_bhs_run_linkage.claimable_100 must be false")
    refs = section.get("evidence_artifact_refs")
    if not isinstance(refs, list) or not refs:
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must be non-empty")
        return
    if not all(isinstance(item, str) and item.strip() for item in refs):
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must contain refs")
        return
    if scheduled_worker_ref and scheduled_worker_ref not in refs:
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must include the scheduled worker pod proof ref"
        )
    if runtime_smoke_ref and runtime_smoke_ref not in refs:
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must include the runtime smoke artifact ref"
        )


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(section, "refs_bind_current_commit", "aggregate_ledger_refs", rejected)


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    pr_ref = _text(section.get("pr_ref")).strip()
    if not pr_ref.startswith("https://github.com/"):
        rejected.append("pr_check_refs.pr_ref must be a GitHub PR URL")
    if current_commit_sha and section.get("head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.head_sha does not match current HEAD")
    _require_true(section, "checks_bind_current_commit", "pr_check_refs", rejected)
    _require_true(section, "required_checks_passed", "pr_check_refs", rejected)


def _validate_independent_review(
    section: Mapping[str, Any],
    *,
    implementer_id: str | None,
    rejected: list[str],
) -> None:
    _require_true(section, "independent", "independent_review_refs", rejected)
    _require_true(section, "no_self_review", "independent_review_refs", rejected)
    _require_true(
        section,
        "reviewer_accepts_shape_only",
        "independent_review_refs",
        rejected,
    )
    reviewer_id = _text(section.get("reviewer_id")).strip()
    packet_implementer_id = _text(section.get("implementer_id")).strip()
    if reviewer_id and packet_implementer_id and reviewer_id == packet_implementer_id:
        rejected.append(
            "independent_review_refs.reviewer_id must differ from implementer_id"
        )
    if implementer_id and reviewer_id == implementer_id:
        rejected.append("independent_review_refs.reviewer_id must not match current worker")


def _validate_freshness_policy(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    subject = sections.get("review_subject", {})
    policy = sections.get("freshness_policy", {})
    anchor = _parse_iso(_text(subject.get("generated_at"))) or _parse_iso(
        _text(policy.get("generated_at"))
    )
    if anchor is None:
        return

    artifact_hours = policy.get("max_artifact_age_hours")
    review_hours = policy.get("max_review_age_hours")
    if not isinstance(artifact_hours, int) or isinstance(artifact_hours, bool):
        rejected.append("freshness_policy.max_artifact_age_hours must be an integer")
        artifact_hours = 0
    elif not 1 <= artifact_hours <= 24:
        rejected.append("freshness_policy.max_artifact_age_hours must be between 1 and 24")
    if not isinstance(review_hours, int) or isinstance(review_hours, bool):
        rejected.append("freshness_policy.max_review_age_hours must be an integer")
        review_hours = 0
    elif not 1 <= review_hours <= 168:
        rejected.append("freshness_policy.max_review_age_hours must be between 1 and 168")
    _require_true(
        policy,
        "all_runtime_refs_within_window",
        "freshness_policy",
        rejected,
    )
    _require_true(
        policy,
        "all_review_refs_within_window",
        "freshness_policy",
        rejected,
    )

    stale_after = _parse_iso(_text(policy.get("stale_after")))
    if stale_after is not None and stale_after <= anchor:
        rejected.append("freshness_policy.stale_after must be after generated_at")

    oldest = _parse_iso(_text(policy.get("oldest_runtime_observed_at")))
    newest = _parse_iso(_text(policy.get("newest_runtime_observed_at")))
    if oldest is not None and newest is not None and newest < oldest:
        rejected.append(
            "freshness_policy.newest_runtime_observed_at must be >= oldest_runtime_observed_at"
        )
    if artifact_hours:
        _reject_if_older_than(
            oldest,
            anchor,
            hours=artifact_hours,
            path="freshness_policy.oldest_runtime_observed_at",
            rejected=rejected,
        )

    runtime_paths = (
        ("approved_worker_pod", "observed_at"),
        ("gpu_operator_device_plugin_status", "observed_at"),
        ("node_allocatable_gpu_proof", "observed_at"),
        ("runtime_smoke_artifact", "executed_at"),
        ("model_gpu_provenance", "captured_at"),
        ("command_transcript_digest_refs", "captured_at"),
    )
    review_paths = (
        ("aggregate_ledger_refs", "reviewed_at"),
        ("independent_review_refs", "authority_current_as_of"),
        ("independent_review_refs", "reviewed_at"),
        ("freshness_policy", "current_head_checked_at"),
    )
    if artifact_hours:
        for section_name, field in runtime_paths:
            observed = _parse_iso(_text(sections.get(section_name, {}).get(field)))
            _reject_if_older_than(
                observed,
                anchor,
                hours=artifact_hours,
                path=f"{section_name}.{field}",
                rejected=rejected,
            )
    if review_hours:
        for section_name, field in review_paths:
            observed = _parse_iso(_text(sections.get(section_name, {}).get(field)))
            _reject_if_older_than(
                observed,
                anchor,
                hours=review_hours,
                path=f"{section_name}.{field}",
                rejected=rejected,
            )


def _validate_claimability_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    if section.get("phase24_score_context") != CURRENT_PHASE24_SCORE_CONTEXT:
        rejected.append(
            "claimability_guardrails.phase24_score_context must match current PHASE-24 score context"
        )
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "phase24_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "helper_claims_scheduled_worker_pod_success",
        "helper_claims_gpu_operator_ready",
        "helper_claims_runtime_smoke_success",
        "helper_verifies_artifact_existence",
        "local_shape_validation_can_raise_official_bhs",
        "template_is_evidence",
        "independent_review_accepted",
        "real_runtime_evidence_accepted_by_official_bhs",
    ):
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")


def _validate_remaining_blockers(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    text = " ".join(_string_list(payload.get("remaining_blockers"))).casefold()
    for token, label in REMAINING_BLOCKER_ACKS:
        if token not in text:
            rejected.append(f"remaining_blockers must acknowledge {label}")


def _reject_placeholders(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        if _is_placeholder(value):
            rejected.append(f"{path} must not be a placeholder in supplied packet")


def _reject_stale_status_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_stale_status_values(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_stale_status_values(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif _text(value).strip().casefold() in STALE_STATUS_VALUES:
        rejected.append(f"{path} must not mark data stale or expired")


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
            _reject_recursive_overclaims(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in CLAIM_TEXT_MARKERS):
            rejected.append(f"{path} contains fake BHS 100 or claimable wording")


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
                or any(token in lowered for token in FORBIDDEN_SECRET_KEYS)
            ):
                rejected.append(f"{child_path} must not contain secret-like keys")
            _reject_secret_like_metadata(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_like_metadata(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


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


def _require_int_at_least(
    section: Mapping[str, Any],
    field: str,
    minimum: int,
    section_name: str,
    *,
    rejected: list[str],
) -> None:
    value = section.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        rejected.append(f"{section_name}.{field} must be an integer")
    elif value < minimum:
        rejected.append(f"{section_name}.{field} must be at least {minimum}")


def _reject_if_older_than(
    observed: datetime | None,
    anchor: datetime,
    *,
    hours: int,
    path: str,
    rejected: list[str],
) -> None:
    if observed is None:
        return
    if observed > anchor + timedelta(minutes=5):
        rejected.append(f"{path} must not be after generated_at")
    if anchor - observed > timedelta(hours=hours):
        rejected.append(f"{path} is stale for the configured freshness window")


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


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{prefix}.{field}")


def _has_ref_scheme(value: str) -> bool:
    parsed = urlparse(value)
    if parsed.scheme in {
        "aggregate",
        "artifact",
        "branch",
        "checks",
        "evidence",
        "gh",
        "https",
        "ledger",
        "pr",
        "review",
    }:
        return True
    return value.startswith("docs/") or value.startswith("out/")


def _disallowed_ref_reason(value: str) -> str:
    lowered = value.strip().casefold()
    if not lowered:
        return ""
    if _is_placeholder(value):
        return "must not contain placeholders"
    if ".template." in lowered or "evidence-templates" in lowered:
        return "must not reference a template"
    if lowered.startswith("file://"):
        return "must not use local file refs"
    if any(marker in lowered for marker in ("localhost", "127.0.0.1", "::1")):
        return "must not use localhost-only refs"
    if _contains_mock_token(value):
        return "must not reference mock, fixture, sample, stub, or fake proof"
    return ""


def _contains_mock_token(value: str) -> bool:
    normalized = value.strip().casefold()
    normalized = normalized.replace("non-mock", "nonruntime").replace(
        "non_mock",
        "nonruntime",
    )
    tokens = {token for token in re.split(r"[^a-z0-9]+", normalized) if token}
    return bool(tokens & MOCK_TOKENS)


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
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




def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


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
        "helper_claims_gpu_operator_ready",
        "helper_claims_runtime_smoke_success",
        "helper_claims_scheduled_worker_pod_success",
        "independent_review_accepted",
        "local_shape_validation_can_raise_official_bhs",
        "phase24_bhs_100_claimed",
        "production_live_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "real_runtime_evidence_accepted_by_official_bhs",
        "score_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "official_bhs_score_claimed",
        "official_score",
        "phase24_score",
        "production_live_score",
    }


def _walk(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{prefix}.{key}" if prefix else str(key)
            items.extend(_walk(child, child_path))
        return items
    if isinstance(value, list):
        for index, child in enumerate(value):
            items.extend(_walk(child, f"{prefix}[{index}]"))
        return items
    items.append((prefix, value))
    return items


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
    worker = _mapping(payload.get("approved_worker_pod"))
    runtime = _mapping(payload.get("runtime_smoke_artifact"))
    provenance = _mapping(payload.get("model_gpu_provenance"))
    strict = _mapping(payload.get("strict_bhs_run_linkage"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    review = _mapping(payload.get("independent_review_refs"))
    return GpuRuntimeCurrentHeadSchedulingClosureAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(TEMPLATE_SCHEMA_VERSION),
        packet_schema_version=(PACKET_SCHEMA_VERSION),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        current_head_closure_refs_complete=refs_complete,
        current_head_sha=_text(subject.get("current_head_sha")),
        reviewed_commit_range=_text(subject.get("reviewed_commit_range")),
        scheduled_worker_pod_ref=_text(worker.get("reviewed_transcript_ref")),
        runtime_smoke_ref=_text(runtime.get("smoke_artifact_ref")),
        model_provenance_ref=_text(provenance.get("model_provenance_ref")),
        strict_bhs_run_manifest_ref=_text(strict.get("manifest_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_id=_text(review.get("reviewer_id")),
        official_bhs_score=0,
        phase24_score_context=(CURRENT_PHASE24_SCORE_CONTEXT),
        claimable_100=False,
        claimable_bhs_100=False,
        helper_verifies_artifact_existence=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This PHASE-24 current-HEAD GPU scheduling closure packet is a "
        "template only. It is not GPU scheduling proof, runtime smoke proof, "
        "independent review, official score proof, or BHS 100 proof."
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
        "binding_status": "template_required",
    },
    "approved_worker_pod": {
        "status": "template_required",
        "namespace": "<approved-namespace>",
        "pod_name": "<scheduled-worker-pod-name>",
        "pod_uid_ref": "<scheduled-worker-pod-uid-ref>",
        "pod_uid_sha256": "<sha256-of-scheduled-worker-pod-uid>",
        "workload_ref": "<worker-workload-ref>",
        "workload_sha256": "<sha256-of-worker-workload>",
        "service_account_ref": "<worker-service-account-ref>",
        "service_account_sha256": "<sha256-of-worker-service-account>",
        "scheduler_event_ref": "<scheduler-event-ref>",
        "scheduler_event_sha256": "<sha256-of-scheduler-event>",
        "node_name": "<scheduled-gpu-node-name>",
        "node_name_ref": "<scheduled-gpu-node-name-ref>",
        "node_name_sha256": "<sha256-of-scheduled-gpu-node-name>",
        "gpu_request_count": 1,
        "gpu_limit_count": 1,
        "approved_worker_pod": True,
        "scheduled": True,
        "ready": True,
        "restart_count": 0,
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "observed_at": "<iso-8601-timestamp>",
        "reviewed_transcript_ref": "<reviewed-worker-pod-transcript-ref>",
        "reviewed_transcript_sha256": "<sha256-of-reviewed-worker-pod-transcript>",
    },
    "gpu_operator_device_plugin_status": {
        "status": "template_required",
        "gpu_operator_status_ref": "<gpu-operator-status-ref>",
        "gpu_operator_status_sha256": "<sha256-of-gpu-operator-status>",
        "device_plugin_daemonset_ref": "<device-plugin-daemonset-ref>",
        "device_plugin_daemonset_sha256": "<sha256-of-device-plugin-daemonset>",
        "device_plugin_pods_ref": "<device-plugin-pods-ref>",
        "device_plugin_pods_sha256": "<sha256-of-device-plugin-pods>",
        "driver_status_ref": "<gpu-driver-status-ref>",
        "driver_status_sha256": "<sha256-of-gpu-driver-status>",
        "nvidia_smi_ref": "<nvidia-smi-ref>",
        "nvidia_smi_sha256": "<sha256-of-nvidia-smi>",
        "operator_ready": True,
        "device_plugin_ready": True,
        "driver_ready": True,
        "healthy_gpu_node_count": 1,
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "observed_at": "<iso-8601-timestamp>",
    },
    "node_allocatable_gpu_proof": {
        "status": "template_required",
        "node_allocatable_ref": "<node-allocatable-gpu-ref>",
        "node_allocatable_sha256": "<sha256-of-node-allocatable-gpu>",
        "node_capacity_ref": "<node-capacity-gpu-ref>",
        "node_capacity_sha256": "<sha256-of-node-capacity-gpu>",
        "kubelet_describe_ref": "<kubelet-describe-ref>",
        "kubelet_describe_sha256": "<sha256-of-kubelet-describe>",
        "approved_node_pool_ref": "<approved-node-pool-ref>",
        "approved_node_pool_sha256": "<sha256-of-approved-node-pool>",
        "resource_name": GPU_RESOURCE_NAME,
        "requested_gpu_count": 1,
        "allocatable_gpu_count": 1,
        "capacity_gpu_count": 1,
        "allocatable_covers_request": True,
        "no_cpu_fallback": True,
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "observed_at": "<iso-8601-timestamp>",
    },
    "runtime_smoke_artifact": {
        "status": "template_required",
        "runtime_kind": LOCAL_RUNTIME_KIND,
        "provider_id": "<approved-non-mock-runtime-provider>",
        "endpoint_identity_ref": "<runtime-endpoint-identity-ref>",
        "endpoint_identity_sha256": "<sha256-of-runtime-endpoint-identity>",
        "smoke_artifact_ref": "<non-mock-gpu-runtime-smoke-ref>",
        "smoke_artifact_sha256": "<sha256-of-non-mock-gpu-runtime-smoke>",
        "request_artifact_ref": "<redacted-runtime-smoke-request-ref>",
        "request_artifact_sha256": "<sha256-of-runtime-smoke-request>",
        "response_artifact_ref": "<redacted-runtime-smoke-response-ref>",
        "response_artifact_sha256": "<sha256-of-runtime-smoke-response>",
        "normalized_response_sha256": "<sha256-of-normalized-response>",
        "runtime_version_ref": "<runtime-version-ref>",
        "runtime_version_sha256": "<sha256-of-runtime-version>",
        "model_id": "<approved-non-mock-model-id>",
        "exit_code": 0,
        "non_mock_runtime": True,
        "mock_runtime": False,
        "live_request_executed": True,
        "gpu_execution_observed": True,
        "cpu_only": False,
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "executed_at": "<iso-8601-timestamp>",
    },
    "model_gpu_provenance": {
        "status": "template_required",
        "model_id": "<approved-non-mock-model-id>",
        "model_identity_ref": "<model-identity-ref>",
        "model_identity_sha256": "<sha256-of-model-identity>",
        "model_provenance_ref": "<model-provenance-ref>",
        "model_provenance_sha256": "<sha256-of-model-provenance>",
        "model_digest_ref": "<model-digest-ref>",
        "model_digest_sha256": "<sha256-of-model-digest>",
        "model_license_ref": "<model-license-ref>",
        "model_license_sha256": "<sha256-of-model-license>",
        "gpu_inventory_ref": "<gpu-inventory-ref>",
        "gpu_inventory_sha256": "<sha256-of-gpu-inventory>",
        "gpu_profile_ref": "<gpu-profile-ref>",
        "gpu_profile_sha256": "<sha256-of-gpu-profile>",
        "gpu_driver_runtime_ref": "<gpu-driver-runtime-ref>",
        "gpu_driver_runtime_sha256": "<sha256-of-gpu-driver-runtime>",
        "cuda_runtime_ref": "<cuda-runtime-ref>",
        "cuda_runtime_sha256": "<sha256-of-cuda-runtime>",
        "approved_model": True,
        "approved_gpu_profile": True,
        "no_fixture_model_id": True,
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
    },
    "command_transcript_digest_refs": {
        "status": "template_required",
        "scheduling_command_ref": "<scheduling-command-ref>",
        "scheduling_command_sha256": "<sha256-of-scheduling-command>",
        "scheduling_transcript_ref": "<redacted-scheduling-transcript-ref>",
        "scheduling_transcript_sha256": "<sha256-of-scheduling-transcript>",
        "gpu_status_command_ref": "<gpu-status-command-ref>",
        "gpu_status_command_sha256": "<sha256-of-gpu-status-command>",
        "gpu_status_transcript_ref": "<redacted-gpu-status-transcript-ref>",
        "gpu_status_transcript_sha256": "<sha256-of-gpu-status-transcript>",
        "runtime_smoke_command_ref": "<runtime-smoke-command-ref>",
        "runtime_smoke_command_sha256": "<sha256-of-runtime-smoke-command>",
        "runtime_smoke_transcript_ref": "<redacted-runtime-smoke-transcript-ref>",
        "runtime_smoke_transcript_sha256": "<sha256-of-runtime-smoke-transcript>",
        "digest_manifest_ref": "<command-digest-manifest-ref>",
        "digest_manifest_sha256": "<sha256-of-command-digest-manifest>",
        "redaction_review_ref": "<command-redaction-review-ref>",
        "redaction_review_sha256": "<sha256-of-command-redaction-review>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "command_digest_matches_artifacts": True,
        "transcripts_redacted": True,
    },
    "strict_bhs_run_linkage": {
        "status": "template_required",
        "strict_mode": True,
        "manifest_ref": "<strict-bhs-run-manifest-ref>",
        "manifest_sha256": "<sha256-of-strict-bhs-run-manifest>",
        "result_ref": "<strict-bhs-run-result-ref>",
        "result_sha256": "<sha256-of-strict-bhs-run-result>",
        "command_ref": "<strict-bhs-run-command-ref>",
        "command_sha256": "<sha256-of-strict-bhs-run-command>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "evidence_artifact_refs": [
            "<reviewed-worker-pod-transcript-ref>",
            "<non-mock-gpu-runtime-smoke-ref>",
        ],
        "includes_gpu_scheduling_artifact": True,
        "includes_runtime_smoke_artifact": True,
        "exit_code": 1,
        "phase24_score": CURRENT_PHASE24_SCORE_CONTEXT,
        "official_bhs_score": 0,
        "claimable_100": False,
    },
    "aggregate_ledger_refs": {
        "status": "template_required",
        "aggregate_breakdown_ref": "<aggregate-breakdown-ref>",
        "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
        "aggregate_review_ref": "<aggregate-review-ref>",
        "aggregate_review_sha256": "<sha256-of-aggregate-review>",
        "bhs_ledger_ref": "<bhs-ledger-ref>",
        "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
        "ledger_delta_ref": "<ledger-delta-ref>",
        "ledger_delta_sha256": "<sha256-of-ledger-delta>",
        "refs_bind_current_commit": True,
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "reviewed_at": "<iso-8601-timestamp>",
    },
    "pr_check_refs": {
        "status": "template_required",
        "pr_ref": "<github-pr-ref>",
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
    "independent_review_refs": {
        "status": "template_required",
        "reviewer_id": "<independent-reviewer-id>",
        "reviewer_identity_ref": "<reviewer-identity-ref>",
        "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
        "reviewer_authority_ref": "<reviewer-authority-ref>",
        "reviewer_authority_sha256": "<sha256-of-reviewer-authority>",
        "reviewer_independence_ref": "<reviewer-independence-ref>",
        "reviewer_independence_sha256": "<sha256-of-reviewer-independence>",
        "reviewer_separation_ref": "<reviewer-separation-ref>",
        "reviewer_separation_sha256": "<sha256-of-reviewer-separation>",
        "authority_current_as_of": "<iso-8601-timestamp>",
        "reviewed_at": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "implementer_id": "<implementer-id>",
        "independent": True,
        "no_self_review": True,
        "reviewer_accepts_shape_only": True,
    },
    "freshness_policy": {
        "generated_at": "<iso-8601-timestamp>",
        "max_artifact_age_hours": 24,
        "max_review_age_hours": 72,
        "oldest_runtime_observed_at": "<iso-8601-timestamp>",
        "newest_runtime_observed_at": "<iso-8601-timestamp>",
        "current_head_checked_at": "<iso-8601-timestamp>",
        "stale_after": "<iso-8601-timestamp>",
        "all_runtime_refs_within_window": True,
        "all_review_refs_within_window": True,
    },
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "phase24_score_context": CURRENT_PHASE24_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase24_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_claims_scheduled_worker_pod_success": False,
        "helper_claims_gpu_operator_ready": False,
        "helper_claims_runtime_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "independent_review_accepted": False,
        "real_runtime_evidence_accepted_by_official_bhs": False,
    },
    "remaining_blockers": [
        "scheduled worker pod refs require external acceptance",
        "GPU operator/device plugin and node allocatable GPU refs require external acceptance",
        "non-mock runtime smoke and model/GPU provenance require external acceptance",
        "command transcripts/digests require external acceptance",
        "aggregate and ledger refs require external acceptance",
        "PR/check refs require external acceptance",
        "independent review refs require external authentication",
        "official BHS remains nonclaiming until the official path accepts real evidence",
    ],
}
