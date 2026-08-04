from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from edc_translation.live_smoke_runtime_artifact_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    live_smoke_runtime_artifact_acceptance_packet_contract,
    live_smoke_runtime_artifact_acceptance_packet_summary,
    load_live_smoke_runtime_artifact_acceptance_packet_template,
    phase25_live_smoke_runtime_artifact_acceptance_packet_blockers,
    validate_live_smoke_runtime_artifact_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "live-smoke-runtime-artifact-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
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


def test_contract_is_fail_closed_and_nonclaiming() -> None:
    contract = live_smoke_runtime_artifact_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["requires_actual_non_mock_local_gpu_runtime_artifact"] is True
    assert contract["requires_non_placeholder_transcripts_and_digests"] is True
    assert contract["requires_dataset_and_license_refs"] is True
    assert contract["requires_runtime_identity_refs"] is True
    assert contract["requires_current_reviewer_authority"] is True
    assert contract["requires_strict_bhs_run_linkage"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_ubuntu_live_proof_placeholders"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_mock_demo_placeholder_smoke_as_live_evidence"] is True
    assert contract["rejects_official_bhs_or_claimable_100_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase25_live_smoke_runtime_artifact_acceptance_packet_blockers()
    )


def test_template_file_validates_as_non_evidence() -> None:
    result = load_live_smoke_runtime_artifact_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["runtime_artifact_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["rejected"] == []
    assert result["missing"] == []


def test_valid_local_packet_validates_shape_only_and_summary_stays_zero() -> None:
    packet = _valid_local_packet()
    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )
    summary = live_smoke_runtime_artifact_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["runtime_artifact_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["runtime_artifact_ref"] == (
        "evidence://phase25-runtime/runtime-artifacts/non-mock-local-gpu.json"
    )
    assert result["dataset_ref"] == "evidence://phase25-runtime/dataset/input-set.jsonl"
    assert result["license_ref"] == "evidence://phase25-runtime/dataset/license.txt"
    assert result["reviewer_id"] == "phase25-runtime-independent-reviewer"
    assert result["strict_bhs_run_manifest_ref"] == (
        "evidence://phase25-runtime/bhs-run/strict-manifest.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase25-runtime/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase25-runtime/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/25"
    assert result["ubuntu_live_capture_status"] == "ubuntu_live_capture_pending"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_local_runtime_artifact_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("runtime_identity_refs", "endpoint_identity_ref"),
        ("live_smoke_runtime_artifact_refs", "runtime_artifact_ref"),
        ("command_transcript_digest_refs", "smoke_transcript_ref"),
        ("dataset_license_refs", "license_review_ref"),
        ("reviewer_authority_refs", "reviewer_authority_ref"),
    ],
)
def test_rejects_missing_runtime_artifact_dataset_license_or_reviewer_refs(
    section: str,
    field: str,
) -> None:
    packet = _valid_local_packet()
    del packet[section][field]

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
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

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        template_payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "live-smoke runtime artifact acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_mock_demo_and_placeholder_smoke_as_accepted_live_evidence() -> None:
    packet = _valid_local_packet()
    packet["runtime_identity_refs"]["provider_id"] = "mock_openai"
    packet["runtime_identity_refs"]["model_id"] = "demo-model"
    packet["live_smoke_runtime_artifact_refs"]["runtime_artifact_ref"] = (
        "evidence://phase25-runtime/mock/demo-runtime-artifact.json"
    )
    packet["live_smoke_runtime_artifact_refs"]["mock_provider"] = True
    packet["live_smoke_runtime_artifact_refs"]["demo_only"] = True
    packet["live_smoke_runtime_artifact_refs"]["placeholder_smoke"] = True

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "runtime_identity_refs.provider_id must be local_openai_compat" in (
        result["rejected"]
    )
    assert "runtime_identity_refs.provider_id must not be mock" in result["rejected"]
    assert (
        "runtime_identity_refs.model_id must not be a mock, fixture, or demo model"
        in result["rejected"]
    )
    assert "live_smoke_runtime_artifact_refs.mock_provider must be false" in (
        result["rejected"]
    )
    assert "live_smoke_runtime_artifact_refs.demo_only must be false" in (
        result["rejected"]
    )
    assert "live_smoke_runtime_artifact_refs.placeholder_smoke must be false" in (
        result["rejected"]
    )
    assert any("mock, fixture, or demo refs" in item for item in result["rejected"])


