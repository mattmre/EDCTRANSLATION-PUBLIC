from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_claimability_exit_criteria import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_claimability_exit_criteria_template,
    phase30_claimability_exit_criteria_blockers,
    phase30_claimability_exit_criteria_contract,
    phase30_claimability_exit_criteria_summary,
    validate_phase30_claimability_exit_criteria,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-claimability-exit-criteria.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"


def test_phase30_claimability_exit_contract_is_fail_closed() -> None:
    contract = phase30_claimability_exit_criteria_contract()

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
    assert contract["requires_strict_bhs_manifest_claimable_100"] is True
    assert contract["requires_product_live_smoke_refs"] is True
    assert contract["requires_blocker_closure_refs"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_placeholders_as_evidence"] is True
    assert contract["rejects_stale_commit_or_range"] is True
    assert contract["rejects_fake_approved_score100_claimable_language"] is True
    assert contract["rejects_localhost_mock_dev_refs"] is True
    assert contract["rejects_secret_like_keys"] is True
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["official_bhs_without_external_evidence_authentication"] == 0
    assert "approved" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_claimability_exit_criteria_blockers()
    )


def test_phase30_claimability_exit_template_file_is_valid_non_evidence() -> None:
    result = load_phase30_claimability_exit_criteria_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_exit_refs_complete"] is False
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


