from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from edc_translation.gpu_runtime_scheduling_attestation import (
    gpu_runtime_scheduling_attestation_template,
    phase24_gpu_runtime_scheduling_attestation_contract,
    phase24_gpu_runtime_scheduling_attestation_summary,
    validate_gpu_runtime_scheduling_attestation,
)


CURRENT_SHA = "0123456789abcdef0123456789abcdef01234567"
BASE_SHA = "fedcba9876543210fedcba9876543210fedcba98"
CURRENT_RANGE = f"{BASE_SHA}..{CURRENT_SHA}"
TEMPLATE = Path(
    "docs/evidence-templates/gpu-runtime-scheduling-attestation.template.json"
)
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64


def _packet(**overrides):
    payload = {
        "artifact_type": "phase24_gpu_runtime_scheduling_attestation",
        "schema_version": "phase24.gpu_runtime_scheduling_attestation.v1",
        "phase_id": "PHASE-24",
        "template_only": False,
        "evidence_status": "supplied_artifact_shape_only",
        "template_notice": "Supplied packet; local validator checks shape only.",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "approved_worker_pod_refs": {
            "worker_deployment_ref": "evidence://phase24/gpu-worker-deployment.json",
            "worker_deployment_sha256": SHA_A,
            "approved_worker_node_ref": "evidence://phase24/gpu-worker-node-a.json",
            "approved_worker_node_sha256": SHA_B,
            "scheduled_pod_ref": "evidence://phase24/gpu-worker-pod.json",
            "scheduled_pod_sha256": SHA_C,
            "pod_uid_ref": "evidence://phase24/pod-uid.txt",
            "namespace": "edc-translation-prod",
            "service_account_ref": "evidence://phase24/service-account.json",
            "gpu_limit_ref": "evidence://phase24/nvidia-gpu-limit.json",
            "gpu_toleration_node_selector_ref": (
                "evidence://phase24/gpu-toleration-node-selector.json"
            ),
        },
        "gpu_operator_refs": {
            "gpu_operator_version_ref": "evidence://phase24/gpu-operator-version.txt",
            "gpu_operator_version_sha256": SHA_D,
            "gpu_operator_health_ref": "evidence://phase24/gpu-operator-health.json",
            "gpu_operator_health_sha256": SHA_E,
            "gpu_node_inventory_ref": "evidence://phase24/gpu-node-inventory.json",
            "gpu_node_inventory_sha256": SHA_F,
            "approved_cluster_ref": "evidence://phase24/approved-cluster.json",
        },
        "device_plugin_evidence_refs": {
            "nvidia_device_plugin_daemonset_ref": (
                "evidence://phase24/nvidia-device-plugin-daemonset.json"
            ),
            "nvidia_device_plugin_daemonset_sha256": SHA_A,
            "device_plugin_logs_ref": "evidence://phase24/nvidia-device-plugin-logs.jsonl",
            "device_plugin_logs_sha256": SHA_B,
            "allocatable_gpu_ref": "evidence://phase24/allocatable-gpu.json",
            "allocatable_gpu_sha256": SHA_C,
            "device_plugin_ready_ref": "evidence://phase24/nvidia-device-plugin-health.json",
        },
        "scheduler_runtime_identity": {
            "scheduler_name": "default-scheduler",
            "scheduler_config_ref": "evidence://phase24/scheduler-config.json",
            "scheduler_config_sha256": SHA_D,
            "runtime_class_name": "nvidia-gpu",
            "runtime_class_ref": "evidence://phase24/nvidia-runtime-class.json",
            "runtime_class_sha256": SHA_E,
            "container_runtime_ref": "evidence://phase24/containerd-nvidia-runtime.json",
            "container_runtime_sha256": SHA_F,
            "runtime_handler": "nvidia-gpu",
            "approved_runtime": True,
            "cpu_only_runtime": False,
            "mock_runtime": False,
        },
        "model_runtime_smoke_refs": {
            "runtime_endpoint_ref": "evidence://phase24/runtime-endpoint.json",
            "runtime_endpoint_sha256": SHA_A,
            "model_id": "qwen36-heretic-48k",
            "model_provenance_ref": "evidence://phase24/qwen36-heretic-48k-provenance.json",
            "model_provenance_sha256": SHA_B,
            "non_mock_smoke_ref": "evidence://phase24/gpu-model-smoke.json",
            "non_mock_smoke_sha256": SHA_C,
            "request_response_binding_ref": (
                "evidence://phase24/request-response-binding.json"
            ),
            "request_response_binding_sha256": SHA_D,
            "gpu_used_by_model_ref": "evidence://phase24/gpu-used-by-model.json",
            "gpu_used_by_model_sha256": SHA_E,
            "non_mock_runtime": True,
            "no_mock_provider": True,
            "gpu_execution_observed": True,
        },
        "command_transcripts": {
            "scheduler_describe_ref": "evidence://phase24/scheduler-describe.txt",
            "scheduler_describe_sha256": SHA_F,
            "pod_describe_ref": "evidence://phase24/pod-describe.txt",
            "pod_describe_sha256": SHA_A,
            "nvidia_smi_transcript_ref": "evidence://phase24/nvidia-smi.jsonl",
            "nvidia_smi_transcript_sha256": SHA_B,
            "smoke_command_ref": "evidence://phase24/smoke-command.txt",
            "smoke_command_sha256": SHA_C,
            "smoke_transcript_ref": "evidence://phase24/smoke-transcript.jsonl",
            "smoke_transcript_sha256": SHA_D,
            "captured_at": "2026-05-24T06:00:00Z",
        },
        "repository_binding": {
            "commit_sha": CURRENT_SHA,
            "commit_range": CURRENT_RANGE,
            "current_commit_ref": "evidence://phase24/current-commit.txt",
            "current_range_ref": "evidence://phase24/current-range.txt",
        },
        "pr_check_refs": {
            "pr_ref": "gh://EDC_TRANSLATION/pull/24",
            "pr_head_ref": "gh://EDC_TRANSLATION/pull/24/head",
            "required_checks_ref": "checks://phase24/required-checks.json",
            "required_checks_sha256": SHA_E,
            "focused_test_command_ref": "evidence://phase24/focused-test-command.txt",
            "focused_test_result_ref": "evidence://phase24/focused-test-result.txt",
            "focused_test_result_sha256": SHA_F,
        },
        "aggregate_ledger_refs": {
            "aggregate_summary_ref": "aggregate://phase24/summary.json",
            "aggregate_summary_sha256": SHA_A,
            "evidence_ledger_ref": "ledger://phase24/evidence-ledger.json",
            "evidence_ledger_sha256": SHA_B,
            "phase24_ledger_entry_ref": "ledger://phase24/entry.json",
            "phase24_ledger_entry_sha256": SHA_C,
        },
        "independent_manual_review_refs": {
            "reviewer_id": "phase24-independent-reviewer",
            "reviewer_identity_ref": "manual-review://phase24/reviewer.json",
            "reviewer_identity_sha256": SHA_D,
            "review_packet_ref": "manual-review://phase24/review-packet.json",
            "review_packet_sha256": SHA_E,
            "review_notes_ref": "manual-review://phase24/review-notes.txt",
            "review_notes_sha256": SHA_F,
            "reviewed_at": "2026-05-24T06:05:00Z",
            "review_status": "reviewed",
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
        "remaining_blockers": [
            "shape-only validation does not verify referenced artifacts",
            "real reviewed GPU/operator/runtime evidence is still required",
        ],
    }
    payload.update(overrides)
    return payload


def _validate(payload):
    return validate_gpu_runtime_scheduling_attestation(
        payload,
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )


def test_contract_and_template_are_nonclaiming():
    contract = phase24_gpu_runtime_scheduling_attestation_contract()
    template = gpu_runtime_scheduling_attestation_template()

    assert contract["phase"] == "PHASE-24"
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["template_as_evidence_rejected"] is True
    assert "approved_worker_pod_refs" in contract["required_top_level_fields"]
    assert template["claimability_summary"]["official_bhs_score"] == 0
    assert template["claimability_summary"]["claimable_100"] is False


def test_template_file_validates_only_as_non_evidence_template():
    payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = validate_gpu_runtime_scheduling_attestation(payload)

    assert result["template_shape_valid"] is True
    assert result["supplied_packet_shape_valid"] is False
    assert result["mode"] == "template"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["rejected"] == []


def test_valid_local_packet_shape_stays_score_zero_and_nonclaimable():
    result = _validate(_packet())

    assert result["template_shape_valid"] is False
    assert result["supplied_packet_shape_valid"] is True
    assert result["supplied_artifact_shape_valid"] is True
    assert result["reviewer_id"] == "phase24-independent-reviewer"
    assert result["commit_sha"] == CURRENT_SHA
    assert result["commit_range"] == CURRENT_RANGE
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["runtime_proof_verified"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("approved_worker_pod_refs", "scheduled_pod_ref"),
        ("gpu_operator_refs", "gpu_operator_health_ref"),
        ("device_plugin_evidence_refs", "device_plugin_logs_ref"),
        ("scheduler_runtime_identity", "runtime_class_ref"),
        ("model_runtime_smoke_refs", "non_mock_smoke_ref"),
        ("independent_manual_review_refs", "review_packet_ref"),
    ],
)
def test_rejects_missing_required_worker_gpu_device_runtime_smoke_review_refs(
    section,
    field,
):
    payload = _packet()
    payload[section] = deepcopy(payload[section])
    payload[section][field] = ""

    result = _validate(payload)

    assert result["supplied_packet_shape_valid"] is False
    assert any(f"{section}.{field}" in item for item in result["rejected"])


