"""PHASE-24 GPU runtime scheduling attestation validation.

This module validates a non-evidence template or a supplied PHASE-24 GPU
runtime scheduling attestation shape. It does not contact Kubernetes, inspect
referenced artifacts, verify a GPU operator, or raise any official BHS score.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-24"
TEMPLATE_ARTIFACT_TYPE = "phase24_gpu_runtime_scheduling_attestation_template"
SUPPLIED_ARTIFACT_TYPE = "phase24_gpu_runtime_scheduling_attestation"
TEMPLATE_SCHEMA_VERSION = "phase24.gpu_runtime_scheduling_attestation_template.v1"
SUPPLIED_SCHEMA_VERSION = "phase24.gpu_runtime_scheduling_attestation.v1"

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
SUPPLIED_EVIDENCE_STATUS = "supplied_artifact_shape_only"
TEMPLATE_REVIEW_STATUSES = frozenset(
    {"pending_review", "pending_independent_review", "pending_operator_review"}
)
SUPPLIED_REVIEW_STATUSES = frozenset({"reviewed", "reviewed_with_blockers"})
MOCK_FIXTURE_MODEL_IDS = frozenset({"edc-local-smoke"})

CLAIMING_STATUS_VALUES = frozenset(
    {
        "accepted",
        "approved",
        "claimable",
        "complete",
        "current",
        "passed",
        "ready",
        "ready_for_claim",
        "scheduled",
        "score100",
        "satisfied",
        "validated",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "approved_worker_pod_refs",
    "gpu_operator_refs",
    "device_plugin_evidence_refs",
    "scheduler_runtime_identity",
    "model_runtime_smoke_refs",
    "command_transcripts",
    "repository_binding",
    "pr_check_refs",
    "aggregate_ledger_refs",
    "independent_manual_review_refs",
    "claimability_summary",
    "remaining_blockers",
)

REQUIRED_APPROVED_WORKER_POD_FIELDS = (
    "worker_deployment_ref",
    "worker_deployment_sha256",
    "approved_worker_node_ref",
    "approved_worker_node_sha256",
    "scheduled_pod_ref",
    "scheduled_pod_sha256",
    "pod_uid_ref",
    "namespace",
    "service_account_ref",
    "gpu_limit_ref",
    "gpu_toleration_node_selector_ref",
)
REQUIRED_GPU_OPERATOR_FIELDS = (
    "gpu_operator_version_ref",
    "gpu_operator_version_sha256",
    "gpu_operator_health_ref",
    "gpu_operator_health_sha256",
    "gpu_node_inventory_ref",
    "gpu_node_inventory_sha256",
    "approved_cluster_ref",
)
REQUIRED_DEVICE_PLUGIN_FIELDS = (
    "nvidia_device_plugin_daemonset_ref",
    "nvidia_device_plugin_daemonset_sha256",
    "device_plugin_logs_ref",
    "device_plugin_logs_sha256",
    "allocatable_gpu_ref",
    "allocatable_gpu_sha256",
    "device_plugin_ready_ref",
)
REQUIRED_SCHEDULER_RUNTIME_FIELDS = (
    "scheduler_name",
    "scheduler_config_ref",
    "scheduler_config_sha256",
    "runtime_class_name",
    "runtime_class_ref",
    "runtime_class_sha256",
    "container_runtime_ref",
    "container_runtime_sha256",
    "runtime_handler",
    "approved_runtime",
    "cpu_only_runtime",
    "mock_runtime",
)
REQUIRED_MODEL_RUNTIME_SMOKE_FIELDS = (
    "runtime_endpoint_ref",
    "runtime_endpoint_sha256",
    "model_id",
    "model_provenance_ref",
    "model_provenance_sha256",
    "non_mock_smoke_ref",
    "non_mock_smoke_sha256",
    "request_response_binding_ref",
    "request_response_binding_sha256",
    "gpu_used_by_model_ref",
    "gpu_used_by_model_sha256",
    "non_mock_runtime",
    "no_mock_provider",
    "gpu_execution_observed",
)
REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "scheduler_describe_ref",
    "scheduler_describe_sha256",
    "pod_describe_ref",
    "pod_describe_sha256",
    "nvidia_smi_transcript_ref",
    "nvidia_smi_transcript_sha256",
    "smoke_command_ref",
    "smoke_command_sha256",
    "smoke_transcript_ref",
    "smoke_transcript_sha256",
    "captured_at",
)
REQUIRED_REPOSITORY_FIELDS = (
    "commit_sha",
    "commit_range",
    "current_commit_ref",
    "current_range_ref",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "pr_head_ref",
    "required_checks_ref",
    "required_checks_sha256",
    "focused_test_command_ref",
    "focused_test_result_ref",
    "focused_test_result_sha256",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_summary_ref",
    "aggregate_summary_sha256",
    "evidence_ledger_ref",
    "evidence_ledger_sha256",
    "phase24_ledger_entry_ref",
    "phase24_ledger_entry_sha256",
)
REQUIRED_MANUAL_REVIEW_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "review_packet_ref",
    "review_packet_sha256",
    "review_notes_ref",
    "review_notes_sha256",
    "reviewed_at",
    "review_status",
    "independent_reviewer",
    "reviewer_not_author",
)
REQUIRED_CLAIMABILITY_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "phase24_claimable_100",
    "production_or_live_bhs_claimed",
    "template_is_evidence",
    "helper_verifies_artifact_existence",
    "local_shape_only",
    "requires_real_gpu_operator_runtime_proof",
)

SECTION_REQUIRED_FIELDS = {
    "approved_worker_pod_refs": REQUIRED_APPROVED_WORKER_POD_FIELDS,
    "gpu_operator_refs": REQUIRED_GPU_OPERATOR_FIELDS,
    "device_plugin_evidence_refs": REQUIRED_DEVICE_PLUGIN_FIELDS,
    "scheduler_runtime_identity": REQUIRED_SCHEDULER_RUNTIME_FIELDS,
    "model_runtime_smoke_refs": REQUIRED_MODEL_RUNTIME_SMOKE_FIELDS,
    "command_transcripts": REQUIRED_COMMAND_TRANSCRIPT_FIELDS,
    "repository_binding": REQUIRED_REPOSITORY_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "independent_manual_review_refs": REQUIRED_MANUAL_REVIEW_FIELDS,
    "claimability_summary": REQUIRED_CLAIMABILITY_FIELDS,
}

FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "auth_token",
        "authorization",
        "bearer_token",
        "client_secret",
        "credential",
        "credentials",
        "id_token",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "secret_key",
        "secret_value",
        "token",
    }
)
SECRET_KEY_TOKENS = (
    "access_key",
    "access_token",
    "api_key",
    "auth_token",
    "authorization",
    "bearer_token",
    "client_secret",
    "id_token",
    "password",
    "private_key",
    "refresh_token",
    "secret_key",
    "secret_value",
)
SECRET_SAFE_KEYS = frozenset(
    {
        "no_mock_provider",
    }
)

BHS_100_BLOCKERS = (
    "Template validation is not GPU runtime scheduling evidence.",
    "Supplied attestation validation is shape-only and does not verify referenced artifacts exist.",
    "Approved worker pod scheduling must be proven by reviewed Kubernetes refs from the current commit/range.",
    "GPU operator and NVIDIA device plugin evidence must be reviewed from the approved cluster.",
    "Non-mock model runtime smoke proof must show GPU execution on the scheduled worker pod.",
    "Command transcripts, PR/check refs, aggregate/ledger refs, and independent manual review refs must be attached.",
    "Official BHS score remains 0 and claimable_100 remains false until real reviewed GPU/operator/runtime proof exists.",
)


@dataclass(frozen=True)
class GpuRuntimeSchedulingAttestationValidation:
    """Structured result for PHASE-24 scheduling attestation validation."""

    template_shape_valid: bool
    supplied_packet_shape_valid: bool
    supplied_artifact_shape_valid: bool
    mode: Literal["template", "supplied_packet", "invalid"]
    phase_id: str
    artifact_type: str
    schema_version: str
    evidence_status: str
    reviewer_id: str
    commit_sha: str
    commit_range: str
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_verifies_artifact_existence: bool
    runtime_proof_verified: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase24_gpu_runtime_scheduling_attestation_contract() -> dict[str, Any]:
    """Return the PHASE-24 GPU scheduling attestation/template contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "supplied_artifact_type": SUPPLIED_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "supplied_schema_version": SUPPLIED_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "phase24_gpu_runtime_scheduling_attestation_shape_validation",
        "template_shape_only": True,
        "supplied_artifact_shape_only": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "template_as_evidence_rejected": True,
        "placeholders_rejected_for_supplied_packets": True,
        "cpu_mock_local_only_final_proof_rejected": True,
        "claiming_status_values_rejected": sorted(CLAIMING_STATUS_VALUES),
        "secret_like_keys_rejected": sorted(FORBIDDEN_SECRET_KEYS),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "digest_fields": [
            f"{section}.{field}"
            for section, fields in SECTION_REQUIRED_FIELDS.items()
            for field in fields
            if _is_digest_field(field)
        ],
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def gpu_runtime_scheduling_attestation_contract() -> dict[str, Any]:
    """Alias for callers that prefer non-phase-prefixed helper names."""

    return phase24_gpu_runtime_scheduling_attestation_contract()


