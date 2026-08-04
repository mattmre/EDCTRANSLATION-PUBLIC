from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.product_e2e_live_linkage_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_product_e2e_live_linkage_packet_template,
    phase29_product_e2e_live_linkage_packet_blockers,
    product_e2e_live_linkage_packet_contract,
    validate_product_e2e_live_linkage_packet,
    validate_product_e2e_live_linkage_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "product-e2e-live-linkage-packet.template.json"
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


def test_phase29_live_linkage_contract_is_fail_closed() -> None:
    contract = product_e2e_live_linkage_packet_contract()

    assert contract["phase"] == "PHASE-29"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert contract["required_surface_coverage_refs"] == ["admin", "api", "cli", "mcp"]
    assert contract["template_must_be_non_evidence"] is True
    assert "templates cannot be supplied as evidence" in contract["rejection_rules"]
    assert "secret-like keys are rejected" in contract["rejection_rules"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase29_product_e2e_live_linkage_packet_blockers()
    )


def test_phase29_live_linkage_template_file_is_valid_non_evidence() -> None:
    result = load_product_e2e_live_linkage_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["supplied_packet_shape_valid"] is False
    assert result["supplied_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_summary"]["official_bhs_score"] == 0
    assert result["helper_summary"]["claimable_bhs_100"] is False
    assert result["helper_summary"]["helper_claims_official_bhs_movement"] is False
    assert result["missing_surfaces"] == []
    assert result["missing"] == []
    assert result["rejected"] == []


