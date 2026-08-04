from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.gpu_runtime_operator_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    gpu_runtime_operator_acceptance_packet_template,
    phase24_gpu_runtime_operator_acceptance_packet_contract,
    validate_gpu_runtime_operator_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "gpu-runtime-operator-acceptance-packet.template.json"
)
HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"
BASE_SHA = "fedcba9876543210fedcba9876543210fedcba98"
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64


def test_contract_metadata_is_fail_closed_and_bhk_371() -> None:
    contract = phase24_gpu_runtime_operator_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-24"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["local_shape_only"] is True
    assert contract["helper_verifies_artifact_existence"] is False
    assert contract["runtime_operator_acceptance_verified"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["rejects_score_100_overclaims"] is True
    assert contract["rejects_local_mock_dev_proof"] is True
    assert contract["rejects_missing_runtime_families"] is True
    assert contract["required_runtime_families"] == [
        "approved_worker_pod",
        "gpu_operator",
        "device_plugin",
        "node_allocatable_gpu",
        "non_mock_runtime_smoke",
        "model_gpu_provenance",
    ]


def test_template_file_is_valid_non_evidence_shape() -> None:
    payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = validate_gpu_runtime_operator_acceptance_packet(payload)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_operator_acceptance_shape_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_generated_template_matches_template_contract() -> None:
    template = gpu_runtime_operator_acceptance_packet_template()

    assert template["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert template["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert template["brutal_honesty_kit"]["version"] == "3.7.1"
    assert template["claimability_guardrails"]["official_bhs_score"] == 0
    assert template["claimability_guardrails"]["claimable_100"] is False
    assert sorted(template["runtime_evidence_families"]) == [
        "approved_worker_pod",
        "device_plugin",
        "gpu_operator",
        "model_gpu_provenance",
        "node_allocatable_gpu",
        "non_mock_runtime_smoke",
    ]


def test_synthetic_complete_packet_shape_stays_score_zero() -> None:
    result = _validate(_packet())

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_operator_acceptance_shape_valid"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["missing_runtime_families"] == []
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["runtime_operator_acceptance_verified"] is False


def test_rejects_stale_or_mismatched_commit_binding() -> None:
    result = validate_gpu_runtime_operator_acceptance_packet(
        _packet(),
        current_commit_sha="a" * 40,
        current_commit_range=f"{'b' * 40}..{'a' * 40}",
    )

    assert result["packet_shape_valid"] is False
    assert (
        "current_commit_binding.commit_sha does not match current revision"
        in result["rejected"]
    )
    assert (
        "current_commit_binding.commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.gpu_operator.reviewed_commit_sha does not match current revision"
        in result["rejected"]
    )


def test_rejects_local_mock_or_dev_proof_refs() -> None:
    payload = _packet()
    payload["runtime_evidence_families"]["approved_worker_pod"][
        "proof_ref"
    ] = "http://localhost:8080/dev-runtime/pod.json"
    payload["runtime_evidence_families"]["gpu_operator"][
        "source_environment"
    ] = "dev-cluster"
    payload["runtime_evidence_families"]["non_mock_runtime_smoke"][
        "runtime_endpoint_ref"
    ] = "mock://fixture/runtime"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_evidence_families.approved_worker_pod.proof_ref must not reference local/mock/dev proof"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.gpu_operator.source_environment must be approved_staging_cluster or production_cluster"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.gpu_operator.source_environment must not reference local/mock/dev proof"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.non_mock_runtime_smoke.runtime_endpoint_ref must not reference local/mock/dev proof"
        in result["rejected"]
    )


def test_rejects_missing_runtime_families() -> None:
    payload = _packet()
    del payload["runtime_evidence_families"]["gpu_operator"]
    del payload["runtime_evidence_families"]["model_gpu_provenance"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert result["missing_runtime_families"] == [
        "gpu_operator",
        "model_gpu_provenance",
    ]
    assert "runtime_evidence_families.gpu_operator" in result["missing"]
    assert "runtime_evidence_families.model_gpu_provenance" in result["missing"]


def test_rejects_invalid_gpu_allocation_and_smoke_proof() -> None:
    payload = _packet()
    families = payload["runtime_evidence_families"]
    families["approved_worker_pod"]["approved_worker_pod_scheduled"] = False
    families["approved_worker_pod"]["gpu_limit_count"] = 0
    families["gpu_operator"]["operator_ready"] = False
    families["device_plugin"]["device_plugin_ready"] = False
    families["node_allocatable_gpu"]["allocatable_resource"] = "cpu"
    families["node_allocatable_gpu"]["allocatable_gpu_count"] = 0
    families["node_allocatable_gpu"]["capacity_gpu_count"] = 0
    families["non_mock_runtime_smoke"]["non_mock_runtime"] = False
    families["non_mock_runtime_smoke"]["no_mock_provider"] = False
    families["non_mock_runtime_smoke"]["gpu_execution_observed"] = False
    families["non_mock_runtime_smoke"]["response_bound_to_model"] = False
    families["non_mock_runtime_smoke"]["model_id"] = "edc-local-smoke"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_evidence_families.approved_worker_pod.approved_worker_pod_scheduled must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.approved_worker_pod.gpu_limit_count must be an integer >= 1"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.gpu_operator.operator_ready must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.device_plugin.device_plugin_ready must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.node_allocatable_gpu.allocatable_resource must be nvidia.com/gpu"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.node_allocatable_gpu.allocatable_gpu_count must be an integer >= 1"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.non_mock_runtime_smoke.non_mock_runtime must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.non_mock_runtime_smoke.model_id must not be mock/fake/local/dev"
        in result["rejected"]
    )


def test_rejects_score_100_and_claimable_overclaims() -> None:
    payload = _packet()
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["phase24_claimable_100"] = True
    payload["claimability_guardrails"]["synthetic_packet_is_evidence"] = True
    payload["runtime_evidence_families"]["gpu_operator"]["status"] = "accepted"
    payload["score100"] = True

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.phase24_claimable_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.synthetic_packet_is_evidence must be false"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.gpu_operator.status must not claim acceptance"
        in result["rejected"]
    )
    assert "runtime_evidence_families.gpu_operator.status must not claim accepted" in (
        result["rejected"]
    )
    assert "score100 must not claim BHS 100" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload):
    return validate_gpu_runtime_operator_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )


