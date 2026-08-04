from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_claimable_100_acceptance_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
    CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_claimable_100_acceptance_packet_template,
    phase30_claimable_100_acceptance_packet_blockers,
    phase30_claimable_100_acceptance_packet_contract,
    phase30_claimable_100_acceptance_packet_summary,
    validate_phase30_claimable_100_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-claimable-100-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"


def test_phase30_claimable_100_acceptance_contract_is_fail_closed() -> None:
    contract = phase30_claimable_100_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_local_bhs_score_context"] == CURRENT_LOCAL_BHS_SCORE_CONTEXT
    assert contract["current_product_e2e_score_context"] == (
        CURRENT_PRODUCT_E2E_SCORE_CONTEXT
    )
    assert contract["current_production_live_score_context"] == (
        CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT
    )
    assert contract["required_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["requires_real_independent_manual_review_refs"] is True
    assert contract["requires_strict_bhs_run_refs"] is True
    assert contract["requires_production_live_artifact_matrix"] is True
    assert contract["requires_product_live_smoke_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_retention_source_tier_refs"] is True
    assert contract["requires_external_reviewer_acceptance"] is True
    assert contract["rejects_stale_commit_or_range"] is True
    assert contract["rejects_local_mock_dev_localhost_final_production_proof"] is True
    assert contract["rejects_secret_like_keys"] is True
    assert contract["official_bhs_without_external_authentication"] == 0
    assert contract["claimable_100_without_external_authentication"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_claimable_100_acceptance_packet_blockers()
    )


def test_phase30_claimable_100_acceptance_template_file_is_non_evidence() -> None:
    result = load_phase30_claimable_100_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_acceptance_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_claimable_100_acceptance_accepts_synthetic_complete_shape() -> None:
    packet = _valid_local_packet()
    result = _validate(packet)
    summary = phase30_claimable_100_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_acceptance_refs_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["strict_bhs_run_local_bhs_score"] == CURRENT_LOCAL_BHS_SCORE_CONTEXT
    assert result["product_e2e_score"] == CURRENT_PRODUCT_E2E_SCORE_CONTEXT
    assert result["production_live_score"] == CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT
    assert result["strict_bhs_run_manifest_ref"] == (
        "https://evidence.acme.invalid/phase30/claimability/bhs-run-manifest.json"
    )
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "claimability_refs_shape_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase30_claimable_100_acceptance_rejects_stale_or_mismatched_commit() -> None:
    packet = _valid_local_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["strict_current_bhs_run_evidence"]["current_head_sha"] = stale_sha
    packet["strict_current_bhs_run_evidence"]["reviewed_commit_range"] = stale_range

    result = _validate(packet)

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
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_claimable_100_acceptance_rejects_placeholder_and_local_proof() -> None:
    packet = _valid_local_packet()
    packet["strict_current_bhs_run_evidence"]["manifest_ref"] = "<path-to-manifest>"
    packet["product_live_smoke_refs"]["smoke_artifact_ref"] = (
        "http://localhost:8080/dev/smoke.json"
    )
    packet["production_live_artifact_matrix"]["production_live_artifact_refs"][0][
        "artifact_ref"
    ] = "https://evidence.acme.invalid/phase30/dev/argocd.json"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "strict_current_bhs_run_evidence.manifest_ref must reference a real"
        in item
        for item in result["rejected"]
    )
    assert any(
        "product_live_smoke_refs.smoke_artifact_ref must not reference local"
        in item
        for item in result["rejected"]
    )
    assert any(
        "production_live_artifact_matrix.production_live_artifact_refs[0].artifact_ref"
        in item
        and "must not reference local" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_claimable_100_acceptance_rejects_score_100_overclaim() -> None:
    packet = _valid_local_packet()
    packet["strict_current_bhs_run_evidence"]["official_bhs_score"] = 100
    packet["strict_current_bhs_run_evidence"]["claimable_100"] = True
    packet["aggregate_ledger_refs"]["aggregate_official_bhs_score"] = 100
    packet["aggregate_ledger_refs"]["aggregate_claimable_100"] = True
    packet["nonclaimable_guardrails"]["official_bhs_score"] = 100
    packet["nonclaimable_guardrails"]["claimable_100"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "strict_current_bhs_run_evidence.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "strict_current_bhs_run_evidence.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert any("must not be 100" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_claimable_100_acceptance_rejects_secret_like_keys() -> None:
    packet = _valid_local_packet()
    packet["pr_check_refs"]["api_key"] = "redacted"
    packet["external_reviewer_acceptance"]["authorization_header"] = "redacted"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("pr_check_refs.api_key must not appear" in item for item in result["rejected"])
    assert any(
        "external_reviewer_acceptance.authorization_header must not appear" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_claimable_100_acceptance_rejects_missing_production_class() -> None:
    packet = _valid_local_packet()
    packet["production_live_artifact_matrix"]["production_live_artifact_refs"] = [
        item
        for item in packet["production_live_artifact_matrix"][
            "production_live_artifact_refs"
        ]
        if item["evidence_class"] != "argocd-gitops"
    ]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "production_live_artifact_matrix.production_live_artifact_refs.argocd-gitops"
        in result["missing"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(packet: dict) -> dict:
    return validate_phase30_claimable_100_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _valid_local_packet() -> dict:
    payload = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase30/claimability"
    reviewer_id = "external-reviewer-phase30-claimability-001"
    manifest_ref = f"{base}/bhs-run-manifest.json"

    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_shape_only_not_official"
    payload["template_notice"] = (
        "This packet supplies local acceptance refs only and cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-19-20-33-42",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "claimability_refs_shape_supplied",
    }
    payload["strict_current_bhs_run_evidence"] = {
        "status": "strict_run_refs_supplied",
        "runner": "bhs-run",
        "strict_mode": True,
        "current": True,
        "manifest_ref": manifest_ref,
        "manifest_sha256": _digest("a"),
        "manifest_generated_at": "2026-05-24T12:01:00Z",
        "command_ref": f"{base}/bhs-run-command.txt",
        "command_sha256": _digest("b"),
        "manifest_review_ref": f"{base}/bhs-run-manifest-review.json",
        "manifest_review_sha256": _digest("c"),
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_bhs_score": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "product_e2e_score": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "production_live_score": CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
        "blocker_count": 5,
        "blockers_ref": f"{base}/bhs-run-blockers.json",
        "blockers_ref_sha256": _digest("d"),
        "blockers": [
            "external production/live proof is not authenticated",
            "independent manual review proof is not authenticated",
            "product/live smoke proof is not authenticated",
        ],
    }
    payload["independent_manual_review"] = {
        "status": "manual_review_refs_supplied",
        "artifact_ref": f"{base}/manual-review-artifact.json",
        "artifact_sha256": _digest("e"),
        "review_record_ref": f"{base}/manual-review-record.json",
        "review_record_sha256": _digest("f"),
        "manual_review_transcript_ref": f"{base}/manual-review-transcript.txt",
        "manual_review_transcript_sha256": _digest("1"),
        "reviewer_id": reviewer_id,
        "reviewer_identity_ref": f"{base}/reviewer-identity.json",
        "reviewer_identity_sha256": _digest("2"),
        "reviewer_authority_ref": f"{base}/reviewer-authority.json",
        "reviewer_authority_sha256": _digest("3"),
        "reviewer_independence_ref": f"{base}/reviewer-independence.json",
        "reviewer_independence_sha256": _digest("4"),
        "reviewer_separation_ref": f"{base}/reviewer-separation.json",
        "reviewer_separation_sha256": _digest("5"),
        "candidate_implementer_id": IMPLEMENTER_ID,
        "independent_manual_reviewed": True,
        "same_agent_review": False,
    }
    payload["production_live_artifact_matrix"] = {
        "status": "production_live_matrix_refs_supplied",
        "matrix_ref": f"{base}/production-live-artifact-matrix.json",
        "matrix_sha256": _digest("6"),
        "environment_ref": f"{base}/production-live-environment.json",
        "environment_sha256": _digest("7"),
        "product_e2e_artifact_ref": f"{base}/product-e2e-artifact.json",
        "product_e2e_artifact_sha256": _digest("8"),
        "production_live_artifact_refs": [],
    }
    for evidence_class, spec in sorted(PRODUCTION_EVIDENCE_REQUIREMENTS.items()):
        payload["production_live_artifact_matrix"]["production_live_artifact_refs"].append(
            {
                "evidence_class": evidence_class,
                "env_var": spec["env"],
                "artifact_kind": spec["kind"],
                "artifact_ref": f"{base}/production/{evidence_class}.json",
                "artifact_sha256": _digest("9"),
                "review_ref": f"{base}/production/{evidence_class}-review.json",
                "review_sha256": _digest("a"),
            }
        )
    payload["product_live_smoke_refs"] = _ref_section(
        "product_live_smoke_refs_supplied",
        {
            "smoke_artifact_ref": f"{base}/product-live-smoke.json",
            "command_transcript_ref": f"{base}/product-live-smoke-command.txt",
            "request_response_transcript_ref": f"{base}/product-live-smoke-rr.txt",
            "environment_ref": f"{base}/product-live-smoke-environment.json",
            "deployment_ref": f"{base}/product-live-smoke-deployment.json",
            "rollback_ref": f"{base}/product-live-smoke-rollback.json",
            "reviewer_ref": f"{base}/product-live-smoke-review.json",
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
            "score_movement_ref": f"{base}/score-movement.json",
        },
        {
            "aggregate_official_bhs_score": 0,
            "aggregate_claimable_100": False,
        },
    )
    payload["pr_check_refs"] = _ref_section(
        "pr_check_refs_supplied",
        {
            "pr_ref": "https://github.com/acme/edc-translation/pull/30",
            "branch_ref": "refs/heads/codex/bhs-lowest-30-19-20-33-42",
            "hosted_ci_check_ref": f"{base}/hosted-ci-checks.json",
            "check_suite_ref": f"{base}/check-suite.json",
            "pr_body_ref": f"{base}/pr-body-validation.json",
            "strict_bhk_gate_ref": f"{base}/strict-bhk-gate.json",
            "review_ref": f"{base}/pr-check-review.json",
        },
    )
    payload["retention_source_tier_refs"] = _ref_section(
        "retention_refs_supplied",
        {
            "retention_policy_ref": f"{base}/retention-policy.json",
            "source_tier_ref": f"{base}/source-tier.json",
            "source_tier_backing_ref": f"{base}/source-tier-backing.json",
            "evidence_retention_manifest_ref": f"{base}/evidence-retention.json",
            "research_source_ledger_ref": f"{base}/research-source-ledger.jsonl",
            "review_ref": f"{base}/retention-source-tier-review.json",
        },
    )
    payload["external_reviewer_acceptance"] = _ref_section(
        "external_acceptance_refs_supplied",
        {
            "identity_ref": f"{base}/external-reviewer-identity.json",
            "authority_ref": f"{base}/external-reviewer-authority.json",
            "independence_ref": f"{base}/external-reviewer-independence.json",
            "separation_ref": f"{base}/external-reviewer-separation.json",
            "acceptance_decision_ref": f"{base}/external-reviewer-decision.json",
            "acceptance_scope_ref": f"{base}/external-reviewer-scope.json",
        },
        {
            "reviewer_id": reviewer_id,
            "candidate_implementer_id": IMPLEMENTER_ID,
            "reviewer_organization": "Independent Review Board",
            "decision_timestamp": "2026-05-24T12:10:00Z",
            "decision_claims_official_bhs": False,
            "decision_claims_claimable_100": False,
        },
    )
    payload["blocker_closure_refs"] = _ref_section(
        "blocker_closure_refs_supplied",
        {
            "blocker_inventory_ref": f"{base}/blocker-inventory.json",
            "closure_plan_ref": f"{base}/blocker-closure-plan.json",
            "closure_review_ref": f"{base}/blocker-closure-review.json",
            "unresolved_blockers_ref": f"{base}/unresolved-blockers.json",
            "closure_validation_ref": f"{base}/blocker-closure-validation.json",
        },
        {
            "open_blockers": [
                "real external acceptance remains unauthenticated",
                "production/live artifacts remain unauthenticated",
            ],
            "unresolved_blockers": [
                "official BHS remains nonclaiming",
            ],
        },
    )
    payload["command_transcripts"] = _ref_section(
        "transcripts_supplied",
        {
            "strict_bhs_run_transcript_ref": f"{base}/strict-bhs-run.txt",
            "manual_review_validation_transcript_ref": f"{base}/manual-review-validation.txt",
            "production_live_matrix_validation_transcript_ref": (
                f"{base}/production-live-matrix-validation.txt"
            ),
            "product_live_smoke_transcript_ref": f"{base}/product-live-smoke.txt",
            "aggregate_recompute_transcript_ref": f"{base}/aggregate-recompute.txt",
            "pr_check_transcript_ref": f"{base}/pr-checks.txt",
            "retention_source_tier_transcript_ref": f"{base}/retention-validation.txt",
            "external_acceptance_validation_transcript_ref": (
                f"{base}/external-acceptance-validation.txt"
            ),
            "redaction_scan_transcript_ref": f"{base}/redaction-scan-command.txt",
        },
    )
    payload["digest_coverage"] = {
        "status": "digest_coverage_supplied",
        "algorithm": "sha256",
        "digest_manifest_ref": f"{base}/digest-coverage.json",
        "digest_manifest_sha256": _digest("b"),
        "covered_ref_count": 96,
        "required_digest_fields": [
            "strict_current_bhs_run_evidence.manifest_sha256",
            "independent_manual_review.artifact_sha256",
            "production_live_artifact_matrix.matrix_sha256",
            "product_live_smoke_refs.smoke_artifact_sha256",
        ],
        "missing_digest_fields": [],
        "all_required_refs_covered": True,
    }
    payload["redaction_scan_refs"] = _ref_section(
        "redaction_scan_refs_supplied",
        {
            "scan_ref": f"{base}/redaction-scan.json",
            "command_ref": f"{base}/redaction-scan-command.txt",
            "scan_scope_ref": f"{base}/redaction-scan-scope.json",
            "finding_summary_ref": f"{base}/redaction-findings.json",
            "redaction_review_ref": f"{base}/redaction-review.json",
        },
        {
            "high_findings": 0,
            "restricted_pattern_findings": 0,
            "unredacted_final_artifacts": [],
        },
    )
    payload["nonclaimable_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_strict_bhs_run": False,
        "helper_claims_independent_manual_review": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_product_live_smoke": False,
        "helper_claims_pr_checks": False,
        "helper_claims_aggregate_ledger": False,
        "helper_claims_retention_source_tier": False,
        "helper_claims_external_reviewer_acceptance": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "requires_real_independent_manual_review": True,
        "requires_strict_bhs_run": True,
        "requires_production_live_artifact_matrix": True,
        "requires_product_live_smoke": True,
        "requires_pr_checks": True,
        "requires_aggregate_ledger_refs": True,
        "requires_retention_source_tier_refs": True,
        "requires_external_reviewer_acceptance": True,
        "no_official_bhs_movement": True,
        "no_global_scorecard_update": True,
        "no_aggregate_json_update": True,
        "no_ledger_update": True,
        "no_pr_body_update": True,
        "template_is_not_evidence": True,
        "synthetic_packet_only": True,
    }
    payload["remaining_blockers"] = [
        "real production/live artifact authentication remains required",
        "independent external reviewer acceptance remains required",
        "official BHS remains 0 from this helper",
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
