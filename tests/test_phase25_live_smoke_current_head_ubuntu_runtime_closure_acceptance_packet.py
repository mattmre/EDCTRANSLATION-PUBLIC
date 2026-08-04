from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet import (
    CURRENT_PHASE25_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template,
    load_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template,
    phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_blockers,
    phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_contract,
    phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_summary,
    validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet,
    validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "live-smoke-current-head-ubuntu-runtime-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase25"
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
SSH_PROOF_DIGEST_FIELD = "passwordless_ssh_proof_" + "sha256"


def test_contract_is_fail_closed_current_head_ubuntu_and_nonclaiming() -> None:
    contract = (
        phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == "PHASE-25"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_reviewed_actual_non_mock_runtime_smoke_artifact"] is True
    assert contract["requires_non_placeholder_transcripts_and_digests"] is True
    assert contract["requires_reviewer_authority"] is True
    assert contract["requires_strict_bhs_run_linkage"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_ubuntu_live_runtime_proof"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["rejects_official_bhs_or_bhs100_overclaims"] is True
    assert contract["runs_ubuntu_probe"] is False
    assert contract["runs_runtime_smoke"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["phase25_score_context"] == CURRENT_PHASE25_SCORE_CONTEXT
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = (
        load_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = (
        validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template(
            live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["current_head_ubuntu_runtime_closure_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["helper_verifies_artifact_existence"] is False
        assert result["helper_authenticates_reviewers"] is False
        assert result["local_shape_validation_can_raise_official_bhs"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_valid_current_head_packet_validates_shape_only() -> None:
    payload = _valid_packet()
    result = _validate(payload)
    summary = (
        phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_summary(
            payload,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
            implementer_id=IMPLEMENTER_ID,
        )
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["current_head_ubuntu_runtime_closure_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["runtime_smoke_artifact_ref"] == (
        "evidence://phase25/current-head/runtime/live-smoke-artifact.json"
    )
    assert result["ubuntu_live_proof_ref"] == (
        "evidence://phase25/current-head/ubuntu/runtime-probe.json"
    )
    assert result["command_digest_manifest_ref"] == (
        "evidence://phase25/current-head/commands/digest-manifest.json"
    )
    assert result["strict_bhs_run_manifest_ref"] == (
        "evidence://phase25/current-head/bhs-run/strict-manifest.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase25/current-head/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase25/current-head/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/25"
    assert result["reviewer_id"] == "phase25-independent-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["phase25_score_context"] == CURRENT_PHASE25_SCORE_CONTEXT
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["helper_authenticates_reviewers"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False


def test_rejects_template_as_packet_and_supplied_placeholders() -> None:
    template_result = (
        validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet(
            _template_payload(),
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
        )
    )
    payload = _valid_packet()
    payload["reviewed_runtime_smoke_artifact"]["runtime_artifact_ref"] = (
        "<placeholder>"
    )
    payload["review_subject"]["current_commit_ref"] = "todo"

    supplied_result = _validate(payload)

    assert template_result["packet_shape_valid"] is False
    assert (
        "PHASE-25 current-HEAD Ubuntu runtime closure template must not be used as evidence"
        in template_result["rejected"]
    )
    assert supplied_result["packet_shape_valid"] is False
    assert any("placeholder" in item for item in supplied_result["rejected"])
    assert supplied_result["official_bhs_score"] == 0


def test_rejects_missing_runtime_ubuntu_aggregate_and_pr_refs() -> None:
    payload = _valid_packet()
    payload.pop("ubuntu_live_runtime_proof")
    del payload["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del payload["pr_check_refs"]["hosted_ci_check_ref"]
    del payload["command_transcript_digest_refs"]["digest_manifest_ref"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "ubuntu_live_runtime_proof" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.hosted_ci_check_ref" in result["missing"]
    assert "command_transcript_digest_refs.digest_manifest_ref" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_stale_current_head_and_reviewed_range_across_sections() -> None:
    payload = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    payload["review_subject"]["current_head_sha"] = stale_sha
    payload["reviewed_runtime_smoke_artifact"]["current_head_sha"] = stale_sha
    payload["ubuntu_live_runtime_proof"]["reviewed_commit_range"] = stale_range
    payload["runtime_model_identity"]["current_head_sha"] = stale_sha
    payload["strict_bhs_run_linkage"]["current_head_sha"] = stale_sha
    payload["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    payload["pr_check_refs"]["head_sha"] = stale_sha
    payload["reviewer_authority_refs"]["reviewed_commit_range"] = stale_range

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "reviewed_runtime_smoke_artifact.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "ubuntu_live_runtime_proof.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert "strict_bhs_run_linkage.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "pr_check_refs.head_sha does not match current HEAD" in result["rejected"]
    assert (
        "reviewer_authority_refs.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )


def test_rejects_runtime_ubuntu_transcript_and_model_gaps() -> None:
    payload = _valid_packet()
    payload["reviewed_runtime_smoke_artifact"]["provider_id"] = "mock_openai"
    payload["reviewed_runtime_smoke_artifact"]["model_id"] = "fixture-model"
    payload["reviewed_runtime_smoke_artifact"]["mock_runtime"] = True
    payload["reviewed_runtime_smoke_artifact"]["gpu_execution_observed"] = False
    payload["reviewed_runtime_smoke_artifact"]["reviewed_artifact_captured"] = False
    payload["ubuntu_live_runtime_proof"]["os_id"] = "debian"
    payload["ubuntu_live_runtime_proof"]["passwordless_ssh_available"] = False
    payload["ubuntu_live_runtime_proof"]["gpu_runtime_visible"] = False
    payload["runtime_model_identity"]["approved_model"] = False
    payload["runtime_model_identity"]["fixture_model"] = True
    payload["command_transcript_digest_refs"]["non_placeholder_transcripts"] = False

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "reviewed_runtime_smoke_artifact.provider_id must be local_openai_compat"
        in result["rejected"]
    )
    assert (
        "reviewed_runtime_smoke_artifact.provider_id must not be mock/fake"
        in result["rejected"]
    )
    assert "reviewed_runtime_smoke_artifact.mock_runtime must be false" in (
        result["rejected"]
    )
    assert (
        "reviewed_runtime_smoke_artifact.gpu_execution_observed must be true"
        in result["rejected"]
    )
    assert (
        "reviewed_runtime_smoke_artifact.reviewed_artifact_captured must be true"
        in result["rejected"]
    )
    assert "ubuntu_live_runtime_proof.os_id must be ubuntu" in result["rejected"]
    assert "ubuntu_live_runtime_proof.passwordless_ssh_available must be true" in (
        result["rejected"]
    )
    assert "ubuntu_live_runtime_proof.gpu_runtime_visible must be true" in (
        result["rejected"]
    )
    assert "runtime_model_identity.approved_model must be true" in (
        result["rejected"]
    )
    assert "runtime_model_identity.fixture_model must be false" in result["rejected"]
    assert "command_transcript_digest_refs.non_placeholder_transcripts must be true" in (
        result["rejected"]
    )


def test_rejects_stale_runtime_and_review_data() -> None:
    payload = _valid_packet()
    payload["reviewed_runtime_smoke_artifact"]["captured_at"] = (
        "2026-05-22T12:00:00Z"
    )
    payload["ubuntu_live_runtime_proof"]["status"] = "stale"
    payload["freshness_policy"]["oldest_runtime_observed_at"] = (
        "2026-05-22T12:00:00Z"
    )
    payload["freshness_policy"]["stale_after"] = "2026-05-24T12:05:00Z"
    payload["freshness_policy"]["no_stale_data"] = False

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "ubuntu_live_runtime_proof.status must be a nonclaiming packet status" in (
        result["rejected"]
    )
    assert "ubuntu_live_runtime_proof.status must not mark data stale or expired" in (
        result["rejected"]
    )
    assert "freshness_policy.stale_after must be after generated_at" in (
        result["rejected"]
    )
    assert "freshness_policy.no_stale_data must be true" in result["rejected"]
    assert (
        "reviewed_runtime_smoke_artifact.captured_at is stale for the configured freshness window"
        in result["rejected"]
    )


def test_rejects_strict_bhs_aggregate_pr_reviewer_and_redaction_gaps() -> None:
    payload = _valid_packet()
    payload["strict_bhs_run_linkage"]["evidence_artifact_refs"] = [
        payload["reviewed_runtime_smoke_artifact"]["runtime_artifact_ref"]
    ]
    payload["strict_bhs_run_linkage"]["includes_ubuntu_live_proof"] = False
    payload["strict_bhs_run_linkage"]["exit_code"] = 0
    payload["aggregate_ledger_refs"]["refs_bind_current_commit"] = False
    payload["pr_check_refs"]["pr_ref"] = "https://example.com/pull/25"
    payload["pr_check_refs"]["required_checks_passed"] = False
    payload["reviewer_authority_refs"]["reviewer_id"] = IMPLEMENTER_ID
    payload["reviewer_authority_refs"]["independent"] = False
    payload["reviewer_authority_refs"]["no_self_review"] = False
    payload["redaction_secret_scan_refs"]["contains_secret_values"] = True

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "strict_bhs_run_linkage.includes_ubuntu_live_proof must be true" in (
        result["rejected"]
    )
    assert (
        "strict_bhs_run_linkage.evidence_artifact_refs must include the Ubuntu live runtime proof ref"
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
    assert "reviewer_authority_refs.independent must be true" in result["rejected"]
    assert "reviewer_authority_refs.no_self_review must be true" in result["rejected"]
    assert "reviewer_authority_refs.reviewer_id must not match current worker" in (
        result["rejected"]
    )
    assert "redaction_secret_scan_refs.contains_secret_values must be false" in (
        result["rejected"]
    )


def test_rejects_secret_like_keys_values_overclaims_and_incomplete_blockers() -> None:
    payload = _valid_packet()
    payload["evidence_status"] = "passed"
    payload["reviewed_runtime_smoke_artifact"]["api_key"] = "redacted"
    payload["command_transcript_digest_refs"]["transcript_excerpt"] = (
        "request log contained token=abc123456789"
    )
    payload["strict_bhs_run_linkage"]["phase25_score"] = 100
    payload["strict_bhs_run_linkage"]["official_bhs_score"] = 100
    payload["strict_bhs_run_linkage"]["claimable_100"] = True
    payload["reviewer_authority_refs"]["status"] = "approved"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["helper_claims_live_smoke_success"] = True
    payload["claimability_guardrails"]["notes"] = "claimable_100=true"
    payload["remaining_blockers"] = ["runtime smoke only"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert f"evidence_status must be {PACKET_EVIDENCE_STATUS}" in result["rejected"]
    assert "evidence_status must not claim passed/approved status" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.phase25_score must not be 100" in (
        result["rejected"]
    )
    assert "reviewer_authority_refs.status must not claim passed/approved status" in (
        result["rejected"]
    )
    assert any("api_key must not contain secret-like keys" in item for item in result["rejected"])
    assert any(
        "transcript_excerpt must not contain secret-like values" in item
        for item in result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.helper_claims_live_smoke_success must be false"
        in result["rejected"]
    )
    assert any("claimable wording" in item for item in result["rejected"])
    assert "remaining_blockers must acknowledge reviewer authority" in (
        result["rejected"]
    )
    assert "remaining_blockers must acknowledge official BHS nonclaiming boundary" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_reused_content_digest_across_distinct_artifacts() -> None:
    payload = _valid_packet()
    shared = "ab" * 32
    payload["reviewed_runtime_smoke_artifact"]["runtime_artifact_sha256"] = shared
    payload["ubuntu_live_runtime_proof"]["ubuntu_host_sha256"] = shared

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any(
        "distinct artifact refs must not share a content digest" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_conflicting_digests_for_same_artifact_ref() -> None:
    payload = _valid_packet()
    shared_ref = "evidence://phase25/current-head/shared/artifact.json"
    payload["reviewed_runtime_smoke_artifact"]["runtime_artifact_ref"] = shared_ref
    payload["reviewed_runtime_smoke_artifact"]["request_artifact_ref"] = shared_ref

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any(
        "must not carry conflicting content digests" in item
        for item in result["rejected"]
    )


def test_valid_packet_assigns_distinct_paired_digests() -> None:
    payload = _valid_packet()
    seen: dict[str, str] = {}
    for name, section in payload.items():
        if not isinstance(section, dict):
            continue
        for field, value in section.items():
            if not field.endswith("_ref") or not isinstance(value, str):
                continue
            digest = section.get(f"{field[: -len('_ref')]}_sha256")
            if not isinstance(digest, str):
                continue
            assert digest not in seen, (
                f"{name}.{field} digest collides with {seen.get(digest)}"
            )
            seen[digest] = f"{name}.{field}"


def _validate(payload: dict) -> dict:
    return validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = PACKET_EVIDENCE_STATUS
    payload["template_notice"] = (
        "Supplied PHASE-25 current-HEAD Ubuntu runtime refs are shape-only "
        "for external review and cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-25-26-27-30-32",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:10:00Z",
        "current_commit_ref": "gh://acme/edc-translation/commit/current-head",
        "reviewed_range_ref": "gh://acme/edc-translation/range/current-head",
        "binding_status": "current_head_range_bound_shape_only",
    }
    payload["reviewed_runtime_smoke_artifact"] = {
        "status": "real_ref_supplied",
        "runtime_kind": "local_openai_compatible_gpu",
        "provider_id": "local_openai_compat",
        "runtime_artifact_ref": (
            "evidence://phase25/current-head/runtime/live-smoke-artifact.json"
        ),
        "runtime_artifact_sha256": SHA_A,
        "request_artifact_ref": (
            "evidence://phase25/current-head/runtime/request.redacted.json"
        ),
        "request_artifact_sha256": SHA_B,
        "response_artifact_ref": (
            "evidence://phase25/current-head/runtime/response.redacted.json"
        ),
        "response_artifact_sha256": SHA_C,
        "normalized_response_sha256": SHA_D,
        "model_id": "qwen36-heretic-48k",
        "exit_code": 0,
        "live_request_executed": True,
        "non_mock_runtime": True,
        "mock_runtime": False,
        "gpu_execution_observed": True,
        "cpu_only": False,
        "reviewed_artifact_captured": True,
        "request_response_artifacts_reviewed": True,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:00:00Z",
    }
    payload["ubuntu_live_runtime_proof"] = {
        "status": "real_ref_supplied",
        "ubuntu_host_ref": "evidence://phase25/current-head/ubuntu/host.json",
        "ubuntu_host_sha256": SHA_E,
        "os_release_ref": "evidence://phase25/current-head/ubuntu/os-release.txt",
        "os_release_sha256": SHA_F,
        "os_id": "ubuntu",
        "kernel_ref": "evidence://phase25/current-head/ubuntu/kernel.txt",
        "kernel_sha256": SHA_1,
        "nvidia_smi_ref": "evidence://phase25/current-head/ubuntu/nvidia-smi.txt",
        "nvidia_smi_sha256": SHA_2,
        "gpu_inventory_ref": "evidence://phase25/current-head/ubuntu/gpu-inventory.json",
        "gpu_inventory_sha256": SHA_3,
        "runtime_probe_ref": "evidence://phase25/current-head/ubuntu/runtime-probe.json",
        "runtime_probe_sha256": SHA_4,
        "connectivity_check_ref": (
            "evidence://phase25/current-head/ubuntu/connectivity-check.json"
        ),
        "connectivity_check_sha256": SHA_5,
        "passwordless_ssh_proof_ref": (
            "evidence://phase25/current-head/ubuntu/passwordless-ssh-proof.json"
        ),
        SSH_PROOF_DIGEST_FIELD: SHA_6,
        "live_ubuntu_host": True,
        "ubuntu_os": True,
        "passwordless_ssh_available": True,
        "live_capture_performed": True,
        "gpu_runtime_visible": True,
        "cpu_only": False,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:01:00Z",
    }
    payload["runtime_model_identity"] = {
        "status": "real_ref_supplied",
        "provider_id": "local_openai_compat",
        "runtime_kind": "local_openai_compatible_gpu",
        "endpoint_identity_ref": (
            "evidence://phase25/current-head/runtime/endpoint.json"
        ),
        "endpoint_identity_sha256": SHA_7,
        "runtime_version_ref": "evidence://phase25/current-head/runtime/version.txt",
        "runtime_version_sha256": SHA_8,
        "runtime_config_ref": "evidence://phase25/current-head/runtime/config.json",
        "runtime_config_sha256": SHA_9,
        "model_id": "qwen36-heretic-48k",
        "model_identity_ref": "evidence://phase25/current-head/model/identity.json",
        "model_identity_sha256": SHA_A,
        "model_provenance_ref": "evidence://phase25/current-head/model/provenance.json",
        "model_provenance_sha256": SHA_B,
        "model_digest_ref": "evidence://phase25/current-head/model/digest.txt",
        "model_digest_sha256": SHA_C,
        "model_license_ref": "evidence://phase25/current-head/model/license.txt",
        "model_license_sha256": SHA_D,
        "approved_runtime": True,
        "approved_model": True,
        "gpu_runtime": True,
        "mock_runtime": False,
        "fixture_model": False,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:02:00Z",
    }
    payload["command_transcript_digest_refs"] = {
        "status": "real_ref_supplied",
        "smoke_command_ref": (
            "evidence://phase25/current-head/commands/live-smoke-command.txt"
        ),
        "smoke_command_sha256": SHA_E,
        "smoke_transcript_ref": (
            "evidence://phase25/current-head/commands/live-smoke.redacted.jsonl"
        ),
        "smoke_transcript_sha256": SHA_F,
        "runtime_probe_command_ref": (
            "evidence://phase25/current-head/commands/runtime-probe-command.txt"
        ),
        "runtime_probe_command_sha256": SHA_1,
        "runtime_probe_transcript_ref": (
            "evidence://phase25/current-head/commands/runtime-probe.redacted.jsonl"
        ),
        "runtime_probe_transcript_sha256": SHA_2,
        "digest_manifest_ref": (
            "evidence://phase25/current-head/commands/digest-manifest.json"
        ),
        "digest_manifest_sha256": SHA_3,
        "redaction_review_ref": (
            "evidence://phase25/current-head/commands/redaction-review.json"
        ),
        "redaction_review_sha256": SHA_4,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:03:00Z",
        "command_digest_matches_artifacts": True,
        "transcripts_redacted": True,
        "non_placeholder_transcripts": True,
    }
    payload["strict_bhs_run_linkage"] = {
        "status": "external_review_pending",
        "strict_mode": True,
        "manifest_ref": "evidence://phase25/current-head/bhs-run/strict-manifest.json",
        "manifest_sha256": SHA_5,
        "result_ref": "evidence://phase25/current-head/bhs-run/result.json",
        "result_sha256": SHA_6,
        "command_ref": "evidence://phase25/current-head/bhs-run/command.txt",
        "command_sha256": SHA_7,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "evidence_artifact_refs": [
            payload["reviewed_runtime_smoke_artifact"]["runtime_artifact_ref"],
            payload["ubuntu_live_runtime_proof"]["runtime_probe_ref"],
            payload["command_transcript_digest_refs"]["digest_manifest_ref"],
        ],
        "includes_runtime_smoke_artifact": True,
        "includes_ubuntu_live_proof": True,
        "includes_transcript_digest_refs": True,
        "exit_code": 1,
        "phase25_score": CURRENT_PHASE25_SCORE_CONTEXT,
        "official_bhs_score": 0,
        "claimable_100": False,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "aggregate_breakdown_ref": (
            "evidence://phase25/current-head/aggregate/breakdown.json"
        ),
        "aggregate_breakdown_sha256": SHA_8,
        "aggregate_review_ref": (
            "evidence://phase25/current-head/aggregate/review.json"
        ),
        "aggregate_review_sha256": SHA_9,
        "bhs_ledger_ref": "evidence://phase25/current-head/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_A,
        "ledger_delta_ref": "evidence://phase25/current-head/ledger/delta.json",
        "ledger_delta_sha256": SHA_B,
        "refs_bind_current_commit": True,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "reviewed_at": "2026-05-24T12:04:00Z",
        "phase25_score_context": CURRENT_PHASE25_SCORE_CONTEXT,
        "aggregate_claims_claimable_100": False,
    }
    payload["pr_check_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "pr_ref": "https://github.com/acme/edc-translation/pull/25",
        "branch_ref": "branch:codex/bhs-lowest-25-26-27-30-32",
        "head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "hosted_ci_check_ref": "evidence://phase25/current-head/pr/hosted-ci.json",
        "hosted_ci_check_sha256": SHA_C,
        "focused_pytest_ref": "evidence://phase25/current-head/pr/focused-pytest.txt",
        "focused_pytest_sha256": SHA_D,
        "ruff_check_ref": "evidence://phase25/current-head/pr/ruff-check.txt",
        "ruff_check_sha256": SHA_E,
        "py_compile_ref": "evidence://phase25/current-head/pr/py-compile.txt",
        "py_compile_sha256": SHA_F,
        "json_validation_ref": "evidence://phase25/current-head/pr/json-validation.txt",
        "json_validation_sha256": SHA_1,
        "bhk_gate_check_ref": "evidence://phase25/current-head/pr/bhk-gate.json",
        "bhk_gate_check_sha256": SHA_2,
        "checks_bind_current_commit": True,
        "required_checks_passed": True,
    }
    payload["reviewer_authority_refs"] = {
        "status": "shape_only_reviewed_with_blockers",
        "reviewer_id": "phase25-independent-reviewer",
        "reviewer_identity_ref": "evidence://phase25/current-head/reviewer/identity.json",
        "reviewer_identity_sha256": SHA_3,
        "reviewer_authority_ref": (
            "evidence://phase25/current-head/reviewer/authority.json"
        ),
        "reviewer_authority_sha256": SHA_4,
        "reviewer_independence_ref": (
            "evidence://phase25/current-head/reviewer/independence.json"
        ),
        "reviewer_independence_sha256": SHA_5,
        "reviewer_separation_ref": (
            "evidence://phase25/current-head/reviewer/separation.json"
        ),
        "reviewer_separation_sha256": SHA_6,
        "authority_scope": (
            "PHASE-25 local current-HEAD Ubuntu runtime closure shape review only"
        ),
        "authority_current_as_of": "2026-05-24T12:05:00Z",
        "reviewed_at": "2026-05-24T12:06:00Z",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "implementer_id": IMPLEMENTER_ID,
        "review_status": "shape_only_reviewed_with_blockers",
        "independent": True,
        "no_self_review": True,
        "reviewer_accepts_shape_only": True,
    }
    payload["freshness_policy"] = {
        "generated_at": "2026-05-24T12:10:00Z",
        "max_artifact_age_hours": 24,
        "max_review_age_hours": 72,
        "oldest_runtime_observed_at": "2026-05-24T12:00:00Z",
        "newest_runtime_observed_at": "2026-05-24T12:07:00Z",
        "current_head_checked_at": "2026-05-24T12:09:00Z",
        "stale_after": "2026-05-25T12:10:00Z",
        "all_runtime_refs_within_window": True,
        "all_review_refs_within_window": True,
        "no_stale_data": True,
    }
    payload["redaction_secret_scan_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "secret_scan_ref": "evidence://phase25/current-head/redaction/secret-scan.json",
        "secret_scan_sha256": SHA_7,
        "redaction_review_ref": (
            "evidence://phase25/current-head/redaction/review.json"
        ),
        "redaction_review_sha256": SHA_8,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:07:00Z",
        "reviewed_redaction": True,
        "contains_secret_values": False,
        "credential_values_recorded": False,
        "no_secret_like_values": True,
    }
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "phase25_score_context": CURRENT_PHASE25_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase25_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_claims_live_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "helper_authenticates_reviewers": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "official_score_authority_attached": False,
        "real_non_mock_live_smoke_accepted_by_official_bhs": False,
    }
    payload["remaining_blockers"] = [
        "reviewed non-mock local GPU/runtime smoke artifact requires external acceptance",
        "non-placeholder transcript and digest refs require external acceptance",
        "reviewer authority refs require external authentication",
        "strict bhs-run linkage requires official review",
        "aggregate and ledger refs require external acceptance",
        "PR/check refs require external acceptance",
        "Ubuntu/live proof requires external acceptance",
        "current HEAD/range binding must be accepted by the official path",
        "stale data rejection remains local shape validation only",
        "placeholder rejection remains local shape validation only",
        "secret-like value rejection remains local shape validation only",
        "official BHS remains nonclaiming until the official path accepts real evidence",
    ]
    _assign_distinct_paired_digests(payload)
    return payload


def _assign_distinct_paired_digests(payload: dict) -> None:
    """Give every ``<artifact>_ref``/``<artifact>_sha256`` pair a unique digest.

    The literal fixture reuses a handful of SHA constants across distinct
    artifacts, which would (correctly) trip the digest-distinctness cross-check.
    Mint a deterministic distinct 64-hex digest for each paired digest field so
    the valid packet models a real digest manifest where each distinct artifact
    has its own content hash.
    """

    counter = 0
    for section in payload.values():
        if not isinstance(section, dict):
            continue
        for field in list(section):
            if not field.endswith("_ref"):
                continue
            digest_field = f"{field[: -len('_ref')]}_sha256"
            if digest_field not in section:
                continue
            counter += 1
            section[digest_field] = f"{counter:064x}"
