from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.model_cache_current_head_provenance_closure_acceptance_packet import (
    CURRENT_PHASE22_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_model_cache_current_head_provenance_closure_acceptance_packet_template,
    model_cache_current_head_provenance_closure_acceptance_packet_template,
    phase22_model_cache_current_head_provenance_closure_acceptance_blockers,
    phase22_model_cache_current_head_provenance_closure_acceptance_contract,
    phase22_model_cache_current_head_provenance_closure_acceptance_summary,
    validate_model_cache_current_head_provenance_closure_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "model-cache-current-head-provenance-closure-acceptance-packet.template.json"
)
HEAD_SHA = "1234567890abcdef1234567890abcdef12345678"
BASE_SHA = "abcdef0123456789abcdef0123456789abcdef01"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase22"
NOW = datetime(2026, 5, 24, 16, 0, 0, tzinfo=UTC)


def test_phase22_current_head_provenance_closure_contract_is_fail_closed() -> None:
    contract = (
        phase22_model_cache_current_head_provenance_closure_acceptance_contract()
    )

    assert contract["phase"] == "PHASE-22"
    assert contract["current_phase22_score_context"] == CURRENT_PHASE22_SCORE_CONTEXT
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_approved_model_cache_manifest"] is True
    assert contract["requires_reproduced_cache_evidence"] is True
    assert contract["requires_approved_license_chain"] is True
    assert contract["requires_model_digest_and_provenance"] is True
    assert contract["requires_runtime_load_smoke_refs"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_reviewer_approval"] is True
    assert contract["requires_current_head_binding"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["rejects_bhs_100_overclaims"] is True
    assert contract["helper_verifies_artifact_existence"] is False
    assert contract["helper_verifies_digest_contents"] is False
    assert contract["helper_reproduces_model_cache"] is False
    assert contract["official_bhs_without_external_authentication"] == 0
    assert contract["claimable_100_without_external_authentication"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase22_model_cache_current_head_provenance_closure_acceptance_blockers()
    )


def test_phase22_current_head_provenance_closure_template_is_non_evidence() -> None:
    result = load_model_cache_current_head_provenance_closure_acceptance_packet_template(
        TEMPLATE
    )

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["current_head_provenance_closure_refs_complete"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_generated_template_matches_checked_in_contract() -> None:
    generated = model_cache_current_head_provenance_closure_acceptance_packet_template()
    checked_in = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    assert generated["artifact_type"] == checked_in["artifact_type"]
    assert generated["schema_version"] == checked_in["schema_version"]
    assert generated["brutal_honesty_kit"]["version"] == "3.7.1"
    assert generated["closure_guardrails"]["official_bhs_score"] == 0
    assert generated["closure_guardrails"]["claimable_100"] is False
    assert sorted(generated["closure_guardrails"]) == sorted(
        checked_in["closure_guardrails"]
    )
    assert generated["remaining_blockers"] == checked_in["remaining_blockers"]


def test_phase22_current_head_provenance_closure_accepts_synthetic_refs() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = phase22_model_cache_current_head_provenance_closure_acceptance_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        current_time=NOW,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["current_head_provenance_closure_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["approved_manifest_ref"].endswith("/manifest.json")
    assert result["runtime_smoke_ref"].endswith("/runtime-smoke.json")
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_official_bhs_movement"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert summary["status"] == "current_head_provenance_closure_refs_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase22_current_head_provenance_closure_rejects_template_as_evidence() -> None:
    result = _validate(_template_payload())

    assert result["packet_shape_valid"] is False
    assert (
        "current-head provenance closure acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase22_current_head_provenance_closure_rejects_stale_head_and_data() -> None:
    packet = _valid_packet()
    stale_range = f"{BASE_SHA}..{OTHER_SHA}"
    packet["subject"]["current_head_sha"] = OTHER_SHA
    packet["subject"]["reviewed_commit_range"] = stale_range
    packet["approved_model_cache_manifest"]["reviewed_head_sha"] = OTHER_SHA
    packet["approved_model_cache_manifest"]["reviewed_commit_range"] = stale_range
    packet["reviewer_approval"]["reviewed_at"] = "2026-04-01T00:00:00Z"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "approved_model_cache_manifest.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "reviewer_approval.reviewed_at is stale for PHASE-22 current-head closure"
        in result["rejected"]
    )


def test_phase22_current_head_provenance_closure_rejects_missing_blocker_refs() -> None:
    packet = _valid_packet()
    del packet["approved_model_cache_manifest"]["manifest_ref"]
    packet["reproduced_cache_evidence"]["hashes_match_manifest"] = False
    packet["approved_license_chain"]["approved_licenses"] = []
    packet["runtime_load_smoke_refs"]["mock_provider_used"] = True
    packet["aggregate_ledger_refs"]["refs_bind_current_commit"] = False

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "approved_model_cache_manifest.manifest_ref" in result["missing"]
    assert (
        "reproduced_cache_evidence.hashes_match_manifest must be true"
        in result["rejected"]
    )
    assert (
        "approved_license_chain.approved_licenses must be a non-empty list"
        in result["rejected"]
    )
    assert "runtime_load_smoke_refs.mock_provider_used must be false" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.refs_bind_current_commit must be true" in (
        result["rejected"]
    )


def test_phase22_current_head_provenance_closure_rejects_placeholders_local_refs_and_digests() -> None:
    packet = _valid_packet()
    packet["approved_model_cache_manifest"]["manifest_ref"] = "<manifest-ref>"
    packet["runtime_load_smoke_refs"]["smoke_result_ref"] = (
        "http://localhost:8080/mock/runtime-smoke.json"
    )
    packet["model_digest_provenance"]["weights_sha256"] = "not-a-digest"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "approved_model_cache_manifest.manifest_ref must not contain placeholders"
        in result["rejected"]
    )
    assert (
        "approved_model_cache_manifest.manifest_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert (
        "runtime_load_smoke_refs.smoke_result_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert (
        "model_digest_provenance.weights_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )


def test_phase22_current_head_provenance_closure_rejects_secret_like_data() -> None:
    packet = _valid_packet()
    packet["reviewer_approval"]["api_key"] = "redacted"
    packet["pr_check_refs"]["auth_note"] = "Bearer REDACTEDTOKEN12345"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "reviewer_approval.api_key must not appear" in item
        for item in result["rejected"]
    )
    assert any(
        "pr_check_refs.auth_note must not contain secret-like values" in item
        for item in result["rejected"]
    )


def test_phase22_current_head_provenance_closure_rejects_reviewer_self_approval() -> None:
    packet = _valid_packet()
    packet["reviewer_approval"]["reviewer_id"] = IMPLEMENTER_ID
    packet["reviewer_approval"]["candidate_implementer_id"] = IMPLEMENTER_ID
    packet["reviewer_approval"]["independent_reviewer"] = False
    packet["reviewer_approval"]["authority_scope"] = "general model review"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "reviewer_approval.reviewer_id must not match candidate_implementer_id"
        in result["rejected"]
    )
    assert "reviewer_approval.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert "reviewer_approval.independent_reviewer must be true" in (
        result["rejected"]
    )
    assert "reviewer_approval.authority_scope must include PHASE-22" in (
        result["rejected"]
    )


