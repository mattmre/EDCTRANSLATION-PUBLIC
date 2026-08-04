from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

from edc_translation.live_smoke_transcript_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    live_smoke_transcript_acceptance_packet_contract,
    live_smoke_transcript_acceptance_packet_summary,
    load_live_smoke_transcript_acceptance_packet_template,
    phase25_live_smoke_transcript_acceptance_packet_blockers,
    validate_live_smoke_transcript_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "live-smoke-transcript-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"


def test_contract_metadata_is_fail_closed_and_nonclaiming() -> None:
    contract = live_smoke_transcript_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_real_non_mock_gpu_runtime_transcript"] is True
    assert contract["requires_command_transcript_digest_binding"] is True
    assert contract["requires_non_placeholder_artifact_refs"] is True
    assert contract["requires_redaction_and_secret_scan_refs"] is True
    assert contract["requires_current_commit_and_range"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_strict_bhs_run_linkage"] is True
    assert contract["requires_reviewer_authority_refs"] is True
    assert contract["requires_live_environment_proof"] is True
    assert contract["rejects_local_mock_dev_refs_as_final_proof"] is True
    assert contract["rejects_score_100_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase25_live_smoke_transcript_acceptance_packet_blockers()
    )


def test_template_file_validates_as_non_evidence() -> None:
    result = load_live_smoke_transcript_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["transcript_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_synthetic_complete_packet_validates_shape_only() -> None:
    packet = _valid_packet()
    result = validate_live_smoke_transcript_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )
    summary = live_smoke_transcript_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["transcript_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["transcript_artifact_ref"] == (
        "evidence://phase25-transcript/live-gpu/smoke-transcript.jsonl"
    )
    assert result["command_transcript_binding_ref"] == (
        "evidence://phase25-transcript/commands/transcript-binding.json"
    )
    assert result["reviewer_id"] == "phase25-transcript-reviewer"
    assert result["model_id"] == "qwen36-heretic-48k"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_transcript_acceptance_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_stale_and_mismatched_commit_bindings() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_commit_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["aggregate_ledger_refs"]["current_commit_sha"] = stale_sha
    packet["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    packet["strict_bhs_run_linkage"]["current_commit_sha"] = stale_sha
    packet["strict_bhs_run_linkage"]["reviewed_commit_range"] = f"{BASE_SHA}..{'b' * 40}"

    result = validate_live_smoke_transcript_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_commit_sha does not match current HEAD" in result["rejected"]
    assert "review_subject.reviewed_commit_range does not match reviewed range" in result["rejected"]
    assert "aggregate_ledger_refs.current_commit_sha does not match current HEAD" in result["rejected"]
    assert "strict_bhs_run_linkage.reviewed_commit_range does not match reviewed range" in result["rejected"]
    assert "strict_bhs_run_linkage.reviewed_commit_range head must match current_commit_sha" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_placeholder_local_mock_and_dev_proof_refs() -> None:
    packet = _valid_packet()
    packet["live_smoke_transcript_refs"]["transcript_artifact_ref"] = (
        "<replace-me-transcript>"
    )
    packet["runtime_model_identity_refs"]["endpoint_ref"] = "http://localhost:8000/v1/chat"
    packet["live_environment_proof_refs"]["gpu_inventory_ref"] = (
        "evidence://phase25-transcript/dev/gpu-inventory.json"
    )
    packet["strict_bhs_run_linkage"]["evidence_artifact_refs"] = [
        "evidence://phase25-transcript/mock/packet.json"
    ]

    result = validate_live_smoke_transcript_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert any(
        "live_smoke_transcript_refs.transcript_artifact_ref must reference a real current artifact"
        in item
        for item in result["rejected"]
    )
    assert any("runtime_model_identity_refs.endpoint_ref must not reference" in item for item in result["rejected"])
    assert any("live_environment_proof_refs.gpu_inventory_ref must not reference" in item for item in result["rejected"])
    assert any("strict_bhs_run_linkage.evidence_artifact_refs[0] must not reference" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def test_rejects_missing_transcript_and_digest_fields() -> None:
    packet = _valid_packet()
    del packet["live_smoke_transcript_refs"]["transcript_artifact_ref"]
    del packet["live_smoke_transcript_refs"]["normalized_transcript_sha256"]
    del packet["command_transcript_digest_refs"]["smoke_transcript_digest_ref"]
    packet["command_transcript_digest_refs"]["command_transcript_binding_sha256"] = "not-sha"

    result = validate_live_smoke_transcript_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "live_smoke_transcript_refs.transcript_artifact_ref" in result["missing"]
    assert "live_smoke_transcript_refs.normalized_transcript_sha256" in result["missing"]
    assert "command_transcript_digest_refs.smoke_transcript_digest_ref" in result["missing"]
    assert (
        "command_transcript_digest_refs.command_transcript_binding_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_mock_runtime_and_live_success_overclaim() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "live_smoke_complete"
    packet["runtime_model_identity_refs"]["provider_id"] = "mock_openai"
    packet["runtime_model_identity_refs"]["model_id"] = "edc-local-smoke"
    packet["runtime_model_identity_refs"]["mock_runtime"] = True
    packet["claimability_guardrails"]["helper_claims_live_smoke_success"] = True
    packet["remaining_blockers"].append("live smoke succeeded")

    result = validate_live_smoke_transcript_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "evidence_status must be local_transcript_shape_only" in result["rejected"]
    assert "runtime_model_identity_refs.provider_id must be local_openai_compat" in result["rejected"]
    assert "runtime_model_identity_refs.provider_id must not be mock or fake" in result["rejected"]
    assert "runtime_model_identity_refs.model_id must not be mock or fixture" in result["rejected"]
    assert "runtime_model_identity_refs.mock_runtime must be false" in result["rejected"]
    assert "claimability_guardrails.helper_claims_live_smoke_success must be false" in result["rejected"]
    assert any("live-success" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_score_100_and_claimable_overclaim() -> None:
    packet = _valid_packet()
    packet["strict_bhs_run_linkage"]["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["claimable_bhs_100"] = True
    packet["reviewer_authority_refs"]["review_status"] = "approved"
    packet["reviewer_authority_refs"]["authority_scope"] = "approved score100 claimable_100=true"

    result = validate_live_smoke_transcript_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "strict_bhs_run_linkage.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in result["rejected"]
    assert "reviewer_authority_refs.review_status must be a nonclaiming review status" in result["rejected"]
    assert any("score100" in item or "claimable" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _valid_packet() -> dict:
    packet = deepcopy(_template_payload())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_transcript_shape_only"
    packet["template_notice"] = (
        "Supplied shape only; local validation does not prove live-smoke success "
        "or raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/bhs-lowest-30-43-44-16-24",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "PHASE-25 live-smoke transcript acceptance shape",
    }
    packet["runtime_model_identity_refs"] = {
        "provider_id": "local_openai_compat",
        "runtime_kind": "local_openai_compatible_gpu",
        "endpoint_ref": "evidence://phase25-transcript/runtime/endpoint.json",
        "endpoint_sha256": _digest("endpoint"),
        "runtime_version_ref": "evidence://phase25-transcript/runtime/version.txt",
        "runtime_version_sha256": _digest("runtime-version"),
        "model_id": "qwen36-heretic-48k",
        "model_identity_ref": "evidence://phase25-transcript/model/identity.json",
        "model_identity_sha256": _digest("model-identity"),
        "model_provenance_ref": "evidence://phase25-transcript/model/provenance.json",
        "model_provenance_sha256": _digest("model-provenance"),
        "approved_runtime": True,
        "mock_runtime": False,
        "cpu_only": False,
    }
    packet["live_environment_proof_refs"] = {
        "environment_kind": "approved_local_gpu_runtime",
        "host_identity_ref": "evidence://phase25-transcript/live-gpu/host.json",
        "host_identity_sha256": _digest("host"),
        "os_release_ref": "evidence://phase25-transcript/live-gpu/os-release.txt",
        "os_release_sha256": _digest("os-release"),
        "gpu_inventory_ref": "evidence://phase25-transcript/live-gpu/gpu-inventory.json",
        "gpu_inventory_sha256": _digest("gpu-inventory"),
        "runtime_probe_ref": "evidence://phase25-transcript/live-gpu/runtime-probe.json",
        "runtime_probe_sha256": _digest("runtime-probe"),
        "gpu_count": 1,
        "approved_host": True,
        "cpu_only": False,
    }
    packet["live_smoke_transcript_refs"] = {
        "transcript_artifact_ref": "evidence://phase25-transcript/live-gpu/smoke-transcript.jsonl",
        "transcript_artifact_sha256": _digest("transcript-artifact"),
        "transcript_text_ref": "evidence://phase25-transcript/live-gpu/smoke-transcript.txt",
        "transcript_text_sha256": _digest("transcript-text"),
        "request_artifact_ref": "evidence://phase25-transcript/live-gpu/request.redacted.json",
        "request_artifact_sha256": _digest("request"),
        "response_artifact_ref": "evidence://phase25-transcript/live-gpu/response.redacted.json",
        "response_artifact_sha256": _digest("response"),
        "normalized_transcript_sha256": _digest("normalized-transcript"),
        "started_at": "2026-05-24T12:01:00Z",
        "completed_at": "2026-05-24T12:02:00Z",
        "exit_code": 0,
        "live_request_executed": True,
        "non_mock_runtime": True,
    }
    packet["command_transcript_digest_refs"] = {
        "smoke_command_ref": "evidence://phase25-transcript/commands/smoke-command.txt",
        "smoke_command_sha256": _digest("smoke-command"),
        "smoke_transcript_digest_ref": "evidence://phase25-transcript/commands/smoke-transcript.digest",
        "smoke_transcript_digest_sha256": _digest("smoke-transcript-digest"),
        "runtime_probe_command_ref": "evidence://phase25-transcript/commands/runtime-probe-command.txt",
        "runtime_probe_command_sha256": _digest("runtime-probe-command"),
        "runtime_probe_digest_ref": "evidence://phase25-transcript/commands/runtime-probe.digest",
        "runtime_probe_digest_sha256": _digest("runtime-probe-digest"),
        "command_transcript_binding_ref": "evidence://phase25-transcript/commands/transcript-binding.json",
        "command_transcript_binding_sha256": _digest("command-transcript-binding"),
        "command_digest_matches_transcript": True,
    }
    packet["redaction_secret_scan_refs"] = {
        "redaction_review_ref": "evidence://phase25-transcript/redaction/review.json",
        "redaction_review_sha256": _digest("redaction"),
        "secret_scan_ref": "evidence://phase25-transcript/redaction/secret-scan.json",
        "secret_scan_sha256": _digest("secret-scan"),
        "contains_secret_values": False,
        "credential_values_recorded": False,
        "scan_passed": True,
    }
    packet["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": "evidence://phase25-transcript/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": _digest("aggregate"),
        "bhs_ledger_ref": "evidence://phase25-transcript/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("ledger"),
        "ledger_delta_ref": "evidence://phase25-transcript/ledger/delta.json",
        "ledger_delta_sha256": _digest("ledger-delta"),
        "refs_bind_current_commit": True,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    packet["strict_bhs_run_linkage"] = {
        "strict_mode": True,
        "manifest_ref": "evidence://phase25-transcript/bhs-run/manifest.json",
        "manifest_sha256": _digest("manifest"),
        "command_ref": "evidence://phase25-transcript/bhs-run/command.txt",
        "command_sha256": _digest("bhs-command"),
        "exit_code": 1,
        "claimable_100": False,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "evidence_artifact_refs": [
            "evidence://phase25-transcript/packets/live-smoke-transcript-acceptance.json"
        ],
    }
    packet["reviewer_authority_refs"] = {
        "reviewer_id": "phase25-transcript-reviewer",
        "reviewer_identity_ref": "evidence://phase25-transcript/reviewer/identity.json",
        "reviewer_identity_sha256": _digest("reviewer"),
        "reviewer_authority_ref": "evidence://phase25-transcript/reviewer/authority.json",
        "reviewer_authority_sha256": _digest("authority"),
        "reviewer_separation_ref": "evidence://phase25-transcript/reviewer/separation.json",
        "reviewer_separation_sha256": _digest("separation"),
        "authority_scope": "PHASE-25 transcript shape review only; not score authority",
        "reviewed_at": "2026-05-24T12:05:00Z",
        "review_status": "reviewed_local_transcript_shape_only",
        "independent": True,
        "no_self_review": True,
        "implementer_id": "codex-worker-phase25",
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
        "shape-only validation cannot authenticate transcript refs",
        "official BHS remains 0 until real non-mock live smoke is reviewed",
    ]
    return packet
