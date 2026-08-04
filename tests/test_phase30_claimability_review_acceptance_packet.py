from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_claimability_review_acceptance_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
    CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_claimability_review_acceptance_packet_template,
    phase30_claimability_review_acceptance_packet_blockers,
    phase30_claimability_review_acceptance_packet_contract,
    phase30_claimability_review_acceptance_packet_summary,
    validate_phase30_claimability_review_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-claimability-review-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"


def test_phase30_claimability_review_contract_is_fail_closed() -> None:
    contract = phase30_claimability_review_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["current_local_bhs_score_context"] == (
        CURRENT_LOCAL_BHS_SCORE_CONTEXT
    )
    assert contract["current_product_e2e_score_context"] == (
        CURRENT_PRODUCT_E2E_SCORE_CONTEXT
    )
    assert contract["current_production_live_score_context"] == (
        CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT
    )
    assert contract["required_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["requires_strict_bhs_run_review"] is True
    assert contract["requires_production_live_closure"] is True
    assert contract["requires_independent_reviewer_authority_separation"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_unresolved_blocker_disposition"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_score_claims_without_real_reviewed_artifacts"] is True
    assert contract["helper_claims_official_bhs_movement"] is False
    assert contract["official_bhs_without_external_authentication"] == 0
    assert contract["production_live_without_external_authentication"] == 0
    assert contract["claimable_100_without_external_authentication"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_claimability_review_acceptance_packet_blockers()
    )


def test_phase30_claimability_review_template_file_is_non_evidence() -> None:
    result = load_phase30_claimability_review_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_review_refs_complete"] is False
    assert result["reviewed_score_claims_shape_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["production_live_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_claimability_review_accepts_synthetic_reviewed_shape() -> None:
    packet = _valid_review_packet()
    result = _validate(packet)
    summary = phase30_claimability_review_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_review_refs_complete"] is True
    assert result["reviewed_score_claims_shape_complete"] is True
    assert result["strict_official_bhs_score_claimed"] == 100
    assert result["strict_production_live_score_claimed"] == 100
    assert result["strict_claimable_100_claimed"] is True
    assert result["production_live_score_claimed"] == 100
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["official_bhs_score"] == 0
    assert result["production_live_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_strict_bhs_run"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_independent_manual_review"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "claimability_review_shape_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase30_claimability_review_rejects_template_as_evidence() -> None:
    result = validate_phase30_claimability_review_acceptance_packet(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "claimability review acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_claimability_review_rejects_stale_head_range_and_template_ref() -> None:
    packet = _valid_review_packet()
    stale_sha = "e" * 40
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    packet["strict_bhs_run_review"]["current_head_sha"] = stale_sha
    packet["strict_bhs_run_review"]["reviewed_commit_range"] = (
        f"{BASE_SHA}..{stale_sha}"
    )
    packet["strict_bhs_run_review"]["manifest_ref"] = (
        "docs/evidence-templates/"
        "phase30-claimability-review-acceptance-packet.template.json"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "strict_bhs_run_review.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "strict_bhs_run_review.manifest_ref must not reference a template"
        in result["rejected"]
    )


def test_phase30_claimability_review_rejects_100_claims_without_real_refs() -> None:
    packet = _valid_review_packet()
    packet["strict_bhs_run_review"]["manifest_ref"] = "<path-to-manifest>"
    packet["production_live_closure"]["product_live_smoke_ref"] = (
        "http://localhost:8080/dev/product-live-smoke.json"
    )
    packet["aggregate_ledger_refs"]["bhs_ledger_sha256"] = "bad-digest"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "strict_bhs_run_review.manifest_ref must reference a real current reviewed artifact"
        in result["rejected"]
    )
    assert any(
        "production_live_closure.product_live_smoke_ref must not reference local"
        in item
        for item in result["rejected"]
    )
    assert (
        "aggregate_ledger_refs.bhs_ledger_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )
    assert any(
        "official BHS 100 and production-live 100 claims require complete real"
        in item
        for item in result["rejected"]
    )
    assert result["reviewed_score_claims_shape_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["production_live_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_claimability_review_rejects_self_review_and_blockers() -> None:
    packet = _valid_review_packet()
    packet["manual_review_acceptance"]["reviewer_id"] = IMPLEMENTER_ID
    packet["manual_review_acceptance"]["same_agent_review"] = True
    packet["production_live_closure"]["open_production_live_blockers"] = [
        "live smoke not reviewed"
    ]
    packet["unresolved_blocker_disposition"]["open_blockers"] = [
        "manual review not accepted"
    ]
    packet["unresolved_blocker_disposition"][
        "closure_required_before_claimable_100"
    ] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "manual_review_acceptance.reviewer_id must not match candidate_implementer_id"
        in result["rejected"]
    )
    assert (
        "manual_review_acceptance.reviewer_id must not match implementer_id"
        in result["rejected"]
    )
    assert "manual_review_acceptance.same_agent_review must be false" in (
        result["rejected"]
    )
    assert (
        "production_live_closure.open_production_live_blockers must be empty"
        in result["rejected"]
    )
    assert (
        "unresolved_blocker_disposition.open_blockers must be empty for BHS 100 review"
        in result["rejected"]
    )
    assert (
        "unresolved_blocker_disposition.closure_required_before_claimable_100 must be false"
        in result["rejected"]
    )


def test_phase30_claimability_review_rejects_helper_overclaim_and_secret_keys() -> None:
    packet = _valid_review_packet()
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["helper_claims_strict_bhs_run"] = True
    packet["manual_review_acceptance"]["api_key"] = "redacted"
    packet["pr_check_refs"]["authorization_header"] = "redacted"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.helper_claims_strict_bhs_run must be false"
        in result["rejected"]
    )
    assert any("manual_review_acceptance.api_key must not appear" in item for item in result["rejected"])
    assert any("pr_check_refs.authorization_header must not appear" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(packet: dict) -> dict:
    return validate_phase30_claimability_review_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _valid_review_packet() -> dict:
    payload = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase30/claimability-review"
    reviewer_id = "external-reviewer-phase30-claimability-review-001"

    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_shape_only_not_official"
    payload["template_notice"] = (
        "This packet supplies reviewed claimability refs only. The helper "
        "cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-29-30-33-42-43",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "claimability_review_shape_supplied",
    }
    payload["strict_bhs_run_review"] = {
        "status": "strict_bhs_run_reviewed",
        "runner": "bhs-run",
        "strict_mode": True,
        "manifest_ref": f"{base}/strict-bhs-run-manifest.json",
        "manifest_sha256": _digest("a"),
        "result_ref": f"{base}/strict-bhs-run-result.json",
        "result_sha256": _digest("b"),
        "command_ref": f"{base}/strict-bhs-run-command.txt",
        "command_sha256": _digest("c"),
        "review_ref": f"{base}/strict-bhs-run-review.json",
        "review_sha256": _digest("d"),
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "official_bhs_score_claimed": 100,
        "product_e2e_score_claimed": 100,
        "production_live_score_claimed": 100,
        "claimable_100_claimed": True,
        "blocker_count": 0,
        "blockers_ref": f"{base}/strict-bhs-run-blockers.json",
        "blockers_sha256": _digest("e"),
    }
    payload["production_live_closure"] = {
        "status": "production_live_closure_reviewed",
        "closure_artifact_ref": f"{base}/production-live-closure.json",
        "closure_artifact_sha256": _digest("f"),
        "production_live_bundle_ref": f"{base}/production-live-bundle.json",
        "production_live_bundle_sha256": _digest("1"),
        "product_live_smoke_ref": f"{base}/product-live-smoke.json",
        "product_live_smoke_sha256": _digest("2"),
        "environment_ref": f"{base}/production-live-environment.json",
        "environment_sha256": _digest("3"),
        "closure_review_ref": f"{base}/production-live-closure-review.json",
        "closure_review_sha256": _digest("4"),
        "reviewer_id": reviewer_id,
        "production_live_score_claimed": 100,
        "closed_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "open_production_live_blockers": [],
    }
    payload["manual_review_acceptance"] = {
        "status": "independent_review_accepted",
        "review_artifact_ref": f"{base}/manual-review-artifact.json",
        "review_artifact_sha256": _digest("5"),
        "review_record_ref": f"{base}/manual-review-record.json",
        "review_record_sha256": _digest("6"),
        "reviewer_id": reviewer_id,
        "reviewer_identity_ref": f"{base}/reviewer-identity.json",
        "reviewer_identity_sha256": _digest("7"),
        "reviewer_authority_ref": f"{base}/reviewer-authority.json",
        "reviewer_authority_sha256": _digest("8"),
        "reviewer_independence_ref": f"{base}/reviewer-independence.json",
        "reviewer_independence_sha256": _digest("9"),
        "reviewer_separation_ref": f"{base}/reviewer-separation.json",
        "reviewer_separation_sha256": _digest("a"),
        "candidate_implementer_id": IMPLEMENTER_ID,
        "independent_manual_reviewed": True,
        "same_agent_review": False,
        "decision_ref": f"{base}/manual-review-decision.json",
        "decision_sha256": _digest("b"),
        "decision_timestamp": "2026-05-24T12:05:00Z",
        "reviewer_accepts_claimability": True,
    }
    payload["aggregate_ledger_refs"] = _reviewed_ref_section(
        "aggregate_ledger_refs_supplied",
        base,
        {
            "aggregate_breakdown_ref": "aggregate-breakdown.json",
            "aggregate_recompute_ref": "aggregate-recompute.txt",
            "aggregate_review_ref": "aggregate-review.json",
            "bhs_ledger_ref": "bhs-ledger.jsonl",
            "ledger_integrity_ref": "ledger-integrity.json",
            "ledger_review_ref": "ledger-review.json",
            "score_movement_ref": "score-movement.json",
        },
        {
            "reviewed_head_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "aggregate_official_bhs_score_claimed": 100,
            "aggregate_claimable_100_claimed": True,
        },
    )
    payload["pr_check_refs"] = _reviewed_ref_section(
        "pr_check_refs_supplied",
        base,
        {
            "pr_ref": "pr-30.json",
            "branch_ref": "branch-policy.json",
            "hosted_ci_check_ref": "hosted-ci-checks.json",
            "check_suite_ref": "check-suite.json",
            "pr_body_ref": "pr-body-validation.json",
            "strict_bhk_gate_ref": "strict-bhk-gate.json",
            "review_ref": "pr-check-review.json",
        },
        {
            "reviewed_head_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
        },
    )
    payload["pr_check_refs"]["pr_ref"] = (
        "https://github.com/acme/edc-translation/pull/30"
    )
    payload["pr_check_refs"]["branch_ref"] = (
        "refs/heads/codex/bhs-lowest-29-30-33-42-43"
    )
    payload["unresolved_blocker_disposition"] = _reviewed_ref_section(
        "blockers_disposition_reviewed",
        base,
        {
            "blocker_inventory_ref": "blocker-inventory.json",
            "unresolved_blockers_ref": "unresolved-blockers.json",
            "disposition_ref": "blocker-disposition.json",
            "disposition_review_ref": "blocker-disposition-review.json",
        },
        {
            "closure_required_before_claimable_100": False,
            "open_blockers": [],
            "accepted_unresolved_blockers": [],
            "reviewer_disposition": "No unresolved blockers remain in this reviewed shape.",
        },
    )
    payload["command_transcripts"] = _reviewed_ref_section(
        "transcripts_supplied",
        base,
        {
            "strict_bhs_run_transcript_ref": "strict-bhs-run.txt",
            "production_live_closure_transcript_ref": (
                "production-live-closure.txt"
            ),
            "manual_review_transcript_ref": "manual-review.txt",
            "aggregate_recompute_transcript_ref": "aggregate-recompute.txt",
            "pr_check_transcript_ref": "pr-checks.txt",
            "blocker_disposition_transcript_ref": "blocker-disposition.txt",
        },
    )
    payload["digest_coverage"] = {
        "status": "digest_coverage_supplied",
        "algorithm": "sha256",
        "digest_manifest_ref": f"{base}/digest-coverage.json",
        "digest_manifest_sha256": _digest("c"),
        "covered_ref_count": 64,
        "missing_digest_fields": [],
        "all_required_refs_covered": True,
    }
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_strict_bhs_run": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_independent_manual_review": False,
        "helper_claims_pr_checks": False,
        "helper_claims_aggregate_ledger": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "rejects_template_as_evidence": True,
        "requires_real_reviewed_artifacts_for_score_claims": True,
        "no_official_bhs_movement": True,
        "no_global_scorecard_update": True,
        "no_aggregate_json_update": True,
        "no_ledger_update": True,
        "template_is_not_evidence": True,
        "synthetic_packet_only": True,
    }
    payload["remaining_blockers"] = [
        "external artifact authentication remains outside this helper",
        "manual reviewer acceptance remains outside this helper",
        "official BHS remains nonclaiming from this helper",
    ]
    return payload


def _reviewed_ref_section(
    status: str,
    base: str,
    refs: dict[str, str],
    extra: dict | None = None,
) -> dict:
    section: dict = {"status": status}
    for index, (field, leaf) in enumerate(refs.items(), start=1):
        section[field] = f"{base}/{leaf}"
        if field.endswith("_ref"):
            section[f"{field[:-4]}_sha256"] = _digest(hex(index % 16)[2:])
    if extra:
        section.update(extra)
    return section


def _digest(char: str) -> str:
    return char * 64
