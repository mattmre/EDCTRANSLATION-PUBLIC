from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.live_smoke_execution_attestation import (
    live_smoke_execution_attestation_contract,
    validate_live_smoke_execution_attestation,
)


CURRENT_SHA = "0123456789abcdef0123456789abcdef01234567"
BASE_SHA = "fedcba9876543210fedcba9876543210fedcba98"
CURRENT_RANGE = f"{BASE_SHA}..{CURRENT_SHA}"
TEMPLATE = Path(
    "docs/evidence-templates/live-smoke-execution-attestation.template.json"
)
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64


def _supplied_attestation_payload(**overrides):
    payload = {
        "artifact_type": "phase25_live_smoke_execution_attestation",
        "schema_version": "phase25.live_smoke_execution_attestation.v1",
        "phase_id": "PHASE-25",
        "template_only": False,
        "evidence_status": "supplied_artifact_shape_only",
        "template_notice": "Supplied shape only; local validator does not verify artifact existence.",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "host_identity": {
            "host_label": "Ubuntu-Dev-01",
            "host_identity_ref": "evidence://hosts/ubuntu-dev-01/identity.json",
            "environment": "approved_ubuntu_live_smoke",
            "os": "Ubuntu Linux",
            "execution_host_fingerprint_ref": "evidence://hosts/ubuntu-dev-01/fingerprint.json",
            "gpu_inventory_ref": "evidence://hosts/ubuntu-dev-01/gpu-inventory.json",
        },
        "runtime_gpu_model_identity": {
            "provider_id": "local_openai_compat",
            "runtime_kind": "local_openai_compatible_gpu",
            "runtime_ref": "evidence://runtime/local-openai-compat/runtime.json",
            "runtime_version_ref": "evidence://runtime/local-openai-compat/version.txt",
            "model_id": "qwen36-heretic-48k",
            "model_provenance_ref": "evidence://models/qwen36-heretic-48k/provenance.json",
            "gpu_probe_ref": "evidence://runtime/local-openai-compat/nvidia-smi.json",
            "gpu_count": 1,
            "gpu_names_ref": "evidence://runtime/local-openai-compat/gpu-names.txt",
            "approved_runtime": True,
            "mock_runtime": False,
        },
        "command_transcripts": {
            "smoke_command_ref": "evidence://phase25/live-smoke-command.txt",
            "smoke_transcript_ref": "evidence://phase25/live-smoke-transcript.redacted.jsonl",
            "runtime_probe_transcript_ref": "evidence://phase25/runtime-probe.redacted.jsonl",
            "captured_at": "2026-05-24T06:00:00Z",
            "exit_code": 0,
            "success_markers_ref": "evidence://phase25/success-markers.json",
        },
        "execution_artifacts": {
            "request_artifact_ref": "evidence://phase25/request.redacted.json",
            "request_artifact_sha256": SHA_A,
            "response_artifact_ref": "evidence://phase25/response.redacted.json",
            "response_artifact_sha256": SHA_B,
            "normalized_response_sha256": SHA_C,
            "request_response_binding_ref": "evidence://phase25/request-response-binding.json",
        },
        "non_mock_assertions": {
            "non_mock_runtime": True,
            "no_mock_provider": True,
            "no_fixture_model_id": True,
            "live_request_executed": True,
            "request_response_artifacts_reviewed": True,
            "assertion_ref": "evidence://phase25/non-mock-assertion.json",
        },
        "reviewer_identity": {
            "reviewer_id": "phase25-runtime-reviewer",
            "reviewer_identity_ref": "evidence://reviews/phase25/reviewer.json",
            "reviewed_at": "2026-05-24T06:05:00Z",
            "review_status": "reviewed",
            "review_scope": "PHASE-25 supplied live-smoke execution shape",
        },
        "repository_binding": {
            "commit_sha": CURRENT_SHA,
            "commit_range": CURRENT_RANGE,
        },
        "bhs_run_linkage": {
            "strict_mode": True,
            "strict_bhs_run_manifest_ref": "out/bhs-manifest.phase25.json",
            "strict_bhs_run_manifest_sha256": SHA_D,
            "strict_bhs_run_command_ref": "out/phase25-bhs-run-command.txt",
            "strict_bhs_run_exit_code": 1,
            "claimable_100": False,
            "phase_id": "PHASE-25",
        },
        "redaction_secret_scan": {
            "redaction_review_ref": "evidence://phase25/redaction-review.json",
            "redaction_review_sha256": SHA_E,
            "secret_scan_ref": "evidence://phase25/secret-scan.json",
            "secret_scan_sha256": SHA_F,
            "contains_secret_values": False,
            "credential_values_recorded": False,
            "scan_passed": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_bhs_100": False,
            "production_or_live_bhs_claimed": False,
            "phase25_bhs_100_claimed": False,
            "template_is_evidence": False,
            "helper_verifies_artifact_existence": False,
            "synthetic_shape_only": True,
        },
        "remaining_blockers": [
            "shape-only validation does not verify referenced artifacts",
            "strict bhs-run remains nonclaimable without real reviewed evidence",
        ],
    }
    payload.update(overrides)
    return payload


