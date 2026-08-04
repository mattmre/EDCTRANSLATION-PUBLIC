from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_current_head_review_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_current_head_review_packet_template,
    phase30_current_head_review_packet_blockers,
    phase30_current_head_review_packet_contract,
    validate_phase30_current_head_review_packet,
    validate_phase30_current_head_review_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-current-head-review-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"


def test_phase30_current_head_packet_contract_is_fail_closed() -> None:
    contract = phase30_current_head_review_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["template_must_be_non_evidence"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_fake_current_approved_score100_claimability"] is True
    assert contract["rejects_placeholder_refs_in_supplied_packets"] is True
    assert contract["rejects_secret_like_keys"] is True
    assert contract["requires_exact_reviewed_commit"] is True
    assert contract["requires_exact_reviewed_range"] is True
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["official_bhs_without_real_current_evidence"] == 0
    assert "approved" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_current_head_review_packet_blockers()
    )


def test_phase30_current_head_packet_template_file_is_valid_non_evidence() -> None:
    result = load_phase30_current_head_review_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_strict_bhs_run"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["remaining_blockers_for_bhs_100"]


def test_phase30_current_head_template_rejects_fake_current_claims() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "current"
    payload["review_subject"]["binding_status"] = "current"
    payload["review_subject"]["reviewed_commit_sha"] = HEAD_SHA
    payload["strict_bhs_run"]["status"] = "approved"
    payload["strict_bhs_run"]["manifest_ref"] = "out/phase30/bhs-run.json"
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["strict_bhs_run_claimed"] = True
    payload["manual_review_refs"]["access_token"] = "redacted"

    result = validate_phase30_current_head_review_packet_template(payload)

    assert result["template_shape_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "review_subject.binding_status must be template_placeholder" in (
        result["rejected"]
    )
    assert "template review_subject.reviewed_commit_sha must remain a placeholder" in (
        result["rejected"]
    )
    assert "strict_bhs_run.status must not claim current approval or BHS 100" in (
        result["rejected"]
    )
    assert "strict_bhs_run.manifest_ref must be a placeholder in the template" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert any("must not be true in a PHASE-30 current-HEAD" in item for item in result["rejected"])
    assert any("must not be 100 in a PHASE-30 current-HEAD" in item for item in result["rejected"])
    assert any("access_token must not appear" in item for item in result["rejected"])


