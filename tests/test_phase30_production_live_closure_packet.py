from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_production_live_closure_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_production_live_closure_packet_template,
    phase30_production_live_closure_packet_contract,
    phase30_production_live_closure_packet_summary,
    validate_phase30_production_live_closure_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-production-live-closure-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"


def test_phase30_production_live_closure_contract_is_fail_closed() -> None:
    contract = phase30_production_live_closure_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_local_bhs_score_context"] == CURRENT_LOCAL_BHS_SCORE_CONTEXT
    assert contract["required_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["requires_strict_current_bhs_run_evidence"] is True
    assert contract["requires_product_live_smoke_evidence"] is True
    assert contract["requires_production_live_requirement_refs"] is True
    assert contract["requires_independent_manual_review"] is True
    assert contract["requires_external_reviewer_acceptance"] is True
    assert contract["requires_command_transcripts"] is True
    assert contract["requires_digest_coverage"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_missing_production_classes"] is True
    assert contract["rejects_invalid_digests"] is True
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["official_bhs_without_external_evidence_authentication"] == 0
    assert contract["claimable_100_without_external_evidence_authentication"] is False


def test_phase30_production_live_closure_accepts_valid_local_packet() -> None:
    packet = _synthetic_complete_packet()

    result = validate_phase30_production_live_closure_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )
    summary = phase30_production_live_closure_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is True
    assert result["supplied_closure_refs_complete"] is True
    assert result["strict_bhs_run_local_bhs_score"] == CURRENT_LOCAL_BHS_SCORE_CONTEXT
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert summary["status"] == "shape_ready_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase30_production_live_closure_rejects_missing_refs_and_classes() -> None:
    packet = _synthetic_complete_packet()
    del packet["product_live_smoke_evidence"]["smoke_artifact_ref"]
    packet["production_live_requirement_refs"] = [
        item
        for item in packet["production_live_requirement_refs"]
        if item["evidence_class"] != "secret-manager"
    ]

    result = validate_phase30_production_live_closure_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert "product_live_smoke_evidence.smoke_artifact_ref" in result["missing"]
    assert "production_live_requirement_refs.secret-manager" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_production_live_closure_rejects_template_as_evidence() -> None:
    template_result = load_phase30_production_live_closure_packet_template(TEMPLATE)
    assert template_result["template_shape_valid"] is True
    assert template_result["packet_shape_valid"] is False
    assert template_result["official_bhs_score"] == 0
    assert template_result["claimable_100"] is False

    result = validate_phase30_production_live_closure_packet(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "production/live closure packet template must not be used as evidence"
        in result["rejected"]
    )


def test_phase30_production_live_closure_rejects_fake_claimable_language() -> None:
    packet = _synthetic_complete_packet()
    packet["nonclaimable_summary"]["claimable_100"] = True
    packet["strict_current_bhs_run_evidence"]["local_bhs_score"] = 100
    packet["blocker_closure_refs"]["closure_statement"] = (
        "approved score100 claimable"
    )

    result = validate_phase30_production_live_closure_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert "nonclaimable_summary.claimable_100 must be false" in result["rejected"]
    assert any("local_bhs_score must be below 100" in item for item in result["rejected"])
    assert any("closure_statement must not contain fake" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_production_live_closure_rejects_local_only_proof() -> None:
    packet = _synthetic_complete_packet()
    packet["product_live_smoke_evidence"]["smoke_artifact_ref"] = (
        "http://localhost:8080/mock/product-live-smoke.json"
    )

    result = validate_phase30_production_live_closure_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "product_live_smoke_evidence.smoke_artifact_ref must not reference local, localhost, mock, dev, fixture, sample, or fake evidence"
        in result["rejected"]
    )


def test_phase30_production_live_closure_rejects_stale_commit_and_range() -> None:
    packet = _synthetic_complete_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["strict_current_bhs_run_evidence"]["current_head_sha"] = stale_sha
    packet["strict_current_bhs_run_evidence"]["reviewed_commit_range"] = stale_range

    result = validate_phase30_production_live_closure_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "strict_current_bhs_run_evidence.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "strict_current_bhs_run_evidence.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )


