from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from edc_translation.gpu_runtime_live_smoke_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    gpu_runtime_live_smoke_acceptance_packet_contract,
    gpu_runtime_live_smoke_acceptance_packet_summary,
    load_gpu_runtime_live_smoke_acceptance_packet_template,
    phase24_gpu_runtime_live_smoke_acceptance_packet_blockers,
    validate_gpu_runtime_live_smoke_acceptance_packet,
    validate_gpu_runtime_live_smoke_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "gpu-runtime-live-smoke-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64
SHA_1 = "1" * 64
SHA_2 = "2" * 64
SHA_3 = "3" * 64
SHA_4 = "4" * 64
SHA_5 = "5" * 64
SHA_6 = "6" * 64
SHA_7 = "7" * 64
SHA_8 = "8" * 64
SHA_9 = "9" * 64


def test_contract_is_fail_closed_and_nonclaiming() -> None:
    contract = gpu_runtime_live_smoke_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["requires_scheduled_approved_worker_pod"] is True
    assert contract["requires_gpu_operator_device_plugin_status"] is True
    assert contract["requires_node_allocatable_gpu_proof"] is True
    assert contract["requires_non_mock_runtime_smoke"] is True
    assert contract["requires_model_gpu_provenance"] is True
    assert contract["requires_command_transcripts_and_digests"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_review"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_production_live_official_bhs_claims"] is True
    assert contract["rejects_mock_runtime_smoke"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase24_gpu_runtime_live_smoke_acceptance_packet_blockers()
    )