def test_rejects_placeholder_transcripts_and_bad_digest() -> None:
    packet = _valid_local_packet()
    packet["command_transcript_digest_refs"]["smoke_transcript_ref"] = (
        "<placeholder-smoke-transcript>"
    )
    packet["command_transcript_digest_refs"]["smoke_transcript_sha256"] = "not-sha"

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "command_transcript_digest_refs.smoke_transcript_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert any(
        "command_transcript_digest_refs.smoke_transcript_ref must not contain placeholders"
        in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_dataset_fixture_and_license_not_allowed() -> None:
    packet = _valid_local_packet()
    packet["dataset_license_refs"]["dataset_ref"] = (
        "evidence://phase25-runtime/fixture/demo-dataset.jsonl"
    )
    packet["dataset_license_refs"]["allowed_for_runtime_smoke"] = False
    packet["dataset_license_refs"]["contains_pii"] = True
    packet["dataset_license_refs"]["synthetic_or_public_fixture"] = True

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "dataset_license_refs.allowed_for_runtime_smoke must be true" in (
        result["rejected"]
    )
    assert "dataset_license_refs.contains_pii must be false" in result["rejected"]
    assert "dataset_license_refs.synthetic_or_public_fixture must be false" in (
        result["rejected"]
    )
    assert any("dataset_license_refs.dataset_ref must not contain" in item for item in result["rejected"])


def test_rejects_stale_commit_and_range() -> None:
    packet = _valid_local_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_commit_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["strict_bhs_run_linkage"]["current_commit_sha"] = stale_sha
    packet["strict_bhs_run_linkage"]["reviewed_commit_range"] = stale_range
    packet["aggregate_ledger_refs"]["current_commit_sha"] = stale_sha
    packet["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    packet["pr_check_refs"]["current_commit_sha"] = stale_sha
    packet["pr_check_refs"]["reviewed_commit_range"] = stale_range

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "pr_check_refs.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )


def test_rejects_ubuntu_live_placeholder_overclaim() -> None:
    packet = _valid_local_packet()
    packet["ubuntu_live_proof_placeholders"]["live_capture_status"] = "accepted"
    packet["ubuntu_live_proof_placeholders"]["accepted_as_live_proof"] = True
    packet["ubuntu_live_proof_placeholders"]["placeholder_only"] = False

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "ubuntu_live_proof_placeholders.live_capture_status must remain pending"
        in result["rejected"]
    )
    assert "ubuntu_live_proof_placeholders.accepted_as_live_proof must be false" in (
        result["rejected"]
    )
    assert "ubuntu_live_proof_placeholders.placeholder_only must be true" in (
        result["rejected"]
    )