def _packet() -> dict:
    return {
        "artifact_type": PACKET_ARTIFACT_TYPE,
        "schema_version": PACKET_SCHEMA_VERSION,
        "phase_id": "PHASE-24",
        "template_only": False,
        "evidence_status": "local_operator_acceptance_shape_only",
        "generated_at": "2026-05-24T12:00:00Z",
        "template_notice": (
            "Supplied packet; local validator checks required refs only."
        ),
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "subject": {
            "repository": "EDC_TRANSLATION",
            "phase_id": "PHASE-24",
            "packet_scope": "local_shape_only",
            "operator_acceptance_scope": "requires_real_runtime_operator_artifacts",
        },
        "runtime_evidence_families": {
            "approved_worker_pod": _family(
                "approved_worker_pod",
                namespace="edc-translation-prod",
                pod_name="gpu-worker-prod-pod-7",
                pod_uid="b7e3128d-7724-41c7-9db0-d83b2ad84b79",
                service_account="edc-translation-worker",
                node_name="gpu-worker-a",
                scheduler_name="default-scheduler",
                gpu_limit_count=1,
                gpu_request_count=1,
                approved_worker_pod_scheduled=True,
            ),
            "gpu_operator": _family(
                "gpu_operator",
                operator_name="gpu-operator",
                operator_namespace="gpu-operator",
                operator_version="v24.9.2",
                operator_ready=True,
            ),
            "device_plugin": _family(
                "device_plugin",
                daemonset_name="nvidia-device-plugin-daemonset",
                device_plugin_ready=True,
                plugin_pod_count=3,
                ready_plugin_pod_count=3,
            ),
            "node_allocatable_gpu": _family(
                "node_allocatable_gpu",
                node_name="gpu-worker-a",
                allocatable_resource="nvidia.com/gpu",
                allocatable_gpu_count=1,
                capacity_gpu_count=1,
                gpu_vendor="nvidia",
            ),
            "non_mock_runtime_smoke": _family(
                "non_mock_runtime_smoke",
                runtime_endpoint_ref="evidence://phase24/runtime-endpoint.json",
                runtime_endpoint_sha256=SHA_A,
                model_id="qwen36-heretic-48k",
                smoke_result_ref="evidence://phase24/gpu-runtime-smoke.json",
                smoke_result_sha256=SHA_B,
                non_mock_runtime=True,
                no_mock_provider=True,
                gpu_execution_observed=True,
                response_bound_to_model=True,
            ),
            "model_gpu_provenance": _family(
                "model_gpu_provenance",
                model_id="qwen36-heretic-48k",
                model_provenance_ref="evidence://phase24/model-provenance.json",
                model_provenance_sha256=SHA_C,
                model_digest_ref="evidence://phase24/model-digest.txt",
                model_digest_sha256=SHA_D,
                gpu_driver_version_ref="evidence://phase24/gpu-driver-version.txt",
                gpu_driver_version_sha256=SHA_E,
                cuda_runtime_ref="evidence://phase24/cuda-runtime.txt",
                cuda_runtime_sha256=SHA_F,
            ),
        },
        "current_commit_binding": {
            "repository": "EDC_TRANSLATION",
            "branch": "codex/bhs-lowest-30-43-44-16-24",
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "git_status_ref": "evidence://phase24/git-status.txt",
            "git_status_sha256": SHA_A,
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "evidence://phase24/aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA_B,
            "bhs_ledger_ref": "evidence://phase24/bhs-ledger.jsonl",
            "bhs_ledger_sha256": SHA_C,
            "phase24_ledger_entry_ref": "evidence://phase24/ledger-entry.json",
            "phase24_ledger_entry_sha256": SHA_D,
            "refs_bind_current_commit": True,
        },
        "pr_check_refs": {
            "pr_ref": "gh://EDC_TRANSLATION/pull/phase24",
            "pr_head_sha": HEAD_SHA,
            "required_checks_ref": "evidence://phase24/required-checks.json",
            "required_checks_sha256": SHA_E,
            "hosted_checks_ref": "evidence://phase24/hosted-checks.json",
            "hosted_checks_sha256": SHA_F,
            "focused_test_result_ref": "evidence://phase24/focused-pytest.txt",
            "focused_test_result_sha256": SHA_A,
        },
        "independent_review_artifacts": {
            "reviewer_id": "phase24-independent-operator-reviewer",
            "reviewer_identity_ref": "review://phase24/reviewer-identity.json",
            "reviewer_identity_sha256": SHA_B,
            "operator_acceptance_review_ref": "review://phase24/operator-review.json",
            "operator_acceptance_review_sha256": SHA_C,
            "review_notes_ref": "review://phase24/review-notes.md",
            "review_notes_sha256": SHA_D,
            "reviewed_at": "2026-05-24T12:05:00Z",
            "review_status": "shape_only_reviewed",
            "independent_reviewer": True,
            "reviewer_not_author": True,
        },
        "acceptance_rules": {
            "requires_scheduled_approved_worker_pod": True,
            "requires_gpu_operator_status": True,
            "requires_device_plugin_status": True,
            "requires_node_allocatable_gpu_proof": True,
            "requires_non_mock_runtime_smoke": True,
            "requires_model_gpu_provenance": True,
            "requires_command_transcripts_and_digests": True,
            "requires_current_commit_binding": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_review_artifacts": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase24_claimable_100": False,
            "production_or_live_bhs_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "synthetic_packet_is_evidence": False,
            "requires_real_operator_acceptance": True,
        },
        "remaining_blockers": [
            "shape-only validation does not verify referenced runtime artifacts",
            "real reviewed GPU operator acceptance remains required",
        ],
    }


def _family(family: str, **extra) -> dict:
    item = {
        "family": family,
        "status": "shape_only_reviewed",
        "source_environment": "approved_staging_cluster",
        "proof_ref": f"evidence://phase24/{family}/proof.json",
        "proof_sha256": SHA_A,
        "review_ref": f"review://phase24/{family}/review.json",
        "review_sha256": SHA_B,
        "command_transcript_ref": f"evidence://phase24/{family}/command.txt",
        "command_transcript_sha256": SHA_C,
        "observed_at": "2026-05-24T12:00:00Z",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    item.update(deepcopy(extra))
    return item
