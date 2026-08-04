from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.live_smoke_capture_evidence import (
    live_smoke_capture_package_contract,
    validate_live_smoke_capture_package,
)


CURRENT_SHA = "0123456789abcdef0123456789abcdef01234567"
CURRENT_RANGE = "fedcba9876543210fedcba9876543210fedcba98..0123456789abcdef0123456789abcdef01234567"
UBUNTU_TEMPLATE = Path("docs/evidence-templates/live-smoke.ubuntu-capture.template.json")


def _capture_payload(**overrides):
    payload = {
        "artifact_type": "edc_translation_live_smoke_capture_package",
        "artifact_version": "1.0",
        "status": "reviewed",
        "evidence_kind": "approved_ubuntu_live_smoke",
        "host_identity": {
            "host_label": "Ubuntu-Dev-01",
            "host_id": "ubuntu-dev-01-reviewed-host-id",
            "environment": "approved_ubuntu_live_smoke",
            "os": "Ubuntu Linux",
            "gpu_summary_ref": "evidence://gpu-summary/ubuntu-dev-01",
        },
        "model_runtime_identity": {
            "provider_id": "local_openai_compat",
            "runtime_kind": "local_openai_compatible_gpu",
            "model_id": "approved-local-model-id",
            "model_provenance_ref": "evidence://model-registry/approved-local-model-id",
            "approved_runtime": True,
            "mock_runtime": False,
        },
        "command_transcript": {
            "transcript_ref": "evidence://transcripts/phase25-ubuntu-live-smoke.jsonl",
            "command_ref": "evidence://commands/phase25-live-smoke-command.txt",
            "captured_at": "2026-05-24T06:00:00Z",
            "exit_code": 0,
            "contains_success_markers": True,
            "redacted_secrets": True,
        },
        "non_mock_assertion": {
            "non_mock": True,
            "no_mock_provider": True,
            "no_fixture_model": True,
            "attestation": "Reviewer confirmed the transcript uses the approved runtime, not the mock fixture.",
        },
        "reviewer": {
            "reviewed_by": "phase25-runtime-reviewer",
            "reviewed_at": "2026-05-24T06:05:00Z",
            "review_status": "approved",
        },
        "repository_binding": {
            "commit_sha": CURRENT_SHA,
            "commit_range": CURRENT_RANGE,
        },
        "bhs_run_linkage": {
            "strict_bhs_run_manifest_ref": "out/bhs-manifest.phase25.json",
            "strict_bhs_run_command_ref": "python -m edc_translation.cli bhs-run --out out/bhs-manifest.phase25.json",
            "claimable_100": False,
            "phase_id": "PHASE-25",
        },
        "bhs_claim": {
            "production_or_live_bhs_claimed": False,
            "phase25_bhs_100_claimed": False,
        },
    }
    payload.update(overrides)
    return payload


def test_live_smoke_capture_contract_requires_strict_current_evidence_fields():
    contract = live_smoke_capture_package_contract()

    assert contract["scope"] == "phase25_live_smoke_capture_package"
    assert contract["artifact_type"] == "edc_translation_live_smoke_capture_package"
    assert contract["template_status"] == "template"
    assert "host_identity" in contract["required_fields"]["top_level"]
    assert "model_runtime_identity" in contract["required_fields"]["top_level"]
    assert "command_transcript" in contract["required_fields"]["top_level"]
    assert "non_mock_assertion" in contract["required_fields"]["top_level"]
    assert "repository_binding" in contract["required_fields"]["top_level"]
    assert "bhs_run_linkage" in contract["required_fields"]["top_level"]
    assert contract["strict_bhs_run_linkage"]["bhs_run_linkage.phase_id"] == "PHASE-25"
    assert contract["strict_bhs_run_linkage"]["bhs_run_linkage.claimable_100"] is False


def test_valid_template_shape_is_nonclaiming_and_not_artifact_success():
    payload = json.loads(UBUNTU_TEMPLATE.read_text(encoding="utf-8"))

    result = validate_live_smoke_capture_package(payload, mode="template")

    assert result["valid"] is True
    assert result["mode"] == "template"
    assert result["status"] == "template"
    assert result["production_or_live_bhs_claimed"] is False
    assert result["phase25_bhs_100_claimed"] is False


def test_accepts_synthetic_reviewed_non_mock_current_artifact_shape():
    result = validate_live_smoke_capture_package(
        _capture_payload(),
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["valid"] is True
    assert result["mode"] == "artifact"
    assert result["evidence_kind"] == "approved_ubuntu_live_smoke"
    assert result["reviewer"] == "phase25-runtime-reviewer"
    assert result["commit_sha"] == CURRENT_SHA
    assert result["commit_range"] == CURRENT_RANGE
    assert result["blockers"] == []


def test_rejects_fake_current_overclaim_without_bhs_run_nonclaiming_linkage():
    payload = _capture_payload()
    payload["bhs_claim"] = {
        "production_or_live_bhs_claimed": True,
        "phase25_bhs_100_claimed": True,
    }
    payload["bhs_run_linkage"]["claimable_100"] = True

    result = validate_live_smoke_capture_package(
        payload,
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["valid"] is False
    assert "bhs_run_linkage.claimable_100 must be false for PHASE-25 capture evidence" in result["blockers"]
    assert "bhs_claim.production_or_live_bhs_claimed must be false" in result["blockers"]
    assert "bhs_claim.phase25_bhs_100_claimed must be false" in result["blockers"]
    assert "capture package cannot claim production/live BHS or PHASE-25 BHS 100" in result["blockers"]


def test_rejects_stale_revision_and_range_even_when_shape_otherwise_passes():
    payload = _capture_payload()

    result = validate_live_smoke_capture_package(
        payload,
        current_commit_sha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        current_commit_range="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    )

    assert result["valid"] is False
    assert "repository_binding.commit_sha does not match current revision" in result["blockers"]
    assert "repository_binding.commit_range does not match reviewed range" in result["blockers"]


def test_rejects_missing_non_mock_and_reviewer_fields():
    payload = _capture_payload()
    payload["non_mock_assertion"] = deepcopy(payload["non_mock_assertion"])
    payload["non_mock_assertion"]["non_mock"] = False
    payload["non_mock_assertion"]["attestation"] = ""
    del payload["reviewer"]["reviewed_by"]
    payload["reviewer"]["review_status"] = "pending"

    result = validate_live_smoke_capture_package(
        payload,
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["valid"] is False
    assert "non_mock_assertion.non_mock must be true" in result["blockers"]
    assert "non_mock_assertion.attestation must be non-empty" in result["blockers"]
    assert "reviewer.reviewed_by is required" in result["blockers"]
    assert "reviewer.reviewed_by must be non-empty" in result["blockers"]
    assert "reviewer.review_status must be approved or accepted" in result["blockers"]


def test_rejects_mock_fixture_model_as_live_smoke_proof():
    payload = _capture_payload()
    payload["model_runtime_identity"]["model_id"] = "edc-local-smoke"
    payload["model_runtime_identity"]["mock_runtime"] = True

    result = validate_live_smoke_capture_package(
        payload,
        current_commit_sha=CURRENT_SHA,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["valid"] is False
    assert "fixture model id is not reviewed non-mock live-smoke proof" in result["blockers"]
    assert "model_runtime_identity.mock_runtime must be false" in result["blockers"]