def test_execution_attestation_contract_is_strict_and_nonclaiming():
    contract = live_smoke_execution_attestation_contract()

    assert contract["phase"] == "PHASE-25"
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert "host_identity" in contract["required_top_level_fields"]
    assert "request_artifact_sha256" in contract["required_section_fields"]["execution_artifacts"]
    assert contract["strict_bhs_run_linkage"]["bhs_run_linkage.claimable_100"] is False
    assert contract["non_mock_gate"]["runtime_gpu_model_identity.mock_runtime"] is False
    assert "edc-local-smoke" in contract["non_mock_gate"]["rejected_model_ids"]
    assert contract["template_as_evidence_rejected"] is True


def test_template_file_validates_only_as_non_evidence_template():
    payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = validate_live_smoke_execution_attestation(payload)

    assert result["template_shape_valid"] is True
    assert result["supplied_artifact_shape_valid"] is False
    assert result["mode"] == "template"
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_live_smoke_success"] is False
    assert result["rejected"] == []


def test_rejects_template_as_supplied_evidence():
    payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = validate_live_smoke_execution_attestation(
        payload,
        require_supplied_artifact=True,
    )

    assert result["template_shape_valid"] is False
    assert result["supplied_artifact_shape_valid"] is False
    assert "template artifacts cannot be supplied as live-smoke evidence" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_synthetic_complete_supplied_shape_validates_but_remains_score_zero():
    result = validate_live_smoke_execution_attestation(
        _supplied_attestation_payload(),
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["supplied_artifact_shape_valid"] is True
    assert result["mode"] == "supplied_artifact"
    assert result["reviewer_id"] == "phase25-runtime-reviewer"
    assert result["commit_sha"] == CURRENT_SHA
    assert result["commit_range"] == CURRENT_RANGE
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_rejects_fake_passed_approved_score100_and_claimable_fields():
    payload = _supplied_attestation_payload()
    payload["evidence_status"] = "passed"
    payload["reviewer_identity"]["review_status"] = "approved"
    payload["bhs_run_linkage"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["score100"] = True

    result = validate_live_smoke_execution_attestation(
        payload,
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["supplied_artifact_shape_valid"] is False
    assert "evidence_status must be supplied_artifact_shape_only" in result["rejected"]
    assert "reviewer_identity.review_status must be reviewed or reviewed_with_blockers" in result["rejected"]
    assert "bhs_run_linkage.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in result["rejected"]
    assert "score100 must not claim score100" in result["rejected"]


def test_rejects_stale_commit_and_range_binding():
    result = validate_live_smoke_execution_attestation(
        _supplied_attestation_payload(),
        current_commit_sha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        current_commit_range=(
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
            "..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        ),
    )

    assert result["supplied_artifact_shape_valid"] is False
    assert "repository_binding.commit_sha does not match current revision" in result["rejected"]
    assert "repository_binding.commit_range does not match reviewed range" in result["rejected"]


def test_rejects_mock_runtime_fixture_model_and_missing_non_mock_proof():
    payload = _supplied_attestation_payload()
    payload["runtime_gpu_model_identity"]["model_id"] = "edc-local-smoke"
    payload["runtime_gpu_model_identity"]["model_provenance_ref"] = (
        "evidence://models/edc-local-smoke/provenance.json"
    )
    payload["runtime_gpu_model_identity"]["mock_runtime"] = True
    payload["non_mock_assertions"] = deepcopy(payload["non_mock_assertions"])
    payload["non_mock_assertions"]["non_mock_runtime"] = False
    payload["non_mock_assertions"]["assertion_ref"] = ""

    result = validate_live_smoke_execution_attestation(
        payload,
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["supplied_artifact_shape_valid"] is False
    assert "runtime_gpu_model_identity.model_id must not be edc-local-smoke" in result["rejected"]
    assert "runtime_gpu_model_identity.mock_runtime must be false" in result["rejected"]
    assert "non_mock_assertions.non_mock_runtime must be true" in result["rejected"]
    assert "non_mock_assertions.assertion_ref must be non-empty" in result["rejected"]


def test_rejects_placeholders_in_supplied_artifacts_and_secret_like_keys():
    payload = _supplied_attestation_payload()
    payload["execution_artifacts"]["request_artifact_ref"] = "<request-artifact-ref>"
    payload["runtime_gpu_model_identity"]["api_key"] = "redacted-test-value"

    result = validate_live_smoke_execution_attestation(
        payload,
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["supplied_artifact_shape_valid"] is False
    assert (
        "execution_artifacts.request_artifact_ref must not be a placeholder in supplied artifact shape"
        in result["rejected"]
    )
    assert "runtime_gpu_model_identity.api_key must not contain secret-like keys" in result["rejected"]


def test_rejects_bad_request_response_and_scan_digests():
    payload = _supplied_attestation_payload()
    payload["execution_artifacts"]["request_artifact_sha256"] = "not-a-sha"
    payload["execution_artifacts"]["response_artifact_sha256"] = "also-not-a-sha"
    payload["bhs_run_linkage"]["strict_bhs_run_manifest_sha256"] = "bad"
    payload["redaction_secret_scan"]["secret_scan_sha256"] = "bad"

    result = validate_live_smoke_execution_attestation(
        payload,
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["supplied_artifact_shape_valid"] is False
    assert "execution_artifacts.request_artifact_sha256 must be SHA-256" in result["rejected"]
    assert "execution_artifacts.response_artifact_sha256 must be SHA-256" in result["rejected"]
    assert "bhs_run_linkage.strict_bhs_run_manifest_sha256 must be SHA-256" in result["rejected"]
    assert "redaction_secret_scan.secret_scan_sha256 must be SHA-256" in result["rejected"]
