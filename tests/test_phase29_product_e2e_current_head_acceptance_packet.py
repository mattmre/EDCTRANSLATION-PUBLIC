from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.product_e2e_current_head_acceptance_packet import (
    CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_product_e2e_current_head_acceptance_packet_template,
    phase29_product_e2e_current_head_acceptance_packet_blockers,
    phase29_product_e2e_current_head_acceptance_packet_contract,
    phase29_product_e2e_current_head_acceptance_packet_summary,
    phase29_product_e2e_current_head_acceptance_packet_template,
    validate_product_e2e_current_head_acceptance_packet_template,
    validate_product_e2e_current_head_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "product-e2e-current-head-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase29"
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
    contract = phase29_product_e2e_current_head_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-29"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_deployed_demo_artifact"] is True
    assert contract["requires_non_mock_live_smoke_artifact"] is True
    assert contract["requires_command_transcript_digests"] is True
    assert contract["requires_strict_bhs_run_linkage"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["requires_independent_reviewer_refs"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_mock_live_smoke"] is True
    assert contract["rejects_stale_current_head"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["product_e2e_score_context"] == CURRENT_PRODUCT_E2E_SCORE_CONTEXT
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase29_product_e2e_current_head_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = load_product_e2e_current_head_acceptance_packet_template(TEMPLATE)
    helper_result = validate_product_e2e_current_head_acceptance_packet_template(
        phase29_product_e2e_current_head_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["current_head_acceptance_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["helper_claims_deployed_demo_e2e_success"] is False
        assert result["helper_claims_non_mock_live_smoke_success"] is False
        assert result["local_shape_validation_can_raise_official_bhs"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_valid_current_head_packet_validates_shape_only() -> None:
    payload = _valid_packet()
    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )
    summary = phase29_product_e2e_current_head_acceptance_packet_summary(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["current_head_acceptance_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["deployed_demo_artifact_ref"] == (
        "evidence://phase29/current-head/deployed-demo/product-e2e-artifact.json"
    )
    assert result["live_smoke_artifact_ref"] == (
        "evidence://phase29/current-head/live-smoke/non-mock-artifact.json"
    )
    assert result["strict_bhs_run_manifest_ref"] == (
        "evidence://phase29/current-head/bhs-run/strict-manifest.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase29/current-head/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase29/current-head/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/29"
    assert result["reviewer_id"] == "phase29-independent-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["product_e2e_score_context"] == CURRENT_PRODUCT_E2E_SCORE_CONTEXT
    assert result["claimable_bhs_100"] is False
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
    payload["evidence_status"] = "shape_only_not_official"

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert any(
        "deployed_demo_artifact_refs.artifact_ref must not be a placeholder"
        in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_missing_deployed_live_command_bhs_aggregate_and_pr_refs() -> None:
    payload = _valid_packet()
    payload.pop("deployed_demo_artifact_refs")
    payload.pop("live_smoke_artifact_refs")
    payload.pop("command_transcript_digest_refs")
    payload.pop("strict_bhs_run_linkage")
    del payload["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del payload["pr_check_refs"]["strict_bhk_gate_ref"]

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "deployed_demo_artifact_refs" in result["missing"]
    assert "live_smoke_artifact_refs" in result["missing"]
    assert "command_transcript_digest_refs" in result["missing"]
    assert "strict_bhs_run_linkage" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.strict_bhk_gate_ref" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_stale_current_head_and_reviewed_range_across_sections() -> None:
    payload = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    payload["review_subject"]["current_head_sha"] = stale_sha
    payload["deployed_demo_artifact_refs"]["current_head_sha"] = stale_sha
    payload["live_smoke_artifact_refs"]["reviewed_commit_range"] = stale_range
    payload["command_transcript_digest_refs"]["current_head_sha"] = stale_sha
    payload["strict_bhs_run_linkage"]["current_head_sha"] = stale_sha
    payload["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    payload["pr_check_refs"]["head_sha"] = stale_sha
    payload["reviewer_acceptance_refs"]["reviewed_commit_range"] = stale_range

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "deployed_demo_artifact_refs.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "live_smoke_artifact_refs.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "pr_check_refs.head_sha does not match current HEAD" in result["rejected"]
    assert "reviewer_acceptance_refs.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )


def test_rejects_mock_live_smoke_and_localhost_final_refs() -> None:
    payload = _valid_packet()
    payload["live_smoke_artifact_refs"]["provider_id"] = "mock_openai"
    payload["live_smoke_artifact_refs"]["model_id"] = "fixture-model"
    payload["live_smoke_artifact_refs"]["mock_runtime"] = True
    payload["live_smoke_artifact_refs"]["non_mock_runtime"] = False
    payload["live_smoke_artifact_refs"]["live_request_executed"] = False
    payload["live_smoke_artifact_refs"]["runtime_ref"] = (
        "evidence://phase29/current-head/live-smoke/mock/runtime.json"
    )
    payload["deployed_demo_artifact_refs"]["entrypoint_ref"] = (
        "http://127.0.0.1:8080/demo"
    )

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "live_smoke_artifact_refs.provider_id must not be mock or fake" in (
        result["rejected"]
    )
    assert (
        "live_smoke_artifact_refs.model_id must not be a mock or fixture model"
        in result["rejected"]
    )
    assert "live_smoke_artifact_refs.mock_runtime must be false" in result["rejected"]
    assert "live_smoke_artifact_refs.non_mock_runtime must be true" in result["rejected"]
    assert "live_smoke_artifact_refs.live_request_executed must be true" in (
        result["rejected"]
    )
    assert any(
        "live_smoke_artifact_refs.runtime_ref must not reference mock" in item
        or "live_smoke_artifact_refs.runtime_ref must not reference mock, fixture"
        in item
        for item in result["rejected"]
    )
    assert any(
        "deployed_demo_artifact_refs.entrypoint_ref must not use localhost-only refs"
        in item
        for item in result["rejected"]
    )


def test_rejects_missing_command_digest_and_strict_bhs_run_pairing() -> None:
    payload = _valid_packet()
    payload["command_transcript_digest_refs"]["product_e2e_command_sha256"] = "bad"
    payload["command_transcript_digest_refs"]["command_digest_matches_artifacts"] = False
    payload["command_transcript_digest_refs"]["transcripts_redacted"] = False
    payload["strict_bhs_run_linkage"]["evidence_artifact_refs"] = [
        payload["deployed_demo_artifact_refs"]["artifact_ref"]
    ]
    payload["strict_bhs_run_linkage"]["includes_live_smoke_artifact"] = False
    payload["strict_bhs_run_linkage"]["exit_code"] = 0

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "command_transcript_digest_refs.product_e2e_command_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert (
        "command_transcript_digest_refs.command_digest_matches_artifacts must be true"
        in result["rejected"]
    )
    assert "command_transcript_digest_refs.transcripts_redacted must be true" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.includes_live_smoke_artifact must be true" in (
        result["rejected"]
    )
    assert (
        "strict_bhs_run_linkage.evidence_artifact_refs must include the non-mock "
        "live-smoke artifact ref"
    ) in result["rejected"]
    assert "strict_bhs_run_linkage.exit_code must remain blocked at 1" in (
        result["rejected"]
    )


def test_rejects_official_bhs_overclaims_self_review_and_secrets() -> None:
    payload = _valid_packet()
    payload["evidence_status"] = "score100"
    payload["strict_bhs_run_linkage"]["claimable_100"] = True
    payload["strict_bhs_run_linkage"]["official_bhs_score"] = 100
    payload["strict_bhs_run_linkage"]["product_e2e_score"] = 100
    payload["reviewer_acceptance_refs"]["status"] = "approved"
    payload["reviewer_acceptance_refs"]["reviewer_id"] = IMPLEMENTER_ID
    payload["reviewer_acceptance_refs"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["production_or_live_bhs_claimed"] = True
    payload["claimability_guardrails"]["real_deployed_demo_e2e_reviewed"] = True
    payload["claimability_guardrails"]["notes"] = "claimable_100=true"

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert "evidence_status must be shape_only_not_official" in result["rejected"]
    assert "evidence_status must not claim PHASE-29 completion" in result["rejected"]
    assert "strict_bhs_run_linkage.claimable_100 must be false" in result["rejected"]
    assert "strict_bhs_run_linkage.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.product_e2e_score must match current PHASE-29 score context" in (
        result["rejected"]
    )
    assert "reviewer_acceptance_refs.status must not claim passed/approved/score100" in (
        result["rejected"]
    )
    assert "reviewer_acceptance_refs.reviewer_id must not match current worker" in (
        result["rejected"]
    )
    assert any("api_key must not contain secret-like keys" in item for item in result["rejected"])
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.production_or_live_bhs_claimed must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.real_deployed_demo_e2e_reviewed must be false" in (
        result["rejected"]
    )
    assert any("claimable wording" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_malformed_commit_range_base_sha() -> None:
    payload = _valid_packet()
    bad_range = f"not-a-real-base-sha..{HEAD_SHA}"
    for section in (
        "review_subject",
        "deployed_demo_artifact_refs",
        "live_smoke_artifact_refs",
        "command_transcript_digest_refs",
        "strict_bhs_run_linkage",
        "aggregate_ledger_refs",
        "pr_check_refs",
        "reviewer_acceptance_refs",
    ):
        payload[section]["reviewed_commit_range"] = bad_range

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=bad_range,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "review_subject.reviewed_commit_range base must be a 40-character hex SHA"
        in result["rejected"]
    )
    assert (
        "deployed_demo_artifact_refs.reviewed_commit_range base must be a "
        "40-character hex SHA"
        in result["rejected"]
    )
    assert (
        "reviewer_acceptance_refs.reviewed_commit_range base must be a "
        "40-character hex SHA"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_well_formed_commit_range_base_sha_is_accepted() -> None:
    payload = _valid_packet()
    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is True
    assert not any(
        "base must be a 40-character hex SHA" in item for item in result["rejected"]
    )


def test_rejects_incomplete_remaining_blocker_acknowledgements() -> None:
    payload = _valid_packet()
    payload["remaining_blockers"] = ["only deployed/demo evidence remains"]

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "remaining_blockers must acknowledge non-mock live-smoke" in (
        result["rejected"]
    )
    assert "remaining_blockers must acknowledge strict bhs-run" in result["rejected"]
    assert "remaining_blockers must acknowledge aggregate" in result["rejected"]
    assert "remaining_blockers must acknowledge ledger" in result["rejected"]
    assert "remaining_blockers must acknowledge pr/check" in result["rejected"]
    assert "remaining_blockers must acknowledge independent review" in (
        result["rejected"]
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "shape_only_not_official"
    payload["template_notice"] = (
        "Supplied PHASE-29 current-HEAD refs are shape-only for external "
        "review and cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/phase29-current-head-acceptance",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_range_bound_shape_only",
    }
    payload["deployed_demo_artifact_refs"] = {
        "status": "real_ref_supplied",
        "environment": "deployed_demo",
        "artifact_ref": (
            "evidence://phase29/current-head/deployed-demo/product-e2e-artifact.json"
        ),
        "artifact_sha256": SHA_A,
        "deployment_ref": (
            "evidence://phase29/current-head/deployed-demo/deployment.json"
        ),
        "deployment_sha256": SHA_B,
        "entrypoint_ref": (
            "evidence://phase29/current-head/deployed-demo/entrypoint.json"
        ),
        "entrypoint_sha256": SHA_C,
        "request_response_bundle_ref": (
            "evidence://phase29/current-head/deployed-demo/request-response.json"
        ),
        "request_response_bundle_sha256": SHA_D,
        "surface_coverage_ref": (
            "evidence://phase29/current-head/deployed-demo/surface-coverage.json"
        ),
        "surface_coverage_sha256": SHA_E,
        "redaction_review_ref": (
            "evidence://phase29/current-head/deployed-demo/redaction-review.json"
        ),
        "redaction_review_sha256": SHA_F,
        "reviewer_ref": "evidence://phase29/current-head/review/product-e2e.json",
        "reviewer_sha256": SHA_1,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "artifact_reviewed": True,
    }
    payload["live_smoke_artifact_refs"] = {
        "status": "real_ref_supplied",
        "artifact_ref": (
            "evidence://phase29/current-head/live-smoke/non-mock-artifact.json"
        ),
        "artifact_sha256": SHA_2,
        "provider_id": "approved-openai-compatible-runtime",
        "model_id": "qwen36-heretic-48k",
        "runtime_ref": "evidence://phase29/current-head/live-smoke/runtime.json",
        "runtime_sha256": SHA_3,
        "model_provenance_ref": (
            "evidence://phase29/current-head/live-smoke/model-provenance.json"
        ),
        "model_provenance_sha256": SHA_4,
        "request_artifact_ref": (
            "evidence://phase29/current-head/live-smoke/request.redacted.json"
        ),
        "request_artifact_sha256": SHA_5,
        "response_artifact_ref": (
            "evidence://phase29/current-head/live-smoke/response.redacted.json"
        ),
        "response_artifact_sha256": SHA_6,
        "non_mock_assertion_ref": (
            "evidence://phase29/current-head/live-smoke/non-mock-assertion.json"
        ),
        "non_mock_assertion_sha256": SHA_7,
        "reviewer_ref": "evidence://phase29/current-head/review/live-smoke.json",
        "reviewer_sha256": SHA_8,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "mock_runtime": False,
        "non_mock_runtime": True,
        "live_request_executed": True,
        "request_response_artifacts_reviewed": True,
    }
    payload["command_transcript_digest_refs"] = {
        "status": "real_ref_supplied",
        "product_e2e_command_ref": (
            "evidence://phase29/current-head/commands/product-e2e-command.txt"
        ),
        "product_e2e_command_sha256": SHA_9,
        "product_e2e_transcript_ref": (
            "evidence://phase29/current-head/commands/product-e2e.redacted.jsonl"
        ),
        "product_e2e_transcript_sha256": SHA_A,
        "live_smoke_command_ref": (
            "evidence://phase29/current-head/commands/live-smoke-command.txt"
        ),
        "live_smoke_command_sha256": SHA_B,
        "live_smoke_transcript_ref": (
            "evidence://phase29/current-head/commands/live-smoke.redacted.jsonl"
        ),
        "live_smoke_transcript_sha256": SHA_C,
        "strict_bhs_command_ref": (
            "evidence://phase29/current-head/commands/strict-bhs-command.txt"
        ),
        "strict_bhs_command_sha256": SHA_D,
        "strict_bhs_transcript_ref": (
            "evidence://phase29/current-head/commands/strict-bhs.redacted.jsonl"
        ),
        "strict_bhs_transcript_sha256": SHA_E,
        "transcript_bundle_ref": (
            "evidence://phase29/current-head/commands/transcript-bundle.json"
        ),
        "transcript_bundle_sha256": SHA_F,
        "redaction_review_ref": (
            "evidence://phase29/current-head/commands/redaction-review.json"
        ),
        "redaction_review_sha256": SHA_1,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:01:00Z",
        "command_digest_matches_artifacts": True,
        "transcripts_redacted": True,
    }
    payload["strict_bhs_run_linkage"] = {
        "status": "external_review_pending",
        "strict_mode": True,
        "manifest_ref": "evidence://phase29/current-head/bhs-run/strict-manifest.json",
        "manifest_sha256": SHA_2,
        "result_ref": "evidence://phase29/current-head/bhs-run/result.json",
        "result_sha256": SHA_3,
        "command_ref": "evidence://phase29/current-head/bhs-run/command.txt",
        "command_sha256": SHA_4,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "evidence_artifact_refs": [
            payload["deployed_demo_artifact_refs"]["artifact_ref"],
            payload["live_smoke_artifact_refs"]["artifact_ref"],
        ],
        "includes_deployed_demo_artifact": True,
        "includes_live_smoke_artifact": True,
        "exit_code": 1,
        "product_e2e_score": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "official_bhs_score": 0,
        "claimable_100": False,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "aggregate_breakdown_ref": (
            "evidence://phase29/current-head/aggregate/breakdown.json"
        ),
        "aggregate_breakdown_sha256": SHA_5,
        "aggregate_review_ref": (
            "evidence://phase29/current-head/aggregate/review.json"
        ),
        "aggregate_review_sha256": SHA_6,
        "bhs_ledger_ref": "evidence://phase29/current-head/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_7,
        "ledger_delta_ref": "evidence://phase29/current-head/ledger/delta.json",
        "ledger_delta_sha256": SHA_8,
        "refs_bind_current_commit": True,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["pr_check_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "pr_ref": "https://github.com/acme/edc-translation/pull/29",
        "branch_ref": "branch:codex/phase29-current-head-acceptance",
        "head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "hosted_ci_check_ref": "evidence://phase29/current-head/pr/hosted-ci.json",
        "hosted_ci_check_sha256": SHA_9,
        "strict_bhk_gate_ref": (
            "evidence://phase29/current-head/pr/strict-bhk-gate.json"
        ),
        "strict_bhk_gate_sha256": SHA_A,
        "pr_body_validation_ref": (
            "evidence://phase29/current-head/pr/body-validation.json"
        ),
        "pr_body_validation_sha256": SHA_B,
        "checks_bind_current_commit": True,
        "required_checks_passed": True,
    }
    payload["reviewer_acceptance_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "reviewer_id": "phase29-independent-reviewer",
        "reviewer_identity_ref": (
            "evidence://phase29/current-head/reviewer/identity.json"
        ),
        "reviewer_identity_sha256": SHA_C,
        "reviewer_authority_ref": (
            "evidence://phase29/current-head/reviewer/authority.json"
        ),
        "reviewer_authority_sha256": SHA_D,
        "reviewer_independence_ref": (
            "evidence://phase29/current-head/reviewer/independence.json"
        ),
        "reviewer_independence_sha256": SHA_E,
        "reviewer_separation_ref": (
            "evidence://phase29/current-head/reviewer/separation.json"
        ),
        "reviewer_separation_sha256": SHA_F,
        "authority_current_as_of": "2026-05-24T12:02:00Z",
        "reviewed_at": "2026-05-24T12:03:00Z",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "implementer_id": IMPLEMENTER_ID,
        "independent": True,
        "no_self_review": True,
        "reviewer_accepts_shape_only": True,
    }
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "product_e2e_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_claims_deployed_demo_e2e_success": False,
        "helper_claims_non_mock_live_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "real_deployed_demo_e2e_reviewed": False,
        "real_non_mock_live_smoke_reviewed": False,
        "independent_review_accepted": False,
    }
    payload["remaining_blockers"] = [
        "deployed/demo artifact refs require external acceptance",
        "non-mock live-smoke artifact refs require external acceptance",
        "strict bhs-run linkage requires external acceptance",
        "aggregate and ledger refs require external acceptance",
        "PR/check refs require external acceptance",
        "independent review refs require external authentication",
    ]
    return payload
