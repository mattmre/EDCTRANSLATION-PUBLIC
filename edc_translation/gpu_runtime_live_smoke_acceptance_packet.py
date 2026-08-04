"""PHASE-24 GPU/runtime live-smoke acceptance packet validation.

This helper validates a local JSON shape for GPU scheduling, GPU readiness,
runtime smoke, and provenance evidence. It does not contact Kubernetes, inspect
GPU hardware, dereference artifacts, authenticate reviewers, verify digests
against files, or raise official BHS.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-24"
TEMPLATE_ARTIFACT_TYPE = "phase24_gpu_runtime_live_smoke_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase24_gpu_runtime_live_smoke_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase24.gpu_runtime_live_smoke_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase24.gpu_runtime_live_smoke_acceptance_packet.v1"

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_acceptance_shape_only"
GPU_RESOURCE_NAME = "nvidia.com/gpu"
LOCAL_RUNTIME_KIND = "local_openai_compatible_gpu"
ACCEPTED_REVIEW_STATUSES = frozenset(
    {
        "external_review_pending",
        "reviewed_local_acceptance_shape_only",
        "reviewed_with_blockers",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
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
        "score100",
        "score_100",
        "validated",
    }
)
MOCK_TOKENS = ("fixture", "fake", "mock", "sample")

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "scheduled_worker_pod_refs",
    "gpu_operator_device_plugin_refs",
    "node_allocatable_gpu_refs",
    "runtime_smoke_refs",
    "model_gpu_provenance_refs",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "strict_bhs_run_linkage",
    "pr_check_refs",
    "independent_review_refs",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_commit_sha",
    "reviewed_commit_range",
    "generated_at",
    "acceptance_scope",
)
REQUIRED_SCHEDULED_WORKER_FIELDS = (
    "worker_pod_ref",
    "worker_pod_sha256",
    "namespace",
    "pod_name",
    "workload_ref",
    "workload_sha256",
    "scheduling_event_ref",
    "scheduling_event_sha256",
    "node_name_ref",
    "node_name_sha256",
    "approved_worker_pod",
    "scheduled",
    "ready",
    "restart_count",
)
REQUIRED_GPU_OPERATOR_FIELDS = (
    "gpu_operator_status_ref",
    "gpu_operator_status_sha256",
    "device_plugin_daemonset_ref",
    "device_plugin_daemonset_sha256",
    "driver_status_ref",
    "driver_status_sha256",
    "operator_ready",
    "device_plugin_ready",
    "driver_ready",
    "healthy_gpu_node_count",
)
REQUIRED_NODE_ALLOCATABLE_FIELDS = (
    "node_allocatable_ref",
    "node_allocatable_sha256",
    "kubelet_capacity_ref",
    "kubelet_capacity_sha256",
    "approved_node_pool_ref",
    "approved_node_pool_sha256",
    "resource_name",
    "requested_gpu_count",
    "allocatable_gpu_count",
    "allocatable_matches_request",
    "no_cpu_fallback",
)
REQUIRED_RUNTIME_SMOKE_FIELDS = (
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
    "exit_code",
    "non_mock_runtime",
    "mock_runtime",
    "live_request_executed",
    "gpu_execution_observed",
    "cpu_only",
)
REQUIRED_PROVENANCE_FIELDS = (
    "model_id",
    "model_identity_ref",
    "model_identity_sha256",
    "model_provenance_ref",
    "model_provenance_sha256",
    "model_license_ref",
    "model_license_sha256",
    "gpu_inventory_ref",
    "gpu_inventory_sha256",
    "gpu_profile_ref",
    "gpu_profile_sha256",
    "gpu_driver_runtime_ref",
    "gpu_driver_runtime_sha256",
    "approved_model",
    "approved_gpu_profile",
    "no_fixture_model_id",
)
REQUIRED_COMMAND_FIELDS = (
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
    "captured_at",
    "exit_code",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_review_ref",
    "aggregate_review_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_delta_ref",
    "ledger_delta_sha256",
    "refs_bind_current_commit",
    "current_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_BHS_RUN_FIELDS = (
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "command_ref",
    "command_sha256",
    "exit_code",
    "claimable_100",
    "current_commit_sha",
    "reviewed_commit_range",
    "evidence_artifact_refs",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "pr_review_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "branch_policy_ref",
    "branch_policy_sha256",
    "bhk_gate_check_ref",
    "bhk_gate_check_sha256",
)
REQUIRED_REVIEW_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "authority_scope",
    "reviewed_at",
    "review_status",
    "independent",
    "no_self_review",
    "implementer_id",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_or_live_bhs_claimed",
    "phase24_bhs_100_claimed",
    "helper_claims_runtime_smoke_success",
    "helper_verifies_artifact_existence",
    "template_is_evidence",
    "local_shape_validation_can_raise_official_bhs",
    "official_score_authority_attached",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "scheduled_worker_pod_refs": REQUIRED_SCHEDULED_WORKER_FIELDS,
    "gpu_operator_device_plugin_refs": REQUIRED_GPU_OPERATOR_FIELDS,
    "node_allocatable_gpu_refs": REQUIRED_NODE_ALLOCATABLE_FIELDS,
    "runtime_smoke_refs": REQUIRED_RUNTIME_SMOKE_FIELDS,
    "model_gpu_provenance_refs": REQUIRED_PROVENANCE_FIELDS,
    "command_transcripts_digests": REQUIRED_COMMAND_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "strict_bhs_run_linkage": REQUIRED_BHS_RUN_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "independent_review_refs": REQUIRED_REVIEW_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

REF_FIELDS_BY_SECTION = {
    "scheduled_worker_pod_refs": (
        "worker_pod_ref",
        "workload_ref",
        "scheduling_event_ref",
        "node_name_ref",
    ),
    "gpu_operator_device_plugin_refs": (
        "gpu_operator_status_ref",
        "device_plugin_daemonset_ref",
        "driver_status_ref",
    ),
    "node_allocatable_gpu_refs": (
        "node_allocatable_ref",
        "kubelet_capacity_ref",
        "approved_node_pool_ref",
    ),
    "runtime_smoke_refs": (
        "endpoint_identity_ref",
        "smoke_artifact_ref",
        "request_artifact_ref",
        "response_artifact_ref",
        "runtime_version_ref",
    ),
    "model_gpu_provenance_refs": (
        "model_identity_ref",
        "model_provenance_ref",
        "model_license_ref",
        "gpu_inventory_ref",
        "gpu_profile_ref",
        "gpu_driver_runtime_ref",
    ),
    "command_transcripts_digests": (
        "scheduling_command_ref",
        "scheduling_transcript_ref",
        "gpu_status_command_ref",
        "gpu_status_transcript_ref",
        "runtime_smoke_command_ref",
        "runtime_smoke_transcript_ref",
    ),
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_review_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
    ),
    "strict_bhs_run_linkage": ("manifest_ref", "command_ref"),
    "pr_check_refs": (
        "pr_ref",
        "pr_review_ref",
        "hosted_ci_check_ref",
        "branch_policy_ref",
        "bhk_gate_check_ref",
    ),
    "independent_review_refs": (
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "reviewer_separation_ref",
    ),
}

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
        "cookie",
        "credential",
        "credentials",
        "id_token",
        "password",
        "private_key",
        "raw_secret",
        "refresh_token",
        "secret_key",
        "secret_value",
        "token",
    }
)
SECRET_VALUE_MARKERS = (
    "-----begin private key-----",
    "authorization: bearer ",
    "password=",
    "api_key=",
    "client_secret=",
    "token=",
)

BHS_100_BLOCKERS = (
    "PHASE-24 GPU/runtime scheduling acceptance is local shape-only.",
    "Real reviewed worker pod scheduling, GPU operator/device-plugin status, "
    "node allocatable GPU proof, runtime smoke, and provenance artifacts are "
    "required before official score movement.",
    "Strict bhs-run, aggregate, ledger, PR/check, and independent review refs "
    "must be accepted by the official BHS path before BHS 100 is claimable.",
)


@dataclass(frozen=True)
class GpuRuntimeLiveSmokeAcceptancePacketResult:
    """Structured PHASE-24 GPU/runtime scheduling acceptance result."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    acceptance_refs_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    worker_pod_ref: str
    runtime_smoke_ref: str
    model_provenance_ref: str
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
    blockers: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def gpu_runtime_live_smoke_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-24 packet contract."""

    return {
        "phase": PHASE_ID,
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
        "accepted_packet_evidence_status": PACKET_EVIDENCE_STATUS,
        "requires_scheduled_approved_worker_pod": True,
        "requires_gpu_operator_device_plugin_status": True,
        "requires_node_allocatable_gpu_proof": True,
        "requires_non_mock_runtime_smoke": True,
        "requires_model_gpu_provenance": True,
        "requires_command_transcripts_and_digests": True,
        "requires_current_head_and_range": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_review": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_fake_passed_approved_score100_claimable_language": True,
        "rejects_production_live_official_bhs_claims": True,
        "rejects_mock_runtime_smoke": True,
        "rejects_cpu_only_or_unscheduled_gpu_proof": True,
        "rejects_invalid_digests": True,
        "rejects_stale_commit_or_range": True,
        "rejects_secret_like_keys": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase24_gpu_runtime_live_smoke_acceptance_packet_contract() -> dict[str, Any]:
    """Compatibility alias for the PHASE-24 contract."""

    return gpu_runtime_live_smoke_acceptance_packet_contract()


def phase24_gpu_runtime_live_smoke_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local shape validation."""

    return list(BHS_100_BLOCKERS)