def test_rejects_template_as_evidence():
    payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = validate_gpu_runtime_scheduling_attestation(
        payload,
        require_supplied_attestation=True,
    )

    assert result["template_shape_valid"] is False
    assert result["supplied_packet_shape_valid"] is False
    assert "template files must not be used as GPU scheduling evidence" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_fake_claimable_passed_ready_score100_language():
    payload = _packet()
    payload["claimability_summary"]["claimable_100"] = True
    payload["claimability_summary"]["official_bhs_score"] = 100
    payload["operator_status"] = "ready"
    payload["score100"] = True

    result = _validate(payload)

    assert result["supplied_packet_shape_valid"] is False
    assert "claimability_summary.claimable_100 must be false" in result["rejected"]
    assert "claimability_summary.official_bhs_score must be 0" in result["rejected"]
    assert "operator_status must not claim scheduled/ready/passed status" in result["rejected"]
    assert "score100 must not claim score100" in result["rejected"]


def test_rejects_cpu_only_mock_or_local_only_final_proof():
    payload = _packet()
    payload["approved_worker_pod_refs"]["scheduled_pod_ref"] = (
        "evidence://phase24/local-only-cpu-worker-pod.json"
    )
    payload["scheduler_runtime_identity"]["runtime_class_name"] = "local-cpu"
    payload["scheduler_runtime_identity"]["runtime_handler"] = "cpu-only"
    payload["scheduler_runtime_identity"]["cpu_only_runtime"] = True

    result = _validate(payload)

    assert result["supplied_packet_shape_valid"] is False
    assert "scheduler_runtime_identity.cpu_only_runtime must be false" in result["rejected"]
    assert (
        "approved_worker_pod_refs.scheduled_pod_ref must not use CPU-only/mock/local-only final proof"
        in result["rejected"]
    )
    assert (
        "scheduler_runtime_identity.runtime_class_name must not use CPU-only/mock/local-only final proof"
        in result["rejected"]
    )
    assert (
        "scheduler_runtime_identity.runtime_handler must not use CPU-only/mock/local-only final proof"
        in result["rejected"]
    )