def test_synthetic_complete_packet_validates_shape_only_and_remains_nonclaimable() -> None:
    result = validate_product_e2e_live_linkage_packet(
        _synthetic_complete_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["supplied_packet_shape_valid"] is True
    assert result["supplied_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["deployed_product_e2e_artifact_ref"] == (
        "evidence://phase29/current/product-e2e-artifact.json"
    )
    assert result["live_smoke_artifact_ref"] == (
        "evidence://phase29/current/live-smoke-artifact.json"
    )
    assert result["surface_coverage"] == ["admin", "api", "cli", "mcp"]
    assert result["missing_surfaces"] == []
    assert result["strict_bhs_run_manifest_ref"] == (
        "evidence://phase29/bhs-run/strict-manifest.json"
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_summary"]["official_bhs_score"] == 0
    assert result["helper_summary"]["claimable_bhs_100"] is False
    assert result["helper_summary"]["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_rejects_template_as_evidence_stale_commit_and_placeholders() -> None:
    template_result = validate_product_e2e_live_linkage_packet(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert template_result["supplied_packet_shape_valid"] is False
    assert "product E2E live-linkage template must not be used as evidence" in (
        template_result["rejected"]
    )
    assert template_result["official_bhs_score"] == 0
    assert template_result["claimable_bhs_100"] is False

    payload = _synthetic_complete_packet()
    stale_sha = "e" * 40
    payload["review_subject"]["reviewed_commit_sha"] = stale_sha
    payload["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["deployed_product_e2e_artifact"]["artifact_ref"] = (
        "<reviewed-product-e2e-artifact-ref>"
    )

    result = validate_product_e2e_live_linkage_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["supplied_packet_shape_valid"] is False
    assert "review_subject.reviewed_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "deployed_product_e2e_artifact.artifact_ref must reference a real artifact ref"
        in result["rejected"]
    )
    assert any("must not be a placeholder" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_missing_product_live_and_surface_coverage_refs() -> None:
    payload = _synthetic_complete_packet()
    payload.pop("deployed_product_e2e_artifact")
    payload.pop("live_smoke_artifact")
    payload["surface_coverage_refs"] = [
        item for item in payload["surface_coverage_refs"] if item["surface"] in {"api", "cli"}
    ]

    result = validate_product_e2e_live_linkage_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["supplied_packet_shape_valid"] is False
    assert "deployed_product_e2e_artifact" in result["missing"]
    assert "live_smoke_artifact" in result["missing"]
    assert (
        "deployed_product_e2e_artifact is required; live-smoke evidence cannot substitute for deployed product E2E"
        in result["rejected"]
    )
    assert (
        "live_smoke_artifact is required; deployed product E2E cannot substitute for live smoke"
        in result["rejected"]
    )
    assert result["missing_surfaces"] == ["admin", "mcp"]
    assert "surface_coverage_refs missing required surfaces: admin, mcp" in (
        result["rejected"]
    )


def test_rejects_local_mock_dev_and_localhost_refs_as_final_evidence() -> None:
    payload = _synthetic_complete_packet()
    payload["deployed_product_e2e_artifact"]["entrypoint_ref"] = (
        "http://127.0.0.1:8080/api/v1/translation/admin"
    )
    payload["live_smoke_artifact"]["runtime_ref"] = (
        "evidence://phase29/local/runtime.json"
    )
    payload["live_smoke_artifact"]["provider_id"] = "mock_provider"
    payload["live_smoke_artifact"]["model_id"] = "edc-local-smoke"
    payload["live_smoke_artifact"]["mock_runtime"] = True
    payload["surface_coverage_refs"][0]["coverage_ref"] = (
        "evidence://phase29/dev/api-coverage.json"
    )

    result = validate_product_e2e_live_linkage_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["supplied_packet_shape_valid"] is False
    assert any("entrypoint_ref must not use localhost-only refs" in item for item in result["rejected"])
    assert any("runtime_ref must not use local/mock/dev refs" in item for item in result["rejected"])
    assert any("coverage_ref must not use local/mock/dev refs" in item for item in result["rejected"])
    assert "live_smoke_artifact.provider_id must not be mock or fake" in result["rejected"]
    assert "live_smoke_artifact.model_id must not be a mock fixture model" in result["rejected"]
    assert "live_smoke_artifact.mock_runtime must be false" in result["rejected"]


def test_rejects_fake_passed_approved_score100_claimable_and_secret_keys() -> None:
    payload = _synthetic_complete_packet()
    payload["deployed_product_e2e_artifact"]["status"] = "passed"
    payload["reviewer_refs"]["status"] = "approved"
    payload["strict_bhs_run_linkage"]["claimable_100"] = True
    payload["nonclaimable_boundaries"]["official_bhs_score"] = 100
    payload["nonclaimable_boundaries"]["claimable_bhs_100"] = True
    payload["score100"] = True
    payload["reviewer_refs"]["api_key"] = "redacted-test-value"

    result = validate_product_e2e_live_linkage_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["supplied_packet_shape_valid"] is False
    assert "deployed_product_e2e_artifact.status must not claim passed/approved/score100" in (
        result["rejected"]
    )
    assert "reviewer_refs.status must not claim passed/approved/score100" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.claimable_100 must be false" in result["rejected"]
    assert "nonclaimable_boundaries.official_bhs_score must be 0" in result["rejected"]
    assert "nonclaimable_boundaries.claimable_bhs_100 must be false" in result["rejected"]
    assert "score100 must not claim score100" in result["rejected"]
    assert any("api_key must not contain secret-like keys" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_bad_request_response_bhs_and_ledger_digests() -> None:
    payload = _synthetic_complete_packet()
    payload["request_response_transcripts"]["request_transcript_sha256"] = "not-a-sha"
    payload["request_response_transcripts"]["response_transcript_sha256"] = "also-bad"
    payload["strict_bhs_run_linkage"]["manifest_sha256"] = "bad"
    payload["aggregate_ledger_refs"]["bhs_ledger_sha256"] = "bad"

    result = validate_product_e2e_live_linkage_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["supplied_packet_shape_valid"] is False
    assert "request_response_transcripts.request_transcript_sha256 must be SHA-256" in (
        result["rejected"]
    )
    assert "request_response_transcripts.response_transcript_sha256 must be SHA-256" in (
        result["rejected"]
    )
    assert "strict_bhs_run_linkage.manifest_sha256 must be SHA-256" in result["rejected"]
    assert "aggregate_ledger_refs.bhs_ledger_sha256 must be SHA-256" in result["rejected"]


def test_template_validator_rejects_fake_template_current_claims() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "passed"
    payload["review_subject"]["binding_status"] = "current"
    payload["strict_bhs_run_linkage"]["manifest_ref"] = (
        "evidence://phase29/bhs-run/strict-manifest.json"
    )
    payload["nonclaimable_boundaries"]["official_bhs_score"] = 100

    result = validate_product_e2e_live_linkage_packet_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "review_subject.binding_status must be template_placeholder" in result["rejected"]
    assert (
        "strict_bhs_run_linkage.manifest_ref must be a placeholder in the template"
        in result["rejected"]
    )
    assert "nonclaimable_boundaries.official_bhs_score must be 0" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _synthetic_complete_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "shape_only_not_official"
    payload["template_notice"] = (
        "Supplied PHASE-29 linkage refs are shape-only for external review; "
        "this helper does not claim official BHS movement."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-43-49-25-29",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_revision_recorded",
    }
    payload["deployed_product_e2e_artifact"] = {
        "status": "real_ref_supplied",
        "artifact_ref": "evidence://phase29/current/product-e2e-artifact.json",
        "artifact_sha256": SHA_A,
        "deployment_ref": "evidence://phase29/current/deployed-product-stack.json",
        "deployment_review_ref": "evidence://phase29/current/deployment-review.json",
        "entrypoint_ref": "evidence://phase29/current/product-entrypoint-trace.json",
        "product_transcript_ref": "evidence://phase29/current/product-e2e-transcript.redacted.jsonl",
        "product_transcript_sha256": SHA_B,
        "review_ref": "evidence://phase29/current/product-e2e-review.json",
        "blocker_acknowledgements": [
            "product E2E artifact ref is supplied for review but not locally accepted"
        ],
    }
    payload["live_smoke_artifact"] = {
        "status": "real_ref_supplied",
        "artifact_ref": "evidence://phase29/current/live-smoke-artifact.json",
        "artifact_sha256": SHA_C,
        "runtime_ref": "evidence://phase29/runtime/qwen36-heretic/runtime.json",
        "model_provenance_ref": "evidence://phase29/models/qwen36-heretic/provenance.json",
        "non_mock_assertion_ref": "evidence://phase29/live-smoke/runtime-assertion.json",
        "smoke_transcript_ref": "evidence://phase29/live-smoke/transcript.redacted.jsonl",
        "smoke_transcript_sha256": SHA_D,
        "provider_id": "openai_compatible_runtime",
        "model_id": "qwen36-heretic-48k",
        "mock_runtime": False,
        "request_response_artifacts_reviewed": True,
        "review_ref": "evidence://phase29/live-smoke/review.json",
        "blocker_acknowledgements": [
            "live-smoke artifact ref is supplied for review but not locally accepted"
        ],
    }
    payload["surface_coverage_refs"] = [
        _surface_ref("api"),
        _surface_ref("cli"),
        _surface_ref("mcp"),
        _surface_ref("admin"),
    ]
    payload["dataset_license_refs"] = {
        "status": "real_ref_supplied",
        "dataset_name": "EDC_TRANSLATION CC0 smoke phrases",
        "license_id": "CC0-1.0",
        "dataset_ref": "evidence://phase29/datasets/cc0-smoke-phrases.json",
        "dataset_sha256": SHA_E,
        "license_ref": "evidence://phase29/datasets/cc0-license.txt",
        "license_review_ref": "evidence://phase29/datasets/license-review.json",
        "blocker_acknowledgements": [
            "dataset and license refs require external review before score movement"
        ],
    }
    payload["request_response_transcripts"] = {
        "status": "real_ref_supplied",
        "request_transcript_ref": "evidence://phase29/transcripts/request.redacted.jsonl",
        "request_transcript_sha256": SHA_A,
        "response_transcript_ref": "evidence://phase29/transcripts/response.redacted.jsonl",
        "response_transcript_sha256": SHA_B,
        "normalized_response_sha256": SHA_C,
        "request_response_binding_ref": "evidence://phase29/transcripts/request-response-binding.json",
        "redaction_review_ref": "evidence://phase29/transcripts/redaction-review.json",
        "blocker_acknowledgements": [
            "request and response transcripts are digest-bound but not verified by this helper"
        ],
    }
    payload["strict_bhs_run_linkage"] = {
        "status": "external_review_pending",
        "strict_mode": True,
        "phase_id": "PHASE-29",
        "manifest_ref": "evidence://phase29/bhs-run/strict-manifest.json",
        "manifest_sha256": SHA_D,
        "command_ref": "evidence://phase29/bhs-run/strict-command.txt",
        "review_ref": "evidence://phase29/bhs-run/review.json",
        "exit_code": 1,
        "claimable_100": False,
        "blocker_acknowledgements": [
            "strict bhs-run ref remains nonclaimable until external evidence acceptance"
        ],
    }
    payload["aggregate_ledger_refs"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": "evidence://phase29/aggregate/bhs-aggregate-breakdown.json",
        "aggregate_breakdown_sha256": SHA_E,
        "bhs_ledger_ref": "evidence://phase29/aggregate/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_F,
        "recompute_ref": "evidence://phase29/aggregate/recompute.txt",
        "review_ref": "evidence://phase29/aggregate/review.json",
        "blocker_acknowledgements": [
            "aggregate and ledger refs are linked but not accepted by this helper"
        ],
    }
    payload["pr_check_refs"] = {
        "status": "real_ref_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/29",
        "hosted_ci_check_ref": "evidence://phase29/pr/hosted-ci-checks.json",
        "strict_bhk_gate_check_ref": "evidence://phase29/pr/strict-bhk-gate.txt",
        "pr_body_validation_ref": "evidence://phase29/pr/pr-body-validation.txt",
        "review_ref": "evidence://phase29/pr/check-review.json",
        "blocker_acknowledgements": [
            "PR and check refs are supplied without claiming hosted approval"
        ],
    }
    payload["reviewer_refs"] = {
        "status": "external_review_pending",
        "product_e2e_reviewer_ref": "evidence://phase29/reviewers/product-e2e-reviewer.json",
        "live_smoke_reviewer_ref": "evidence://phase29/reviewers/live-smoke-reviewer.json",
        "bhs_run_reviewer_ref": "evidence://phase29/reviewers/bhs-run-reviewer.json",
        "aggregate_reviewer_ref": "evidence://phase29/reviewers/aggregate-reviewer.json",
        "pr_check_reviewer_ref": "evidence://phase29/reviewers/pr-check-reviewer.json",
        "reviewer_independence_ref": "evidence://phase29/reviewers/independence.json",
        "review_scope": "PHASE-29 product E2E live-linkage shape review",
        "blocker_acknowledgements": [
            "reviewer refs are present but not authenticated by local validation"
        ],
    }
    payload["remaining_blockers"] = [
        "external review must accept product E2E and live-smoke artifacts together before PHASE-29 can claim movement"
    ]
    return payload


def _surface_ref(surface: str) -> dict:
    return {
        "surface": surface,
        "status": "real_ref_supplied",
        "coverage_ref": f"evidence://phase29/surfaces/{surface}-coverage.json",
        "test_transcript_ref": f"evidence://phase29/surfaces/{surface}-transcript.txt",
        "review_ref": f"evidence://phase29/surfaces/{surface}-review.json",
        "blocker_acknowledgements": [
            f"{surface} coverage ref is supplied for review without local acceptance"
        ],
    }
