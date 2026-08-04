from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_external_review_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_external_review_acceptance_packet_template,
    phase30_external_review_acceptance_packet_blockers,
    phase30_external_review_acceptance_packet_contract,
    phase30_external_review_acceptance_packet_summary,
    validate_phase30_external_review_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-external-review-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"


def test_phase30_external_review_acceptance_contract_is_fail_closed() -> None:
    contract = phase30_external_review_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["requires_current_head_binding"] is True
    assert contract["requires_current_range_binding"] is True
    assert contract["requires_strict_bhs_manifest_refs"] is True
    assert contract["requires_product_live_smoke_refs"] is True
    assert contract["requires_production_live_requirement_refs"] is True
    assert (
        contract["requires_independent_reviewer_identity_authority_separation"]
        is True
    )
    assert contract["requires_review_decision_refs"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_retention_source_tier_refs"] is True
    assert contract["requires_blocker_closure_refs"] is True
    assert contract["requires_command_transcripts_and_digests"] is True
    assert contract["requires_nonclaimable_local_boundaries"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_placeholders_as_evidence"] is True
    assert contract["rejects_stale_commit_or_range"] is True
    assert contract["rejects_self_review"] is True
    assert contract["rejects_fake_approved_score100_claimable_language"] is True
    assert contract["rejects_localhost_mock_dev_refs"] is True
    assert contract["rejects_missing_blocker_closure"] is True
    assert contract["rejects_secret_like_keys"] is True
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["official_bhs_without_external_evidence_authentication"] == 0
    assert "approved" in contract["claiming_statuses_rejected"]
    assert "accepted" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_external_review_acceptance_packet_blockers()
    )


def test_phase30_external_review_acceptance_template_file_is_valid_non_evidence() -> None:
    result = load_phase30_external_review_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_acceptance_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["strict_bhs_manifest_claimable_100"] is False
    assert result["helper_claims_strict_bhs_run"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_external_review_acceptance_accepts_synthetic_shape_only() -> None:
    packet = _synthetic_complete_packet()
    result = validate_phase30_external_review_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )
    summary = phase30_external_review_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_acceptance_refs_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["strict_bhs_manifest_claimable_100"] is True
    assert result["reviewer_id"] == "external-reviewer-001"
    assert result["strict_bhs_run_manifest_ref"] == (
        "out/phase30/external-review/bhs-run-manifest.json"
    )
    assert result["product_live_smoke_artifact_ref"] == (
        "out/phase30/external-review/product-live-smoke.json"
    )
    assert result["manual_review_artifact_ref"] == (
        "out/phase30/external-review/manual-review-artifact.json"
    )
    assert result["review_decision_ref"] == (
        "out/phase30/external-review/review-decision.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "out/phase30/external-review/aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "out/phase30/external-review/bhs-ledger.jsonl"
    )
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert "shape-only" in result["remaining_blockers_for_bhs_100"][0]
    assert summary["status"] == "shape_ready_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False
    assert summary["helper_claims_strict_bhs_run"] is False


def test_phase30_external_review_acceptance_rejects_template_stale_and_placeholders() -> None:
    template_result = validate_phase30_external_review_acceptance_packet(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert template_result["packet_shape_valid"] is False
    assert (
        "external review acceptance packet template must not be used as evidence"
        in template_result["rejected"]
    )

    payload = _synthetic_complete_packet()
    stale_sha = "e" * 40
    payload["review_subject"]["current_head_sha"] = stale_sha
    payload["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["strict_bhs_run_manifest_refs"]["manifest_ref"] = (
        "docs/evidence-templates/phase30-external-review-acceptance-packet.template.json"
    )
    payload["product_live_smoke_refs"]["smoke_artifact_ref"] = (
        "<path-to-real-product-live-smoke>"
    )

    result = validate_phase30_external_review_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "strict_bhs_run_manifest_refs.manifest_ref must not reference a template" in (
        result["rejected"]
    )
    assert (
        "product_live_smoke_refs.smoke_artifact_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase30_external_review_acceptance_rejects_self_review_and_fake_claims() -> None:
    payload = _synthetic_complete_packet()
    payload["reviewer_identity"]["reviewer_id"] = IMPLEMENTER_ID
    payload["manual_review_refs"]["status"] = "approved"
    payload["product_live_smoke_refs"]["smoke_artifact_ref"] = (
        "http://localhost:8080/mock/product-live-smoke.json"
    )
    payload["blocker_closure_refs"]["closure_statement"] = (
        "approved score100 claimable"
    )
    payload["blocker_closure_refs"]["open_blockers"] = ["manual review missing"]
    del payload["blocker_closure_refs"]["closure_review_ref"]
    payload["nonclaimable_local_boundaries"]["official_bhs_score"] = 100
    payload["nonclaimable_local_boundaries"]["claimable_bhs_100"] = True
    payload["pr_check_refs"]["bearer_token"] = "redacted"

    result = validate_phase30_external_review_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert "reviewer_identity.reviewer_id must not match candidate_implementer_id" in (
        result["rejected"]
    )
    assert "reviewer_identity.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert "manual_review_refs.status must be one of" in " ".join(
        result["rejected"]
    )
    assert any("status must not claim" in item for item in result["rejected"])
    assert (
        "product_live_smoke_refs.smoke_artifact_ref must not reference localhost, mock, dev, fixture, or sample evidence"
        in result["rejected"]
    )
    assert "blocker_closure_refs.closure_review_ref" in result["missing"]
    assert "blocker_closure_refs.open_blockers must be empty" in result["rejected"]
    assert any("closure_statement must not contain fake" in item for item in result["rejected"])
    assert (
        "nonclaimable_local_boundaries.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "nonclaimable_local_boundaries.claimable_bhs_100 must be false"
        in result["rejected"]
    )
    assert any("bearer_token must not appear" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase30_external_review_acceptance_requires_manifest_aggregate_and_digests() -> None:
    payload = _synthetic_complete_packet()
    payload["strict_bhs_run_manifest_refs"]["claimable_100"] = False
    payload["strict_bhs_run_manifest_refs"]["official_score"] = 99
    payload["strict_bhs_run_manifest_refs"]["blockers"] = ["production refs missing"]
    payload["strict_bhs_run_manifest_refs"]["manifest_sha256"] = "not-a-digest"
    payload["aggregate_ledger_refs"]["aggregate_claimable_100"] = False
    payload["aggregate_ledger_refs"]["aggregate_official_score"] = 99
    payload["command_transcripts_digests"]["pr_check_transcript_sha256"] = "bad"

    result = validate_phase30_external_review_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "strict_bhs_run_manifest_refs.claimable_100 must be true" in (
        result["rejected"]
    )
    assert "strict_bhs_run_manifest_refs.official_score must be 100" in (
        result["rejected"]
    )
    assert "strict_bhs_run_manifest_refs.blockers must be empty" in result["rejected"]
    assert (
        "strict_bhs_run_manifest_refs.manifest_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_claimable_100 must be true" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_official_score must be 100" in (
        result["rejected"]
    )
    assert (
        "command_transcripts_digests.pr_check_transcript_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )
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
        "This packet supplies external-review acceptance refs. Local shape "
        "validation cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-43-49-25-29",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_range_bound",
    }
    payload["strict_bhs_run_manifest_refs"] = {
        "status": "real_ref_supplied",
        "manifest_ref": "out/phase30/external-review/bhs-run-manifest.json",
        "manifest_sha256": _digest("b"),
        "command_ref": "out/phase30/external-review/bhs-run-command.txt",
        "command_sha256": _digest("c"),
        "manifest_review_ref": "out/phase30/external-review/bhs-run-review.json",
        "manifest_review_sha256": _digest("d"),
        "claimable_100": True,
        "official_score": 100,
        "local_score": 100,
        "product_e2e_score": 100,
        "production_live_score": 100,
        "evidence_artifact_refs": {
            "local_evidence_ref": "out/phase30/external-review/local-evidence.json",
            "product_live_smoke_ref": (
                "out/phase30/external-review/product-live-smoke.json"
            ),
            "production_live_bundle_ref": (
                "out/phase30/external-review/production-live-bundle.json"
            ),
            "manual_review_ref": (
                "out/phase30/external-review/manual-review-artifact.json"
            ),
            "aggregate_breakdown_ref": (
                "out/phase30/external-review/aggregate-breakdown.json"
            ),
            "bhs_ledger_ref": "out/phase30/external-review/bhs-ledger.jsonl",
        },
        "blockers": [],
    }
    payload["product_live_smoke_refs"] = {
        "status": "real_ref_supplied",
        "smoke_artifact_ref": "out/phase30/external-review/product-live-smoke.json",
        "smoke_artifact_sha256": _digest("e"),
        "command_ref": "out/phase30/external-review/product-live-smoke-command.txt",
        "command_sha256": _digest("f"),
        "review_ref": "out/phase30/external-review/product-live-smoke-review.json",
        "review_sha256": _digest("1"),
        "environment_ref": "out/phase30/external-review/product-live-environment.json",
        "deployment_ref": "out/phase30/external-review/product-live-deployment.json",
        "rollback_ref": "out/phase30/external-review/product-live-rollback.json",
    }
    for item in payload["production_live_requirement_refs"]:
        evidence_class = item["evidence_class"]
        item["status"] = "real_ref_supplied"
        item["artifact_ref"] = (
            f"out/phase30/external-review/production/{evidence_class}.json"
        )
        item["artifact_sha256"] = _digest("2")
        item["review_ref"] = (
            f"out/phase30/external-review/production/{evidence_class}-review.json"
        )
        item["review_sha256"] = _digest("3")
        item["validation_ref"] = (
            f"out/phase30/external-review/production/{evidence_class}-validation.txt"
        )
        item["validation_sha256"] = _digest("4")
        item["requirement_ref"] = (
            f"out/phase30/external-review/production/{evidence_class}-requirement.json"
        )
    payload["manual_review_refs"] = {
        "status": "real_ref_supplied",
        "artifact_ref": "out/phase30/external-review/manual-review-artifact.json",
        "artifact_sha256": _digest("5"),
        "review_record_ref": "out/phase30/external-review/manual-review-record.json",
        "validation_ref": "out/phase30/external-review/manual-review-validation.txt",
        "reviewer_independence_ref": (
            "out/phase30/external-review/reviewer-independence.json"
        ),
        "disproof_attempt_ref": (
            "out/phase30/external-review/manual-review-disproof.json"
        ),
        "reviewer_separation_ref": (
            "out/phase30/external-review/reviewer-separation.json"
        ),
    }
    payload["reviewer_identity"] = {
        "status": "real_ref_supplied",
        "reviewer_id": "external-reviewer-001",
        "reviewer_name": "External Reviewer",
        "reviewer_organization": "Independent Review Board",
        "reviewer_role": "authorized external reviewer",
        "authority_ref": "out/phase30/external-review/reviewer-authority.json",
        "authority_scope": "PHASE-30 strict production/live BHS gate review",
        "independence_ref": "out/phase30/external-review/reviewer-independence.json",
        "separation_ref": "out/phase30/external-review/reviewer-separation.json",
        "identity_verification_ref": (
            "out/phase30/external-review/reviewer-identity.json"
        ),
        "candidate_implementer_id": IMPLEMENTER_ID,
    }
    payload["review_decision_refs"] = {
        "status": "decision_refs_supplied",
        "acceptance_decision_ref": (
            "out/phase30/external-review/review-decision.json"
        ),
        "acceptance_decision_sha256": _digest("6"),
        "decision_rationale_ref": (
            "out/phase30/external-review/review-rationale.json"
        ),
        "decision_scope_ref": "out/phase30/external-review/review-scope.json",
        "reviewer_signature_ref": (
            "out/phase30/external-review/reviewer-signature.json"
        ),
        "decision_boundaries_ref": (
            "out/phase30/external-review/decision-boundaries.json"
        ),
        "decision_timestamp": "2026-05-24T12:05:00Z",
        "decision_claims_official_bhs": False,
        "decision_claims_claimable_100": False,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": (
            "out/phase30/external-review/aggregate-breakdown.json"
        ),
        "aggregate_breakdown_sha256": _digest("7"),
        "aggregate_recompute_ref": (
            "out/phase30/external-review/aggregate-recompute.txt"
        ),
        "aggregate_recompute_sha256": _digest("8"),
        "aggregate_review_ref": "out/phase30/external-review/aggregate-review.json",
        "aggregate_claimable_100": True,
        "aggregate_official_score": 100,
        "bhs_ledger_ref": "out/phase30/external-review/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("9"),
        "ledger_integrity_ref": "out/phase30/external-review/bhs-ledger-integrity.json",
        "ledger_review_ref": "out/phase30/external-review/bhs-ledger-review.json",
        "score_movement_ref": "out/phase30/external-review/score-movement.json",
    }
    payload["pr_check_refs"] = {
        "status": "real_ref_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/30",
        "hosted_ci_check_ref": "out/phase30/external-review/hosted-ci-checks.json",
        "hosted_ci_check_sha256": _digest("a"),
        "pr_body_validation_ref": (
            "out/phase30/external-review/pr-body-validation.txt"
        ),
        "strict_bhk_gate_check_ref": (
            "out/phase30/external-review/strict-bhk-gate.txt"
        ),
        "branch_policy_ref": "out/phase30/external-review/branch-policy.json",
        "review_ref": "out/phase30/external-review/pr-check-review.json",
    }
    payload["retention_source_tier_refs"] = {
        "status": "real_ref_supplied",
        "retention_policy_ref": "out/phase30/external-review/retention-policy.json",
        "retention_mapping_ref": "out/phase30/external-review/retention-mapping.json",
        "source_tier_ref": "out/phase30/external-review/source-tier.json",
        "source_tier_backing_ref": (
            "out/phase30/external-review/source-tier-backing.json"
        ),
        "research_source_ledger_ref": (
            "out/phase30/external-review/research-source-ledger.jsonl"
        ),
        "evidence_retention_manifest_ref": (
            "out/phase30/external-review/evidence-retention.json"
        ),
        "review_ref": (
            "out/phase30/external-review/retention-source-tier-review.json"
        ),
    }
    payload["blocker_closure_refs"] = {
        "status": "closure_refs_supplied",
        "blocker_inventory_ref": (
            "out/phase30/external-review/blocker-inventory.json"
        ),
        "blocker_inventory_sha256": _digest("b"),
        "blocker_closure_ref": "out/phase30/external-review/blocker-closure.json",
        "closure_review_ref": (
            "out/phase30/external-review/blocker-closure-review.json"
        ),
        "final_review_package_ref": (
            "out/phase30/external-review/final-review-package.json"
        ),
        "unresolved_blockers_ref": (
            "out/phase30/external-review/unresolved-blockers.json"
        ),
        "closure_validation_ref": (
            "out/phase30/external-review/blocker-closure-validation.txt"
        ),
        "closure_statement": (
            "Blocker closure refs are supplied for external review only."
        ),
        "open_blockers": [],
    }
    payload["command_transcripts_digests"] = {
        "status": "transcript_digest_refs_supplied",
        "strict_bhs_run_transcript_ref": (
            "out/phase30/external-review/bhs-run-command.txt"
        ),
        "strict_bhs_run_transcript_sha256": _digest("c"),
        "product_live_smoke_transcript_ref": (
            "out/phase30/external-review/product-live-smoke-command.txt"
        ),
        "product_live_smoke_transcript_sha256": _digest("d"),
        "production_live_validation_bundle_ref": (
            "out/phase30/external-review/production-live-validation-bundle.zip"
        ),
        "production_live_validation_bundle_sha256": _digest("e"),
        "manual_review_validation_transcript_ref": (
            "out/phase30/external-review/manual-review-validation.txt"
        ),
        "manual_review_validation_transcript_sha256": _digest("f"),
        "aggregate_recompute_transcript_ref": (
            "out/phase30/external-review/aggregate-recompute.txt"
        ),
        "aggregate_recompute_transcript_sha256": _digest("1"),
        "pr_check_transcript_ref": "out/phase30/external-review/pr-checks.txt",
        "pr_check_transcript_sha256": _digest("2"),
        "blocker_closure_validation_transcript_ref": (
            "out/phase30/external-review/blocker-closure-validation.txt"
        ),
        "blocker_closure_validation_transcript_sha256": _digest("3"),
    }
    return payload


def _digest(char: str) -> str:
    return char * 64
