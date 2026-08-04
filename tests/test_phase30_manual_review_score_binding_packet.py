from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_manual_review_score_binding_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
    CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_manual_review_score_binding_packet_template,
    phase30_manual_review_score_binding_packet_blockers,
    phase30_manual_review_score_binding_packet_contract,
    phase30_manual_review_score_binding_packet_summary,
    validate_phase30_manual_review_score_binding_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-manual-review-score-binding-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"


def test_phase30_manual_review_score_binding_contract_is_fail_closed() -> None:
    contract = phase30_manual_review_score_binding_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_local_bhs_score_context"] == CURRENT_LOCAL_BHS_SCORE_CONTEXT
    assert contract["requires_strict_bhs_run_manifest_refs"] is True
    assert contract["requires_lane_score_binding"] is True
    assert contract["requires_reviewer_identity_authority_separation_refs"] is True
    assert contract["requires_disproof_and_blocker_inventory_refs"] is True
    assert contract["requires_production_live_artifact_bundle_refs"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_same_agent_self_review"] is True
    assert contract["rejects_lane_score_mismatches"] is True
    assert contract["rejects_secret_like_keys"] is True
    assert contract["official_bhs_without_real_independent_manual_review"] == 0
    assert contract["claimable_100_without_real_production_live_evidence"] is False
    assert contract["local_review_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_manual_review_score_binding_packet_blockers()
    )


def test_phase30_manual_review_score_binding_template_file_is_non_evidence() -> None:
    result = load_phase30_manual_review_score_binding_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_review_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_manual_review_score_binding_accepts_valid_local_packet() -> None:
    packet = _valid_local_packet()
    result = _validate(packet)
    summary = phase30_manual_review_score_binding_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_review_refs_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_review_can_raise_official_bhs"] is False
    assert result["manifest_official_score"] == 0
    assert result["manifest_claimable_100"] is False
    assert result["local_score"] == CURRENT_LOCAL_BHS_SCORE_CONTEXT
    assert result["product_e2e_score"] == CURRENT_PRODUCT_E2E_SCORE_CONTEXT
    assert result["production_live_score"] == CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT
    assert result["strict_bhs_run_manifest_ref"] == (
        "https://evidence.acme.invalid/phase30/score-binding/bhs-run-manifest.json"
    )
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "local_review_packet_valid"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_missing_manual_review_authority_separation_refs() -> None:
    packet = _valid_local_packet()
    del packet["manual_reviewed_score_artifact_refs"]["artifact_ref"]
    del packet["reviewer_identity_authority_separation_refs"]["authority_ref"]
    del packet["reviewer_identity_authority_separation_refs"]["separation_ref"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "manual_reviewed_score_artifact_refs.artifact_ref" in result["missing"]
    assert (
        "reviewer_identity_authority_separation_refs.authority_ref"
        in result["missing"]
    )
    assert (
        "reviewer_identity_authority_separation_refs.separation_ref"
        in result["missing"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_same_agent_review() -> None:
    packet = _valid_local_packet()
    packet["reviewer_identity_authority_separation_refs"]["reviewer_id"] = IMPLEMENTER_ID
    packet["manual_reviewed_score_artifact_refs"]["reviewer_id"] = IMPLEMENTER_ID
    packet["reviewer_identity_authority_separation_refs"]["separation"] = "self-review"
    packet["reviewer_identity_authority_separation_refs"]["same_agent_review"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "reviewer_identity_authority_separation_refs.reviewer_id must not match candidate_implementer_id"
        in result["rejected"]
    )
    assert (
        "reviewer_identity_authority_separation_refs.reviewer_id must not match implementer_id"
        in result["rejected"]
    )
    assert any("separation must prove independent" in item for item in result["rejected"])
    assert (
        "reviewer_identity_authority_separation_refs.same_agent_review must be false"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_lane_score_mismatch() -> None:
    packet = _valid_local_packet()
    packet["lane_score_binding"]["local_score"] = CURRENT_LOCAL_BHS_SCORE_CONTEXT - 1

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "lane_score_binding.local_score must match strict bhs-run manifest" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_template_as_evidence() -> None:
    result = _validate(_template_payload())

    assert result["packet_shape_valid"] is False
    assert "manual review score-binding packet template must not be used as evidence" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_fake_claimable_language() -> None:
    packet = _valid_local_packet()
    packet["nonclaimable_guardrails"]["claimable_100"] = True
    packet["disproof_blocker_inventory_refs"]["review_statement"] = (
        "approved score100 claimable"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "nonclaimable_guardrails.claimable_100 must be false" in result["rejected"]
    assert any("claimable_100 must not be true" in item for item in result["rejected"])
    assert any("review_statement must not contain fake" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_local_only_production_proof() -> None:
    packet = _valid_local_packet()
    packet["production_live_artifact_bundle_refs"]["bundle_ref"] = (
        "http://localhost:8080/dev/prod-bundle.json"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "production_live_artifact_bundle_refs.bundle_ref must not reference local"
        in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_stale_commit_or_range() -> None:
    packet = _valid_local_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["strict_bhs_run_manifest_refs"]["current_head_sha"] = stale_sha
    packet["strict_bhs_run_manifest_refs"]["reviewed_commit_range"] = stale_range
    packet["reviewed_commit_range_refs"]["current_head_sha"] = stale_sha
    packet["reviewed_commit_range_refs"]["reviewed_commit_range"] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "strict_bhs_run_manifest_refs.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "reviewed_commit_range_refs.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_missing_blocker_disproof_refs() -> None:
    packet = _valid_local_packet()
    del packet["disproof_blocker_inventory_refs"]["disproof_attempt_ref"]
    del packet["disproof_blocker_inventory_refs"]["blocker_inventory_ref"]
    packet["disproof_blocker_inventory_refs"]["open_blockers"] = []

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "disproof_blocker_inventory_refs.disproof_attempt_ref" in result["missing"]
    assert "disproof_blocker_inventory_refs.blocker_inventory_ref" in result["missing"]
    assert (
        "disproof_blocker_inventory_refs.open_blockers must list remaining blockers"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_bad_digest() -> None:
    packet = _valid_local_packet()
    packet["strict_bhs_run_manifest_refs"]["manifest_sha256"] = "not-a-digest"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "strict_bhs_run_manifest_refs.manifest_sha256 must be a 64-character hex SHA-256"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_manual_review_score_binding_rejects_secret_like_keys() -> None:
    packet = _valid_local_packet()
    packet["pr_check_refs"]["api_key"] = "redacted"
    packet["reviewer_identity_authority_separation_refs"]["authorization_header"] = (
        "redacted"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("pr_check_refs.api_key must not appear" in item for item in result["rejected"])
    assert any(
        "reviewer_identity_authority_separation_refs.authorization_header must not appear"
        in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(packet: dict) -> dict:
    return validate_phase30_manual_review_score_binding_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _valid_local_packet() -> dict:
    payload = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase30/score-binding"
    manifest_ref = f"{base}/bhs-run-manifest.json"
    manifest_digest = _digest("a")
    reviewer_id = "external-reviewer-phase30-score-binding-001"
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_review_only_not_official"
    payload["template_notice"] = (
        "This packet supplies local score-binding refs only and cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-19-20-33-42",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_head_range_bound",
    }
    payload["strict_bhs_run_manifest_refs"] = {
        "status": "strict_run_refs_supplied",
        "runner": "bhs-run",
        "strict_mode": True,
        "current": True,
        "manifest_ref": manifest_ref,
        "manifest_sha256": manifest_digest,
        "manifest_generated_at": "2026-05-24T12:01:00Z",
        "command_ref": f"{base}/bhs-run-command.txt",
        "command_sha256": _digest("b"),
        "manifest_review_ref": f"{base}/bhs-run-manifest-review.json",
        "manifest_review_sha256": _digest("c"),
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "claimable_100": False,
        "official_score": 0,
        "local_score": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "product_e2e_score": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "production_live_score": CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
        "blocker_count": 3,
        "blockers_ref": f"{base}/bhs-run-blockers.json",
        "blockers_ref_sha256": _digest("d"),
        "blockers": [
            "external production/live proof missing",
            "independent manual review proof missing",
            "blocker closure proof missing",
        ],
    }
    payload["lane_score_binding"] = {
        "status": "lane_scores_bound",
        "manifest_ref": manifest_ref,
        "manifest_sha256": manifest_digest,
        "official_score": 0,
        "claimable_100": False,
        "local_score": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "local_score_ref": f"{base}/repo-lane-score.json",
        "local_score_sha256": _digest("e"),
        "product_e2e_score": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "product_e2e_score_ref": f"{base}/product-e2e-score.json",
        "product_e2e_score_sha256": _digest("f"),
        "production_live_score": CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
        "production_live_score_ref": f"{base}/production-live-score.json",
        "production_live_score_sha256": _digest("1"),
        "binding_review_ref": f"{base}/lane-score-binding-review.json",
        "binding_review_sha256": _digest("2"),
    }
    payload["manual_reviewed_score_artifact_refs"] = {
        "status": "manual_review_refs_supplied",
        "artifact_ref": f"{base}/manual-reviewed-score-artifact.json",
        "artifact_sha256": _digest("3"),
        "reviewed_score_ref": f"{base}/reviewed-score.json",
        "reviewed_score_sha256": _digest("4"),
        "score_artifact_review_ref": f"{base}/score-artifact-review.json",
        "score_artifact_review_sha256": _digest("5"),
        "manual_review_transcript_ref": f"{base}/manual-review-transcript.txt",
        "manual_review_transcript_sha256": _digest("6"),
        "reviewer_id": reviewer_id,
        "reviewer_identity_ref": f"{base}/reviewer-identity.json",
        "reviewer_identity_sha256": _digest("7"),
        "reviewer_authority_ref": f"{base}/reviewer-authority.json",
        "reviewer_authority_sha256": _digest("8"),
        "reviewer_separation_ref": f"{base}/reviewer-separation.json",
        "reviewer_separation_sha256": _digest("9"),
        "reviewer_independence_ref": f"{base}/reviewer-independence.json",
        "reviewer_independence_sha256": _digest("a"),
        "independent_manual_reviewed": True,
    }
    payload["reviewer_identity_authority_separation_refs"] = {
        "status": "reviewer_identity_authority_separation_refs_supplied",
        "reviewer_id": reviewer_id,
        "reviewer_name": "External Score Reviewer",
        "reviewer_organization": "Independent Review Board",
        "reviewer_role": "manual score-binding reviewer",
        "identity_ref": f"{base}/reviewer-identity.json",
        "identity_sha256": _digest("b"),
        "authority_ref": f"{base}/reviewer-authority.json",
        "authority_sha256": _digest("c"),
        "authority_scope_ref": f"{base}/reviewer-authority-scope.json",
        "authority_scope_sha256": _digest("d"),
        "independence_ref": f"{base}/reviewer-independence.json",
        "independence_sha256": _digest("e"),
        "separation": "external-review-board",
        "separation_ref": f"{base}/reviewer-separation.json",
        "separation_sha256": _digest("f"),
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_is_independent": True,
        "reviewer_is_candidate_implementer": False,
        "same_agent_review": False,
    }
    payload["reviewed_commit_range_refs"] = {
        "status": "reviewed_commit_range_refs_supplied",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "current_head_ref": f"{base}/current-head.json",
        "current_head_sha256": _digest("1"),
        "reviewed_range_ref": f"{base}/reviewed-range.json",
        "reviewed_range_sha256": _digest("2"),
        "range_diff_ref": f"{base}/reviewed-range.diff",
        "range_diff_sha256": _digest("3"),
        "range_review_ref": f"{base}/range-review.json",
        "range_review_sha256": _digest("4"),
    }
    payload["score_rationale_refs"] = {
        "status": "score_rationale_refs_supplied",
        "local_score_rationale_ref": f"{base}/local-score-rationale.json",
        "local_score_rationale_sha256": _digest("5"),
        "product_e2e_score_rationale_ref": f"{base}/product-e2e-score-rationale.json",
        "product_e2e_score_rationale_sha256": _digest("6"),
        "production_live_score_rationale_ref": f"{base}/production-live-score-rationale.json",
        "production_live_score_rationale_sha256": _digest("7"),
        "blocker_rationale_ref": f"{base}/blocker-rationale.json",
        "blocker_rationale_sha256": _digest("8"),
        "nonclaimable_rationale_ref": f"{base}/nonclaim-rationale.json",
        "nonclaimable_rationale_sha256": _digest("9"),
        "score_review_ref": f"{base}/score-review.json",
        "score_review_sha256": _digest("a"),
        "rationale_statement": "Scores are bound to the strict run and blockers remain open.",
    }
    payload["disproof_blocker_inventory_refs"] = {
        "status": "blocker_disproof_refs_supplied",
        "disproof_attempt_ref": f"{base}/disproof-attempt.json",
        "disproof_attempt_sha256": _digest("b"),
        "disproof_result_ref": f"{base}/disproof-result.json",
        "disproof_result_sha256": _digest("c"),
        "blocker_inventory_ref": f"{base}/blocker-inventory.json",
        "blocker_inventory_sha256": _digest("d"),
        "open_blockers_ref": f"{base}/open-blockers.json",
        "open_blockers_sha256": _digest("e"),
        "blocker_closure_plan_ref": f"{base}/blocker-closure-plan.json",
        "blocker_closure_plan_sha256": _digest("f"),
        "blocker_review_ref": f"{base}/blocker-review.json",
        "blocker_review_sha256": _digest("1"),
        "unresolved_blockers_ref": f"{base}/unresolved-blockers.json",
        "unresolved_blockers_sha256": _digest("2"),
        "disproof_outcome": "failed_to_disprove_remaining_blockers",
        "open_blockers": [
            "real production/live artifacts are not authenticated",
            "manual review acceptance is not externally proven",
        ],
        "unresolved_blockers": [
            "official BHS remains nonclaiming",
        ],
    }
    payload["production_live_artifact_bundle_refs"] = {
        "status": "production_live_refs_supplied",
        "bundle_ref": f"{base}/production-live-bundle.json",
        "bundle_sha256": _digest("3"),
        "environment_ref": f"{base}/production-environment.json",
        "environment_sha256": _digest("4"),
        "evidence_manifest_ref": f"{base}/production-evidence-manifest.json",
        "evidence_manifest_sha256": _digest("5"),
        "product_e2e_artifact_ref": f"{base}/product-e2e-artifact.json",
        "product_e2e_artifact_sha256": _digest("6"),
        "production_live_artifact_refs": [],
    }
    for evidence_class, spec in sorted(PRODUCTION_EVIDENCE_REQUIREMENTS.items()):
        payload["production_live_artifact_bundle_refs"][
            "production_live_artifact_refs"
        ].append(
            {
                "evidence_class": evidence_class,
                "env_var": spec["env"],
                "artifact_kind": spec["kind"],
                "artifact_ref": f"{base}/production/{evidence_class}.json",
                "artifact_sha256": _digest("7"),
                "review_ref": f"{base}/production/{evidence_class}-review.json",
                "review_sha256": _digest("8"),
            }
        )
    payload["aggregate_ledger_refs"] = {
        "status": "aggregate_ledger_refs_supplied",
        "aggregate_breakdown_ref": f"{base}/aggregate-breakdown.json",
        "aggregate_breakdown_sha256": _digest("9"),
        "aggregate_review_ref": f"{base}/aggregate-review.json",
        "aggregate_review_sha256": _digest("a"),
        "bhs_ledger_ref": f"{base}/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("b"),
        "ledger_integrity_ref": f"{base}/ledger-integrity.json",
        "ledger_integrity_sha256": _digest("c"),
        "ledger_review_ref": f"{base}/ledger-review.json",
        "ledger_review_sha256": _digest("d"),
        "score_movement_ref": f"{base}/score-movement.json",
        "score_movement_sha256": _digest("e"),
        "recompute_transcript_ref": f"{base}/aggregate-recompute.txt",
        "recompute_transcript_sha256": _digest("f"),
        "aggregate_official_score": 0,
        "aggregate_claimable_100": False,
    }
    payload["pr_check_refs"] = {
        "status": "pr_check_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/30",
        "branch_ref": "refs/heads/codex/bhs-lowest-30-19-20-33-42",
        "hosted_ci_check_ref": f"{base}/hosted-ci-checks.json",
        "hosted_ci_check_sha256": _digest("1"),
        "check_suite_ref": f"{base}/check-suite.json",
        "check_suite_sha256": _digest("2"),
        "pr_body_ref": f"{base}/pr-body-validation.json",
        "pr_body_sha256": _digest("3"),
        "strict_bhk_gate_ref": f"{base}/strict-bhk-gate.json",
        "strict_bhk_gate_sha256": _digest("4"),
        "review_ref": f"{base}/pr-check-review.json",
        "review_sha256": _digest("5"),
    }
    payload["retention_source_tier_refs"] = {
        "status": "retention_refs_supplied",
        "retention_policy_ref": f"{base}/retention-policy.json",
        "retention_policy_sha256": _digest("6"),
        "source_tier_ref": f"{base}/source-tier.json",
        "source_tier_sha256": _digest("7"),
        "source_tier_backing_ref": f"{base}/source-tier-backing.json",
        "source_tier_backing_sha256": _digest("8"),
        "evidence_retention_manifest_ref": f"{base}/evidence-retention.json",
        "evidence_retention_manifest_sha256": _digest("9"),
        "research_source_ledger_ref": f"{base}/research-source-ledger.jsonl",
        "research_source_ledger_sha256": _digest("a"),
        "review_ref": f"{base}/retention-source-tier-review.json",
        "review_sha256": _digest("b"),
    }
    payload["command_transcripts"] = {
        "status": "transcripts_supplied",
        "bhs_run_command_ref": f"{base}/bhs-run-command.txt",
        "bhs_run_command_sha256": _digest("c"),
        "manual_review_validation_command_ref": f"{base}/manual-review-validation-command.txt",
        "manual_review_validation_command_sha256": _digest("d"),
        "reviewer_authority_validation_command_ref": f"{base}/reviewer-authority-validation-command.txt",
        "reviewer_authority_validation_command_sha256": _digest("e"),
        "score_binding_validation_command_ref": f"{base}/score-binding-validation-command.txt",
        "score_binding_validation_command_sha256": _digest("f"),
        "production_live_bundle_validation_command_ref": (
            f"{base}/production-live-bundle-validation-command.txt"
        ),
        "production_live_bundle_validation_command_sha256": _digest("1"),
        "aggregate_recompute_command_ref": f"{base}/aggregate-recompute-command.txt",
        "aggregate_recompute_command_sha256": _digest("2"),
        "redaction_scan_command_ref": f"{base}/redaction-scan-command.txt",
        "redaction_scan_command_sha256": _digest("3"),
    }
    payload["digest_coverage"] = {
        "status": "digest_coverage_supplied",
        "algorithm": "sha256",
        "digest_manifest_ref": f"{base}/digest-coverage.json",
        "digest_manifest_sha256": _digest("4"),
        "covered_ref_count": 80,
        "required_digest_fields": [
            "strict_bhs_run_manifest_refs.manifest_sha256",
            "manual_reviewed_score_artifact_refs.artifact_sha256",
            "production_live_artifact_bundle_refs.bundle_sha256",
            "redaction_scan_refs.scan_sha256",
        ],
        "missing_digest_fields": [],
        "all_required_refs_covered": True,
    }
    payload["redaction_scan_refs"] = {
        "status": "redaction_scan_refs_supplied",
        "scan_ref": f"{base}/redaction-scan.json",
        "scan_sha256": _digest("5"),
        "command_ref": f"{base}/redaction-scan-command.txt",
        "command_sha256": _digest("6"),
        "scan_scope_ref": f"{base}/redaction-scan-scope.json",
        "scan_scope_sha256": _digest("7"),
        "finding_summary_ref": f"{base}/redaction-findings.json",
        "finding_summary_sha256": _digest("8"),
        "redaction_review_ref": f"{base}/redaction-review.json",
        "redaction_review_sha256": _digest("9"),
        "high_findings": 0,
        "restricted_pattern_findings": 0,
        "unredacted_final_artifacts": [],
    }
    payload["nonclaimable_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_official_bhs": False,
        "helper_claims_manual_review_complete": False,
        "helper_claims_production_live_complete": False,
        "local_review_only": True,
        "local_review_can_raise_official_bhs": False,
        "requires_real_independent_manual_review": True,
        "requires_production_live_evidence": True,
        "no_official_bhs_movement": True,
        "no_global_scorecard_update": True,
        "no_aggregate_json_update": True,
        "no_ledger_update": True,
        "no_pr_body_update": True,
        "template_is_not_evidence": True,
        "guardrail_statement": (
            "Official score remains blocked until external review and production evidence exist."
        ),
    }
    payload["remaining_blockers"] = [
        "external production/live artifact authentication remains required",
        "independent manual review acceptance remains required",
        "official BHS remains 0 from this helper",
    ]
    return payload


def _digest(char: str) -> str:
    return char * 64
