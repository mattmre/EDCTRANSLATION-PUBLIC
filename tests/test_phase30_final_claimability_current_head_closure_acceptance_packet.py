from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_final_claimability_current_head_closure_acceptance_packet import (
    CURRENT_PHASE30_SCORE_CONTEXT,
    CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
    CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_BLOCKER_IDS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_final_claimability_current_head_closure_acceptance_packet_template,
    phase30_final_claimability_current_head_closure_acceptance_packet_blockers,
    phase30_final_claimability_current_head_closure_acceptance_packet_contract,
    phase30_final_claimability_current_head_closure_acceptance_packet_summary,
    validate_phase30_final_claimability_current_head_closure_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-final-claimability-current-head-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"
NOW = datetime(2026, 5, 24, 12, 0, 0, tzinfo=UTC)


def test_phase30_final_claimability_current_head_contract_is_fail_closed() -> None:
    contract = (
        phase30_final_claimability_current_head_closure_acceptance_packet_contract()
    )

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_phase30_score_context"] == CURRENT_PHASE30_SCORE_CONTEXT
    assert contract["current_product_e2e_score_context"] == (
        CURRENT_PRODUCT_E2E_SCORE_CONTEXT
    )
    assert contract["current_production_live_score_context"] == (
        CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT
    )
    assert contract["required_blocker_ids"] == list(REQUIRED_BLOCKER_IDS)
    assert contract["required_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["requires_current_head_binding"] is True
    assert contract["requires_valid_independent_manual_reviewed_score_artifact"] is True
    assert contract["requires_strict_claimable_bhs_run"] is True
    assert contract["requires_product_live_smoke"] is True
    assert contract["requires_production_live_artifacts"] is True
    assert contract["requires_external_reviewer_authority_and_separation"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_retention_source_tier_refs"] is True
    assert (
        contract["requires_externally_accepted_blocker_closure_for_every_blocker"]
        is True
    )
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["rejects_bhs_100_overclaims"] is True
    assert contract["official_bhs_without_external_authentication"] == 0
    assert contract["claimable_100_without_external_authentication"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_final_claimability_current_head_closure_acceptance_packet_blockers()
    )


def test_phase30_final_claimability_current_head_template_is_non_evidence() -> None:
    result = (
        load_phase30_final_claimability_current_head_closure_acceptance_packet_template(
            TEMPLATE
        )
    )

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_final_closure_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["production_live_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_final_claimability_current_head_accepts_complete_refs() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = (
        phase30_final_claimability_current_head_closure_acceptance_packet_summary(
            packet,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
            implementer_id=IMPLEMENTER_ID,
            current_time=NOW,
        )
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_final_closure_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["accepted_blocker_ids"] == sorted(REQUIRED_BLOCKER_IDS)
    assert result["missing_blocker_ids"] == []
    assert result["official_bhs_score"] == 0
    assert result["production_live_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "final_claimability_current_head_closure_refs_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase30_final_claimability_current_head_rejects_stale_head_range_and_data() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["strict_claimable_bhs_run"]["current_head_sha"] = stale_sha
    packet["strict_claimable_bhs_run"]["reviewed_commit_range"] = stale_range
    packet["manual_reviewed_score_artifact"]["reviewed_at"] = (
        "2026-04-01T00:00:00Z"
    )
    packet["blocker_closure_acceptance"]["closure_refs"][0]["accepted_at"] = (
        "2026-04-01T00:00:00Z"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "strict_claimable_bhs_run.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert any(
        "manual_reviewed_score_artifact.reviewed_at is stale" in item
        for item in result["rejected"]
    )
    assert any(
        "blocker_closure_acceptance.closure_refs[0].accepted_at is stale" in item
        for item in result["rejected"]
    )


def test_phase30_final_claimability_current_head_rejects_missing_required_refs() -> None:
    packet = _valid_packet()
    del packet["strict_claimable_bhs_run"]["result_ref"]
    del packet["manual_reviewed_score_artifact"]["score_artifact_ref"]
    del packet["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del packet["pr_check_refs"]["hosted_ci_check_ref"]
    del packet["retention_source_tier_refs"]["source_tier_ref"]
    packet["production_live_artifacts"]["artifact_refs"] = [
        item
        for item in packet["production_live_artifacts"]["artifact_refs"]
        if item["evidence_class"] != "argocd-gitops"
    ]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "strict_claimable_bhs_run.result_ref" in result["missing"]
    assert "manual_reviewed_score_artifact.score_artifact_ref" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.hosted_ci_check_ref" in result["missing"]
    assert "retention_source_tier_refs.source_tier_ref" in result["missing"]
    assert "production_live_artifacts.artifact_refs.argocd-gitops" in (
        result["missing"]
    )


def test_phase30_final_claimability_current_head_rejects_placeholder_local_and_bad_digest() -> None:
    packet = _valid_packet()
    packet["strict_claimable_bhs_run"]["manifest_ref"] = "<path-to-manifest>"
    packet["product_live_smoke"]["smoke_artifact_ref"] = (
        "http://localhost:8080/live/smoke.json"
    )
    packet["production_live_artifacts"]["artifact_refs"][0]["artifact_ref"] = (
        "https://evidence.acme.invalid/phase30/dev/argocd.json"
    )
    packet["aggregate_ledger_refs"]["bhs_ledger_sha256"] = "bad-digest"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "strict_claimable_bhs_run.manifest_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert (
        "product_live_smoke.smoke_artifact_ref must reference a real current artifact"
        in result["rejected"]
    )
    assert any(
        "production_live_artifacts.artifact_refs[0].artifact_ref" in item
        and "must reference a real current artifact" in item
        for item in result["rejected"]
    )
    assert (
        "aggregate_ledger_refs.bhs_ledger_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )


def test_phase30_final_claimability_current_head_rejects_weak_review_separation() -> None:
    packet = _valid_packet()
    packet["manual_reviewed_score_artifact"]["reviewer_id"] = IMPLEMENTER_ID
    packet["manual_reviewed_score_artifact"]["candidate_implementer_id"] = (
        IMPLEMENTER_ID
    )
    packet["manual_reviewed_score_artifact"]["same_agent_review"] = True
    packet["external_reviewer_authority_separation"]["reviewer_id"] = IMPLEMENTER_ID
    packet["external_reviewer_authority_separation"]["separation_method"] = (
        "same-agent"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "manual_reviewed_score_artifact.reviewer_id must not match candidate_implementer_id"
        in result["rejected"]
    )
    assert (
        "manual_reviewed_score_artifact.reviewer_id must not match implementer_id"
        in result["rejected"]
    )
    assert "manual_reviewed_score_artifact.same_agent_review must be false" in (
        result["rejected"]
    )
    assert (
        "external_reviewer_authority_separation.reviewer_id must not match implementer_id"
        in result["rejected"]
    )
    assert any("separation_method must prove" in item for item in result["rejected"])


def test_phase30_final_claimability_current_head_rejects_blocker_closure_gaps() -> None:
    packet = _valid_packet()
    missing_blocker = REQUIRED_BLOCKER_IDS[0]
    packet["blocker_closure_acceptance"]["accepted_blocker_ids"].remove(
        missing_blocker
    )
    packet["blocker_closure_acceptance"]["unaccepted_blocker_ids"] = [
        missing_blocker
    ]
    packet["blocker_closure_acceptance"]["closure_refs"] = [
        item
        for item in packet["blocker_closure_acceptance"]["closure_refs"]
        if item["blocker_id"] != missing_blocker
    ]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert missing_blocker in result["missing_blocker_ids"]
    assert any("accepted_blocker_ids" in item for item in result["missing"])
    assert any("closure_refs" in item for item in result["missing"])
    assert (
        "blocker_closure_acceptance.unaccepted_blocker_ids must be empty"
        in result["rejected"]
    )


def test_phase30_final_claimability_current_head_rejects_overclaims() -> None:
    packet = _valid_packet()
    packet["strict_claimable_bhs_run"]["official_bhs_score"] = 100
    packet["strict_claimable_bhs_run"]["claimable_100"] = True
    packet["manual_reviewed_score_artifact"]["reviewed_official_bhs_score"] = 100
    packet["aggregate_ledger_refs"]["aggregate_official_bhs_score"] = 100
    packet["nonclaiming_guardrails"]["production_complete"] = True
    packet["nonclaiming_guardrails"]["claimable_bhs_100"] = True
    packet["strict_claimable_bhs_run"]["status"] = "approved"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "strict_claimable_bhs_run.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "strict_claimable_bhs_run.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "manual_reviewed_score_artifact.reviewed_official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "nonclaiming_guardrails.production_complete must be false" in (
        result["rejected"]
    )
    assert "nonclaiming_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert any("must not overclaim" in item for item in result["rejected"])
    assert any("must not claim approval" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_final_claimability_current_head_rejects_secret_like_data() -> None:
    packet = _valid_packet()
    packet["manual_reviewed_score_artifact"]["api_key"] = "redacted"
    packet["pr_check_refs"]["review_note"] = "Bearer REDACTEDTOKEN12345"
    packet["redaction_secret_scan"]["secret_like_findings"] = 1

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "manual_reviewed_score_artifact.api_key must not appear" in item
        for item in result["rejected"]
    )
    assert any(
        "pr_check_refs.review_note must not contain secret-like values" in item
        for item in result["rejected"]
    )
    assert "redaction_secret_scan.secret_like_findings must be 0" in (
        result["rejected"]
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(packet: dict) -> dict:
    return validate_phase30_final_claimability_current_head_closure_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        current_time=NOW,
    )


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase30/final-claimability"
    reviewer_id = "external-reviewer-phase30-final-001"

    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_shape_only_not_official"
    payload["template_notice"] = (
        "This packet supplies local refs only and cannot raise official BHS "
        "or claim production completion."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-25-26-27-30-32",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_binding_refs_supplied",
    }
    payload["strict_claimable_bhs_run"] = {
        "status": "strict_claimable_bhs_run_refs_supplied",
        "runner": "bhs-run",
        "strict_mode": True,
        "claimability_gate": True,
        "current": True,
        "manifest_ref": f"{base}/strict-claimability-bhs-run-manifest.json",
        "manifest_sha256": _digest("a"),
        "result_ref": f"{base}/strict-claimability-bhs-run-result.json",
        "result_sha256": _digest("b"),
        "command_ref": f"{base}/strict-claimability-bhs-run-command.txt",
        "command_sha256": _digest("c"),
        "strict_gate_ref": f"{base}/strict-bhk-claimability-gate.json",
        "strict_gate_sha256": _digest("d"),
        "blockers_ref": f"{base}/strict-claimability-blockers.json",
        "blockers_sha256": _digest("e"),
        "manifest_review_ref": f"{base}/strict-claimability-manifest-review.json",
        "manifest_review_sha256": _digest("f"),
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "run_started_at": "2026-05-24T11:30:00Z",
        "run_completed_at": "2026-05-24T11:40:00Z",
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_bhs_score": CURRENT_PHASE30_SCORE_CONTEXT,
        "product_e2e_score": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "production_live_score": CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
        "blocker_count": len(REQUIRED_BLOCKER_IDS),
        "blocker_ids": list(REQUIRED_BLOCKER_IDS),
    }
    payload["manual_reviewed_score_artifact"] = {
        "status": "manual_reviewed_score_refs_supplied",
        "score_artifact_ref": f"{base}/manual-reviewed-score-artifact.json",
        "score_artifact_sha256": _digest("1"),
        "reviewed_score_ref": f"{base}/manual-reviewed-score.json",
        "reviewed_score_sha256": _digest("2"),
        "review_record_ref": f"{base}/manual-review-record.json",
        "review_record_sha256": _digest("3"),
        "manual_review_transcript_ref": f"{base}/manual-review-transcript.txt",
        "manual_review_transcript_sha256": _digest("4"),
        "reviewer_id": reviewer_id,
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": f"{base}/reviewer-identity.json",
        "reviewer_identity_sha256": _digest("5"),
        "reviewer_authority_ref": f"{base}/reviewer-authority.json",
        "reviewer_authority_sha256": _digest("6"),
        "reviewer_independence_ref": f"{base}/reviewer-independence.json",
        "reviewer_independence_sha256": _digest("7"),
        "reviewer_separation_ref": f"{base}/reviewer-separation.json",
        "reviewer_separation_sha256": _digest("8"),
        "score_artifact_current_head_sha": HEAD_SHA,
        "score_artifact_reviewed_commit_range": COMMIT_RANGE,
        "independent_manual_reviewed": True,
        "same_agent_review": False,
        "reviewed_official_bhs_score": 0,
        "reviewed_claimable_100": False,
        "reviewed_at": "2026-05-24T12:00:00Z",
        "decision_claims_official_bhs": False,
        "decision_claims_claimable_100": False,
    }
    payload["product_live_smoke"] = _ref_section(
        "product_live_smoke_refs_supplied",
        {
            "smoke_artifact_ref": f"{base}/product-live-smoke.json",
            "command_transcript_ref": f"{base}/product-live-smoke-command.txt",
            "request_response_transcript_ref": f"{base}/product-live-smoke-rr.txt",
            "environment_ref": f"{base}/product-live-smoke-environment.json",
            "deployment_ref": f"{base}/product-live-smoke-deployment.json",
            "rollback_ref": f"{base}/product-live-smoke-rollback.json",
            "review_ref": f"{base}/product-live-smoke-review.json",
        },
        {
            "provider_id": "approved-live-provider",
            "approved_live_environment": True,
            "mock_provider": False,
            "smoke_passed": True,
            "reviewed_at": "2026-05-24T11:50:00Z",
        },
    )
    payload["production_live_artifacts"] = {
        "status": "production_live_artifacts_refs_supplied",
        "matrix_ref": f"{base}/production-live-artifact-matrix.json",
        "matrix_sha256": _digest("9"),
        "environment_ref": f"{base}/production-live-environment.json",
        "environment_sha256": _digest("a"),
        "artifact_refs": [],
    }
    for evidence_class, spec in sorted(PRODUCTION_EVIDENCE_REQUIREMENTS.items()):
        payload["production_live_artifacts"]["artifact_refs"].append(
            {
                "evidence_class": evidence_class,
                "env_var": spec["env"],
                "artifact_kind": spec["kind"],
                "artifact_ref": f"{base}/production/{evidence_class}.json",
                "artifact_sha256": _digest("b"),
                "review_ref": f"{base}/production/{evidence_class}-review.json",
                "review_sha256": _digest("c"),
                "collected_at": "2026-05-24T11:45:00Z",
                "source_tier": "production",
            }
        )
    payload["external_reviewer_authority_separation"] = _ref_section(
        "external_reviewer_authority_refs_supplied",
        {
            "identity_ref": f"{base}/external-reviewer-identity.json",
            "authority_ref": f"{base}/external-reviewer-authority.json",
            "authority_scope_ref": f"{base}/external-reviewer-scope.json",
            "independence_ref": f"{base}/external-reviewer-independence.json",
            "separation_ref": f"{base}/external-reviewer-separation.json",
            "acceptance_decision_ref": f"{base}/external-reviewer-decision.json",
        },
        {
            "reviewer_id": reviewer_id,
            "candidate_implementer_id": IMPLEMENTER_ID,
            "reviewer_organization": "Independent Review Board",
            "separation_method": "external-reviewer",
            "decision_timestamp": "2026-05-24T12:00:00Z",
            "decision_claims_official_bhs": False,
            "decision_claims_claimable_100": False,
        },
    )
    payload["aggregate_ledger_refs"] = _ref_section(
        "aggregate_ledger_refs_supplied",
        {
            "aggregate_breakdown_ref": f"{base}/aggregate-breakdown.json",
            "aggregate_recompute_ref": f"{base}/aggregate-recompute.txt",
            "aggregate_review_ref": f"{base}/aggregate-review.json",
            "bhs_ledger_ref": f"{base}/bhs-ledger.jsonl",
            "ledger_integrity_ref": f"{base}/ledger-integrity.json",
            "ledger_review_ref": f"{base}/ledger-review.json",
        },
        {
            "reviewed_head_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "generated_at": "2026-05-24T12:00:00Z",
            "aggregate_official_bhs_score": 0,
            "aggregate_claimable_100": False,
        },
    )
    payload["pr_check_refs"] = _ref_section(
        "pr_check_refs_supplied",
        {
            "hosted_ci_check_ref": f"{base}/hosted-ci-checks.json",
            "check_suite_ref": f"{base}/check-suite.json",
            "strict_bhk_gate_ref": f"{base}/strict-bhk-gate-check.json",
            "pr_body_ref": f"{base}/pr-body-validation.json",
            "review_ref": f"{base}/pr-check-review.json",
        },
        {
            "pr_ref": "https://github.com/acme/edc-translation/pull/30",
            "branch_ref": "refs/heads/codex/bhs-lowest-25-26-27-30-32",
            "reviewed_head_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "checked_at": "2026-05-24T12:00:00Z",
        },
    )
    payload["retention_source_tier_refs"] = _ref_section(
        "retention_source_tier_refs_supplied",
        {
            "retention_policy_ref": f"{base}/retention-policy.json",
            "source_tier_ref": f"{base}/source-tier.json",
            "source_tier_backing_ref": f"{base}/source-tier-backing.json",
            "evidence_retention_manifest_ref": f"{base}/evidence-retention.json",
            "research_source_ledger_ref": f"{base}/research-source-ledger.jsonl",
            "review_ref": f"{base}/retention-source-tier-review.json",
        },
        {"reviewed_at": "2026-05-24T12:00:00Z"},
    )
    payload["blocker_closure_acceptance"] = _ref_section(
        "blocker_closure_acceptance_refs_supplied",
        {
            "blocker_inventory_ref": f"{base}/blocker-inventory.json",
            "closure_acceptance_matrix_ref": f"{base}/blocker-closure-matrix.json",
            "external_closure_review_ref": f"{base}/blocker-closure-review.json",
            "still_open_blockers_ref": f"{base}/still-open-blockers.json",
        },
        {
            "accepted_blocker_ids": list(REQUIRED_BLOCKER_IDS),
            "unaccepted_blocker_ids": [],
            "closure_refs": [],
        },
    )
    for index, blocker_id in enumerate(REQUIRED_BLOCKER_IDS, start=1):
        ref_slug = f"blocker-{index:02d}"
        payload["blocker_closure_acceptance"]["closure_refs"].append(
            {
                "blocker_id": blocker_id,
                "blocker_ref": f"{base}/blockers/{ref_slug}.json",
                "blocker_sha256": _digest("d"),
                "closure_evidence_ref": f"{base}/blockers/{ref_slug}-closure.json",
                "closure_evidence_sha256": _digest("e"),
                "external_acceptance_ref": (
                    f"{base}/blockers/{ref_slug}-external-acceptance.json"
                ),
                "external_acceptance_sha256": _digest("f"),
                "external_review_ref": f"{base}/blockers/{ref_slug}-review.json",
                "external_review_sha256": _digest("1"),
                "accepted_by_reviewer_id": reviewer_id,
                "accepted_at": "2026-05-24T12:00:00Z",
                "decision_claims_official_bhs": False,
                "decision_claims_claimable_100": False,
            }
        )
    payload["command_transcripts"] = _ref_section(
        "command_transcripts_supplied",
        {
            "strict_claimable_bhs_run_command_ref": f"{base}/commands/strict-bhs-run.txt",
            "manual_review_score_validation_command_ref": (
                f"{base}/commands/manual-score-validation.txt"
            ),
            "product_live_smoke_validation_command_ref": (
                f"{base}/commands/product-live-smoke-validation.txt"
            ),
            "production_live_artifact_validation_command_ref": (
                f"{base}/commands/production-live-validation.txt"
            ),
            "aggregate_ledger_validation_command_ref": (
                f"{base}/commands/aggregate-ledger-validation.txt"
            ),
            "pr_check_validation_command_ref": f"{base}/commands/pr-check-validation.txt",
            "retention_source_tier_validation_command_ref": (
                f"{base}/commands/retention-validation.txt"
            ),
            "blocker_closure_validation_command_ref": (
                f"{base}/commands/blocker-closure-validation.txt"
            ),
            "redaction_scan_command_ref": f"{base}/commands/redaction-scan.txt",
        },
    )
    payload["digest_coverage"] = {
        "status": "digest_coverage_supplied",
        "algorithm": "sha256",
        "digest_manifest_ref": f"{base}/digest-coverage.json",
        "digest_manifest_sha256": _digest("2"),
        "covered_ref_count": 128,
        "required_digest_fields": [
            "strict_claimable_bhs_run.result_sha256",
            "manual_reviewed_score_artifact.score_artifact_sha256",
            "product_live_smoke.smoke_artifact_sha256",
            "redaction_secret_scan.scan_sha256",
        ],
        "missing_digest_fields": [],
        "all_required_refs_covered": True,
    }
    payload["redaction_secret_scan"] = _ref_section(
        "redaction_secret_scan_refs_supplied",
        {
            "scan_ref": f"{base}/redaction-secret-scan.json",
            "scan_scope_ref": f"{base}/redaction-secret-scan-scope.json",
            "finding_summary_ref": f"{base}/redaction-secret-findings.json",
            "review_ref": f"{base}/redaction-secret-review.json",
        },
        {
            "scan_completed_at": "2026-05-24T12:00:00Z",
            "high_findings": 0,
            "restricted_pattern_findings": 0,
            "secret_like_findings": 0,
            "unredacted_final_artifacts": [],
        },
    )
    payload["nonclaiming_guardrails"] = {
        "official_bhs_score": 0,
        "production_live_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_complete": False,
        "helper_claims_strict_claimable_bhs_run": False,
        "helper_claims_manual_reviewed_score": False,
        "helper_claims_product_live_smoke": False,
        "helper_claims_production_live_artifacts": False,
        "helper_claims_external_reviewer_acceptance": False,
        "helper_claims_aggregate_ledger": False,
        "helper_claims_pr_checks": False,
        "helper_claims_retention_source_tier": False,
        "helper_claims_blocker_closure": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "no_scorecard_update": True,
        "no_aggregate_update": True,
        "no_ledger_update": True,
        "no_pr_body_update": True,
        "template_is_not_evidence": True,
        "synthetic_packet_only": True,
    }
    payload["remaining_blockers"] = [
        "external authentication remains required before official score movement",
        "external manual review and production/live proof remain outside this helper",
    ]
    return payload


def _ref_section(
    status: str,
    refs: dict[str, str],
    extra: dict | None = None,
) -> dict:
    section: dict = {"status": status}
    for index, (field, ref) in enumerate(refs.items(), start=1):
        section[field] = ref
        if field.endswith("_ref"):
            section[f"{field[:-4]}_sha256"] = _digest(hex(index % 16)[2:])
    if extra:
        section.update(extra)
    return section


def _digest(char: str) -> str:
    return char * 64