def gpu_runtime_scheduling_attestation_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-24 scheduling attestation template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "template_notice": (
            "This file is a template only. It is not GPU scheduling proof, "
            "operator proof, runtime proof, manual review proof, or claimable "
            "BHS proof."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "approved_worker_pod_refs": {
            "worker_deployment_ref": "<reviewed-worker-deployment-ref>",
            "worker_deployment_sha256": "<sha256-of-worker-deployment-ref>",
            "approved_worker_node_ref": "<reviewed-approved-worker-node-ref>",
            "approved_worker_node_sha256": "<sha256-of-approved-worker-node-ref>",
            "scheduled_pod_ref": "<reviewed-scheduled-worker-pod-ref>",
            "scheduled_pod_sha256": "<sha256-of-scheduled-worker-pod-ref>",
            "pod_uid_ref": "<reviewed-pod-uid-ref>",
            "namespace": "<approved-namespace>",
            "service_account_ref": "<reviewed-service-account-ref>",
            "gpu_limit_ref": "<reviewed-nvidia-gpu-limit-ref>",
            "gpu_toleration_node_selector_ref": (
                "<reviewed-gpu-toleration-node-selector-ref>"
            ),
        },
        "gpu_operator_refs": {
            "gpu_operator_version_ref": "<reviewed-gpu-operator-version-ref>",
            "gpu_operator_version_sha256": "<sha256-of-gpu-operator-version-ref>",
            "gpu_operator_health_ref": "<reviewed-gpu-operator-health-ref>",
            "gpu_operator_health_sha256": "<sha256-of-gpu-operator-health-ref>",
            "gpu_node_inventory_ref": "<reviewed-gpu-node-inventory-ref>",
            "gpu_node_inventory_sha256": "<sha256-of-gpu-node-inventory-ref>",
            "approved_cluster_ref": "<reviewed-approved-cluster-ref>",
        },
        "device_plugin_evidence_refs": {
            "nvidia_device_plugin_daemonset_ref": (
                "<reviewed-nvidia-device-plugin-daemonset-ref>"
            ),
            "nvidia_device_plugin_daemonset_sha256": (
                "<sha256-of-nvidia-device-plugin-daemonset-ref>"
            ),
            "device_plugin_logs_ref": "<reviewed-device-plugin-logs-ref>",
            "device_plugin_logs_sha256": "<sha256-of-device-plugin-logs-ref>",
            "allocatable_gpu_ref": "<reviewed-allocatable-gpu-ref>",
            "allocatable_gpu_sha256": "<sha256-of-allocatable-gpu-ref>",
            "device_plugin_ready_ref": "<reviewed-device-plugin-health-ref>",
        },
        "scheduler_runtime_identity": {
            "scheduler_name": "<approved-scheduler-name>",
            "scheduler_config_ref": "<reviewed-scheduler-config-ref>",
            "scheduler_config_sha256": "<sha256-of-scheduler-config-ref>",
            "runtime_class_name": "<approved-gpu-runtime-class-name>",
            "runtime_class_ref": "<reviewed-runtime-class-ref>",
            "runtime_class_sha256": "<sha256-of-runtime-class-ref>",
            "container_runtime_ref": "<reviewed-container-runtime-ref>",
            "container_runtime_sha256": "<sha256-of-container-runtime-ref>",
            "runtime_handler": "<approved-gpu-runtime-handler>",
            "approved_runtime": True,
            "cpu_only_runtime": False,
            "mock_runtime": False,
        },
        "model_runtime_smoke_refs": {
            "runtime_endpoint_ref": "<reviewed-runtime-endpoint-ref>",
            "runtime_endpoint_sha256": "<sha256-of-runtime-endpoint-ref>",
            "model_id": "<approved-non-mock-model-id>",
            "model_provenance_ref": "<reviewed-model-provenance-ref>",
            "model_provenance_sha256": "<sha256-of-model-provenance-ref>",
            "non_mock_smoke_ref": "<reviewed-non-mock-smoke-ref>",
            "non_mock_smoke_sha256": "<sha256-of-non-mock-smoke-ref>",
            "request_response_binding_ref": "<reviewed-request-response-binding-ref>",
            "request_response_binding_sha256": (
                "<sha256-of-request-response-binding-ref>"
            ),
            "gpu_used_by_model_ref": "<reviewed-gpu-used-by-model-ref>",
            "gpu_used_by_model_sha256": "<sha256-of-gpu-used-by-model-ref>",
            "non_mock_runtime": True,
            "no_mock_provider": True,
            "gpu_execution_observed": True,
        },
        "command_transcripts": {
            "scheduler_describe_ref": "<reviewed-scheduler-describe-ref>",
            "scheduler_describe_sha256": "<sha256-of-scheduler-describe-ref>",
            "pod_describe_ref": "<reviewed-pod-describe-ref>",
            "pod_describe_sha256": "<sha256-of-pod-describe-ref>",
            "nvidia_smi_transcript_ref": "<reviewed-nvidia-smi-transcript-ref>",
            "nvidia_smi_transcript_sha256": (
                "<sha256-of-nvidia-smi-transcript-ref>"
            ),
            "smoke_command_ref": "<reviewed-smoke-command-ref>",
            "smoke_command_sha256": "<sha256-of-smoke-command-ref>",
            "smoke_transcript_ref": "<reviewed-smoke-transcript-ref>",
            "smoke_transcript_sha256": "<sha256-of-smoke-transcript-ref>",
            "captured_at": "<capture-timestamp>",
        },
        "repository_binding": {
            "commit_sha": "<current-commit-sha>",
            "commit_range": "<base-sha>..<current-commit-sha>",
            "current_commit_ref": "<reviewed-current-commit-ref>",
            "current_range_ref": "<reviewed-current-range-ref>",
        },
        "pr_check_refs": {
            "pr_ref": "<reviewed-pr-ref>",
            "pr_head_ref": "<reviewed-pr-head-ref>",
            "required_checks_ref": "<reviewed-required-checks-ref>",
            "required_checks_sha256": "<sha256-of-required-checks-ref>",
            "focused_test_command_ref": "<reviewed-focused-test-command-ref>",
            "focused_test_result_ref": "<reviewed-focused-test-result-ref>",
            "focused_test_result_sha256": "<sha256-of-focused-test-result-ref>",
        },
        "aggregate_ledger_refs": {
            "aggregate_summary_ref": "<reviewed-aggregate-summary-ref>",
            "aggregate_summary_sha256": "<sha256-of-aggregate-summary-ref>",
            "evidence_ledger_ref": "<reviewed-evidence-ledger-ref>",
            "evidence_ledger_sha256": "<sha256-of-evidence-ledger-ref>",
            "phase24_ledger_entry_ref": "<reviewed-phase24-ledger-entry-ref>",
            "phase24_ledger_entry_sha256": "<sha256-of-phase24-ledger-entry-ref>",
        },
        "independent_manual_review_refs": {
            "reviewer_id": "<independent-reviewer-id>",
            "reviewer_identity_ref": "<reviewed-independent-reviewer-identity-ref>",
            "reviewer_identity_sha256": (
                "<sha256-of-independent-reviewer-identity-ref>"
            ),
            "review_packet_ref": "<reviewed-manual-review-packet-ref>",
            "review_packet_sha256": "<sha256-of-manual-review-packet-ref>",
            "review_notes_ref": "<reviewed-manual-review-notes-ref>",
            "review_notes_sha256": "<sha256-of-manual-review-notes-ref>",
            "reviewed_at": "<review-timestamp>",
            "review_status": "pending_independent_review",
            "independent_reviewer": True,
            "reviewer_not_author": True,
        },
        "claimability_summary": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase24_claimable_100": False,
            "production_or_live_bhs_claimed": False,
            "template_is_evidence": False,
            "helper_verifies_artifact_existence": False,
            "local_shape_only": True,
            "requires_real_gpu_operator_runtime_proof": True,
        },
        "remaining_blockers": list(BHS_100_BLOCKERS),
    }


