from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_current_head_production_live_manual_review_closure_acceptance_packet import (
    CURRENT_PHASE30_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_current_head_production_live_manual_review_closure_acceptance_packet_template,
    phase30_current_head_production_live_manual_review_closure_acceptance_blockers,
    phase30_current_head_production_live_manual_review_closure_acceptance_contract,
    phase30_current_head_production_live_manual_review_closure_acceptance_summary,
    validate_phase30_current_head_production_live_manual_review_closure_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-current-head-production-live-manual-review-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"
NOW = datetime(2026, 5, 24, 12, 0, 0, tzinfo=UTC)


def test_phase30_current_head_closure_contract_is_fail_closed() -> None:
    contract = (
        phase30_current_head_production_live_manual_review_closure_acceptance_contract()
    )

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_phase30_score_context"] == CURRENT_PHASE30_SCORE_CONTEXT
    assert contract["required_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["requires_current_head_binding"] is True
    assert contract["requires_strict_bhs_run_linkage"] is True
    assert contract["requires_production_live_artifact_refs"] is True
    assert contract["requires_reviewer_authority_and_separation"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["rejects_bhs_100_overclaims"] is True
    assert contract["rejects_production_completion_overclaims"] is True
    assert contract["official_bhs_without_external_authentication"] == 0
    assert contract["claimable_100_without_external_authentication"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_current_head_production_live_manual_review_closure_acceptance_blockers()
    )


def test_phase30_current_head_closure_template_is_non_evidence() -> None:
    result = (
        load_phase30_current_head_production_live_manual_review_closure_acceptance_packet_template(
            TEMPLATE
        )
    )

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["closure_refs_shape_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["production_live_score"] == 0
    assert result["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_current_head_closure_accepts_synthetic_complete_refs() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = (
        phase30_current_head_production_live_manual_review_closure_acceptance_summary(
            packet,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
            implementer_id=IMPLEMENTER_ID,
            current_time=NOW,
        )
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["closure_refs_shape_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["production_live_artifact_count"] == len(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["official_bhs_score"] == 0
    assert result["production_live_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == (
        "current_head_production_live_manual_review_closure_refs_supplied"
    )
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase30_current_head_closure_rejects_template_as_evidence() -> None:
    result = _validate(_template_payload())

    assert result["packet_shape_valid"] is False
    assert (
        "current-head closure acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_current_head_closure_rejects_stale_head_range_and_data() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["strict_bhs_run"]["current_head_sha"] = stale_sha
    packet["strict_bhs_run"]["reviewed_commit_range"] = stale_range
    packet["manual_review_closure"]["reviewed_at"] = "2026-04-01T00:00:00Z"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "strict_bhs_run.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "manual_review_closure.reviewed_at is stale for PHASE-30 closure acceptance"
        in result["rejected"]
    )


def test_phase30_current_head_closure_rejects_missing_strict_linkage_and_refs() -> None:
    packet = _valid_packet()
    del packet["strict_bhs_run"]["manifest_ref"]
    packet["production_live_closure"]["artifact_refs"] = [
        item
        for item in packet["production_live_closure"]["artifact_refs"]
        if item["evidence_class"] != "argocd-gitops"
    ]
    del packet["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del packet["pr_check_refs"]["hosted_ci_check_ref"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "strict_bhs_run.manifest_ref" in result["missing"]
    assert "production_live_closure.artifact_refs.argocd-gitops" in (
        result["missing"]
    )
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.hosted_ci_check_ref" in result["missing"]


def test_phase30_current_head_closure_rejects_placeholders_local_refs_and_digests() -> None:
    packet = _valid_packet()
    packet["strict_bhs_run"]["manifest_ref"] = "<path-to-manifest>"
    packet["production_live_closure"]["product_live_smoke_ref"] = (
        "http://localhost:8080/dev/smoke.json"
    )
    packet["aggregate_ledger_refs"]["bhs_ledger_sha256"] = "bad-digest"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "strict_bhs_run.manifest_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert (
        "production_live_closure.product_live_smoke_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert (
        "aggregate_ledger_refs.bhs_ledger_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )


def test_phase30_current_head_closure_rejects_weak_reviewer_authority() -> None:
    packet = _valid_packet()
    packet["manual_review_closure"]["reviewer_id"] = IMPLEMENTER_ID
    packet["manual_review_closure"]["candidate_implementer_id"] = IMPLEMENTER_ID
    packet["manual_review_closure"]["same_agent_review"] = True
    packet["manual_review_closure"]["separation_method"] = "same-agent"
    packet["manual_review_closure"]["authority_scope"] = "general review"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "manual_review_closure.reviewer_id must not match candidate_implementer_id"
        in result["rejected"]
    )
    assert "manual_review_closure.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert "manual_review_closure.same_agent_review must be false" in (
        result["rejected"]
    )
    assert any("separation_method must prove" in item for item in result["rejected"])
    assert (
        "manual_review_closure.authority_scope must include PHASE-30"
        in result["rejected"]
    )


def test_phase30_current_head_closure_rejects_blockers_and_overclaims() -> None:
    packet = _valid_packet()
    packet["strict_bhs_run"]["blocker_count"] = 1
    packet["closure_decision"]["open_blockers"] = ["live smoke not reviewed"]
    packet["closure_decision"]["guardrails"]["official_bhs_score"] = 100
    packet["closure_decision"]["guardrails"]["claimable_100"] = True
    packet["closure_decision"]["guardrails"]["production_complete"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "strict_bhs_run.blocker_count must be 0 for closure review" in (
        result["rejected"]
    )
    assert "closure_decision.open_blockers must be empty" in result["rejected"]
    assert "closure_decision.guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "closure_decision.guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "closure_decision.guardrails.production_complete must be false" in (
        result["rejected"]
    )
    assert any("must not overclaim current repo BHS 100" in item for item in result["rejected"])
    assert any("must not claim production completion" in item for item in result["rejected"])


def test_phase30_current_head_closure_rejects_secret_like_keys_and_values() -> None:
    packet = _valid_packet()
    packet["manual_review_closure"]["api_key"] = "redacted"
    packet["pr_check_refs"]["auth_note"] = "Bearer REDACTEDTOKEN12345"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "manual_review_closure.api_key must not appear" in item
        for item in result["rejected"]
    )
    assert any(
        "pr_check_refs.auth_note must not contain secret-like values" in item
        for item in result["rejected"]
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(packet: dict) -> dict:
    return validate_phase30_current_head_production_live_manual_review_closure_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        current_time=NOW,
    )


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase30/current-head-closure"
    reviewer_id = "external-reviewer-phase30-current-head-001"

    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_shape_only_not_official"
    payload["template_notice"] = (
        "This packet supplies current-head closure refs only. The helper does "
        "not raise official BHS or production completion."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/phase30-current-head-closure",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_refs_supplied",
    }
    payload["strict_bhs_run"] = {
        "status": "strict_bhs_run_current_head_refs_supplied",
        "runner": "bhs-run",
        "strict_mode": True,
        "manifest_ref": f"{base}/strict-bhs-run-manifest.json",
        "manifest_sha256": _digest("a"),
        "result_ref": f"{base}/strict-bhs-run-result.json",
        "result_sha256": _digest("b"),
        "command_ref": f"{base}/strict-bhs-run-command.txt",
        "command_sha256": _digest("c"),
        "strict_gate_ref": f"{base}/strict-bhk-gate.json",
        "strict_gate_sha256": _digest("d"),
        "blockers_ref": f"{base}/strict-bhs-run-blockers.json",
        "blockers_sha256": _digest("e"),
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "run_started_at": "2026-05-24T11:45:00Z",
        "run_completed_at": "2026-05-24T11:55:00Z",
        "blocker_count": 0,
        "official_bhs_score": 0,
        "production_live_score": 0,
        "claimable_100": False,
    }
    payload["production_live_closure"] = {
        "status": "production_live_closure_refs_supplied",
        "bundle_ref": f"{base}/production-live-bundle.json",
        "bundle_sha256": _digest("f"),
        "environment_ref": f"{base}/production-live-environment.json",
        "environment_sha256": _digest("1"),
        "product_live_smoke_ref": f"{base}/product-live-smoke.json",
        "product_live_smoke_sha256": _digest("2"),
        "closure_review_ref": f"{base}/production-live-closure-review.json",
        "closure_review_sha256": _digest("3"),
        "validated_at": "2026-05-24T11:58:00Z",
        "artifact_refs": [],
        "open_blockers": [],
    }
    for evidence_class, spec in sorted(PRODUCTION_EVIDENCE_REQUIREMENTS.items()):
        payload["production_live_closure"]["artifact_refs"].append(
            {
                "evidence_class": evidence_class,
                "env_var": spec["env"],
                "artifact_ref": f"{base}/production/{evidence_class}.json",
                "artifact_sha256": _digest("4"),
                "review_ref": f"{base}/production/{evidence_class}-review.json",
                "review_sha256": _digest("5"),
                "collected_at": "2026-05-24T11:30:00Z",
            }
        )
    payload["manual_review_closure"] = {
        "status": "manual_review_closure_refs_supplied",
        "artifact_ref": f"{base}/manual-review-artifact.json",
        "artifact_sha256": _digest("6"),
        "review_record_ref": f"{base}/manual-review-record.json",
        "review_record_sha256": _digest("7"),
        "reviewer_id": reviewer_id,
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": f"{base}/reviewer-identity.json",
        "reviewer_identity_sha256": _digest("8"),
        "reviewer_authority_ref": f"{base}/reviewer-authority.json",
        "reviewer_authority_sha256": _digest("9"),
        "reviewer_independence_ref": f"{base}/reviewer-independence.json",
        "reviewer_independence_sha256": _digest("a"),
        "reviewer_separation_ref": f"{base}/reviewer-separation.json",
        "reviewer_separation_sha256": _digest("b"),
        "reviewer_role": "independent PHASE-30 closure reviewer",
        "authority_scope": "PHASE-30 strict production/live manual review closure",
        "separation_method": "external-reviewer",
        "independent_manual_reviewed": True,
        "same_agent_review": False,
        "reviewed_at": "2026-05-24T12:00:00Z",
        "decision_ref": f"{base}/manual-review-decision.json",
        "decision_sha256": _digest("c"),
        "decision_claims_official_bhs": False,
        "decision_claims_claimable_100": False,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "aggregate_ledger_refs_supplied",
        "aggregate_breakdown_ref": f"{base}/aggregate-breakdown.json",
        "aggregate_breakdown_sha256": _digest("d"),
        "aggregate_recompute_ref": f"{base}/aggregate-recompute.txt",
        "aggregate_recompute_sha256": _digest("e"),
        "bhs_ledger_ref": f"{base}/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("f"),
        "ledger_integrity_ref": f"{base}/ledger-integrity.json",
        "ledger_integrity_sha256": _digest("1"),
        "ledger_review_ref": f"{base}/ledger-review.json",
        "ledger_review_sha256": _digest("2"),
        "reviewed_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "aggregate_official_bhs_score": 0,
        "aggregate_claimable_100": False,
    }
    payload["pr_check_refs"] = {
        "status": "pr_check_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/30",
        "branch_ref": "refs/heads/codex/phase30-current-head-closure",
        "hosted_ci_check_ref": f"{base}/hosted-ci-checks.json",
        "hosted_ci_check_sha256": _digest("3"),
        "check_suite_ref": f"{base}/check-suite.json",
        "check_suite_sha256": _digest("4"),
        "strict_bhk_gate_ref": f"{base}/strict-bhk-gate-check.json",
        "strict_bhk_gate_sha256": _digest("5"),
        "review_ref": f"{base}/pr-check-review.json",
        "review_sha256": _digest("6"),
        "reviewed_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "checked_at": "2026-05-24T12:00:00Z",
    }
    payload["closure_decision"] = {
        "status": "closure_decision_refs_supplied",
        "blocker_inventory_ref": f"{base}/blocker-inventory.json",
        "blocker_inventory_sha256": _digest("7"),
        "closure_evidence_ref": f"{base}/closure-evidence.json",
        "closure_evidence_sha256": _digest("8"),
        "closure_review_ref": f"{base}/closure-review.json",
        "closure_review_sha256": _digest("9"),
        "open_blockers": [],
        "accepted_unresolved_blockers": [],
        "decided_at": "2026-05-24T12:00:00Z",
        "guardrails": {
            "official_bhs_score": 0,
            "production_live_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "production_complete": False,
            "helper_claims_strict_bhs_run": False,
            "helper_claims_production_live_evidence": False,
            "helper_claims_manual_review": False,
            "local_shape_validation_only": True,
            "local_shape_validation_can_raise_official_bhs": False,
            "no_scorecard_update": True,
            "no_aggregate_update": True,
            "no_ledger_update": True,
        },
    }
    payload["redaction_scan"] = {
        "status": "redaction_scan_refs_supplied",
        "scan_ref": f"{base}/redaction-scan.json",
        "scan_sha256": _digest("a"),
        "scan_completed_at": "2026-05-24T12:00:00Z",
        "findings": [],
        "redacted_values_only": True,
    }
    payload["remaining_blockers"] = [
        "external authentication is still required before any official score movement",
        "parent integration must update scorecard, aggregate, and ledger outside this helper",
    ]
    return payload


def _digest(char: str) -> str:
    return char * 64
