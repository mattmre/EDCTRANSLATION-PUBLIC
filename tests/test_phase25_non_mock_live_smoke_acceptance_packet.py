from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from edc_translation.non_mock_live_smoke_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_non_mock_live_smoke_acceptance_packet_template,
    non_mock_live_smoke_acceptance_packet_contract,
    non_mock_live_smoke_acceptance_packet_summary,
    phase25_non_mock_live_smoke_acceptance_packet_blockers,
    validate_non_mock_live_smoke_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "non-mock-live-smoke-acceptance-packet.template.json"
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
    contract = non_mock_live_smoke_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["requires_non_mock_local_gpu_runtime_smoke_refs"] is True
    assert contract["requires_runtime_endpoint_model_identity_refs"] is True
    assert contract["requires_ubuntu_or_approved_host_identity_refs"] is True
    assert contract["requires_command_transcripts_and_digests"] is True
    assert contract["requires_reviewer_identity_authority_separation_refs"] is True
    assert contract["requires_strict_bhs_run_linkage"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_source_tier_retention_refs"] is True
    assert contract["requires_blocker_closure_refs"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_mock_dev_localhost_only_refs_as_final_live_proof"] is True
    assert contract["rejects_cpu_only_proof"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase25_non_mock_live_smoke_acceptance_packet_blockers()
    )


def test_template_file_validates_as_non_evidence() -> None:
    result = load_non_mock_live_smoke_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["acceptance_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["rejected"] == []
    assert result["missing"] == []


def test_valid_local_packet_validates_shape_only_and_summary_stays_zero() -> None:
    packet = _valid_local_packet()
    result = validate_non_mock_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )
    summary = non_mock_live_smoke_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["acceptance_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["reviewer_id"] == "phase25-independent-reviewer"
    assert result["model_id"] == "qwen36-heretic-48k"
    assert result["runtime_endpoint_ref"] == (
        "evidence://phase25-acceptance/runtime/endpoint-identity.json"
    )
    assert result["local_gpu_smoke_ref"] == (
        "evidence://phase25-acceptance/local-gpu/smoke-artifact.json"
    )
    assert result["strict_bhs_run_manifest_ref"] == (
        "evidence://phase25-acceptance/bhs-run/strict-manifest.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase25-acceptance/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase25-acceptance/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/25"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["helper_claims_live_smoke_success"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_local_acceptance_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("runtime_endpoint_model_identity_refs", "endpoint_ref"),
        ("runtime_endpoint_model_identity_refs", "model_identity_ref"),
        ("host_identity_refs", "host_identity_ref"),
        ("local_gpu_runtime_smoke_refs", "smoke_artifact_ref"),
        ("reviewer_identity_authority_refs", "reviewer_identity_ref"),
    ],
)
def test_rejects_missing_runtime_model_host_smoke_and_reviewer_refs(
    section: str,
    field: str,
) -> None:
    packet = _valid_local_packet()
    del packet[section][field]

    result = validate_non_mock_live_smoke_acceptance_packet(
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

    result = validate_non_mock_live_smoke_acceptance_packet(
        template_payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "non-mock live-smoke acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_fake_claimable_passed_approved_score100_language() -> None:
    packet = _valid_local_packet()
    packet["evidence_status"] = "passed"
    packet["reviewer_identity_authority_refs"]["review_status"] = "approved"
    packet["strict_bhs_run_linkage"]["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["blocker_closure_refs"]["closure_statement"] = (
        "approved score100 claimable_100=true"
    )

    result = validate_non_mock_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "evidence_status must be local_acceptance_shape_only" in result["rejected"]
    assert (
        "reviewer_identity_authority_refs.review_status must be an accepted nonclaiming review status"
        in result["rejected"]
    )
    assert "strict_bhs_run_linkage.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert any("fake score100 or claimable wording" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_localhost_mock_final_proof() -> None:
    packet = _valid_local_packet()
    packet["runtime_endpoint_model_identity_refs"]["provider_id"] = "mock_openai"
    packet["runtime_endpoint_model_identity_refs"]["endpoint_ref"] = (
        "http://localhost:8000/v1/models"
    )
    packet["runtime_endpoint_model_identity_refs"]["model_id"] = "edc-local-smoke"
    packet["local_gpu_runtime_smoke_refs"]["smoke_artifact_ref"] = (
        "evidence://phase25-acceptance/mock/final-smoke.json"
    )

    result = validate_non_mock_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_endpoint_model_identity_refs.provider_id must be local_openai_compat"
        in result["rejected"]
    )
    assert (
        "runtime_endpoint_model_identity_refs.provider_id must not be mock"
        in result["rejected"]
    )
    assert (
        "runtime_endpoint_model_identity_refs.model_id must not be a mock or fixture model"
        in result["rejected"]
    )
    assert any(
        "runtime_endpoint_model_identity_refs.endpoint_ref must not reference mock/dev/localhost-only proof"
        in item
        for item in result["rejected"]
    )
    assert any(
        "local_gpu_runtime_smoke_refs.smoke_artifact_ref must not reference mock/dev/localhost-only proof"
        in item
        for item in result["rejected"]
    )


def test_rejects_cpu_only_proof() -> None:
    packet = _valid_local_packet()
    packet["runtime_endpoint_model_identity_refs"]["runtime_kind"] = "cpu_only_runtime"
    packet["runtime_endpoint_model_identity_refs"]["cpu_only"] = True
    packet["local_gpu_runtime_smoke_refs"]["gpu_count"] = 0
    packet["local_gpu_runtime_smoke_refs"]["gpu_probe_ref"] = (
        "evidence://phase25-acceptance/cpu/probe.json"
    )

    result = validate_non_mock_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_endpoint_model_identity_refs.runtime_kind must be local_openai_compatible_gpu"
        in result["rejected"]
    )
    assert "runtime_endpoint_model_identity_refs.cpu_only must be false" in result["rejected"]
    assert "local_gpu_runtime_smoke_refs.gpu_count must be at least 1" in result["rejected"]
    assert any("must not reference CPU-only proof" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_bad_digest() -> None:
    packet = _valid_local_packet()
    packet["request_response_artifact_refs"]["normalized_response_sha256"] = "not-sha"
    packet["command_transcripts_digests"]["smoke_command_sha256"] = "0" * 64

    result = validate_non_mock_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "request_response_artifact_refs.normalized_response_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert (
        "command_transcripts_digests.smoke_command_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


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

    result = validate_non_mock_live_smoke_acceptance_packet(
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
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_secret_like_keys() -> None:
    packet = _valid_local_packet()
    packet["runtime_endpoint_model_identity_refs"]["api_key"] = "redacted"

    result = validate_non_mock_live_smoke_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_endpoint_model_identity_refs.api_key must not contain secret-like keys"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_local_packet() -> dict:
    packet = deepcopy(_template_payload())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_acceptance_shape_only"
    packet["template_notice"] = (
        "Supplied shape only; local validation does not prove live-smoke success "
        "or raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/bhs-lowest-30-25-39-45-18",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "PHASE-25 non-mock local GPU/runtime live-smoke acceptance",
    }
    packet["host_identity_refs"] = {
        "host_label": "approved-gpu-runner-01",
        "host_identity_ref": "evidence://phase25-acceptance/host/identity.json",
        "host_identity_sha256": SHA_A,
        "host_environment": "approved_local_gpu_runtime",
        "os_release_ref": "evidence://phase25-acceptance/host/os-release.txt",
        "os_release_sha256": SHA_B,
        "host_fingerprint_ref": "evidence://phase25-acceptance/host/fingerprint.json",
        "host_fingerprint_sha256": SHA_C,
        "ubuntu_or_approved_host": True,
    }
    packet["runtime_endpoint_model_identity_refs"] = {
        "provider_id": "local_openai_compat",
        "runtime_kind": "local_openai_compatible_gpu",
        "endpoint_ref": "evidence://phase25-acceptance/runtime/endpoint-identity.json",
        "endpoint_identity_sha256": SHA_D,
        "runtime_version_ref": "evidence://phase25-acceptance/runtime/version.txt",
        "runtime_version_sha256": SHA_E,
        "model_id": "qwen36-heretic-48k",
        "model_identity_ref": "evidence://phase25-acceptance/model/identity.json",
        "model_identity_sha256": SHA_F,
        "model_provenance_ref": "evidence://phase25-acceptance/model/provenance.json",
        "model_provenance_sha256": SHA_1,
        "approved_runtime": True,
        "mock_runtime": False,
        "cpu_only": False,
    }
    packet["local_gpu_runtime_smoke_refs"] = {
        "smoke_artifact_ref": "evidence://phase25-acceptance/local-gpu/smoke-artifact.json",
        "smoke_artifact_sha256": SHA_2,
        "gpu_inventory_ref": "evidence://phase25-acceptance/local-gpu/inventory.json",
        "gpu_inventory_sha256": SHA_3,
        "gpu_probe_ref": "evidence://phase25-acceptance/local-gpu/probe.json",
        "gpu_probe_sha256": SHA_4,
        "driver_runtime_ref": "evidence://phase25-acceptance/local-gpu/driver-runtime.json",
        "driver_runtime_sha256": SHA_5,
        "gpu_count": 1,
        "gpu_names_ref": "evidence://phase25-acceptance/local-gpu/gpu-names.txt",
        "gpu_names_sha256": SHA_6,
        "non_mock_runtime": True,
        "no_mock_provider": True,
        "no_fixture_model_id": True,
        "live_request_executed": True,
    }
    packet["request_response_artifact_refs"] = {
        "request_artifact_ref": "evidence://phase25-acceptance/request-response/request.redacted.json",
        "request_artifact_sha256": SHA_7,
        "response_artifact_ref": "evidence://phase25-acceptance/request-response/response.redacted.json",
        "response_artifact_sha256": SHA_8,
        "normalized_response_sha256": SHA_9,
        "request_response_binding_ref": "evidence://phase25-acceptance/request-response/binding.json",
        "request_response_binding_sha256": SHA_A,
    }
    packet["command_transcripts_digests"] = {
        "smoke_command_ref": "evidence://phase25-acceptance/commands/smoke-command.txt",
        "smoke_command_sha256": SHA_B,
        "smoke_transcript_ref": "evidence://phase25-acceptance/commands/smoke-transcript.jsonl",
        "smoke_transcript_sha256": SHA_C,
        "runtime_probe_command_ref": "evidence://phase25-acceptance/commands/runtime-probe-command.txt",
        "runtime_probe_command_sha256": SHA_D,
        "runtime_probe_transcript_ref": "evidence://phase25-acceptance/commands/runtime-probe.jsonl",
        "runtime_probe_transcript_sha256": SHA_E,
        "captured_at": "2026-05-24T12:01:00Z",
        "exit_code": 0,
    }
    packet["redaction_scan_refs"] = {
        "redaction_review_ref": "evidence://phase25-acceptance/redaction/review.json",
        "redaction_review_sha256": SHA_F,
        "secret_scan_ref": "evidence://phase25-acceptance/redaction/secret-scan.json",
        "secret_scan_sha256": SHA_1,
        "contains_secret_values": False,
        "credential_values_recorded": False,
        "scan_passed": True,
    }
    packet["reviewer_identity_authority_refs"] = {
        "reviewer_id": "phase25-independent-reviewer",
        "reviewer_identity_ref": "evidence://phase25-acceptance/reviewer/identity.json",
        "reviewer_identity_sha256": SHA_2,
        "reviewer_authority_ref": "evidence://phase25-acceptance/reviewer/authority.json",
        "reviewer_authority_sha256": SHA_3,
        "reviewer_separation_ref": "evidence://phase25-acceptance/reviewer/separation.json",
        "reviewer_separation_sha256": SHA_4,
        "authority_scope": "PHASE-25 local acceptance shape review only",
        "reviewed_at": "2026-05-24T12:05:00Z",
        "review_status": "reviewed_local_acceptance_shape_only",
        "independent": True,
        "no_self_review": True,
        "implementer_id": "codex-worker-phase25",
    }
    packet["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": "evidence://phase25-acceptance/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": SHA_5,
        "aggregate_review_ref": "evidence://phase25-acceptance/aggregate/review.json",
        "aggregate_review_sha256": SHA_6,
        "bhs_ledger_ref": "evidence://phase25-acceptance/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_7,
        "ledger_delta_ref": "evidence://phase25-acceptance/ledger/delta.json",
        "ledger_delta_sha256": SHA_8,
        "refs_bind_current_commit": True,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    packet["strict_bhs_run_linkage"] = {
        "strict_mode": True,
        "manifest_ref": "evidence://phase25-acceptance/bhs-run/strict-manifest.json",
        "manifest_sha256": SHA_9,
        "command_ref": "evidence://phase25-acceptance/bhs-run/strict-command.txt",
        "command_sha256": SHA_A,
        "exit_code": 1,
        "claimable_100": False,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "evidence_artifact_refs": [
            "evidence://phase25-acceptance/packets/non-mock-live-smoke-acceptance.json"
        ],
    }
    packet["pr_check_refs"] = {
        "pr_ref": "https://github.com/acme/edc-translation/pull/25",
        "pr_review_ref": "evidence://phase25-acceptance/pr/review.json",
        "hosted_ci_check_ref": "evidence://phase25-acceptance/pr/hosted-ci-check.json",
        "hosted_ci_check_sha256": SHA_B,
        "branch_policy_ref": "evidence://phase25-acceptance/pr/branch-policy.json",
        "branch_policy_sha256": SHA_C,
        "bhk_gate_check_ref": "evidence://phase25-acceptance/pr/bhk-gate-check.json",
        "bhk_gate_check_sha256": SHA_D,
    }
    packet["source_tier_retention_refs"] = {
        "source_tier_ref": "evidence://phase25-acceptance/source-tier/source-tier.json",
        "source_tier_sha256": SHA_E,
        "retention_policy_ref": "evidence://phase25-acceptance/retention/policy.json",
        "retention_policy_sha256": SHA_F,
        "retention_mapping_ref": "evidence://phase25-acceptance/retention/mapping.json",
        "retention_mapping_sha256": SHA_1,
        "retention_period_ref": "evidence://phase25-acceptance/retention/period.json",
        "retention_period_sha256": SHA_2,
    }
    packet["blocker_closure_refs"] = {
        "blocker_matrix_ref": "evidence://phase25-acceptance/blockers/matrix.json",
        "blocker_matrix_sha256": SHA_3,
        "closure_review_ref": "evidence://phase25-acceptance/blockers/closure-review.json",
        "closure_review_sha256": SHA_4,
        "unresolved_blockers": [],
        "closure_statement": (
            "Local Phase 25 blocker closure is shape-only; no official score movement."
        ),
        "all_phase25_smoke_blockers_closed": True,
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_bhs_claimed": False,
        "phase25_bhs_100_claimed": False,
        "helper_claims_live_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "template_is_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "real_non_mock_live_smoke_reviewed": False,
        "official_score_authority_attached": False,
    }
    packet["remaining_blockers"] = [
        "shape-only validation cannot authenticate refs or reviewer authority",
        "official BHS remains 0 until real non-mock live smoke is reviewed",
    ]
    return packet