def test_phase30_claimability_exit_accepts_synthetic_complete_shape_only() -> None:
    packet = _synthetic_complete_packet()
    result = validate_phase30_claimability_exit_criteria(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )
    summary = phase30_claimability_exit_criteria_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_exit_refs_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["strict_bhs_manifest_claimable_100"] is True
    assert result["strict_bhs_run_manifest_ref"] == (
        "out/phase30/exit/bhs-run-manifest.json"
    )
    assert result["product_live_smoke_artifact_ref"] == (
        "out/phase30/exit/product-live-smoke.json"
    )
    assert result["manual_review_artifact_ref"] == (
        "out/phase30/exit/manual-review-artifact.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "out/phase30/exit/aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "out/phase30/exit/bhs-ledger.jsonl"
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


def test_phase30_claimability_exit_rejects_template_stale_range_and_placeholders() -> None:
    template_result = validate_phase30_claimability_exit_criteria(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert template_result["packet_shape_valid"] is False
    assert "claimability exit-criteria template must not be used as evidence" in (
        template_result["rejected"]
    )

    payload = _synthetic_complete_packet()
    stale_sha = "e" * 40
    payload["review_subject"]["current_head_sha"] = stale_sha
    payload["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["strict_bhs_run"]["manifest_ref"] = (
        "docs/evidence-templates/phase30-claimability-exit-criteria.template.json"
    )
    payload["product_live_smoke_refs"]["smoke_artifact_ref"] = (
        "<path-to-real-smoke-artifact>"
    )

    result = validate_phase30_claimability_exit_criteria(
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
    assert "strict_bhs_run.manifest_ref must not reference a template" in (
        result["rejected"]
    )
    assert (
        "product_live_smoke_refs.smoke_artifact_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase30_claimability_exit_rejects_fake_claims_local_refs_missing_closure_and_secrets() -> None:
    payload = _synthetic_complete_packet()
    payload["manual_review_refs"]["status"] = "approved"
    payload["product_live_smoke_refs"]["smoke_artifact_ref"] = (
        "http://localhost:8000/mock/product-live-smoke.json"
    )
    payload["blocker_closure_refs"]["closure_statement"] = (
        "approved score100 claimable"
    )
    payload["blocker_closure_refs"]["open_blockers"] = [
        "manual review still missing"
    ]
    del payload["blocker_closure_refs"]["closure_review_ref"]
    payload["helper_summary"]["official_bhs_score"] = 100
    payload["helper_summary"]["claimable_bhs_100"] = True
    payload["pr_check_refs"]["bearer_token"] = "redacted"

    result = validate_phase30_claimability_exit_criteria(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "manual_review_refs.status must be one of" in " ".join(result["rejected"])
    assert "manual_review_refs.status must not claim approval, score100, or claimability" in (
        result["rejected"]
    )
    assert (
        "product_live_smoke_refs.smoke_artifact_ref must not reference localhost, mock, dev, fixture, or sample evidence"
        in result["rejected"]
    )
    assert "blocker_closure_refs.closure_review_ref" in result["missing"]
    assert "blocker_closure_refs.open_blockers must be empty" in result["rejected"]
    assert any("closure_statement must not contain fake" in item for item in result["rejected"])
    assert "helper_summary.official_bhs_score must be null or 0" in result["rejected"]
    assert "helper_summary.claimable_bhs_100 must be false" in result["rejected"]
    assert any("bearer_token must not appear" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase30_claimability_exit_requires_manifest_and_aggregate_claimable_facts() -> None:
    payload = _synthetic_complete_packet()
    payload["strict_bhs_run"]["claimable_100"] = False
    payload["strict_bhs_run"]["official_score"] = 99
    payload["strict_bhs_run"]["blockers"] = ["production live refs missing"]
    payload["aggregate_ledger_refs"]["aggregate_claimable_100"] = False
    payload["aggregate_ledger_refs"]["aggregate_official_score"] = 99

    result = validate_phase30_claimability_exit_criteria(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "strict_bhs_run.claimable_100 must be true" in result["rejected"]
    assert "strict_bhs_run.official_score must be 100" in result["rejected"]
    assert "strict_bhs_run.blockers must be empty" in result["rejected"]
    assert "aggregate_ledger_refs.aggregate_claimable_100 must be true" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_official_score must be 100" in (
        result["rejected"]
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
        "This packet supplies exit-criteria refs for external review. Local "
        "shape validation cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-20-44-45-19",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_range_bound",
    }
    payload["strict_bhs_run"] = {
        "status": "real_ref_supplied",
        "manifest_ref": "out/phase30/exit/bhs-run-manifest.json",
        "manifest_sha256": "b" * 64,
        "command_ref": "out/phase30/exit/bhs-run-command.txt",
        "review_ref": "out/phase30/exit/bhs-run-review.json",
        "claimable_100": True,
        "official_score": 100,
        "local_score": 100,
        "product_e2e_score": 100,
        "production_live_score": 100,
        "evidence_artifact_refs": {
            "local_evidence_ref": "out/phase30/exit/local-evidence.json",
            "product_live_smoke_ref": "out/phase30/exit/product-live-smoke.json",
            "production_live_bundle_ref": "out/phase30/exit/production-live-bundle.json",
            "manual_review_ref": "out/phase30/exit/manual-review-artifact.json",
            "aggregate_breakdown_ref": "out/phase30/exit/aggregate-breakdown.json",
            "bhs_ledger_ref": "out/phase30/exit/bhs-ledger.jsonl",
        },
        "blockers": [],
    }
    payload["product_live_smoke_refs"] = {
        "status": "real_ref_supplied",
        "smoke_artifact_ref": "out/phase30/exit/product-live-smoke.json",
        "command_ref": "out/phase30/exit/product-live-smoke-command.txt",
        "review_ref": "out/phase30/exit/product-live-smoke-review.json",
        "environment_ref": "out/phase30/exit/product-live-environment.json",
        "deployment_ref": "out/phase30/exit/product-live-deployment.json",
        "rollback_ref": "out/phase30/exit/product-live-rollback.json",
    }
    for item in payload["production_live_requirement_refs"]:
        evidence_class = item["evidence_class"]
        item["status"] = "real_ref_supplied"
        item["artifact_ref"] = f"out/phase30/exit/production/{evidence_class}.json"
        item["review_ref"] = f"out/phase30/exit/production/{evidence_class}-review.json"
        item["validation_ref"] = (
            f"out/phase30/exit/production/{evidence_class}-validation.txt"
        )
        item["requirement_ref"] = (
            f"out/phase30/exit/production/{evidence_class}-requirement.json"
        )
    payload["manual_review_refs"] = {
        "status": "real_ref_supplied",
        "artifact_ref": "out/phase30/exit/manual-review-artifact.json",
        "review_record_ref": "out/phase30/exit/manual-review-record.json",
        "validation_ref": "out/phase30/exit/manual-review-validation.txt",
        "reviewer_independence_ref": "out/phase30/exit/reviewer-independence.json",
        "disproof_attempt_ref": "out/phase30/exit/manual-review-disproof.json",
        "reviewer_separation_ref": "out/phase30/exit/reviewer-separation.json",
    }
    payload["aggregate_ledger_refs"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": "out/phase30/exit/aggregate-breakdown.json",
        "aggregate_recompute_ref": "out/phase30/exit/aggregate-recompute.txt",
        "aggregate_review_ref": "out/phase30/exit/aggregate-review.json",
        "aggregate_claimable_100": True,
        "aggregate_official_score": 100,
        "bhs_ledger_ref": "out/phase30/exit/bhs-ledger.jsonl",
        "ledger_integrity_ref": "out/phase30/exit/bhs-ledger-integrity.json",
        "ledger_review_ref": "out/phase30/exit/bhs-ledger-review.json",
        "score_movement_ref": "out/phase30/exit/score-movement-review.json",
    }
    payload["pr_check_refs"] = {
        "status": "real_ref_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/30",
        "hosted_ci_check_ref": "out/phase30/exit/hosted-ci-checks.json",
        "pr_body_validation_ref": "out/phase30/exit/pr-body-validation.txt",
        "strict_bhk_gate_check_ref": "out/phase30/exit/strict-bhk-gate.txt",
        "branch_policy_ref": "out/phase30/exit/branch-policy.json",
        "review_ref": "out/phase30/exit/pr-check-review.json",
    }
    payload["retention_source_tier_refs"] = {
        "status": "real_ref_supplied",
        "retention_policy_ref": "out/phase30/exit/retention-policy.json",
        "retention_mapping_ref": "out/phase30/exit/retention-mapping.json",
        "source_tier_ref": "out/phase30/exit/source-tier.json",
        "source_tier_backing_ref": "out/phase30/exit/source-tier-backing.json",
        "research_source_ledger_ref": "out/phase30/exit/research-source-ledger.jsonl",
        "evidence_retention_manifest_ref": "out/phase30/exit/evidence-retention.json",
        "review_ref": "out/phase30/exit/retention-source-tier-review.json",
    }
    payload["blocker_closure_refs"] = {
        "status": "closure_refs_supplied",
        "blocker_inventory_ref": "out/phase30/exit/blocker-inventory.json",
        "blocker_closure_ref": "out/phase30/exit/blocker-closure.json",
        "closure_review_ref": "out/phase30/exit/blocker-closure-review.json",
        "final_review_package_ref": "out/phase30/exit/final-review-package.json",
        "unresolved_blockers_ref": "out/phase30/exit/unresolved-blockers.json",
        "closure_validation_ref": "out/phase30/exit/blocker-closure-validation.txt",
        "closure_statement": "Blocker closure refs are supplied for external review only.",
        "open_blockers": [],
    }
    return payload
