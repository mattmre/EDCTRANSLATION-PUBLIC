from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.live_smoke_reviewer_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    live_smoke_reviewer_packet_contract,
    load_live_smoke_reviewer_packet_template,
    phase25_live_smoke_reviewer_packet_blockers,
    validate_live_smoke_reviewer_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "live-smoke-reviewer-packet.template.json"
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


def test_live_smoke_reviewer_packet_contract_is_fail_closed() -> None:
    contract = live_smoke_reviewer_packet_contract()

    assert contract["phase"] == "PHASE-25"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_stale_commit_or_range"] is True
    assert contract["rejects_local_dev_localhost_refs_as_final_evidence"] is True
    assert contract["requires_strict_bhs_run_linkage"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["ubuntu_boundary"]["ubuntu_noninteractive_ssh_available"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase25_live_smoke_reviewer_packet_blockers()
    )


def test_reviewer_packet_template_file_validates_as_non_evidence() -> None:
    result = load_live_smoke_reviewer_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_shape_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_live_smoke_success"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["ubuntu_noninteractive_ssh_available"] is False
    assert result["ubuntu_live_proof_claimed"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_reviewer_packet_template_rejects_template_as_supplied_evidence() -> None:
    result = validate_live_smoke_reviewer_packet(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "live-smoke reviewer packet template must not be used as evidence" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_synthetic_complete_reviewer_packet_validates_shape_only() -> None:
    result = validate_live_smoke_reviewer_packet(
        _synthetic_complete_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_shape_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["reviewer_id"] == "phase25-runtime-reviewer"
    assert result["model_id"] == "qwen36-heretic-48k"
    assert result["strict_bhs_run_manifest_ref"] == (
        "evidence://phase25-review/bhs-run/manifest.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase25-review/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase25-review/ledger/bhs-ledger.jsonl"
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_live_smoke_success"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["ubuntu_noninteractive_ssh_available"] is False
    assert result["ubuntu_live_proof_claimed"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_rejects_stale_commit_range_placeholders_and_local_refs() -> None:
    payload = _synthetic_complete_packet()
    stale_sha = "e" * 40
    payload["repository_binding"]["commit_sha"] = stale_sha
    payload["repository_binding"]["commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["request_response_transcripts"]["request_transcript_ref"] = (
        "<request-transcript-ref>"
    )
    payload["bhs_run_linkage"]["strict_bhs_run_manifest_ref"] = (
        "http://localhost:8080/bhs-run.json"
    )

    result = validate_live_smoke_reviewer_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "repository_binding.commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "repository_binding.commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "request_response_transcripts.request_transcript_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert any(
        "strict_bhs_run_manifest_ref must not reference local/dev/localhost-only"
        in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_mock_model_runtime_and_missing_non_mock_proof() -> None:
    payload = _synthetic_complete_packet()
    payload["runtime_model_identity"]["model_id"] = "edc-local-smoke"
    payload["runtime_model_identity"]["model_provenance_ref"] = (
        "evidence://phase25-review/models/edc-local-smoke/provenance.json"
    )
    payload["runtime_model_identity"]["mock_runtime"] = True
    payload["non_mock_assertions"] = deepcopy(payload["non_mock_assertions"])
    payload["non_mock_assertions"]["non_mock_runtime"] = False
    payload["non_mock_assertions"]["no_fixture_model_id"] = False

    result = validate_live_smoke_reviewer_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "runtime_model_identity.model_id must not be edc-local-smoke" in (
        result["rejected"]
    )
    assert "runtime_model_identity.mock_runtime must be false" in result["rejected"]
    assert "non_mock_assertions.non_mock_runtime must be true" in result["rejected"]
    assert "non_mock_assertions.no_fixture_model_id must be true" in (
        result["rejected"]
    )


def test_rejects_fake_passed_approved_score100_and_claimable_language() -> None:
    payload = _synthetic_complete_packet()
    payload["evidence_status"] = "passed"
    payload["reviewer_authority"]["review_status"] = "approved"
    payload["aggregate_ledger_refs"]["status"] = "score100"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["score100"] = True

    result = validate_live_smoke_reviewer_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "evidence_status must be external_review_packet_shape_only or synthetic_review_packet_shape_only"
        in result["rejected"]
    )
    assert "reviewer_authority.review_status must be external_review_pending, reviewed_shape_only, or reviewed_with_blockers" in result["rejected"]
    assert any("aggregate_ledger_refs.status must be one of" in item for item in result["rejected"])
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in result["rejected"]
    assert "score100 must not be true" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_bad_digests_secret_keys_and_ubuntu_claims() -> None:
    payload = _synthetic_complete_packet()
    payload["request_response_transcripts"]["response_transcript_sha256"] = "not-sha"
    payload["redaction_secret_scan"]["secret_scan_sha256"] = "bad"
    payload["runtime_model_identity"]["api_key"] = "redacted-test-value"
    payload["ubuntu_unavailable_boundary"]["ubuntu_noninteractive_ssh_available"] = True
    payload["ubuntu_unavailable_boundary"]["ubuntu_live_proof_claimed"] = True
    payload["ubuntu_unavailable_boundary"]["ubuntu_evidence_refs"] = [
        "evidence://phase25-review/ubuntu/live-proof.json"
    ]

    result = validate_live_smoke_reviewer_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "request_response_transcripts.response_transcript_sha256 must be SHA-256" in (
        result["rejected"]
    )
    assert "redaction_secret_scan.secret_scan_sha256 must be SHA-256" in (
        result["rejected"]
    )
    assert "runtime_model_identity.api_key must not contain secret-like keys" in (
        result["rejected"]
    )
    assert (
        "ubuntu_unavailable_boundary.ubuntu_noninteractive_ssh_available must be false"
        in result["rejected"]
    )
    assert "ubuntu_unavailable_boundary.ubuntu_live_proof_claimed must be false" in (
        result["rejected"]
    )
    assert "ubuntu_unavailable_boundary.ubuntu_evidence_refs must be empty" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _synthetic_complete_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "synthetic_review_packet_shape_only"
    payload["template_notice"] = (
        "Supplied shape only; local validation cannot prove smoke execution, "
        "Ubuntu availability, or BHS movement."
    )
    payload["review_subject"] = {
        "repository": "https://github.com/example/edc-translation",
        "branch": "codex/bhs-lowest-30-43-49-25-29",
        "packet_generated_at": "2026-05-24T12:00:00Z",
        "review_scope": "PHASE-25 local non-mock live-smoke reviewer packet shape",
        "evidence_kind": "local_non_mock_live_smoke_reviewer_packet",
    }
    payload["host_identity"] = {
        "host_label": "gpu-runner-01",
        "host_identity_ref": "evidence://phase25-review/host/identity.json",
        "environment": "local_gpu_runtime",
        "os_ref": "evidence://phase25-review/host/os-release.txt",
        "host_fingerprint_ref": "evidence://phase25-review/host/fingerprint.json",
    }
    payload["runtime_model_identity"] = {
        "provider_id": "local_openai_compat",
        "runtime_kind": "local_openai_compatible_gpu",
        "runtime_ref": "evidence://phase25-review/runtime/local-openai-compat.json",
        "runtime_version_ref": "evidence://phase25-review/runtime/version.txt",
        "model_id": "qwen36-heretic-48k",
        "model_identity_ref": "evidence://phase25-review/models/qwen36-heretic-48k/identity.json",
        "model_provenance_ref": "evidence://phase25-review/models/qwen36-heretic-48k/provenance.json",
        "approved_runtime": True,
        "mock_runtime": False,
    }
    payload["gpu_runtime_refs"] = {
        "gpu_inventory_ref": "evidence://phase25-review/gpu/inventory.json",
        "gpu_probe_ref": "evidence://phase25-review/gpu/probe.json",
        "driver_runtime_ref": "evidence://phase25-review/gpu/driver-runtime.json",
        "gpu_count": 1,
        "gpu_names_ref": "evidence://phase25-review/gpu/names.txt",
    }
    payload["non_mock_assertions"] = {
        "non_mock_runtime": True,
        "no_mock_provider": True,
        "no_fixture_model_id": True,
        "live_request_executed": True,
        "model_loaded_from_provenance_ref": True,
        "request_response_artifacts_reviewed": True,
        "assertion_ref": "evidence://phase25-review/non-mock/assertion.json",
    }
    payload["request_response_transcripts"] = {
        "request_transcript_ref": "evidence://phase25-review/transcripts/request.json",
        "request_transcript_sha256": SHA_A,
        "response_transcript_ref": "evidence://phase25-review/transcripts/response.json",
        "response_transcript_sha256": SHA_B,
        "normalized_response_sha256": SHA_C,
        "request_response_binding_ref": "evidence://phase25-review/transcripts/binding.json",
        "request_response_binding_sha256": SHA_D,
    }
    payload["command_transcripts"] = {
        "smoke_command_ref": "evidence://phase25-review/commands/smoke-command.txt",
        "smoke_command_sha256": SHA_E,
        "smoke_transcript_ref": "evidence://phase25-review/commands/smoke-transcript.jsonl",
        "smoke_transcript_sha256": SHA_F,
        "runtime_probe_transcript_ref": "evidence://phase25-review/commands/runtime-probe.jsonl",
        "runtime_probe_transcript_sha256": SHA_1,
        "captured_at": "2026-05-24T12:01:00Z",
        "exit_code": 0,
    }
    payload["repository_binding"] = {
        "commit_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:02:00Z",
    }
    payload["reviewer_authority"] = {
        "reviewer_id": "phase25-runtime-reviewer",
        "reviewer_identity_ref": "evidence://phase25-review/reviewer/identity.json",
        "reviewer_authority_ref": "evidence://phase25-review/reviewer/authority.json",
        "authority_scope": "PHASE-25 shape review authority only",
        "reviewed_at": "2026-05-24T12:05:00Z",
        "review_status": "reviewed_shape_only",
        "independent": True,
        "no_self_review": True,
    }
    payload["redaction_secret_scan"] = {
        "redaction_review_ref": "evidence://phase25-review/redaction/review.json",
        "redaction_review_sha256": SHA_2,
        "secret_scan_ref": "evidence://phase25-review/redaction/scan.json",
        "secret_scan_sha256": SHA_3,
        "contains_secret_values": False,
        "credential_values_recorded": False,
        "scan_passed": True,
    }
    payload["bhs_run_linkage"] = {
        "strict_mode": True,
        "strict_bhs_run_manifest_ref": "evidence://phase25-review/bhs-run/manifest.json",
        "strict_bhs_run_manifest_sha256": SHA_4,
        "strict_bhs_run_command_ref": "evidence://phase25-review/bhs-run/command.txt",
        "strict_bhs_run_command_sha256": SHA_5,
        "strict_bhs_run_exit_code": 1,
        "claimable_100": False,
        "phase_id": "PHASE-25",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "shape_only_linked",
        "aggregate_breakdown_ref": "evidence://phase25-review/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": SHA_6,
        "aggregate_review_ref": "evidence://phase25-review/aggregate/review.json",
        "aggregate_review_sha256": SHA_7,
        "bhs_ledger_ref": "evidence://phase25-review/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_8,
        "ledger_delta_ref": "evidence://phase25-review/ledger/delta.json",
        "ledger_delta_sha256": SHA_9,
        "refs_bind_current_commit": True,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["ubuntu_unavailable_boundary"] = {
        "ubuntu_noninteractive_ssh_available": False,
        "ubuntu_live_proof_claimed": False,
        "ubuntu_evidence_refs": [],
        "unavailable_reason_ref": "evidence://phase25-review/ubuntu/unavailable.json",
        "unavailable_reason_sha256": SHA_A,
        "boundary_statement": "Ubuntu noninteractive SSH is unavailable; local readiness only.",
        "local_readiness_only": True,
    }
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "production_or_live_bhs_claimed": False,
        "phase25_bhs_100_claimed": False,
        "helper_claims_live_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "template_is_evidence": False,
        "synthetic_shape_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
    }
    payload["remaining_blockers"] = [
        "shape-only validation does not verify referenced artifact existence",
        "Ubuntu proof remains unavailable through noninteractive SSH",
        "strict bhs-run remains nonclaimable until real reviewed evidence exists",
    ]
    return payload