def load_gpu_runtime_live_smoke_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_gpu_runtime_live_smoke_acceptance_packet_template(payload)


def validate_gpu_runtime_live_smoke_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the PHASE-24 non-evidence template shape."""

    return _validate(payload, mode="template")


def validate_gpu_runtime_live_smoke_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-24 acceptance packet shape.

    A valid result proves only local structure. It does not prove the GPU smoke
    happened, authenticate references, or make BHS claimable.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def gpu_runtime_live_smoke_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Return a compact nonclaiming packet summary."""

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_local_acceptance_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "acceptance_refs_complete": result["acceptance_refs_complete"],
        "reviewed_commit_sha": result["reviewed_commit_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "reviewer_id": result["reviewer_id"],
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
            scope=f"phase24_gpu_runtime_live_smoke_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            acceptance_refs_complete=False,
            missing=[],
            rejected=[
                "PHASE-24 GPU/runtime live-smoke acceptance packet must be a JSON object"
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

    _validate_review_subject(
        sections.get("review_subject", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_scheduled_worker(
        sections.get("scheduled_worker_pod_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_gpu_operator(
        sections.get("gpu_operator_device_plugin_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_node_allocatable(
        sections.get("node_allocatable_gpu_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_runtime_smoke(
        sections.get("runtime_smoke_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_model_gpu_provenance(
        sections.get("model_gpu_provenance_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_command_transcripts(
        sections.get("command_transcripts_digests", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_aggregate_ledger(
        sections.get("aggregate_ledger_refs", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_strict_bhs_run(
        sections.get("strict_bhs_run_linkage", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_pr_check_refs(
        sections.get("pr_check_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_independent_review(
        sections.get("independent_review_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_claimability_guardrails(
        sections.get("claimability_guardrails", {}),
        rejected=rejected,
    )

    if mode == "packet":
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_template_refs(payload, rejected=rejected)
        _reject_mock_or_cpu_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase24_gpu_runtime_live_smoke_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=packet_shape_valid,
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
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "artifact", missing=missing)

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for templates")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        return

    if payload.get("template_only") is True or payload.get(
        "artifact_type"
    ) == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "GPU/runtime live-smoke acceptance packet template must not be used as evidence"
        )
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")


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


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _require_commit_binding(
        section,
        section_name="review_subject",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_scheduled_worker(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("scheduled_worker_pod_refs", section, rejected=rejected)
    _require_true(section, "approved_worker_pod", "scheduled_worker_pod_refs", rejected)
    _require_true(section, "scheduled", "scheduled_worker_pod_refs", rejected)
    _require_true(section, "ready", "scheduled_worker_pod_refs", rejected)
    restart_count = section.get("restart_count")
    if not isinstance(restart_count, int) or isinstance(restart_count, bool):
        rejected.append("scheduled_worker_pod_refs.restart_count must be an integer")
    elif restart_count < 0:
        rejected.append("scheduled_worker_pod_refs.restart_count must be non-negative")


def _validate_gpu_operator(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields(
        "gpu_operator_device_plugin_refs",
        section,
        rejected=rejected,
    )
    _require_true(
        section,
        "operator_ready",
        "gpu_operator_device_plugin_refs",
        rejected,
    )
    _require_true(
        section,
        "device_plugin_ready",
        "gpu_operator_device_plugin_refs",
        rejected,
    )
    _require_true(section, "driver_ready", "gpu_operator_device_plugin_refs", rejected)
    healthy_count = section.get("healthy_gpu_node_count")
    if not isinstance(healthy_count, int) or isinstance(healthy_count, bool):
        rejected.append(
            "gpu_operator_device_plugin_refs.healthy_gpu_node_count must be an integer"
        )
    elif healthy_count < 1:
        rejected.append(
            "gpu_operator_device_plugin_refs.healthy_gpu_node_count must be at least 1"
        )


def _validate_node_allocatable(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("node_allocatable_gpu_refs", section, rejected=rejected)
    if section.get("resource_name") != GPU_RESOURCE_NAME:
        rejected.append(f"node_allocatable_gpu_refs.resource_name must be {GPU_RESOURCE_NAME}")
    for field in ("requested_gpu_count", "allocatable_gpu_count"):
        count = section.get(field)
        if not isinstance(count, int) or isinstance(count, bool):
            rejected.append(f"node_allocatable_gpu_refs.{field} must be an integer")
        elif count < 1:
            rejected.append(f"node_allocatable_gpu_refs.{field} must be at least 1")
    _require_true(
        section,
        "allocatable_matches_request",
        "node_allocatable_gpu_refs",
        rejected,
    )
    _require_true(section, "no_cpu_fallback", "node_allocatable_gpu_refs", rejected)


def _validate_runtime_smoke(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("runtime_smoke_refs", section, rejected=rejected)
    if section.get("runtime_kind") != LOCAL_RUNTIME_KIND:
        rejected.append(f"runtime_smoke_refs.runtime_kind must be {LOCAL_RUNTIME_KIND}")
    provider_id = str(section.get("provider_id", "")).casefold()
    if any(token in provider_id for token in MOCK_TOKENS):
        rejected.append("runtime_smoke_refs.provider_id must not be mock or fixture")
    if section.get("exit_code") != 0:
        rejected.append("runtime_smoke_refs.exit_code must be 0")
    _require_true(section, "non_mock_runtime", "runtime_smoke_refs", rejected)
    _require_false(section, "mock_runtime", "runtime_smoke_refs", rejected)
    _require_true(section, "live_request_executed", "runtime_smoke_refs", rejected)
    _require_true(section, "gpu_execution_observed", "runtime_smoke_refs", rejected)
    _require_false(section, "cpu_only", "runtime_smoke_refs", rejected)


def _validate_model_gpu_provenance(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("model_gpu_provenance_refs", section, rejected=rejected)
    model_id = str(section.get("model_id", "")).casefold()
    if not model_id:
        rejected.append("model_gpu_provenance_refs.model_id must identify a model")
    if any(token in model_id for token in MOCK_TOKENS):
        rejected.append(
            "model_gpu_provenance_refs.model_id must not be a mock or fixture model"
        )
    _require_true(section, "approved_model", "model_gpu_provenance_refs", rejected)
    _require_true(
        section,
        "approved_gpu_profile",
        "model_gpu_provenance_refs",
        rejected,
    )
    _require_true(section, "no_fixture_model_id", "model_gpu_provenance_refs", rejected)


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("command_transcripts_digests", section, rejected=rejected)
    if section.get("exit_code") != 0:
        rejected.append("command_transcripts_digests.exit_code must be 0")
    if not str(section.get("captured_at", "")).strip():
        rejected.append("command_transcripts_digests.captured_at must be populated")


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("aggregate_ledger_refs", section, rejected=rejected)
    _require_true(section, "refs_bind_current_commit", "aggregate_ledger_refs", rejected)
    _require_commit_binding(
        section,
        section_name="aggregate_ledger_refs",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_strict_bhs_run(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("strict_bhs_run_linkage", section, rejected=rejected)
    _require_true(section, "strict_mode", "strict_bhs_run_linkage", rejected)
    if section.get("claimable_100") is not False:
        rejected.append("strict_bhs_run_linkage.claimable_100 must be false")
    _require_commit_binding(
        section,
        section_name="strict_bhs_run_linkage",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    refs = section.get("evidence_artifact_refs")
    if not isinstance(refs, list) or not refs:
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must be non-empty")
    elif not all(isinstance(item, str) and item.strip() for item in refs):
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must contain only refs"
        )


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("pr_check_refs", section, rejected=rejected)
    pr_ref = str(section.get("pr_ref", "")).strip()
    if not pr_ref.startswith("https://github.com/"):
        rejected.append("pr_check_refs.pr_ref must be a GitHub PR URL")


def _validate_independent_review(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_ref_fields("independent_review_refs", section, rejected=rejected)
    if section.get("review_status") not in ACCEPTED_REVIEW_STATUSES:
        rejected.append(
            "independent_review_refs.review_status must be an accepted nonclaiming review status"
        )
    _require_true(section, "independent", "independent_review_refs", rejected)
    _require_true(section, "no_self_review", "independent_review_refs", rejected)
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    implementer_id = str(section.get("implementer_id", "")).strip()
    if reviewer_id and implementer_id and reviewer_id == implementer_id:
        rejected.append("independent_review_refs.reviewer_id must differ from implementer_id")


def _validate_claimability_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_bhs_claimed",
        "phase24_bhs_100_claimed",
        "helper_claims_runtime_smoke_success",
        "helper_verifies_artifact_existence",
        "template_is_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "official_score_authority_attached",
    ):
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")


def _require_commit_binding(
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
        rejected.append(
            f"{section_name}.reviewed_commit_range does not match reviewed range"
        )
    if not _is_commit_sha(str(section.get("current_commit_sha", ""))):
        rejected.append(f"{section_name}.current_commit_sha must be a 40-char SHA")
    reviewed_range = str(section.get("reviewed_commit_range", ""))
    if ".." not in reviewed_range:
        rejected.append(f"{section_name}.reviewed_commit_range must be a commit range")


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


def _validate_ref_fields(
    section_name: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in REF_FIELDS_BY_SECTION.get(section_name, ()):
        value = section.get(field)
        if not isinstance(value, str) or not value.strip():
            rejected.append(f"{section_name}.{field} must be a non-empty ref")
    for field, value in section.items():
        if field.endswith("_sha256") or field == "normalized_response_sha256":
            if not _is_sha256(value):
                rejected.append(f"{section_name}.{field} must be SHA-256")


def _section(
    payload: Mapping[str, Any],
    name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    value = payload.get(name)
    if value is None:
        missing.append(name)
        return None
    if not isinstance(value, Mapping):
        rejected.append(f"{name} must be a JSON object")
        return None
    return value


def _require_fields(
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    section_name: str,
    *,
    missing: list[str],
) -> None:
    for field in required_fields:
        if field not in section:
            missing.append(f"{section_name}.{field}")


def _reject_supplied_placeholders(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        lowered = value.strip().casefold()
        if value.strip().startswith("<") and value.strip().endswith(">"):
            rejected.append(f"{path} must not contain template placeholders")
        if lowered in {"tbd", "todo", "placeholder", "template_required"}:
            rejected.append(f"{path} must not contain unresolved placeholder values")


def _reject_template_refs(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        field_name = path.rsplit(".", 1)[-1]
        if ("_ref" in field_name or field_name.endswith("ref")) and (
            "template" in value.casefold()
        ):
            rejected.append(f"{path} must not reference a template artifact")


def _reject_mock_or_cpu_refs(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        lowered = value.casefold()
        if ("_ref" in path or path.endswith("ref")) and any(
            token in lowered for token in MOCK_TOKENS
        ):
            rejected.append(f"{path} must not reference mock or fixture proof")
        if ("_ref" in path or path.endswith("ref")) and "/cpu/" in lowered:
            rejected.append(f"{path} must not reference CPU-only proof")


def _reject_recursive_overclaims(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    claiming_text = (
        "bhs 100",
        "claimable_100=true",
        "official_bhs_score=100",
        "official bhs 100",
        "production/live proof",
        "production validated",
        "score100",
        "score_100",
    )
    for path, value in _walk(payload):
        if isinstance(value, str):
            lowered = value.casefold()
            if lowered in CLAIMING_STATUSES or any(
                token in lowered for token in claiming_text
            ):
                rejected.append(f"{path} must not contain official-BHS claim wording")
        elif path.endswith("official_bhs_score") and value not in (0, None):
            rejected.append(f"{path} must not claim a non-zero official BHS score")
        elif path.endswith("claimable_100") and value is True:
            rejected.append(f"{path} must not claim BHS 100")
        elif path.endswith("claimable_bhs_100") and value is True:
            rejected.append(f"{path} must not claim BHS 100")
        elif path.endswith("production_or_live_bhs_claimed") and value is True:
            rejected.append(f"{path} must not claim production/live BHS")


def _reject_secret_like_fields_and_values(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        field_name = path.rsplit(".", 1)[-1].casefold()
        if field_name in FORBIDDEN_SECRET_KEYS:
            rejected.append(f"{path} must not contain secret-like keys")
        if isinstance(value, str):
            lowered = value.casefold()
            if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
                rejected.append(f"{path} must not contain secret-like values")


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    acceptance_refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    scheduled_worker = _mapping(payload.get("scheduled_worker_pod_refs"))
    runtime_smoke = _mapping(payload.get("runtime_smoke_refs"))
    provenance = _mapping(payload.get("model_gpu_provenance_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    review = _mapping(payload.get("independent_review_refs"))
    result = GpuRuntimeLiveSmokeAcceptancePacketResult(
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
        acceptance_refs_complete=acceptance_refs_complete,
        reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        worker_pod_ref=str(scheduled_worker.get("worker_pod_ref", "")),
        runtime_smoke_ref=str(runtime_smoke.get("smoke_artifact_ref", "")),
        model_provenance_ref=str(provenance.get("model_provenance_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        reviewer_id=str(review.get("reviewer_id", "")),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        blockers=[] if packet_shape_valid or template_shape_valid else sorted(set(rejected)),
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    )
    return result.to_dict()




def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in value
    )


def _is_commit_sha(value: str) -> bool:
    return len(value) == 40 and all(char in "0123456789abcdefABCDEF" for char in value)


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
    items.append((prefix, value))
    return items