def test_phase30_production_live_closure_rejects_bad_digest() -> None:
    packet = _synthetic_complete_packet()
    packet["strict_current_bhs_run_evidence"]["bhs_run_manifest_sha256"] = "bad"
    packet["digest_coverage"]["coverage_manifest_sha256"] = "bad"

    result = validate_phase30_production_live_closure_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "strict_current_bhs_run_evidence.bhs_run_manifest_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )
    assert (
        "digest_coverage.coverage_manifest_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )


def test_phase30_production_live_closure_rejects_secret_like_keys() -> None:
    packet = _synthetic_complete_packet()
    packet["pr_check_refs"]["api_key"] = "redacted"
    packet["external_reviewer_acceptance"]["authorization_header"] = "redacted"

    result = validate_phase30_production_live_closure_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert any("pr_check_refs.api_key must not appear" in item for item in result["rejected"])
    assert any(
        "external_reviewer_acceptance.authorization_header must not appear" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _synthetic_complete_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "shape_only_not_official"
    payload["template_notice"] = (
        "This local packet supplies refs for external review only. It does not "
        "raise official BHS or make claimability true."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-42-44-24-27",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_range_bound",
    }
    payload["strict_current_bhs_run_evidence"] = {
        "status": "real_ref_supplied",
        "bhs_run_manifest_ref": "out/phase30/production-live-closure/bhs-run-manifest.json",
        "bhs_run_manifest_sha256": _digest("a"),
        "bhs_run_transcript_ref": "out/phase30/production-live-closure/bhs-run.txt",
        "bhs_run_transcript_sha256": _digest("b"),
        "bhs_run_review_ref": "out/phase30/production-live-closure/bhs-run-review.json",
        "bhs_run_review_sha256": _digest("c"),
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "strict_mode": True,
        "local_bhs_score": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "official_bhs_score_claimed": False,
        "claimable_100_claimed": False,
        "evidence_refs": {
            "current_evidence_ref": "out/phase30/production-live-closure/current-evidence.json",
            "product_live_smoke_ref": "out/phase30/production-live-closure/product-live-smoke.json",
            "production_live_bundle_ref": "out/phase30/production-live-closure/production-live-bundle.json",
            "manual_review_ref": "out/phase30/production-live-closure/manual-review.json",
            "aggregate_breakdown_ref": "out/phase30/production-live-closure/aggregate-breakdown.json",
            "bhs_ledger_ref": "out/phase30/production-live-closure/bhs-ledger.jsonl",
        },
    }
    payload["product_live_smoke_evidence"] = {
        "status": "real_ref_supplied",
        "smoke_artifact_ref": "out/phase30/production-live-closure/product-live-smoke.json",
        "smoke_artifact_sha256": _digest("d"),
        "command_transcript_ref": "out/phase30/production-live-closure/product-live-smoke-command.txt",
        "command_transcript_sha256": _digest("e"),
        "request_response_transcript_ref": "out/phase30/production-live-closure/product-live-request-response.jsonl",
        "request_response_transcript_sha256": _digest("f"),
        "environment_ref": "out/phase30/production-live-closure/product-live-environment.json",
        "deployment_ref": "out/phase30/production-live-closure/product-live-deployment.json",
        "rollback_ref": "out/phase30/production-live-closure/product-live-rollback.json",
        "reviewer_ref": "out/phase30/production-live-closure/product-live-reviewer.json",
    }
    for item in payload["production_live_requirement_refs"]:
        evidence_class = item["evidence_class"]
        item["status"] = "real_ref_supplied"
        item["artifact_ref"] = (
            f"out/phase30/production-live-closure/production/{evidence_class}.json"
        )
        item["artifact_sha256"] = _digest("1")
        item["review_ref"] = (
            f"out/phase30/production-live-closure/production/{evidence_class}-review.json"
        )
        item["review_sha256"] = _digest("2")
        item["validation_ref"] = (
            f"out/phase30/production-live-closure/production/{evidence_class}-validation.txt"
        )
        item["validation_sha256"] = _digest("3")
        item["requirement_ref"] = (
            f"out/phase30/production-live-closure/production/{evidence_class}-requirement.json"
        )
    payload["independent_manual_review"] = {
        "status": "real_ref_supplied",
        "artifact_ref": "out/phase30/production-live-closure/manual-review.json",
        "artifact_sha256": _digest("4"),
        "review_record_ref": "out/phase30/production-live-closure/manual-review-record.json",
        "review_record_sha256": _digest("5"),
        "reviewer_independence_ref": "out/phase30/production-live-closure/manual-review-independence.json",
        "reviewer_separation_ref": "out/phase30/production-live-closure/manual-review-separation.json",
        "disproof_attempt_ref": "out/phase30/production-live-closure/manual-review-disproof.json",
        "manual_review_transcript_ref": "out/phase30/production-live-closure/manual-review-transcript.txt",
        "manual_review_transcript_sha256": _digest("6"),
        "reviewer_id": "external-reviewer-001",
        "candidate_implementer_id": IMPLEMENTER_ID,
    }
    payload["external_reviewer_acceptance"] = {
        "status": "acceptance_refs_supplied",
        "reviewer_id": "external-reviewer-001",
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_organization": "Independent Review Board",
        "authority_ref": "out/phase30/production-live-closure/reviewer-authority.json",
        "authority_sha256": _digest("7"),
        "identity_verification_ref": "out/phase30/production-live-closure/reviewer-identity.json",
        "independence_ref": "out/phase30/production-live-closure/reviewer-independence.json",
        "separation_ref": "out/phase30/production-live-closure/reviewer-separation.json",
        "acceptance_decision_ref": "out/phase30/production-live-closure/reviewer-decision.json",
        "acceptance_decision_sha256": _digest("8"),
        "acceptance_scope_ref": "out/phase30/production-live-closure/reviewer-scope.json",
        "decision_timestamp": "2026-05-24T12:10:00Z",
        "decision_claims_official_bhs": False,
        "decision_claims_claimable_100": False,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": "out/phase30/production-live-closure/aggregate-breakdown.json",
        "aggregate_breakdown_sha256": _digest("9"),
        "aggregate_recompute_ref": "out/phase30/production-live-closure/aggregate-recompute.txt",
        "aggregate_recompute_sha256": _digest("a"),
        "aggregate_review_ref": "out/phase30/production-live-closure/aggregate-review.json",
        "bhs_ledger_ref": "out/phase30/production-live-closure/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("b"),
        "ledger_integrity_ref": "out/phase30/production-live-closure/ledger-integrity.json",
        "ledger_review_ref": "out/phase30/production-live-closure/ledger-review.json",
        "score_movement_ref": "out/phase30/production-live-closure/score-movement.json",
        "aggregate_claims_official_bhs": False,
        "aggregate_claims_claimable_100": False,
    }
    payload["pr_check_refs"] = {
        "status": "real_ref_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/30",
        "hosted_ci_check_ref": "out/phase30/production-live-closure/hosted-ci-checks.json",
        "hosted_ci_check_sha256": _digest("c"),
        "pr_body_validation_ref": "out/phase30/production-live-closure/pr-body-validation.txt",
        "strict_bhk_gate_check_ref": "out/phase30/production-live-closure/strict-bhk-gate.txt",
        "branch_policy_ref": "out/phase30/production-live-closure/branch-policy.json",
        "review_ref": "out/phase30/production-live-closure/pr-check-review.json",
    }
    payload["retention_source_tier_refs"] = {
        "status": "real_ref_supplied",
        "retention_policy_ref": "out/phase30/production-live-closure/retention-policy.json",
        "retention_mapping_ref": "out/phase30/production-live-closure/retention-mapping.json",
        "source_tier_ref": "out/phase30/production-live-closure/source-tier.json",
        "source_tier_backing_ref": "out/phase30/production-live-closure/source-tier-backing.json",
        "research_source_ledger_ref": "out/phase30/production-live-closure/research-source-ledger.jsonl",
        "evidence_retention_manifest_ref": "out/phase30/production-live-closure/evidence-retention.json",
        "review_ref": "out/phase30/production-live-closure/retention-source-tier-review.json",
    }
    payload["blocker_closure_refs"] = {
        "status": "closure_refs_supplied",
        "blocker_inventory_ref": "out/phase30/production-live-closure/blocker-inventory.json",
        "blocker_inventory_sha256": _digest("d"),
        "blocker_closure_ref": "out/phase30/production-live-closure/blocker-closure.json",
        "blocker_closure_sha256": _digest("e"),
        "closure_review_ref": "out/phase30/production-live-closure/blocker-closure-review.json",
        "final_review_package_ref": "out/phase30/production-live-closure/final-review-package.json",
        "unresolved_blockers_ref": "out/phase30/production-live-closure/unresolved-blockers.json",
        "closure_validation_ref": "out/phase30/production-live-closure/blocker-closure-validation.txt",
        "closure_validation_sha256": _digest("f"),
        "closure_statement": (
            "Blocker closure refs are supplied for external review with no "
            "official score movement."
        ),
        "open_blockers": [],
    }
    payload["command_transcripts"] = {
        "status": "transcript_digest_refs_supplied",
        "strict_bhs_run_transcript_ref": "out/phase30/production-live-closure/bhs-run.txt",
        "strict_bhs_run_transcript_sha256": _digest("1"),
        "product_live_smoke_transcript_ref": "out/phase30/production-live-closure/product-live-smoke-command.txt",
        "product_live_smoke_transcript_sha256": _digest("2"),
        "production_live_validation_bundle_ref": "out/phase30/production-live-closure/production-live-validation-bundle.zip",
        "production_live_validation_bundle_sha256": _digest("3"),
        "manual_review_validation_transcript_ref": "out/phase30/production-live-closure/manual-review-transcript.txt",
        "manual_review_validation_transcript_sha256": _digest("4"),
        "aggregate_recompute_transcript_ref": "out/phase30/production-live-closure/aggregate-recompute.txt",
        "aggregate_recompute_transcript_sha256": _digest("5"),
        "pr_check_transcript_ref": "out/phase30/production-live-closure/pr-checks.txt",
        "pr_check_transcript_sha256": _digest("6"),
        "blocker_closure_validation_transcript_ref": "out/phase30/production-live-closure/blocker-closure-validation.txt",
        "blocker_closure_validation_transcript_sha256": _digest("7"),
    }
    payload["digest_coverage"] = {
        "status": "digest_coverage_supplied",
        "algorithm": "sha256",
        "coverage_manifest_ref": "out/phase30/production-live-closure/digest-coverage.json",
        "coverage_manifest_sha256": _digest("8"),
        "covered_sections": [
            "strict_current_bhs_run_evidence",
            "product_live_smoke_evidence",
            "production_live_requirement_refs",
            "independent_manual_review",
            "external_reviewer_acceptance",
            "aggregate_ledger_refs",
            "pr_check_refs",
            "blocker_closure_refs",
            "command_transcripts",
        ],
        "missing_digest_refs": [],
        "all_required_refs_have_sha256": True,
    }
    return payload


def _digest(char: str) -> str:
    return char * 64