def test_phase30_current_head_packet_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase30_current_head_review_packet(
        _synthetic_complete_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_refs_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_strict_bhs_run"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["strict_bhs_run_manifest_ref"] == "out/phase30/current/bhs-run-manifest.json"
    assert result["manual_review_artifact_ref"] == "out/phase30/current/manual-review-artifact.json"
    assert result["aggregate_breakdown_ref"] == "out/phase30/current/aggregate-breakdown.json"
    assert result["bhs_ledger_ref"] == "out/phase30/current/bhs-ledger.jsonl"
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert "shape-only" in result["remaining_blockers_for_bhs_100"][0]


def test_phase30_current_head_packet_rejects_template_stale_head_and_placeholders() -> None:
    template_result = validate_phase30_current_head_review_packet(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert template_result["packet_shape_valid"] is False
    assert "current-HEAD review packet template must not be used as evidence" in (
        template_result["rejected"]
    )

    payload = _synthetic_complete_packet()
    stale_sha = "e" * 40
    payload["review_subject"]["reviewed_commit_sha"] = stale_sha
    payload["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["strict_bhs_run"]["manifest_ref"] = (
        "docs/evidence-templates/phase30-current-head-review-packet.template.json"
    )
    payload["production_live_artifact_refs"][0]["artifact_ref"] = (
        "<path-to-real-production-artifact>"
    )

    result = validate_phase30_current_head_review_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.reviewed_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "strict_bhs_run.manifest_ref must not reference a template" in (
        result["rejected"]
    )
    assert any("artifact_ref must reference a real current artifact" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase30_current_head_packet_rejects_overclaims_missing_blockers_and_secret_keys() -> None:
    payload = _synthetic_complete_packet()
    payload["manual_review_refs"]["status"] = "approved"
    payload["strict_bhs_run"]["blocker_acknowledgements"] = []
    payload["remaining_blockers"] = []
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["pr_check_refs"]["bearer_token"] = "redacted"

    result = validate_phase30_current_head_review_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "manual_review_refs.status must be one of" in " ".join(result["rejected"])
    assert "manual_review_refs.status must not claim current approval or BHS 100" in (
        result["rejected"]
    )
    assert "strict_bhs_run.blocker_acknowledgements must be a non-empty list" in (
        result["rejected"]
    )
    assert "remaining_blockers must be a non-empty list" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert any("bearer_token must not appear" in item for item in result["rejected"])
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
        "This packet supplies real-looking refs for external review, but local "
        "shape validation cannot raise official BHS or prove BHS 100."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/phase30-current-head-review-packet",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_revision_recorded",
    }
    payload["strict_bhs_run"] = {
        "status": "real_ref_supplied",
        "manifest_ref": "out/phase30/current/bhs-run-manifest.json",
        "command_ref": "out/phase30/current/bhs-run-command.txt",
        "review_ref": "out/phase30/current/bhs-run-review.json",
        "blocker_acknowledgements": [
            "strict run ref is supplied for external review, not locally claimed"
        ],
    }
    for item in payload["production_live_artifact_refs"]:
        evidence_class = item["evidence_class"]
        item["status"] = "real_ref_supplied"
        item["artifact_ref"] = f"out/phase30/current/production/{evidence_class}.json"
        item["review_ref"] = f"out/phase30/current/production/{evidence_class}-review.json"
        item["validation_ref"] = (
            f"out/phase30/current/production/{evidence_class}-validation.txt"
        )
        item["blocker_acknowledgements"] = [
            "production/live artifact still requires external acceptance"
        ]
    payload["manual_review_refs"] = {
        "status": "external_review_pending",
        "artifact_ref": "out/phase30/current/manual-review-artifact.json",
        "review_record_ref": "out/phase30/current/manual-review-record.json",
        "validation_ref": "out/phase30/current/manual-review-validation.txt",
        "reviewer_independence_ref": "out/phase30/current/reviewer-independence.json",
        "blocker_acknowledgements": [
            "manual review ref is present but not authenticated by this helper"
        ],
    }
    payload["aggregate_ledger_refs"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": "out/phase30/current/aggregate-breakdown.json",
        "aggregate_review_ref": "out/phase30/current/aggregate-review.json",
        "bhs_ledger_ref": "out/phase30/current/bhs-ledger.jsonl",
        "ledger_integrity_ref": "out/phase30/current/bhs-ledger-integrity.json",
        "ledger_review_ref": "out/phase30/current/bhs-ledger-review.json",
        "recompute_ref": "out/phase30/current/aggregate-recompute.txt",
        "blocker_acknowledgements": [
            "aggregate and ledger refs remain subject to external review"
        ],
    }
    payload["pr_check_refs"] = {
        "status": "real_ref_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/30",
        "hosted_ci_check_ref": "out/phase30/current/hosted-ci-checks.json",
        "pr_body_validation_ref": "out/phase30/current/pr-body-validation.txt",
        "strict_bhk_gate_check_ref": "out/phase30/current/strict-bhk-gate.txt",
        "review_ref": "out/phase30/current/pr-check-review.json",
        "blocker_acknowledgements": [
            "PR/check refs are supplied for review without claiming approval"
        ],
    }
    payload["retention_source_tier_refs"] = {
        "status": "real_ref_supplied",
        "retention_policy_ref": "out/phase30/current/retention-policy.json",
        "retention_mapping_ref": "out/phase30/current/retention-mapping.json",
        "source_tier_ref": "out/phase30/current/source-tier.json",
        "research_source_ref": "out/phase30/current/research-source-review.json",
        "review_ref": "out/phase30/current/retention-source-tier-review.json",
        "blocker_acknowledgements": [
            "retention and source-tier refs still need external acceptance"
        ],
    }
    payload["blocker_acknowledgements"] = [
        "known PHASE-30 blockers are acknowledged, not locally closed"
    ]
    payload["remaining_blockers"] = [
        "external strict evidence review must accept all refs before BHS can move"
    ]
    return payload