def test_phase22_current_head_provenance_closure_rejects_bhs_overclaims() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "claimable_100"
    packet["closure_guardrails"]["official_bhs_score"] = 100
    packet["closure_guardrails"]["claimable_100"] = True
    packet["reviewer_approval"]["decision_claims_claimable_100"] = True
    packet["template_notice"] = "BHS 100 is now claimable."

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "evidence_status is not an accepted fail-closed status" in (
        result["rejected"]
    )
    assert "closure_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "closure_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "reviewer_approval.decision_claims_claimable_100 must be false"
        in result["rejected"]
    )
    assert any("must not overclaim current repo BHS 100" in item for item in result["rejected"])
    assert any("must not contain BHS 100 overclaim language" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(packet: dict) -> dict:
    return validate_model_cache_current_head_provenance_closure_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        current_time=NOW,
    )


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase22/current-head-provenance-closure"
    weights_sha = _digest("4")
    reviewer_id = "external-reviewer-phase22-current-head-001"

    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "current_head_provenance_closure_refs_supplied"
    payload["generated_at"] = "2026-05-24T16:00:00Z"
    payload["template_notice"] = (
        "This packet supplies current HEAD model cache provenance closure refs "
        "only. The helper does not raise official BHS."
    )
    payload["subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-44-16-19-22-24",
        "phase_id": "PHASE-22",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T16:00:00Z",
        "packet_scope": "local_shape_only_not_official",
        "model_cache_scope": "current_head_provenance_closure_refs",
    }
    payload["approved_model_cache_manifest"] = {
        "status": "approved_manifest_refs_supplied",
        "manifest_ref": f"{base}/manifest.json",
        "manifest_sha256": _digest("a"),
        "manifest_version": "phase22-model-cache-manifest.v2",
        "artifact_count": 2,
        "artifact_digest_manifest_ref": f"{base}/manifest-digests.json",
        "artifact_digest_manifest_sha256": _digest("b"),
        "manifest_review_ref": f"{base}/manifest-review.json",
        "manifest_review_sha256": _digest("c"),
        "approved_at": "2026-05-24T15:50:00Z",
        "reviewed_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["reproduced_cache_evidence"] = {
        "status": "reproduced_cache_refs_supplied",
        "reproduction_run_ref": f"{base}/cache-reproduction-run.json",
        "reproduction_run_sha256": _digest("d"),
        "fresh_checkout_ref": f"{base}/fresh-checkout.json",
        "fresh_checkout_sha256": _digest("e"),
        "regenerated_hashes_ref": f"{base}/regenerated-hashes.json",
        "regenerated_hashes_sha256": _digest("f"),
        "cache_boundary_ref": f"{base}/cache-boundary.json",
        "cache_boundary_sha256": _digest("1"),
        "reproduction_command_ref": f"{base}/reproduction-command.txt",
        "reproduction_command_sha256": _digest("2"),
        "reproduced_from_clean_checkout": True,
        "hashes_match_manifest": True,
        "reproduced_at": "2026-05-24T15:51:00Z",
        "reviewed_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["approved_license_chain"] = {
        "status": "approved_license_chain_refs_supplied",
        "license_chain_ref": f"{base}/license-chain.json",
        "license_chain_sha256": _digest("3"),
        "acquisition_evidence_ref": f"{base}/acquisition-evidence.json",
        "acquisition_evidence_sha256": _digest("4"),
        "license_review_ref": f"{base}/license-review.json",
        "license_review_sha256": _digest("5"),
        "approved_licenses": ["Apache-2.0", "MIT"],
        "rejected_licenses": [],
        "reviewer_approved": True,
        "approved_at": "2026-05-24T15:52:00Z",
        "reviewed_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["model_digest_provenance"] = {
        "status": "model_digest_provenance_refs_supplied",
        "model_id": "nllb-200-distilled-600m-ct2-approved",
        "source_model_id": "facebook/nllb-200-distilled-600M",
        "revision": "8f987abcdef01234567890abcdef012345678901",
        "weights_sha256": weights_sha,
        "provenance_ref": f"{base}/model-provenance.json",
        "provenance_sha256": _digest("6"),
        "sbom_ref": f"{base}/model-sbom.json",
        "sbom_sha256": _digest("7"),
        "slsa_provenance_ref": f"{base}/slsa-provenance.json",
        "slsa_provenance_sha256": _digest("8"),
        "intoto_attestation_ref": f"{base}/intoto-attestation.json",
        "intoto_attestation_sha256": _digest("9"),
        "digest_review_ref": f"{base}/digest-review.json",
        "digest_review_sha256": _digest("a"),
        "captured_at": "2026-05-24T15:53:00Z",
        "reviewed_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["runtime_load_smoke_refs"] = {
        "status": "runtime_load_smoke_refs_supplied",
        "smoke_result_ref": f"{base}/runtime-smoke.json",
        "smoke_result_sha256": _digest("b"),
        "runtime_config_ref": f"{base}/runtime-config.json",
        "runtime_config_sha256": _digest("c"),
        "command_transcript_ref": f"{base}/runtime-transcript.txt",
        "command_transcript_sha256": _digest("d"),
        "loaded_model_id": "nllb-200-distilled-600m-ct2-approved",
        "loaded_weights_sha256": weights_sha,
        "model_loaded": True,
        "response_bound_to_model_digest": True,
        "mock_provider_used": False,
        "smoke_completed_at": "2026-05-24T15:54:00Z",
        "reviewed_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "aggregate_ledger_refs_supplied",
        "aggregate_breakdown_ref": f"{base}/aggregate-breakdown.json",
        "aggregate_breakdown_sha256": _digest("e"),
        "aggregate_recompute_ref": f"{base}/aggregate-recompute.txt",
        "aggregate_recompute_sha256": _digest("f"),
        "bhs_ledger_ref": f"{base}/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("1"),
        "phase22_ledger_entry_ref": f"{base}/phase22-ledger-entry.json",
        "phase22_ledger_entry_sha256": _digest("2"),
        "reviewed_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "refs_bind_current_commit": True,
        "generated_at": "2026-05-24T15:55:00Z",
    }
    payload["pr_check_refs"] = {
        "status": "pr_check_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/22",
        "pr_head_sha": HEAD_SHA,
        "branch_ref": "refs/heads/codex/bhs-lowest-44-16-19-22-24",
        "required_checks_ref": f"{base}/required-checks.json",
        "required_checks_sha256": _digest("3"),
        "hosted_checks_ref": f"{base}/hosted-checks.json",
        "hosted_checks_sha256": _digest("4"),
        "focused_test_result_ref": f"{base}/focused-result.json",
        "focused_test_result_sha256": _digest("5"),
        "strict_bhk_gate_ref": f"{base}/strict-bhk-gate.json",
        "strict_bhk_gate_sha256": _digest("6"),
        "checked_at": "2026-05-24T15:56:00Z",
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["reviewer_approval"] = {
        "status": "reviewer_approval_refs_supplied",
        "reviewer_id": reviewer_id,
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": f"{base}/reviewer-identity.json",
        "reviewer_identity_sha256": _digest("7"),
        "reviewer_independence_ref": f"{base}/reviewer-independence.json",
        "reviewer_independence_sha256": _digest("8"),
        "approval_ref": f"{base}/reviewer-approval.json",
        "approval_sha256": _digest("9"),
        "review_notes_ref": f"{base}/review-notes.md",
        "review_notes_sha256": _digest("a"),
        "reviewed_at": "2026-05-24T15:57:00Z",
        "independent_reviewer": True,
        "reviewer_not_author": True,
        "authority_scope": "PHASE-22 model cache provenance closure",
        "decision_claims_official_bhs": False,
        "decision_claims_claimable_100": False,
    }
    payload["redaction_scan"] = {
        "status": "redaction_scan_refs_supplied",
        "scan_ref": f"{base}/redaction-scan.json",
        "scan_sha256": _digest("b"),
        "scan_completed_at": "2026-05-24T15:58:00Z",
        "findings": [],
        "redacted_values_only": True,
    }
    payload["closure_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "phase22_claimable_100": False,
        "production_or_live_bhs_claimed": False,
        "helper_verifies_artifact_existence": False,
        "helper_verifies_digest_contents": False,
        "helper_reproduces_model_cache": False,
        "references_verified_by_helper": False,
        "local_shape_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "no_scorecard_update": True,
        "no_aggregate_update": True,
        "no_ledger_update": True,
    }
    payload["remaining_blockers"] = [
        "external authentication is still required for the approved model cache manifest",
        "external review is still required before any official score movement",
    ]
    return payload


def _digest(char: str) -> str:
    return char * 64