def phase24_gpu_runtime_scheduling_attestation_template() -> dict[str, Any]:
    """Alias for callers that prefer phase-prefixed helper names."""

    return gpu_runtime_scheduling_attestation_template()


def remaining_phase24_gpu_runtime_scheduling_attestation_blockers() -> list[str]:
    """Return blockers that remain until real GPU/operator/runtime proof exists."""

    return list(BHS_100_BLOCKERS)


def load_gpu_runtime_scheduling_attestation(
    path: str | Path,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_attestation: bool = False,
    require_supplied_artifact: bool | None = None,
) -> dict[str, Any]:
    """Load and validate a PHASE-24 scheduling attestation JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    require_supplied = require_supplied_attestation or bool(require_supplied_artifact)
    return validate_gpu_runtime_scheduling_attestation(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        require_supplied_attestation=require_supplied,
    )


def load_phase24_gpu_runtime_scheduling_attestation(
    path: str | Path,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_attestation: bool = False,
    require_supplied_artifact: bool | None = None,
) -> dict[str, Any]:
    """Alias for loading and validating a PHASE-24 scheduling attestation."""

    return load_gpu_runtime_scheduling_attestation(
        path,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        require_supplied_attestation=require_supplied_attestation,
        require_supplied_artifact=require_supplied_artifact,
    )


def validate_phase24_gpu_runtime_scheduling_attestation(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_attestation: bool = False,
    require_supplied_artifact: bool | None = None,
) -> dict[str, Any]:
    """Alias for the PHASE-24 scheduling attestation validator."""

    return validate_gpu_runtime_scheduling_attestation(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        require_supplied_attestation=require_supplied_attestation,
        require_supplied_artifact=require_supplied_artifact,
    )


def validate_gpu_runtime_scheduling_attestation(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_attestation: bool = False,
    require_supplied_artifact: bool | None = None,
) -> dict[str, Any]:
    """Validate a PHASE-24 template or supplied scheduling attestation shape.

    A valid supplied packet result proves only local JSON shape and guardrail
    coverage. It does not verify referenced artifacts or claim BHS 100.
    """

    missing: list[str] = []
    rejected: list[str] = []
    mode: Literal["template", "supplied_packet", "invalid"] = "invalid"
    require_supplied = require_supplied_attestation or bool(require_supplied_artifact)

    if not isinstance(payload, Mapping):
        return _result(
            mode=mode,
            payload={},
            missing=[],
            rejected=["gpu runtime scheduling attestation must be a JSON object"],
        )

    template_only = payload.get("template_only") is True
    supplied_packet = payload.get("template_only") is False
    if template_only:
        mode = "template"
    elif supplied_packet:
        mode = "supplied_packet"

    _validate_top_level(
        payload,
        mode=mode,
        require_supplied_attestation=require_supplied,
        missing=missing,
        rejected=rejected,
    )

    for section_name, fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        _require_fields(section, fields, section_name, missing=missing)
        _validate_template_reference_placeholders(
            section,
            mode=mode,
            path=section_name,
            rejected=rejected,
        )
        if mode == "supplied_packet":
            _validate_supplied_section_values(
                section,
                fields=fields,
                path=section_name,
                rejected=rejected,
            )

    _validate_approved_worker_pod_refs(
        _mapping(payload.get("approved_worker_pod_refs")),
        mode=mode,
        rejected=rejected,
    )
    _validate_gpu_operator_refs(
        _mapping(payload.get("gpu_operator_refs")),
        mode=mode,
        rejected=rejected,
    )
    _validate_device_plugin_refs(
        _mapping(payload.get("device_plugin_evidence_refs")),
        mode=mode,
        rejected=rejected,
    )
    _validate_scheduler_runtime_identity(
        _mapping(payload.get("scheduler_runtime_identity")),
        mode=mode,
        rejected=rejected,
    )
    _validate_model_runtime_smoke_refs(
        _mapping(payload.get("model_runtime_smoke_refs")),
        mode=mode,
        rejected=rejected,
    )
    _validate_repository_binding(
        _mapping(payload.get("repository_binding")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_independent_manual_review(
        _mapping(payload.get("independent_manual_review_refs")),
        mode=mode,
        rejected=rejected,
    )
    _validate_claimability_summary(
        _mapping(payload.get("claimability_summary")),
        rejected=rejected,
    )

    if mode == "supplied_packet":
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_cpu_mock_local_only_final_proof(payload, rejected=rejected)
        _reject_template_references(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    return _result(mode=mode, payload=payload, missing=missing, rejected=rejected)


def summarize_gpu_runtime_scheduling_attestation(
    payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a nonclaiming PHASE-24 scheduling attestation summary."""

    result = None
    if payload is not None:
        result = validate_gpu_runtime_scheduling_attestation(payload)

    return {
        "phase": PHASE_ID,
        "status": "shape_only" if result is None else result["mode"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_verifies_artifact_existence": False,
        "runtime_proof_verified": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "validation": result,
    }


def phase24_gpu_runtime_scheduling_attestation_summary(
    payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Alias for the PHASE-24 scheduling attestation summary."""

    return summarize_gpu_runtime_scheduling_attestation(payload)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    require_supplied_attestation: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "artifact", missing=missing)

    if require_supplied_attestation and mode == "template":
        rejected.append("template files must not be used as GPU scheduling evidence")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif mode == "supplied_packet":
        if payload.get("artifact_type") != SUPPLIED_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {SUPPLIED_ARTIFACT_TYPE}")
        if payload.get("schema_version") != SUPPLIED_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {SUPPLIED_SCHEMA_VERSION}")
        if payload.get("evidence_status") != SUPPLIED_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {SUPPLIED_EVIDENCE_STATUS}")
    else:
        rejected.append(
            "template_only must be true for templates or false for supplied attestations"
        )

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") not in (True, False):
        rejected.append("template_only must be a boolean")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )

    blockers = payload.get("remaining_blockers")
    if not _string_list(blockers):
        rejected.append("remaining_blockers must list blockers before PHASE-24 closure")


def _validate_approved_worker_pod_refs(
    worker: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    rejected: list[str],
) -> None:
    if mode != "supplied_packet":
        return
    for field in REQUIRED_APPROVED_WORKER_POD_FIELDS:
        if _is_blank(worker.get(field)):
            rejected.append(f"approved_worker_pod_refs.{field} must be non-empty")


def _validate_gpu_operator_refs(
    operator: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    rejected: list[str],
) -> None:
    if mode != "supplied_packet":
        return
    for field in REQUIRED_GPU_OPERATOR_FIELDS:
        if _is_blank(operator.get(field)):
            rejected.append(f"gpu_operator_refs.{field} must be non-empty")


def _validate_device_plugin_refs(
    plugin: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    rejected: list[str],
) -> None:
    if mode != "supplied_packet":
        return
    for field in REQUIRED_DEVICE_PLUGIN_FIELDS:
        if _is_blank(plugin.get(field)):
            rejected.append(f"device_plugin_evidence_refs.{field} must be non-empty")


def _validate_scheduler_runtime_identity(
    runtime: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    rejected: list[str],
) -> None:
    if runtime.get("approved_runtime") is not True:
        rejected.append("scheduler_runtime_identity.approved_runtime must be true")
    if runtime.get("cpu_only_runtime") is not False:
        rejected.append("scheduler_runtime_identity.cpu_only_runtime must be false")
    if runtime.get("mock_runtime") is not False:
        rejected.append("scheduler_runtime_identity.mock_runtime must be false")
    if mode != "supplied_packet":
        return
    for field in REQUIRED_SCHEDULER_RUNTIME_FIELDS:
        if _is_blank(runtime.get(field)):
            rejected.append(f"scheduler_runtime_identity.{field} must be non-empty")
    runtime_class_name = str(runtime.get("runtime_class_name", "")).casefold()
    runtime_handler = str(runtime.get("runtime_handler", "")).casefold()
    if "gpu" not in runtime_class_name and "nvidia" not in runtime_class_name:
        rejected.append(
            "scheduler_runtime_identity.runtime_class_name must reference a GPU runtime"
        )
    if "gpu" not in runtime_handler and "nvidia" not in runtime_handler:
        rejected.append(
            "scheduler_runtime_identity.runtime_handler must reference a GPU runtime"
        )


def _validate_model_runtime_smoke_refs(
    smoke: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    rejected: list[str],
) -> None:
    if smoke.get("non_mock_runtime") is not True:
        rejected.append("model_runtime_smoke_refs.non_mock_runtime must be true")
    if smoke.get("no_mock_provider") is not True:
        rejected.append("model_runtime_smoke_refs.no_mock_provider must be true")
    if smoke.get("gpu_execution_observed") is not True:
        rejected.append("model_runtime_smoke_refs.gpu_execution_observed must be true")
    if mode != "supplied_packet":
        return
    for field in REQUIRED_MODEL_RUNTIME_SMOKE_FIELDS:
        if _is_blank(smoke.get(field)):
            rejected.append(f"model_runtime_smoke_refs.{field} must be non-empty")
    model_id = str(smoke.get("model_id", "")).strip()
    if model_id.casefold() in MOCK_FIXTURE_MODEL_IDS:
        rejected.append("model_runtime_smoke_refs.model_id must not be edc-local-smoke")
    if _looks_mock_or_fixture(model_id):
        rejected.append("model_runtime_smoke_refs.model_id must not be mock/fake/fixture")


def _validate_repository_binding(
    repo: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode != "supplied_packet":
        return
    commit_sha = str(repo.get("commit_sha", "")).strip()
    commit_range = str(repo.get("commit_range", "")).strip()
    if not _is_git_sha(commit_sha):
        rejected.append("repository_binding.commit_sha must be a 40-character hex SHA")
    if ".." not in commit_range:
        rejected.append("repository_binding.commit_range must contain '..'")
    if commit_sha and commit_range and commit_sha not in commit_range:
        rejected.append("repository_binding.commit_range must include commit_sha")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("repository_binding.commit_sha does not match current revision")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("repository_binding.commit_range does not match reviewed range")
    for field in ("current_commit_ref", "current_range_ref"):
        if _is_blank(repo.get(field)):
            rejected.append(f"repository_binding.{field} must be non-empty")


def _validate_independent_manual_review(
    review: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    rejected: list[str],
) -> None:
    review_status = str(review.get("review_status", "")).strip()
    if mode == "template":
        if review_status not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                "independent_manual_review_refs.review_status must be pending_review, pending_operator_review, or pending_independent_review"
            )
        return
    if mode != "supplied_packet":
        return
    if review_status not in SUPPLIED_REVIEW_STATUSES:
        rejected.append(
            "independent_manual_review_refs.review_status must be reviewed or reviewed_with_blockers"
        )
    if review.get("independent_reviewer") is not True:
        rejected.append("independent_manual_review_refs.independent_reviewer must be true")
    if review.get("reviewer_not_author") is not True:
        rejected.append("independent_manual_review_refs.reviewer_not_author must be true")
    for field in REQUIRED_MANUAL_REVIEW_FIELDS:
        if _is_blank(review.get(field)):
            rejected.append(f"independent_manual_review_refs.{field} must be non-empty")


def _validate_claimability_summary(
    summary: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if summary.get("official_bhs_score") != 0:
        rejected.append("claimability_summary.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "phase24_claimable_100",
        "production_or_live_bhs_claimed",
        "template_is_evidence",
        "helper_verifies_artifact_existence",
    ):
        if summary.get(field) is not False:
            rejected.append(f"claimability_summary.{field} must be false")
    if summary.get("local_shape_only") is not True:
        rejected.append("claimability_summary.local_shape_only must be true")
    if summary.get("requires_real_gpu_operator_runtime_proof") is not True:
        rejected.append(
            "claimability_summary.requires_real_gpu_operator_runtime_proof must be true"
        )


def _validate_template_reference_placeholders(
    value: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    path: str,
    rejected: list[str],
) -> None:
    if mode != "template":
        return
    for key, nested in value.items():
        nested_path = f"{path}.{key}"
        if isinstance(nested, Mapping):
            _validate_template_reference_placeholders(
                nested,
                mode=mode,
                path=nested_path,
                rejected=rejected,
            )
        elif isinstance(nested, list):
            for index, item in enumerate(nested):
                if isinstance(item, Mapping):
                    _validate_template_reference_placeholders(
                        item,
                        mode=mode,
                        path=f"{nested_path}[{index}]",
                        rejected=rejected,
                    )
        elif _is_reference_or_digest_field(str(key)):
            text = str(nested).strip()
            if text and not _is_placeholder(text):
                rejected.append(f"{nested_path} must be a placeholder in a template")


def _validate_supplied_section_values(
    section: Mapping[str, Any],
    *,
    fields: tuple[str, ...],
    path: str,
    rejected: list[str],
) -> None:
    for field in fields:
        value = section.get(field)
        field_path = f"{path}.{field}"
        if _is_reference_field(field) and _is_blank(value):
            rejected.append(f"{field_path} must be non-empty")
        if _is_digest_field(field) and not _is_sha256(str(value)):
            rejected.append(f"{field_path} must be SHA-256")


def _reject_supplied_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_supplied_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_supplied_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder_or_tbd(value):
        rejected.append(f"{path} must not be a placeholder/TBD in supplied evidence")


def _reject_cpu_mock_local_only_final_proof(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_cpu_mock_local_only_final_proof(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_cpu_mock_local_only_final_proof(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _contains_cpu_mock_local_only_marker(value):
        rejected.append(f"{path} must not use CPU-only/mock/local-only final proof")


def _reject_template_references(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_template_references(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_references(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered = value.casefold()
        if (
            _looks_like_evidence_ref(value)
            and "template" in lowered
            and "non-evidence" not in lowered
        ):
            rejected.append(f"{path} must not reference a template as evidence")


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
            if lowered in {
                "bhs_100_claimed",
                "claimable",
                "claimable_100",
                "claimable_bhs_100",
                "phase24_claimable_100",
                "production_or_live_bhs_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in {
                "bhs_score",
                "official_bhs_score",
                "official_score",
                "phase24_score",
            } and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if "score100" in lowered and nested not in (False, None, "", 0):
                rejected.append(f"{nested_path} must not claim score100")
            if _is_status_key(lowered) and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim scheduled/ready/passed status"
                )
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered_value = value.casefold()
        fake_patterns = (
            "100/100",
            "bhs_official: 100",
            "official_bhs_score=100",
            "official_bhs_score: 100",
            "claimable_100=true",
            "claimable_100: true",
            "score100",
        )
        if any(pattern in lowered_value for pattern in fake_patterns):
            rejected.append(f"{path} must not contain fake score100/claimable wording")


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEYS
                or any(token in lowered for token in SECRET_KEY_TOKENS)
            ):
                rejected.append(f"{nested_path} must not contain secret-like keys")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    mode: Literal["template", "supplied_packet", "invalid"],
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review = _mapping(payload.get("independent_manual_review_refs"))
    repo = _mapping(payload.get("repository_binding"))
    template_valid = mode == "template" and not missing and not rejected
    supplied_valid = mode == "supplied_packet" and not missing and not rejected
    return GpuRuntimeSchedulingAttestationValidation(
        template_shape_valid=template_valid,
        supplied_packet_shape_valid=supplied_valid,
        supplied_artifact_shape_valid=supplied_valid,
        mode=mode,
        phase_id=str(payload.get("phase_id", "")).strip(),
        artifact_type=str(payload.get("artifact_type", "")).strip(),
        schema_version=str(payload.get("schema_version", "")).strip(),
        evidence_status=str(payload.get("evidence_status", "")).strip(),
        reviewer_id=str(review.get("reviewer_id", "")).strip(),
        commit_sha=str(repo.get("commit_sha", "")).strip(),
        commit_range=str(repo.get("commit_range", "")).strip(),
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        helper_verifies_artifact_existence=False,
        runtime_proof_verified=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _section(
    payload: Mapping[str, Any],
    section_name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    section = payload.get(section_name)
    if section is None:
        missing.append(section_name)
        return None
    if not isinstance(section, Mapping):
        rejected.append(f"{section_name} must be a JSON object")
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




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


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


def _is_reference_field(key: str) -> bool:
    lowered = key.casefold()
    return lowered.endswith("_ref")


def _is_digest_field(key: str) -> bool:
    lowered = key.casefold()
    return lowered.endswith("_sha256") or lowered.endswith("_digest")


def _is_reference_or_digest_field(key: str) -> bool:
    return _is_reference_field(key) or _is_digest_field(key)


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_placeholder_or_tbd(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    return (
        _is_placeholder(stripped)
        or lowered in {"tbd", "todo", "replace-me", "placeholder"}
        or " tbd " in f" {lowered} "
        or "placeholder" in lowered
    )


def _is_sha256(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_git_sha(value: str) -> bool:
    stripped = value.strip()
    return len(stripped) == 40 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_status_key(value: str) -> bool:
    return value == "status" or value.endswith("_status") or value == "evidence_status"


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUS_VALUES


def _looks_mock_or_fixture(value: str) -> bool:
    lowered = value.strip().casefold().replace("_", "-")
    if "non-mock" in lowered:
        lowered = lowered.replace("non-mock", "")
    tokens = [token for token in re.split(r"[^a-z0-9]+", lowered) if token]
    return any(token in {"mock", "fake", "fixture"} for token in tokens)


def _contains_cpu_mock_local_only_marker(value: str) -> bool:
    lowered = value.strip().casefold().replace("_", "-")
    if "non-mock" in lowered:
        lowered = lowered.replace("non-mock", "")
    if any(token in lowered for token in ("cpu-only", "local-cpu", "local-only")):
        return True
    tokens = [token for token in re.split(r"[^a-z0-9]+", lowered) if token]
    return any(token in {"mock", "fake", "fixture"} for token in tokens)


def _looks_like_evidence_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        lowered.startswith("evidence://")
        or lowered.startswith("artifact://")
        or lowered.startswith("ledger://")
        or lowered.startswith("aggregate://")
        or lowered.startswith("manual-review://")
        or lowered.startswith("gh://")
        or lowered.startswith("pr://")
        or lowered.startswith("checks://")
        or lowered.endswith(".json")
        or lowered.endswith(".jsonl")
        or lowered.endswith(".txt")
    )