def test_rejects_invalid_digests():
    payload = _packet()
    payload["command_transcripts"]["smoke_transcript_sha256"] = "not-a-sha"
    payload["gpu_operator_refs"]["gpu_operator_health_sha256"] = "bad"
    payload["aggregate_ledger_refs"]["evidence_ledger_sha256"] = "123"

    result = _validate(payload)

    assert result["supplied_packet_shape_valid"] is False
    assert "command_transcripts.smoke_transcript_sha256 must be SHA-256" in result["rejected"]
    assert "gpu_operator_refs.gpu_operator_health_sha256 must be SHA-256" in result["rejected"]
    assert "aggregate_ledger_refs.evidence_ledger_sha256 must be SHA-256" in result["rejected"]


def test_rejects_stale_commit_and_range_binding():
    result = validate_gpu_runtime_scheduling_attestation(
        _packet(),
        current_commit_sha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        current_commit_range=(
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
            "..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        ),
    )

    assert result["supplied_packet_shape_valid"] is False
    assert "repository_binding.commit_sha does not match current revision" in result["rejected"]
    assert "repository_binding.commit_range does not match reviewed range" in result["rejected"]


def test_rejects_secret_like_keys():
    payload = _packet()
    payload["scheduler_runtime_identity"]["api_key"] = "redacted-test-value"

    result = _validate(payload)

    assert result["supplied_packet_shape_valid"] is False
    assert "scheduler_runtime_identity.api_key must not contain secret-like keys" in result["rejected"]


def test_summary_remains_official_score_zero_until_real_runtime_proof():
    summary = phase24_gpu_runtime_scheduling_attestation_summary(_packet())

    assert summary["phase"] == "PHASE-24"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False
    assert summary["helper_verifies_artifact_existence"] is False
    assert summary["runtime_proof_verified"] is False