def test_rejects_official_bhs_and_claimable_100_overclaims() -> None:
    packet = _valid_local_packet()
    packet["strict_bhs_run_linkage"]["claimable_100"] = True
    packet["aggregate_ledger_refs"]["aggregate_claims_claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["claimable_bhs_100"] = True
    packet["claimability_guardrails"]["phase25_bhs_100_claimed"] = True
    packet["reviewer_authority_refs"]["authority_scope"] = (
        "PHASE-25 approved score100 claimable_100=true"
    )

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "strict_bhs_run_linkage.claimable_100 must be false" in result["rejected"]
    assert "aggregate_ledger_refs.aggregate_claims_claimable_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.phase25_bhs_100_claimed must be false" in (
        result["rejected"]
    )
    assert any("fake score100 or claimable wording" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_secret_like_keys() -> None:
    packet = _valid_local_packet()
    packet["runtime_identity_refs"]["api_key"] = "redacted"

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "runtime_identity_refs.api_key must not contain secret-like keys" in (
        result["rejected"]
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
    packet["evidence_status"] = "local_runtime_artifact_shape_only"
    packet["template_notice"] = (
        "Supplied shape only; local validation does not prove live-smoke "
        "runtime success or raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/bhs-lowest-44-16-22-24-25",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "PHASE-25 live-smoke runtime artifact acceptance",
    }
    packet["runtime_identity_refs"] = {
        "provider_id": "local_openai_compat",
        "runtime_kind": "local_openai_compatible_gpu",
        "endpoint_identity_ref": "evidence://phase25-runtime/runtime/endpoint.json",
        "endpoint_identity_sha256": SHA_A,
        "runtime_version_ref": "evidence://phase25-runtime/runtime/version.txt",
        "runtime_version_sha256": SHA_B,
        "runtime_config_ref": "evidence://phase25-runtime/runtime/config.json",
        "runtime_config_sha256": SHA_C,
        "model_id": "qwen36-heretic-48k",
        "model_identity_ref": "evidence://phase25-runtime/model/identity.json",
        "model_identity_sha256": SHA_D,
        "model_provenance_ref": "evidence://phase25-runtime/model/provenance.json",
        "model_provenance_sha256": SHA_E,
        "approved_runtime": True,
        "mock_runtime": False,
        "gpu_runtime": True,
        "cpu_only": False,
    }
    packet["live_smoke_runtime_artifact_refs"] = {
        "runtime_artifact_ref": (
            "evidence://phase25-runtime/runtime-artifacts/non-mock-local-gpu.json"
        ),
        "runtime_artifact_sha256": SHA_F,
        "runtime_artifact_type": "non_mock_local_gpu_runtime_smoke",
        "artifact_captured_at": "2026-05-24T12:01:00Z",
        "gpu_inventory_ref": "evidence://phase25-runtime/gpu/inventory.json",
        "gpu_inventory_sha256": SHA_1,
        "gpu_probe_ref": "evidence://phase25-runtime/gpu/probe.json",
        "gpu_probe_sha256": SHA_2,
        "driver_runtime_ref": "evidence://phase25-runtime/gpu/driver-runtime.json",
        "driver_runtime_sha256": SHA_3,
        "request_artifact_ref": "evidence://phase25-runtime/request/request.redacted.json",
        "request_artifact_sha256": SHA_4,
        "response_artifact_ref": (
            "evidence://phase25-runtime/response/response.redacted.json"
        ),
        "response_artifact_sha256": SHA_5,
        "request_response_binding_ref": (
            "evidence://phase25-runtime/request-response/binding.json"
        ),
        "request_response_binding_sha256": SHA_6,
        "result_exit_code": 0,
        "live_request_executed": True,
        "non_mock_runtime": True,
        "mock_provider": False,
        "demo_only": False,
        "placeholder_smoke": False,
    }
    packet["command_transcript_digest_refs"] = {
        "smoke_command_ref": "evidence://phase25-runtime/commands/smoke-command.txt",
        "smoke_command_sha256": SHA_7,
        "smoke_transcript_ref": "evidence://phase25-runtime/commands/smoke.jsonl",
        "smoke_transcript_sha256": SHA_8,
        "runtime_probe_command_ref": (
            "evidence://phase25-runtime/commands/runtime-probe-command.txt"
        ),
        "runtime_probe_command_sha256": SHA_9,
        "runtime_probe_transcript_ref": (
            "evidence://phase25-runtime/commands/runtime-probe.jsonl"
        ),
        "runtime_probe_transcript_sha256": SHA_A,
        "transcript_bundle_ref": "evidence://phase25-runtime/commands/bundle.json",
        "transcript_bundle_sha256": SHA_B,
        "captured_at": "2026-05-24T12:02:00Z",
        "exit_code": 0,
        "command_digest_matches_artifact": True,
    }
    packet["dataset_license_refs"] = {
        "dataset_ref": "evidence://phase25-runtime/dataset/input-set.jsonl",
        "dataset_sha256": SHA_C,
        "dataset_card_ref": "evidence://phase25-runtime/dataset/card.md",
        "dataset_card_sha256": SHA_D,
        "dataset_tier": "approved_public",
        "license_ref": "evidence://phase25-runtime/dataset/license.txt",
        "license_sha256": SHA_E,
        "license_review_ref": "evidence://phase25-runtime/dataset/license-review.json",
        "license_review_sha256": SHA_F,
        "allowed_for_runtime_smoke": True,
        "contains_pii": False,
        "synthetic_or_public_fixture": False,
    }
    packet["reviewer_authority_refs"] = {
        "reviewer_id": "phase25-runtime-independent-reviewer",
        "reviewer_identity_ref": "evidence://phase25-runtime/reviewer/identity.json",
        "reviewer_identity_sha256": SHA_1,
        "reviewer_authority_ref": "evidence://phase25-runtime/reviewer/authority.json",
        "reviewer_authority_sha256": SHA_2,
        "reviewer_separation_ref": "evidence://phase25-runtime/reviewer/separation.json",
        "reviewer_separation_sha256": SHA_3,
        "authority_current_as_of": "2026-05-24T12:03:00Z",
        "authority_scope": "PHASE-25 local runtime artifact shape review only",
        "reviewed_at": "2026-05-24T12:04:00Z",
        "review_status": "reviewed_local_runtime_artifact_shape_only",
        "independent": True,
        "no_self_review": True,
        "implementer_id": "codex-worker-phase25",
        "reviewer_accepts_shape_only": True,
    }
    packet["strict_bhs_run_linkage"] = {
        "strict_mode": True,
        "manifest_ref": "evidence://phase25-runtime/bhs-run/strict-manifest.json",
        "manifest_sha256": SHA_4,
        "result_ref": "evidence://phase25-runtime/bhs-run/result.json",
        "result_sha256": SHA_5,
        "command_ref": "evidence://phase25-runtime/bhs-run/command.txt",
        "command_sha256": SHA_6,
        "exit_code": 1,
        "claimable_100": False,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "evidence_artifact_refs": [
            "evidence://phase25-runtime/packets/runtime-artifact-acceptance.json"
        ],
    }
    packet["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": "evidence://phase25-runtime/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": SHA_7,
        "aggregate_review_ref": "evidence://phase25-runtime/aggregate/review.json",
        "aggregate_review_sha256": SHA_8,
        "bhs_ledger_ref": "evidence://phase25-runtime/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_9,
        "ledger_delta_ref": "evidence://phase25-runtime/ledger/delta.json",
        "ledger_delta_sha256": SHA_A,
        "refs_bind_current_commit": True,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "aggregate_claims_claimable_100": False,
    }
    packet["pr_check_refs"] = {
        "pr_ref": "https://github.com/acme/edc-translation/pull/25",
        "branch_ref": "evidence://phase25-runtime/pr/branch.json",
        "pr_review_ref": "evidence://phase25-runtime/pr/review.json",
        "pr_review_sha256": SHA_B,
        "hosted_ci_check_ref": "evidence://phase25-runtime/pr/hosted-ci.json",
        "hosted_ci_check_sha256": SHA_C,
        "bhk_gate_check_ref": "evidence://phase25-runtime/pr/bhk-gate.json",
        "bhk_gate_check_sha256": SHA_D,
        "branch_policy_ref": "evidence://phase25-runtime/pr/branch-policy.json",
        "branch_policy_sha256": SHA_E,
        "checks_bind_current_commit": True,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    packet["ubuntu_live_proof_placeholders"] = {
        "ubuntu_target_host": "approved ubuntu live-smoke target withheld",
        "connectivity_check_ref": "pending://phase25-runtime/ubuntu/connectivity.json",
        "connectivity_check_sha256": SHA_F,
        "gpu_runtime_capture_ref": "pending://phase25-runtime/ubuntu/gpu-runtime.json",
        "gpu_runtime_capture_sha256": SHA_1,
        "live_capture_status": "ubuntu_live_capture_pending",
        "live_capture_required_before_claimable_100": True,
        "accepted_as_live_proof": False,
        "placeholder_only": True,
        "no_credentials_recorded": True,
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
        "local shape validation cannot authenticate refs or reviewer authority",
        "official BHS remains 0 until real non-mock runtime smoke is reviewed",
    ]
    return packet
