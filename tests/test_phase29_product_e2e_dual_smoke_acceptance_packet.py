from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.product_e2e_dual_smoke_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_product_e2e_dual_smoke_acceptance_packet,
    load_product_e2e_dual_smoke_acceptance_packet_template,
    phase29_product_e2e_dual_smoke_acceptance_packet_blockers,
    phase29_product_e2e_dual_smoke_acceptance_packet_contract,
    phase29_product_e2e_dual_smoke_acceptance_packet_summary,
    phase29_product_e2e_dual_smoke_acceptance_packet_template,
    validate_product_e2e_dual_smoke_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "product-e2e-dual-smoke-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase29"


def test_contract_is_fail_closed_and_nonclaiming() -> None:
    contract = phase29_product_e2e_dual_smoke_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-29"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_deployed_demo_e2e_artifact_refs"] is True
    assert contract["requires_non_mock_live_smoke_artifact_refs"] is True
    assert contract["requires_current_head_binding"] is True
    assert contract["requires_current_range_binding"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_aggregate_breakdown_refs"] is True
    assert contract["requires_bhs_ledger_refs"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_mock_live_smoke"] is True
    assert contract["rejects_production_live_overclaims"] is True
    assert contract["rejects_official_bhs_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase29_product_e2e_dual_smoke_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = load_product_e2e_dual_smoke_acceptance_packet_template(TEMPLATE)
    helper_result = validate_product_e2e_dual_smoke_acceptance_packet(
        phase29_product_e2e_dual_smoke_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["acceptance_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["helper_claims_deployed_demo_e2e_success"] is False
        assert result["helper_claims_non_mock_live_smoke_success"] is False
        assert result["local_shape_validation_can_raise_official_bhs"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_load_supplied_packet_file_validates_shape_and_honors_binding(
    tmp_path: Path,
) -> None:
    payload = _valid_packet()
    packet_path = tmp_path / "supplied-packet.json"
    packet_path.write_text(json.dumps(payload), encoding="utf-8")

    file_result = load_product_e2e_dual_smoke_acceptance_packet(
        packet_path,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )
    memory_result = validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert file_result == memory_result
    assert file_result["template_shape_valid"] is False
    assert file_result["packet_shape_valid"] is True
    assert file_result["acceptance_refs_complete"] is True
    assert file_result["missing"] == []
    assert file_result["rejected"] == []

    # The loader must forward the commit-binding kwargs: a mismatched HEAD SHA
    # has to surface the same stale-binding rejection as the in-memory path.
    stale_result = load_product_e2e_dual_smoke_acceptance_packet(
        str(packet_path),
        current_commit_sha="0" * 40,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )
    assert stale_result["packet_shape_valid"] is False
    assert (
        "review_subject.current_head_sha does not match current review binding"
        in stale_result["rejected"]
    )


def test_valid_local_packet_validates_shape_only() -> None:
    payload = _valid_packet()
    result = validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )
    summary = phase29_product_e2e_dual_smoke_acceptance_packet_summary(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["acceptance_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["deployed_demo_e2e_artifact_ref"] == (
        "evidence://phase29/product-e2e/deployed-demo-artifact.json"
    )
    assert result["non_mock_live_smoke_artifact_ref"] == (
        "evidence://phase29/live-smoke/non-mock-smoke-artifact.json"
    )
    assert result["reviewer_id"] == "phase29-independent-reviewer"
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase29/aggregate/bhs-aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase29/ledger/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/29"
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_deployed_demo_e2e_success"] is False
    assert result["helper_claims_non_mock_live_smoke_success"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False


def test_rejects_template_as_packet_evidence_and_placeholders() -> None:
    payload = _template_payload()
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_acceptance_shape_only"

    result = validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha must be a 40-character hex commit SHA" in (
        result["rejected"]
    )
    assert (
        "deployed_demo_e2e_artifact.artifact_ref must not reference a template "
        "or placeholder"
    ) in result["rejected"]
    assert (
        "non_mock_live_smoke_artifact.runtime_ref must not reference a template "
        "or placeholder"
    ) in result["rejected"]
    assert (
        "aggregate_ledger_refs.refs_bind_current_commit must be true"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_missing_head_reviewer_pr_check_and_ledger_refs() -> None:
    payload = _valid_packet()
    del payload["review_subject"]["current_head_sha"]
    del payload["reviewer_refs"]["reviewer_identity_ref"]
    del payload["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del payload["pr_check_refs"]["strict_bhk_gate_ref"]

    result = validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha" in result["missing"]
    assert "reviewer_refs.reviewer_identity_ref" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.strict_bhk_gate_ref" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_stale_commit_binding_across_required_sections() -> None:
    payload = _valid_packet()
    stale_sha = "e" * 40
    payload["review_subject"]["current_head_sha"] = stale_sha
    payload["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["strict_bhs_run_linkage"]["current_head_sha"] = stale_sha
    payload["aggregate_ledger_refs"]["current_head_sha"] = stale_sha
    payload["pr_check_refs"]["head_sha"] = stale_sha

    result = validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current review binding" in (
        result["rejected"]
    )
    assert (
        "review_subject.reviewed_commit_range does not match current review binding"
        in result["rejected"]
    )
    assert (
        "strict_bhs_run_linkage.current_head_sha does not match current review binding"
        in result["rejected"]
    )
    assert (
        "aggregate_ledger_refs.current_head_sha does not match current review binding"
        in result["rejected"]
    )
    assert "pr_check_refs.head_sha does not match current review binding" in (
        result["rejected"]
    )


def test_rejects_mock_live_smoke_and_localhost_final_proof() -> None:
    payload = _valid_packet()
    payload["non_mock_live_smoke_artifact"]["provider_id"] = "mock_openai"
    payload["non_mock_live_smoke_artifact"]["model_id"] = "fixture-model"
    payload["non_mock_live_smoke_artifact"]["mock_runtime"] = True
    payload["non_mock_live_smoke_artifact"]["live_request_executed"] = False
    payload["non_mock_live_smoke_artifact"]["runtime_ref"] = (
        "http://localhost:8000/mock/runtime.json"
    )
    payload["deployed_demo_e2e_artifact"]["demo_entrypoint_ref"] = (
        "http://127.0.0.1:8080/demo"
    )

    result = validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "non_mock_live_smoke_artifact.provider_id must not be mock, fixture, "
        "sample, stub, or fake"
    ) in result["rejected"]
    assert (
        "non_mock_live_smoke_artifact.model_id must not be a mock or fixture model"
        in result["rejected"]
    )
    assert "non_mock_live_smoke_artifact.mock_runtime must be false" in (
        result["rejected"]
    )
    assert "non_mock_live_smoke_artifact.live_request_executed must be true" in (
        result["rejected"]
    )
    assert (
        "non_mock_live_smoke_artifact.runtime_ref must not reference "
        "localhost-only proof"
    ) in result["rejected"]
    assert (
        "deployed_demo_e2e_artifact.demo_entrypoint_ref must not reference "
        "localhost-only proof"
    ) in result["rejected"]


def test_rejects_official_bhs_production_live_and_self_review_overclaims() -> None:
    payload = _valid_packet()
    payload["evidence_status"] = "score100"
    payload["strict_bhs_run_linkage"]["official_bhs_score"] = 100
    payload["strict_bhs_run_linkage"]["production_live_score"] = 100
    payload["strict_bhs_run_linkage"]["product_e2e_score"] = 100
    payload["strict_bhs_run_linkage"]["claimable_100"] = True
    payload["reviewer_refs"]["reviewer_id"] = IMPLEMENTER_ID
    payload["reviewer_refs"]["implementer_id"] = IMPLEMENTER_ID
    payload["reviewer_refs"]["review_status"] = "approved"
    payload["nonclaimable_boundaries"]["official_bhs_score"] = 100
    payload["nonclaimable_boundaries"]["claimable_bhs_100"] = True
    payload["nonclaimable_boundaries"]["production_or_live_bhs_claimed"] = True
    payload["nonclaimable_boundaries"]["real_deployed_demo_e2e_reviewed"] = True
    payload["pr_check_refs"]["api_key"] = "redacted"

    result = validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert "evidence_status must not claim PHASE-29 completion" in result["rejected"]
    assert "strict_bhs_run_linkage.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.production_live_score must be 0" in (
        result["rejected"]
    )
    assert (
        "strict_bhs_run_linkage.product_e2e_score must stay at the current "
        "nonclaiming context"
    ) in result["rejected"]
    assert "strict_bhs_run_linkage.claimable_100 must be false" in result[
        "rejected"
    ]
    assert "reviewer_refs.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert "reviewer_refs.reviewer_id must not match current worker" in (
        result["rejected"]
    )
    assert "reviewer_refs.review_status must be nonclaiming" in result["rejected"]
    assert "nonclaimable_boundaries.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "nonclaimable_boundaries.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert (
        "nonclaimable_boundaries.production_or_live_bhs_claimed must be false"
        in result["rejected"]
    )
    assert (
        "nonclaimable_boundaries.real_deployed_demo_e2e_reviewed must be false"
        in result["rejected"]
    )
    assert any("api_key must not appear" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_bad_digests_and_missing_blocker_acknowledgements() -> None:
    payload = _valid_packet()
    payload["deployed_demo_e2e_artifact"]["artifact_sha256"] = "not-a-digest"
    payload["non_mock_live_smoke_artifact"]["smoke_transcript_sha256"] = "bad"
    payload["remaining_blockers"] = ["only aggregate refs remain"]

    result = validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "deployed_demo_e2e_artifact.artifact_sha256 must be a "
        "64-character hex SHA-256"
    ) in result["rejected"]
    assert (
        "non_mock_live_smoke_artifact.smoke_transcript_sha256 must be a "
        "64-character hex SHA-256"
    ) in result["rejected"]
    assert (
        "remaining_blockers must acknowledge deployed/demo is missing"
        in result["rejected"]
    )
    assert (
        "remaining_blockers must acknowledge non-mock live-smoke is missing"
        in result["rejected"]
    )
    assert (
        "remaining_blockers must acknowledge independent review is missing"
        in result["rejected"]
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_acceptance_shape_only"
    payload["template_notice"] = (
        "This supplied packet is local shape validation only and cannot raise "
        "official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-29-30-33-42-43",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_range_bound_shape_only",
    }
    payload["deployed_demo_e2e_artifact"] = {
        "status": "real_ref_supplied_shape_only",
        "environment": "deployed_demo",
        "artifact_ref": "evidence://phase29/product-e2e/deployed-demo-artifact.json",
        "artifact_sha256": _digest("1"),
        "deployment_ref": "evidence://phase29/product-e2e/deployment.json",
        "deployment_sha256": _digest("2"),
        "demo_entrypoint_ref": "evidence://phase29/product-e2e/entrypoint.json",
        "demo_entrypoint_sha256": _digest("3"),
        "e2e_command_ref": "evidence://phase29/product-e2e/command.txt",
        "e2e_command_sha256": _digest("4"),
        "e2e_transcript_ref": "evidence://phase29/product-e2e/transcript.txt",
        "e2e_transcript_sha256": _digest("5"),
        "request_response_bundle_ref": (
            "evidence://phase29/product-e2e/request-response.json"
        ),
        "request_response_bundle_sha256": _digest("6"),
        "coverage_ref": "evidence://phase29/product-e2e/coverage.json",
        "coverage_sha256": _digest("7"),
        "review_ref": "evidence://phase29/product-e2e/review.json",
        "review_sha256": _digest("8"),
        "reviewed": True,
    }
    payload["non_mock_live_smoke_artifact"] = {
        "status": "real_ref_supplied_shape_only",
        "artifact_ref": "evidence://phase29/live-smoke/non-mock-smoke-artifact.json",
        "artifact_sha256": _digest("8"),
        "provider_id": "approved-openai-compatible-runtime",
        "model_id": "qwen36-heretic-48k",
        "runtime_ref": "evidence://phase29/live-smoke/runtime.json",
        "runtime_sha256": _digest("9"),
        "model_provenance_ref": "evidence://phase29/live-smoke/model-provenance.json",
        "model_provenance_sha256": _digest("a"),
        "non_mock_assertion_ref": "evidence://phase29/live-smoke/non-mock.json",
        "non_mock_assertion_sha256": _digest("b"),
        "smoke_command_ref": "evidence://phase29/live-smoke/command.txt",
        "smoke_command_sha256": _digest("c"),
        "smoke_transcript_ref": "evidence://phase29/live-smoke/transcript.txt",
        "smoke_transcript_sha256": _digest("d"),
        "request_response_artifact_ref": (
            "evidence://phase29/live-smoke/request-response.json"
        ),
        "request_response_artifact_sha256": _digest("e"),
        "review_ref": "evidence://phase29/live-smoke/review.json",
        "review_sha256": _digest("f"),
        "mock_runtime": False,
        "live_request_executed": True,
        "request_response_artifacts_reviewed": True,
    }
    payload["strict_bhs_run_linkage"] = {
        "status": "local_acceptance_shape_only",
        "strict_mode": True,
        "manifest_ref": "evidence://phase29/bhs-run/strict-manifest.json",
        "manifest_sha256": _digest("1"),
        "command_ref": "evidence://phase29/bhs-run/command.txt",
        "command_sha256": _digest("2"),
        "result_ref": "evidence://phase29/bhs-run/result.json",
        "result_sha256": _digest("3"),
        "exit_code": 1,
        "local_score": 100,
        "product_e2e_score": 50,
        "production_live_score": 0,
        "official_bhs_score": 0,
        "claimable_100": False,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["reviewer_refs"] = {
        "status": "shape_reviewed_nonclaiming",
        "reviewer_id": "phase29-independent-reviewer",
        "reviewer_identity_ref": "evidence://phase29/reviewer/identity.json",
        "reviewer_identity_sha256": _digest("4"),
        "reviewer_authority_ref": "evidence://phase29/reviewer/authority.json",
        "reviewer_authority_sha256": _digest("5"),
        "reviewer_independence_ref": (
            "evidence://phase29/reviewer/independence.json"
        ),
        "reviewer_independence_sha256": _digest("6"),
        "reviewer_separation_ref": "evidence://phase29/reviewer/separation.json",
        "reviewer_separation_sha256": _digest("7"),
        "implementer_id": IMPLEMENTER_ID,
        "no_self_review": True,
        "reviewed_at": "2026-05-24T12:05:00Z",
        "review_status": "shape_reviewed_nonclaiming",
    }
    payload["aggregate_ledger_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "aggregate_breakdown_ref": (
            "evidence://phase29/aggregate/bhs-aggregate-breakdown.json"
        ),
        "aggregate_breakdown_sha256": _digest("8"),
        "aggregate_review_ref": "evidence://phase29/aggregate/review.json",
        "aggregate_review_sha256": _digest("9"),
        "bhs_ledger_ref": "evidence://phase29/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("a"),
        "ledger_delta_ref": "evidence://phase29/ledger/delta.json",
        "ledger_delta_sha256": _digest("b"),
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "refs_bind_current_commit": True,
    }
    payload["pr_check_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "pr_ref": "https://github.com/acme/edc-translation/pull/29",
        "branch_ref": "branch:codex/bhs-lowest-29-30-33-42-43",
        "head_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "hosted_ci_check_ref": "evidence://phase29/pr/hosted-ci-check.json",
        "hosted_ci_check_sha256": _digest("c"),
        "strict_bhk_gate_ref": "evidence://phase29/pr/strict-bhk-gate.json",
        "strict_bhk_gate_sha256": _digest("d"),
        "pr_body_validation_ref": "evidence://phase29/pr/body-validation.json",
        "pr_body_validation_sha256": _digest("e"),
        "required_checks_passed": True,
    }
    payload["nonclaimable_boundaries"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "product_e2e_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_claims_deployed_demo_e2e_success": False,
        "helper_claims_non_mock_live_smoke_success": False,
        "template_is_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "real_deployed_demo_e2e_reviewed": False,
        "real_non_mock_live_smoke_reviewed": False,
        "independent_review_accepted": False,
    }
    payload["remaining_blockers"] = [
        "real reviewed deployed/demo product E2E evidence is missing unless "
        "external refs are supplied",
        "real reviewed non-mock live-smoke evidence is missing unless external "
        "refs are supplied",
        "independent review remains missing unless authenticated reviewer refs "
        "and decisions are supplied",
    ]
    return payload


def _digest(char: str) -> str:
    return char * 64
