from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.gpu_runtime_current_head_scheduling_closure_acceptance_packet import (
    CURRENT_PHASE24_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    gpu_runtime_current_head_scheduling_closure_acceptance_packet_template,
    load_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template,
    phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_blockers,
    phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_contract,
    phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_summary,
    validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "gpu-runtime-current-head-scheduling-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase24"
SHA_A = "a1" * 32
SHA_B = "b2" * 32
SHA_C = "c3" * 32
SHA_D = "d4" * 32
SHA_E = "e5" * 32
SHA_F = "f6" * 32
SHA_1 = "10" * 32
SHA_2 = "21" * 32
SHA_3 = "32" * 32
SHA_4 = "43" * 32
SHA_5 = "54" * 32
SHA_6 = "65" * 32
SHA_7 = "76" * 32
SHA_8 = "87" * 32
SHA_9 = "98" * 32


def test_contract_is_fail_closed_current_head_and_nonclaiming() -> None:
    contract = (
        phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == "PHASE-24"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_real_scheduled_approved_worker_pod"] is True
    assert contract["requires_gpu_operator_device_plugin_status"] is True
    assert contract["requires_node_allocatable_gpu_proof"] is True
    assert contract["requires_non_mock_runtime_smoke"] is True
    assert contract["requires_model_gpu_provenance"] is True
    assert contract["requires_reviewed_command_transcripts_and_digests"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_review"] is True
    assert contract["requires_fresh_runtime_and_review_refs"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["rejects_official_bhs_or_bhs100_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["phase24_score_context"] == CURRENT_PHASE24_SCORE_CONTEXT
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = (
        load_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = (
        load_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    direct_helper_result = (
        validate_template_dict(
            gpu_runtime_current_head_scheduling_closure_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result, direct_helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["current_head_closure_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["helper_verifies_artifact_existence"] is False
        assert result["local_shape_validation_can_raise_official_bhs"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_valid_current_head_packet_validates_shape_only() -> None:
    payload = _valid_packet()
    result = validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )
    summary = phase24_gpu_runtime_current_head_scheduling_closure_acceptance_packet_summary(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["current_head_closure_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["scheduled_worker_pod_ref"] == (
        "evidence://phase24/current-head/k8s/worker-pod.redacted.json"
    )
    assert result["runtime_smoke_ref"] == (
        "evidence://phase24/current-head/runtime/smoke-artifact.json"
    )
    assert result["model_provenance_ref"] == (
        "evidence://phase24/current-head/model/provenance.json"
    )
    assert result["strict_bhs_run_manifest_ref"] == (
        "evidence://phase24/current-head/bhs-run/strict-manifest.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase24/current-head/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase24/current-head/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/24"
    assert result["reviewer_id"] == "phase24-independent-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["phase24_score_context"] == CURRENT_PHASE24_SCORE_CONTEXT
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False


def test_rejects_template_as_packet_and_supplied_placeholders() -> None:
    template_payload = _template_payload()
    template_result = (
        validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
            template_payload,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
        )
    )

    payload = _valid_packet()
    payload["runtime_smoke_artifact"]["smoke_artifact_ref"] = "<placeholder>"
    payload["review_subject"]["current_commit_ref"] = "todo"

    supplied_result = (
        validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
            payload,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
        )
    )

    assert template_result["packet_shape_valid"] is False
    assert (
        "PHASE-24 current-HEAD scheduling closure template must not be used as evidence"
        in template_result["rejected"]
    )
    assert supplied_result["packet_shape_valid"] is False
    assert any("placeholder" in item for item in supplied_result["rejected"])
    assert supplied_result["official_bhs_score"] == 0


def test_rejects_missing_required_runtime_aggregate_and_pr_refs() -> None:
    payload = _valid_packet()
    payload.pop("gpu_operator_device_plugin_status")
    del payload["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del payload["pr_check_refs"]["hosted_ci_check_ref"]

    result = validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "gpu_operator_device_plugin_status" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.hosted_ci_check_ref" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_stale_current_head_and_reviewed_range_across_sections() -> None:
    payload = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    payload["review_subject"]["current_head_sha"] = stale_sha
    payload["approved_worker_pod"]["current_head_sha"] = stale_sha
    payload["runtime_smoke_artifact"]["reviewed_commit_range"] = stale_range
    payload["command_transcript_digest_refs"]["current_head_sha"] = stale_sha
    payload["strict_bhs_run_linkage"]["current_head_sha"] = stale_sha
    payload["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    payload["pr_check_refs"]["head_sha"] = stale_sha
    payload["independent_review_refs"]["reviewed_commit_range"] = stale_range

    result = validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "approved_worker_pod.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "runtime_smoke_artifact.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert "strict_bhs_run_linkage.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "pr_check_refs.head_sha does not match current HEAD" in result["rejected"]
    assert (
        "independent_review_refs.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )


def test_rejects_gpu_scheduling_operator_allocatable_and_runtime_gaps() -> None:
    payload = _valid_packet()
    payload["approved_worker_pod"]["scheduled"] = False
    payload["approved_worker_pod"]["ready"] = False
    payload["approved_worker_pod"]["gpu_request_count"] = 0
    payload["gpu_operator_device_plugin_status"]["operator_ready"] = False
    payload["gpu_operator_device_plugin_status"]["device_plugin_ready"] = False
    payload["gpu_operator_device_plugin_status"]["healthy_gpu_node_count"] = 0
    payload["node_allocatable_gpu_proof"]["resource_name"] = "cpu"
    payload["node_allocatable_gpu_proof"]["allocatable_gpu_count"] = 0
    payload["node_allocatable_gpu_proof"]["no_cpu_fallback"] = False
    payload["runtime_smoke_artifact"]["provider_id"] = "mock_openai"
    payload["runtime_smoke_artifact"]["model_id"] = "fixture-model"
    payload["runtime_smoke_artifact"]["mock_runtime"] = True
    payload["runtime_smoke_artifact"]["gpu_execution_observed"] = False
    payload["runtime_smoke_artifact"]["cpu_only"] = True
    payload["model_gpu_provenance"]["model_id"] = "fake-model"
    payload["model_gpu_provenance"]["approved_model"] = False

    result = validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "approved_worker_pod.scheduled must be true" in result["rejected"]
    assert "approved_worker_pod.ready must be true" in result["rejected"]
    assert "approved_worker_pod.gpu_request_count must be at least 1" in (
        result["rejected"]
    )
    assert (
        "gpu_operator_device_plugin_status.operator_ready must be true"
        in result["rejected"]
    )
    assert (
        "gpu_operator_device_plugin_status.healthy_gpu_node_count must be at least 1"
        in result["rejected"]
    )
    assert "node_allocatable_gpu_proof.resource_name must be nvidia.com/gpu" in (
        result["rejected"]
    )
    assert "node_allocatable_gpu_proof.no_cpu_fallback must be true" in (
        result["rejected"]
    )
    assert "runtime_smoke_artifact.provider_id must not be mock/fake" in (
        result["rejected"]
    )
    assert "runtime_smoke_artifact.mock_runtime must be false" in result["rejected"]
    assert "runtime_smoke_artifact.gpu_execution_observed must be true" in (
        result["rejected"]
    )
    assert "model_gpu_provenance.approved_model must be true" in result["rejected"]


def test_rejects_stale_runtime_and_review_data() -> None:
    payload = _valid_packet()
    payload["approved_worker_pod"]["observed_at"] = "2026-05-22T12:00:00Z"
    payload["gpu_operator_device_plugin_status"]["status"] = "stale"
    payload["freshness_policy"]["oldest_runtime_observed_at"] = (
        "2026-05-22T12:00:00Z"
    )
    payload["freshness_policy"]["stale_after"] = "2026-05-24T12:10:00Z"
    payload["freshness_policy"]["all_runtime_refs_within_window"] = False

    result = validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "gpu_operator_device_plugin_status.status must be a nonclaiming packet status" in (
        result["rejected"]
    )
    assert "gpu_operator_device_plugin_status.status must not mark data stale or expired" in (
        result["rejected"]
    )
    assert "freshness_policy.stale_after must be after generated_at" in (
        result["rejected"]
    )
    assert "freshness_policy.all_runtime_refs_within_window must be true" in (
        result["rejected"]
    )
    assert "approved_worker_pod.observed_at is stale for the configured freshness window" in (
        result["rejected"]
    )
    assert "freshness_policy.oldest_runtime_observed_at is stale for the configured freshness window" in (
        result["rejected"]
    )


def test_rejects_command_strict_bhs_aggregate_pr_and_review_gaps() -> None:
    payload = _valid_packet()
    payload["command_transcript_digest_refs"]["scheduling_command_sha256"] = "bad"
    payload["command_transcript_digest_refs"]["command_digest_matches_artifacts"] = False
    payload["command_transcript_digest_refs"]["transcripts_redacted"] = False
    payload["strict_bhs_run_linkage"]["evidence_artifact_refs"] = [
        payload["approved_worker_pod"]["reviewed_transcript_ref"]
    ]
    payload["strict_bhs_run_linkage"]["includes_runtime_smoke_artifact"] = False
    payload["strict_bhs_run_linkage"]["exit_code"] = 0
    payload["aggregate_ledger_refs"]["refs_bind_current_commit"] = False
    payload["pr_check_refs"]["pr_ref"] = "https://example.com/pull/24"
    payload["pr_check_refs"]["required_checks_passed"] = False
    payload["independent_review_refs"]["reviewer_id"] = IMPLEMENTER_ID
    payload["independent_review_refs"]["independent"] = False
    payload["independent_review_refs"]["no_self_review"] = False

    result = validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "command_transcript_digest_refs.scheduling_command_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert (
        "command_transcript_digest_refs.command_digest_matches_artifacts must be true"
        in result["rejected"]
    )
    assert "command_transcript_digest_refs.transcripts_redacted must be true" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.includes_runtime_smoke_artifact must be true" in (
        result["rejected"]
    )
    assert (
        "strict_bhs_run_linkage.evidence_artifact_refs must include the runtime smoke artifact ref"
        in result["rejected"]
    )
    assert "strict_bhs_run_linkage.exit_code must remain blocked at 1" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.refs_bind_current_commit must be true" in (
        result["rejected"]
    )
    assert "pr_check_refs.pr_ref must be a GitHub PR URL" in result["rejected"]
    assert "pr_check_refs.required_checks_passed must be true" in result["rejected"]
    assert "independent_review_refs.independent must be true" in result["rejected"]
    assert "independent_review_refs.no_self_review must be true" in result["rejected"]
    assert "independent_review_refs.reviewer_id must not match current worker" in (
        result["rejected"]
    )


def test_rejects_official_bhs_overclaims_secrets_and_incomplete_blockers() -> None:
    payload = _valid_packet()
    payload["evidence_status"] = "passed"
    payload["strict_bhs_run_linkage"]["phase24_score"] = 100
    payload["strict_bhs_run_linkage"]["official_bhs_score"] = 100
    payload["strict_bhs_run_linkage"]["claimable_100"] = True
    payload["independent_review_refs"]["status"] = "approved"
    payload["independent_review_refs"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["helper_claims_runtime_smoke_success"] = True
    payload["claimability_guardrails"]["independent_review_accepted"] = True
    payload["claimability_guardrails"]["notes"] = "claimable_100=true"
    payload["remaining_blockers"] = ["scheduled worker pod only"]

    result = validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "evidence_status must be shape_only_not_official" in result["rejected"]
    assert "evidence_status must not claim passed/approved status" in result["rejected"]
    assert "strict_bhs_run_linkage.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.claimable_100 must be false" in result["rejected"]
    assert "strict_bhs_run_linkage.phase24_score must not be 100" in (
        result["rejected"]
    )
    assert "independent_review_refs.status must not claim passed/approved status" in (
        result["rejected"]
    )
    assert any("api_key must not contain secret-like keys" in item for item in result["rejected"])
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.helper_claims_runtime_smoke_success must be false"
        in result["rejected"]
    )
    assert "claimability_guardrails.independent_review_accepted must be false" in (
        result["rejected"]
    )
    assert any("claimable wording" in item for item in result["rejected"])
    assert "remaining_blockers must acknowledge GPU operator/device plugin" in (
        result["rejected"]
    )
    assert "remaining_blockers must acknowledge official BHS nonclaiming boundary" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def validate_template_dict(payload: dict) -> dict:
    from edc_translation.gpu_runtime_current_head_scheduling_closure_acceptance_packet import (
        validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template,
    )

    return (
        validate_gpu_runtime_current_head_scheduling_closure_acceptance_packet_template(
            payload
        )
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "shape_only_not_official"
    payload["template_notice"] = (
        "Supplied PHASE-24 current-HEAD refs are shape-only for external "
        "review and cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-44-16-19-22-24",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:10:00Z",
        "current_commit_ref": "gh://acme/edc-translation/commit/current-head",
        "reviewed_range_ref": "gh://acme/edc-translation/range/current-head",
        "binding_status": "current_head_range_bound_shape_only",
    }
    payload["approved_worker_pod"] = {
        "status": "real_ref_supplied",
        "namespace": "edc-translation",
        "pod_name": "edc-translation-worker-gpu-0",
        "pod_uid_ref": "evidence://phase24/current-head/k8s/pod-uid.txt",
        "pod_uid_sha256": SHA_A,
        "workload_ref": "evidence://phase24/current-head/k8s/worker-workload.json",
        "workload_sha256": SHA_B,
        "service_account_ref": (
            "evidence://phase24/current-head/k8s/service-account.json"
        ),
        "service_account_sha256": SHA_C,
        "scheduler_event_ref": (
            "evidence://phase24/current-head/k8s/scheduler-events.jsonl"
        ),
        "scheduler_event_sha256": SHA_D,
        "node_name": "gpu-node-a",
        "node_name_ref": "evidence://phase24/current-head/k8s/node-name.txt",
        "node_name_sha256": SHA_E,
        "gpu_request_count": 1,
        "gpu_limit_count": 1,
        "approved_worker_pod": True,
        "scheduled": True,
        "ready": True,
        "restart_count": 0,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "observed_at": "2026-05-24T12:00:00Z",
        "reviewed_transcript_ref": (
            "evidence://phase24/current-head/k8s/worker-pod.redacted.json"
        ),
        "reviewed_transcript_sha256": SHA_F,
    }
    payload["gpu_operator_device_plugin_status"] = {
        "status": "real_ref_supplied",
        "gpu_operator_status_ref": (
            "evidence://phase24/current-head/gpu/operator-status.json"
        ),
        "gpu_operator_status_sha256": SHA_1,
        "device_plugin_daemonset_ref": (
            "evidence://phase24/current-head/gpu/device-plugin-daemonset.json"
        ),
        "device_plugin_daemonset_sha256": SHA_2,
        "device_plugin_pods_ref": (
            "evidence://phase24/current-head/gpu/device-plugin-pods.json"
        ),
        "device_plugin_pods_sha256": SHA_3,
        "driver_status_ref": "evidence://phase24/current-head/gpu/driver-status.json",
        "driver_status_sha256": SHA_4,
        "nvidia_smi_ref": "evidence://phase24/current-head/gpu/nvidia-smi.txt",
        "nvidia_smi_sha256": SHA_5,
        "operator_ready": True,
        "device_plugin_ready": True,
        "driver_ready": True,
        "healthy_gpu_node_count": 1,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "observed_at": "2026-05-24T12:01:00Z",
    }
    payload["node_allocatable_gpu_proof"] = {
        "status": "real_ref_supplied",
        "node_allocatable_ref": (
            "evidence://phase24/current-head/gpu/node-allocatable.json"
        ),
        "node_allocatable_sha256": SHA_6,
        "node_capacity_ref": "evidence://phase24/current-head/gpu/node-capacity.json",
        "node_capacity_sha256": SHA_7,
        "kubelet_describe_ref": (
            "evidence://phase24/current-head/gpu/kubelet-describe.json"
        ),
        "kubelet_describe_sha256": SHA_8,
        "approved_node_pool_ref": (
            "evidence://phase24/current-head/gpu/approved-node-pool.json"
        ),
        "approved_node_pool_sha256": SHA_9,
        "resource_name": "nvidia.com/gpu",
        "requested_gpu_count": 1,
        "allocatable_gpu_count": 1,
        "capacity_gpu_count": 1,
        "allocatable_covers_request": True,
        "no_cpu_fallback": True,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "observed_at": "2026-05-24T12:02:00Z",
    }
    payload["runtime_smoke_artifact"] = {
        "status": "real_ref_supplied",
        "runtime_kind": "local_openai_compatible_gpu",
        "provider_id": "approved-openai-compatible-gpu-runtime",
        "endpoint_identity_ref": (
            "evidence://phase24/current-head/runtime/endpoint.json"
        ),
        "endpoint_identity_sha256": SHA_A,
        "smoke_artifact_ref": (
            "evidence://phase24/current-head/runtime/smoke-artifact.json"
        ),
        "smoke_artifact_sha256": SHA_B,
        "request_artifact_ref": (
            "evidence://phase24/current-head/runtime/request.redacted.json"
        ),
        "request_artifact_sha256": SHA_C,
        "response_artifact_ref": (
            "evidence://phase24/current-head/runtime/response.redacted.json"
        ),
        "response_artifact_sha256": SHA_D,
        "normalized_response_sha256": SHA_E,
        "runtime_version_ref": (
            "evidence://phase24/current-head/runtime/version.txt"
        ),
        "runtime_version_sha256": SHA_F,
        "model_id": "qwen36-heretic-48k",
        "exit_code": 0,
        "non_mock_runtime": True,
        "mock_runtime": False,
        "live_request_executed": True,
        "gpu_execution_observed": True,
        "cpu_only": False,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "executed_at": "2026-05-24T12:03:00Z",
    }
    payload["model_gpu_provenance"] = {
        "status": "real_ref_supplied",
        "model_id": "qwen36-heretic-48k",
        "model_identity_ref": "evidence://phase24/current-head/model/identity.json",
        "model_identity_sha256": SHA_1,
        "model_provenance_ref": (
            "evidence://phase24/current-head/model/provenance.json"
        ),
        "model_provenance_sha256": SHA_2,
        "model_digest_ref": "evidence://phase24/current-head/model/digest.txt",
        "model_digest_sha256": SHA_3,
        "model_license_ref": "evidence://phase24/current-head/model/license.txt",
        "model_license_sha256": SHA_4,
        "gpu_inventory_ref": "evidence://phase24/current-head/gpu/inventory.json",
        "gpu_inventory_sha256": SHA_5,
        "gpu_profile_ref": "evidence://phase24/current-head/gpu/profile.json",
        "gpu_profile_sha256": SHA_6,
        "gpu_driver_runtime_ref": (
            "evidence://phase24/current-head/gpu/driver-runtime.json"
        ),
        "gpu_driver_runtime_sha256": SHA_7,
        "cuda_runtime_ref": "evidence://phase24/current-head/gpu/cuda-runtime.txt",
        "cuda_runtime_sha256": SHA_8,
        "approved_model": True,
        "approved_gpu_profile": True,
        "no_fixture_model_id": True,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:04:00Z",
    }
    payload["command_transcript_digest_refs"] = {
        "status": "real_ref_supplied",
        "scheduling_command_ref": (
            "evidence://phase24/current-head/commands/scheduling-command.txt"
        ),
        "scheduling_command_sha256": SHA_9,
        "scheduling_transcript_ref": (
            "evidence://phase24/current-head/commands/scheduling.redacted.jsonl"
        ),
        "scheduling_transcript_sha256": SHA_A,
        "gpu_status_command_ref": (
            "evidence://phase24/current-head/commands/gpu-status-command.txt"
        ),
        "gpu_status_command_sha256": SHA_B,
        "gpu_status_transcript_ref": (
            "evidence://phase24/current-head/commands/gpu-status.redacted.jsonl"
        ),
        "gpu_status_transcript_sha256": SHA_C,
        "runtime_smoke_command_ref": (
            "evidence://phase24/current-head/commands/runtime-smoke-command.txt"
        ),
        "runtime_smoke_command_sha256": SHA_D,
        "runtime_smoke_transcript_ref": (
            "evidence://phase24/current-head/commands/runtime-smoke.redacted.jsonl"
        ),
        "runtime_smoke_transcript_sha256": SHA_E,
        "digest_manifest_ref": (
            "evidence://phase24/current-head/commands/digest-manifest.json"
        ),
        "digest_manifest_sha256": SHA_F,
        "redaction_review_ref": (
            "evidence://phase24/current-head/commands/redaction-review.json"
        ),
        "redaction_review_sha256": SHA_1,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:05:00Z",
        "command_digest_matches_artifacts": True,
        "transcripts_redacted": True,
    }
    payload["strict_bhs_run_linkage"] = {
        "status": "external_review_pending",
        "strict_mode": True,
        "manifest_ref": "evidence://phase24/current-head/bhs-run/strict-manifest.json",
        "manifest_sha256": SHA_2,
        "result_ref": "evidence://phase24/current-head/bhs-run/result.json",
        "result_sha256": SHA_3,
        "command_ref": "evidence://phase24/current-head/bhs-run/command.txt",
        "command_sha256": SHA_4,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "evidence_artifact_refs": [
            payload["approved_worker_pod"]["reviewed_transcript_ref"],
            payload["runtime_smoke_artifact"]["smoke_artifact_ref"],
        ],
        "includes_gpu_scheduling_artifact": True,
        "includes_runtime_smoke_artifact": True,
        "exit_code": 1,
        "phase24_score": CURRENT_PHASE24_SCORE_CONTEXT,
        "official_bhs_score": 0,
        "claimable_100": False,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "aggregate_breakdown_ref": (
            "evidence://phase24/current-head/aggregate/breakdown.json"
        ),
        "aggregate_breakdown_sha256": SHA_5,
        "aggregate_review_ref": (
            "evidence://phase24/current-head/aggregate/review.json"
        ),
        "aggregate_review_sha256": SHA_6,
        "bhs_ledger_ref": "evidence://phase24/current-head/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_7,
        "ledger_delta_ref": "evidence://phase24/current-head/ledger/delta.json",
        "ledger_delta_sha256": SHA_8,
        "refs_bind_current_commit": True,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "reviewed_at": "2026-05-24T12:06:00Z",
    }
    payload["pr_check_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "pr_ref": "https://github.com/acme/edc-translation/pull/24",
        "branch_ref": "branch:codex/bhs-lowest-44-16-19-22-24",
        "head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "hosted_ci_check_ref": "evidence://phase24/current-head/pr/hosted-ci.json",
        "hosted_ci_check_sha256": SHA_9,
        "focused_pytest_ref": "evidence://phase24/current-head/pr/focused-pytest.txt",
        "focused_pytest_sha256": SHA_A,
        "ruff_check_ref": "evidence://phase24/current-head/pr/ruff-check.txt",
        "ruff_check_sha256": SHA_B,
        "py_compile_ref": "evidence://phase24/current-head/pr/py-compile.txt",
        "py_compile_sha256": SHA_C,
        "json_validation_ref": (
            "evidence://phase24/current-head/pr/json-validation.txt"
        ),
        "json_validation_sha256": SHA_D,
        "checks_bind_current_commit": True,
        "required_checks_passed": True,
    }
    payload["independent_review_refs"] = {
        "status": "shape_only_reviewed_with_blockers",
        "reviewer_id": "phase24-independent-reviewer",
        "reviewer_identity_ref": (
            "evidence://phase24/current-head/reviewer/identity.json"
        ),
        "reviewer_identity_sha256": SHA_E,
        "reviewer_authority_ref": (
            "evidence://phase24/current-head/reviewer/authority.json"
        ),
        "reviewer_authority_sha256": SHA_F,
        "reviewer_independence_ref": (
            "evidence://phase24/current-head/reviewer/independence.json"
        ),
        "reviewer_independence_sha256": SHA_1,
        "reviewer_separation_ref": (
            "evidence://phase24/current-head/reviewer/separation.json"
        ),
        "reviewer_separation_sha256": SHA_2,
        "authority_current_as_of": "2026-05-24T12:07:00Z",
        "reviewed_at": "2026-05-24T12:08:00Z",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "implementer_id": IMPLEMENTER_ID,
        "independent": True,
        "no_self_review": True,
        "reviewer_accepts_shape_only": True,
    }
    payload["freshness_policy"] = {
        "generated_at": "2026-05-24T12:10:00Z",
        "max_artifact_age_hours": 24,
        "max_review_age_hours": 72,
        "oldest_runtime_observed_at": "2026-05-24T12:00:00Z",
        "newest_runtime_observed_at": "2026-05-24T12:05:00Z",
        "current_head_checked_at": "2026-05-24T12:09:00Z",
        "stale_after": "2026-05-25T12:10:00Z",
        "all_runtime_refs_within_window": True,
        "all_review_refs_within_window": True,
    }
    payload["claimability_guardrails"] = {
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
    }
    payload["remaining_blockers"] = [
        "scheduled worker pod refs require external acceptance",
        "GPU operator/device plugin and node allocatable GPU refs require external acceptance",
        "non-mock runtime smoke and model/GPU provenance require external acceptance",
        "command transcripts/digests require external acceptance",
        "aggregate and ledger refs require external acceptance",
        "PR/check refs require external acceptance",
        "independent review refs require external authentication",
        "official BHS remains nonclaiming until the official path accepts real evidence",
    ]
    return payload