def test_template_file_validates_as_non_evidence() -> None:
    result = load_gpu_runtime_live_smoke_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["acceptance_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_valid_local_packet_validates_shape_only_and_summary_stays_zero() -> None:
    packet = _valid_local_packet()
    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )
    summary = gpu_runtime_live_smoke_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["acceptance_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["worker_pod_ref"] == (
        "evidence://phase24-acceptance/k8s/worker-pod.json"
    )
    assert result["runtime_smoke_ref"] == (
        "evidence://phase24-acceptance/runtime/smoke-artifact.json"
    )
    assert result["model_provenance_ref"] == (
        "evidence://phase24-acceptance/model/provenance.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase24-acceptance/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase24-acceptance/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/24"
    assert result["reviewer_id"] == "phase24-independent-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_local_acceptance_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("scheduled_worker_pod_refs", "worker_pod_ref"),
        ("gpu_operator_device_plugin_refs", "device_plugin_daemonset_ref"),
        ("node_allocatable_gpu_refs", "node_allocatable_ref"),
        ("runtime_smoke_refs", "smoke_artifact_ref"),
        ("model_gpu_provenance_refs", "model_provenance_ref"),
        ("command_transcripts_digests", "runtime_smoke_transcript_ref"),
        ("aggregate_ledger_refs", "bhs_ledger_ref"),
        ("pr_check_refs", "hosted_ci_check_ref"),
        ("independent_review_refs", "reviewer_identity_ref"),
    ],
)
def test_rejects_missing_required_refs(section: str, field: str) -> None:
    packet = _valid_local_packet()
    del packet[section][field]

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert f"{section}.{field}" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_template_as_evidence() -> None:
    template_payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        template_payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "GPU/runtime live-smoke acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_official_bhs_and_production_live_overclaims() -> None:
    packet = _valid_local_packet()
    packet["evidence_status"] = "passed"
    packet["strict_bhs_run_linkage"]["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["production_or_live_bhs_claimed"] = True
    packet["remaining_blockers"] = ["production validated bhs 100"]

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "evidence_status must be local_acceptance_shape_only" in result["rejected"]
    assert "strict_bhs_run_linkage.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.production_or_live_bhs_claimed must be false"
        in result["rejected"]
    )
    assert any("official-BHS claim wording" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_mock_runtime_and_cpu_fallback() -> None:
    packet = _valid_local_packet()
    packet["runtime_smoke_refs"]["provider_id"] = "mock_openai"
    packet["runtime_smoke_refs"]["runtime_kind"] = "cpu_only_runtime"
    packet["runtime_smoke_refs"]["mock_runtime"] = True
    packet["runtime_smoke_refs"]["cpu_only"] = True
    packet["runtime_smoke_refs"]["gpu_execution_observed"] = False
    packet["model_gpu_provenance_refs"]["model_id"] = "fixture-model"
    packet["node_allocatable_gpu_refs"]["allocatable_gpu_count"] = 0
    packet["node_allocatable_gpu_refs"]["no_cpu_fallback"] = False

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "runtime_smoke_refs.provider_id must not be mock or fixture" in (
        result["rejected"]
    )
    assert "runtime_smoke_refs.runtime_kind must be local_openai_compatible_gpu" in (
        result["rejected"]
    )
    assert "runtime_smoke_refs.mock_runtime must be false" in result["rejected"]
    assert "runtime_smoke_refs.cpu_only must be false" in result["rejected"]
    assert "runtime_smoke_refs.gpu_execution_observed must be true" in (
        result["rejected"]
    )
    assert "node_allocatable_gpu_refs.allocatable_gpu_count must be at least 1" in (
        result["rejected"]
    )
    assert "node_allocatable_gpu_refs.no_cpu_fallback must be true" in (
        result["rejected"]
    )
    assert any("model_id must not be a mock or fixture model" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def test_rejects_unscheduled_or_unready_gpu_operator() -> None:
    packet = _valid_local_packet()
    packet["scheduled_worker_pod_refs"]["scheduled"] = False
    packet["scheduled_worker_pod_refs"]["ready"] = False
    packet["gpu_operator_device_plugin_refs"]["operator_ready"] = False
    packet["gpu_operator_device_plugin_refs"]["device_plugin_ready"] = False
    packet["gpu_operator_device_plugin_refs"]["healthy_gpu_node_count"] = 0

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "scheduled_worker_pod_refs.scheduled must be true" in result["rejected"]
    assert "scheduled_worker_pod_refs.ready must be true" in result["rejected"]
    assert "gpu_operator_device_plugin_refs.operator_ready must be true" in (
        result["rejected"]
    )
    assert "gpu_operator_device_plugin_refs.device_plugin_ready must be true" in (
        result["rejected"]
    )
    assert (
        "gpu_operator_device_plugin_refs.healthy_gpu_node_count must be at least 1"
        in result["rejected"]
    )


def test_rejects_bad_digest() -> None:
    packet = _valid_local_packet()
    packet["runtime_smoke_refs"]["normalized_response_sha256"] = "not-sha"
    packet["command_transcripts_digests"]["runtime_smoke_command_sha256"] = "not-sha"

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "runtime_smoke_refs.normalized_response_sha256 must be SHA-256" in (
        result["rejected"]
    )
    assert "command_transcripts_digests.runtime_smoke_command_sha256 must be SHA-256" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_stale_commit_and_range() -> None:
    packet = _valid_local_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_commit_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["aggregate_ledger_refs"]["current_commit_sha"] = stale_sha
    packet["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    packet["strict_bhs_run_linkage"]["current_commit_sha"] = stale_sha
    packet["strict_bhs_run_linkage"]["reviewed_commit_range"] = stale_range

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert result["claimable_100"] is False


def test_rejects_self_review_and_secret_like_keys() -> None:
    packet = _valid_local_packet()
    packet["independent_review_refs"]["reviewer_id"] = "codex-worker-phase24"
    packet["runtime_smoke_refs"]["api_key"] = "redacted"

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "independent_review_refs.reviewer_id must differ from implementer_id" in (
        result["rejected"]
    )
    assert "runtime_smoke_refs.api_key must not contain secret-like keys" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0


@pytest.mark.parametrize("payload", [None, 42, "packet", ["not", "a", "dict"]])
def test_rejects_non_mapping_payload(payload: object) -> None:
    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert result["template_shape_valid"] is False
    assert (
        "PHASE-24 GPU/runtime live-smoke acceptance packet must be a JSON object"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_template_validator_rejects_non_mapping_payload() -> None:
    result = validate_gpu_runtime_live_smoke_acceptance_packet_template(42)

    assert result["template_shape_valid"] is False
    assert (
        "PHASE-24 GPU/runtime live-smoke acceptance packet must be a JSON object"
        in result["rejected"]
    )


def test_rejects_template_placeholders_and_unresolved_values() -> None:
    packet = _valid_local_packet()
    packet["scheduled_worker_pod_refs"]["pod_name"] = "<POD_NAME>"
    packet["runtime_smoke_refs"]["provider_id"] = "TBD"

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "scheduled_worker_pod_refs.pod_name must not contain template placeholders"
        in result["rejected"]
    )
    assert (
        "runtime_smoke_refs.provider_id must not contain unresolved placeholder values"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_ref_pointing_at_template_artifact() -> None:
    packet = _valid_local_packet()
    packet["runtime_smoke_refs"]["smoke_artifact_ref"] = (
        "evidence://phase24-acceptance/runtime/smoke-artifact.template.json"
    )

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_smoke_refs.smoke_artifact_ref must not reference a template artifact"
        in result["rejected"]
    )


def test_rejects_non_github_pr_ref() -> None:
    packet = _valid_local_packet()
    packet["pr_check_refs"]["pr_ref"] = (
        "https://gitlab.com/acme/edc-translation/-/merge_requests/24"
    )

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "pr_check_refs.pr_ref must be a GitHub PR URL" in result["rejected"]


def test_rejects_empty_or_nonstring_strict_bhs_evidence_refs() -> None:
    empty = _valid_local_packet()
    empty["strict_bhs_run_linkage"]["evidence_artifact_refs"] = []
    empty_result = validate_gpu_runtime_live_smoke_acceptance_packet(
        empty,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert empty_result["packet_shape_valid"] is False
    assert (
        "strict_bhs_run_linkage.evidence_artifact_refs must be non-empty"
        in empty_result["rejected"]
    )

    bad = _valid_local_packet()
    bad["strict_bhs_run_linkage"]["evidence_artifact_refs"] = ["   "]
    bad_result = validate_gpu_runtime_live_smoke_acceptance_packet(
        bad,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert bad_result["packet_shape_valid"] is False
    assert (
        "strict_bhs_run_linkage.evidence_artifact_refs must contain only refs"
        in bad_result["rejected"]
    )


def test_rejects_unaccepted_review_status() -> None:
    packet = _valid_local_packet()
    packet["independent_review_refs"]["review_status"] = "in_progress"

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "independent_review_refs.review_status must be an accepted nonclaiming review status"
        in result["rejected"]
    )


@pytest.mark.parametrize(
    ("restart_count", "expected"),
    [
        (-1, "scheduled_worker_pod_refs.restart_count must be non-negative"),
        (True, "scheduled_worker_pod_refs.restart_count must be an integer"),
        ("0", "scheduled_worker_pod_refs.restart_count must be an integer"),
    ],
)
def test_rejects_invalid_restart_count(restart_count: object, expected: str) -> None:
    packet = _valid_local_packet()
    packet["scheduled_worker_pod_refs"]["restart_count"] = restart_count

    result = validate_gpu_runtime_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert expected in result["rejected"]


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_local_packet() -> dict:
    packet = deepcopy(_template_payload())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_acceptance_shape_only"
    packet["template_notice"] = (
        "Supplied shape only; local validation does not prove GPU/runtime "
        "readiness or raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/bhs-lowest-44-16-22-24-25",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "PHASE-24 GPU/runtime scheduling acceptance",
    }
    packet["scheduled_worker_pod_refs"] = {
        "worker_pod_ref": "evidence://phase24-acceptance/k8s/worker-pod.json",
        "worker_pod_sha256": SHA_A,
        "namespace": "edc-translation",
        "pod_name": "edc-translation-worker-gpu-0",
        "workload_ref": "evidence://phase24-acceptance/k8s/worker-workload.json",
        "workload_sha256": SHA_B,
        "scheduling_event_ref": "evidence://phase24-acceptance/k8s/scheduling-events.jsonl",
        "scheduling_event_sha256": SHA_C,
        "node_name_ref": "evidence://phase24-acceptance/k8s/node-name.txt",
        "node_name_sha256": SHA_D,
        "approved_worker_pod": True,
        "scheduled": True,
        "ready": True,
        "restart_count": 0,
    }
    packet["gpu_operator_device_plugin_refs"] = {
        "gpu_operator_status_ref": "evidence://phase24-acceptance/gpu/operator-status.json",
        "gpu_operator_status_sha256": SHA_E,
        "device_plugin_daemonset_ref": "evidence://phase24-acceptance/gpu/device-plugin.json",
        "device_plugin_daemonset_sha256": SHA_F,
        "driver_status_ref": "evidence://phase24-acceptance/gpu/driver-status.json",
        "driver_status_sha256": SHA_1,
        "operator_ready": True,
        "device_plugin_ready": True,
        "driver_ready": True,
        "healthy_gpu_node_count": 1,
    }
    packet["node_allocatable_gpu_refs"] = {
        "node_allocatable_ref": "evidence://phase24-acceptance/gpu/node-allocatable.json",
        "node_allocatable_sha256": SHA_2,
        "kubelet_capacity_ref": "evidence://phase24-acceptance/gpu/kubelet-capacity.json",
        "kubelet_capacity_sha256": SHA_3,
        "approved_node_pool_ref": "evidence://phase24-acceptance/gpu/approved-node-pool.json",
        "approved_node_pool_sha256": SHA_4,
        "resource_name": "nvidia.com/gpu",
        "requested_gpu_count": 1,
        "allocatable_gpu_count": 1,
        "allocatable_matches_request": True,
        "no_cpu_fallback": True,
    }
    packet["runtime_smoke_refs"] = {
        "runtime_kind": "local_openai_compatible_gpu",
        "provider_id": "local_openai_compat",
        "endpoint_identity_ref": "evidence://phase24-acceptance/runtime/endpoint.json",
        "endpoint_identity_sha256": SHA_5,
        "smoke_artifact_ref": "evidence://phase24-acceptance/runtime/smoke-artifact.json",
        "smoke_artifact_sha256": SHA_6,
        "request_artifact_ref": "evidence://phase24-acceptance/runtime/request.redacted.json",
        "request_artifact_sha256": SHA_7,
        "response_artifact_ref": "evidence://phase24-acceptance/runtime/response.redacted.json",
        "response_artifact_sha256": SHA_8,
        "normalized_response_sha256": SHA_9,
        "runtime_version_ref": "evidence://phase24-acceptance/runtime/version.txt",
        "runtime_version_sha256": SHA_A,
        "exit_code": 0,
        "non_mock_runtime": True,
        "mock_runtime": False,
        "live_request_executed": True,
        "gpu_execution_observed": True,
        "cpu_only": False,
    }
    packet["model_gpu_provenance_refs"] = {
        "model_id": "qwen36-heretic-48k",
        "model_identity_ref": "evidence://phase24-acceptance/model/identity.json",
        "model_identity_sha256": SHA_B,
        "model_provenance_ref": "evidence://phase24-acceptance/model/provenance.json",
        "model_provenance_sha256": SHA_C,
        "model_license_ref": "evidence://phase24-acceptance/model/license.txt",
        "model_license_sha256": SHA_D,
        "gpu_inventory_ref": "evidence://phase24-acceptance/gpu/inventory.json",
        "gpu_inventory_sha256": SHA_E,
        "gpu_profile_ref": "evidence://phase24-acceptance/gpu/profile.json",
        "gpu_profile_sha256": SHA_F,
        "gpu_driver_runtime_ref": "evidence://phase24-acceptance/gpu/driver-runtime.json",
        "gpu_driver_runtime_sha256": SHA_1,
        "approved_model": True,
        "approved_gpu_profile": True,
        "no_fixture_model_id": True,
    }
    packet["command_transcripts_digests"] = {
        "scheduling_command_ref": "evidence://phase24-acceptance/commands/scheduling-command.txt",
        "scheduling_command_sha256": SHA_2,
        "scheduling_transcript_ref": "evidence://phase24-acceptance/commands/scheduling.jsonl",
        "scheduling_transcript_sha256": SHA_3,
        "gpu_status_command_ref": "evidence://phase24-acceptance/commands/gpu-status-command.txt",
        "gpu_status_command_sha256": SHA_4,
        "gpu_status_transcript_ref": "evidence://phase24-acceptance/commands/gpu-status.jsonl",
        "gpu_status_transcript_sha256": SHA_5,
        "runtime_smoke_command_ref": "evidence://phase24-acceptance/commands/runtime-smoke-command.txt",
        "runtime_smoke_command_sha256": SHA_6,
        "runtime_smoke_transcript_ref": "evidence://phase24-acceptance/commands/runtime-smoke.jsonl",
        "runtime_smoke_transcript_sha256": SHA_7,
        "captured_at": "2026-05-24T12:01:00Z",
        "exit_code": 0,
    }
    packet["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": "evidence://phase24-acceptance/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": SHA_8,
        "aggregate_review_ref": "evidence://phase24-acceptance/aggregate/review.json",
        "aggregate_review_sha256": SHA_9,
        "bhs_ledger_ref": "evidence://phase24-acceptance/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_A,
        "ledger_delta_ref": "evidence://phase24-acceptance/ledger/delta.json",
        "ledger_delta_sha256": SHA_B,
        "refs_bind_current_commit": True,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    packet["strict_bhs_run_linkage"] = {
        "strict_mode": True,
        "manifest_ref": "evidence://phase24-acceptance/bhs-run/strict-manifest.json",
        "manifest_sha256": SHA_C,
        "command_ref": "evidence://phase24-acceptance/bhs-run/strict-command.txt",
        "command_sha256": SHA_D,
        "exit_code": 1,
        "claimable_100": False,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "evidence_artifact_refs": [
            "evidence://phase24-acceptance/packets/gpu-runtime-live-smoke.json"
        ],
    }
    packet["pr_check_refs"] = {
        "pr_ref": "https://github.com/acme/edc-translation/pull/24",
        "pr_review_ref": "evidence://phase24-acceptance/pr/review.json",
        "hosted_ci_check_ref": "evidence://phase24-acceptance/pr/hosted-ci-check.json",
        "hosted_ci_check_sha256": SHA_E,
        "branch_policy_ref": "evidence://phase24-acceptance/pr/branch-policy.json",
        "branch_policy_sha256": SHA_F,
        "bhk_gate_check_ref": "evidence://phase24-acceptance/pr/bhk-gate-check.json",
        "bhk_gate_check_sha256": SHA_1,
    }
    packet["independent_review_refs"] = {
        "reviewer_id": "phase24-independent-reviewer",
        "reviewer_identity_ref": "evidence://phase24-acceptance/reviewer/identity.json",
        "reviewer_identity_sha256": SHA_2,
        "reviewer_authority_ref": "evidence://phase24-acceptance/reviewer/authority.json",
        "reviewer_authority_sha256": SHA_3,
        "reviewer_separation_ref": "evidence://phase24-acceptance/reviewer/separation.json",
        "reviewer_separation_sha256": SHA_4,
        "authority_scope": "PHASE-24 local acceptance shape review only",
        "reviewed_at": "2026-05-24T12:05:00Z",
        "review_status": "reviewed_local_acceptance_shape_only",
        "independent": True,
        "no_self_review": True,
        "implementer_id": "codex-worker-phase24",
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_bhs_claimed": False,
        "phase24_bhs_100_claimed": False,
        "helper_claims_runtime_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "template_is_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_score_authority_attached": False,
    }
    packet["remaining_blockers"] = [
        "shape-only validation cannot authenticate refs or reviewer authority",
        "official BHS remains 0 until real GPU/runtime evidence is reviewed",
    ]
    return packet
