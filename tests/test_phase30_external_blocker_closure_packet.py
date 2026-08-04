from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_external_blocker_closure_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
    CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_BLOCKER_CLASSES,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_external_blocker_closure_packet_template,
    phase30_external_blocker_closure_packet_blockers,
    phase30_external_blocker_closure_packet_contract,
    phase30_external_blocker_closure_packet_summary,
    validate_phase30_external_blocker_closure_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-external-blocker-closure-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"


def test_phase30_external_blocker_closure_contract_is_fail_closed() -> None:
    contract = phase30_external_blocker_closure_packet_contract()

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
    assert contract["required_blocker_classes"] == sorted(REQUIRED_BLOCKER_CLASSES)
    assert contract["requires_real_current_strict_bhs_run"] is True
    assert contract["requires_product_live_smoke"] is True
    assert contract["requires_production_live_artifact_matrix"] is True
    assert contract["requires_external_reviewer_authority_separation"] is True
    assert (
        contract["requires_accepted_blocker_closure_for_each_open_blocker"] is True
    )
    assert contract["requires_current_aggregate_ledger_refs"] is True
    assert contract["requires_current_pr_check_refs"] is True
    assert contract["requires_source_tier_retention_refs"] is True
    assert contract["requires_independent_manual_reviewed_score"] is True
    assert contract["rejects_stale_commit_or_range"] is True
    assert contract["rejects_missing_blocker_classes"] is True
    assert contract["rejects_local_mock_dev_localhost_final_production_proof"] is True
    assert contract["official_bhs_without_external_authentication"] == 0
    assert contract["claimable_100_without_external_authentication"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_external_blocker_closure_packet_blockers()
    )


def test_phase30_external_blocker_closure_template_file_is_non_evidence() -> None:
    result = load_phase30_external_blocker_closure_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_external_blocker_closure_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_external_blocker_closure_accepts_synthetic_complete_shape() -> None:
    packet = _valid_local_packet()
    result = _validate(packet)
    summary = phase30_external_blocker_closure_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_external_blocker_closure_refs_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["strict_bhs_run_manifest_ref"] == (
        "https://evidence.acme.invalid/phase30/external-blocker-closure/bhs-run-manifest.json"
    )
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["accepted_blocker_classes"] == sorted(REQUIRED_BLOCKER_CLASSES)
    assert result["missing_blocker_classes"] == []
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "external_blocker_closure_refs_shape_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase30_external_blocker_closure_rejects_stale_or_mismatched_commit() -> None:
    packet = _valid_local_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["strict_current_bhs_run"]["current_head_sha"] = stale_sha
    packet["strict_current_bhs_run"]["reviewed_commit_range"] = stale_range
    packet["independent_manual_reviewed_score"]["score_artifact_current_head_sha"] = (
        stale_sha
    )
    packet["independent_manual_reviewed_score"][
        "score_artifact_reviewed_commit_range"
    ] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "strict_current_bhs_run.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert any(
        item.startswith(
            "independent_manual_reviewed_score.score_artifact_current_head_sha"
        )
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_external_blocker_closure_rejects_placeholder_and_local_proof() -> None:
    packet = _valid_local_packet()
    packet["strict_current_bhs_run"]["manifest_ref"] = "<path-to-manifest>"
    packet["product_live_smoke_refs"]["smoke_artifact_ref"] = (
        "http://localhost:8080/dev/smoke.json"
    )
    packet["production_live_artifact_matrix"]["production_live_artifact_refs"][0][
        "artifact_ref"
    ] = "https://evidence.acme.invalid/phase30/dev/argocd.json"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any(
        "strict_current_bhs_run.manifest_ref must reference a real" in item
        for item in result["rejected"]
    )
    assert any(
        "strict_current_bhs_run.manifest_ref must not contain placeholders" in item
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


def test_phase30_external_blocker_closure_rejects_missing_blocker_classes() -> None:
    packet = _valid_local_packet()
    packet["blocker_closure_acceptance"]["accepted_blocker_classes"] = [
        blocker_class
        for blocker_class in packet["blocker_closure_acceptance"][
            "accepted_blocker_classes"
        ]
        if blocker_class != "independent_manual_reviewed_score"
    ]
    packet["blocker_closure_acceptance"]["accepted_closure_refs"] = [
        item
        for item in packet["blocker_closure_acceptance"]["accepted_closure_refs"]
        if item["blocker_class"] != "independent_manual_reviewed_score"
    ]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "independent_manual_reviewed_score" in result["missing_blocker_classes"]
    assert (
        "blocker_closure_acceptance.accepted_blocker_classes.independent_manual_reviewed_score"
        in result["missing"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase30_external_blocker_closure_rejects_score_100_overclaim() -> None:
    packet = _valid_local_packet()
    packet["strict_current_bhs_run"]["official_bhs_score"] = 100
    packet["strict_current_bhs_run"]["claimable_100"] = True
    packet["aggregate_ledger_refs"]["aggregate_official_bhs_score"] = 100
    packet["aggregate_ledger_refs"]["aggregate_claimable_100"] = True
    packet["independent_manual_reviewed_score"]["reviewed_official_bhs_score"] = 100
    packet["independent_manual_reviewed_score"]["reviewed_claimable_100"] = True
    packet["nonclaimable_guardrails"]["official_bhs_score"] = 100
    packet["nonclaimable_guardrails"]["claimable_100"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "strict_current_bhs_run.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "strict_current_bhs_run.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert (
        "independent_manual_reviewed_score.reviewed_official_bhs_score must be 0"
        in result["rejected"]
    )
    assert any("must not be 100" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(packet: dict) -> dict:
    return validate_phase30_external_blocker_closure_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _valid_local_packet() -> dict:
    payload = deepcopy(_template_payload())
    base = "https://evidence.acme.invalid/phase30/external-blocker-closure"
    reviewer_id = "external-reviewer-phase30-blocker-closure-001"
    manifest_ref = f"{base}/bhs-run-manifest.json"

    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_shape_only_not_official"
    payload["template_notice"] = (
        "This packet supplies local external blocker closure refs only and cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-25-27-39-45",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "local_shape_only_not_official",
    }
    payload["strict_current_bhs_run"] = {
        "status": "strict_run_refs_supplied",
        "runner": "bhs-run",
        "strict_mode": True,
        "current": True,
        "manifest_ref": manifest_ref,
        "manifest_sha256": _digest("a"),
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
        "blockers_ref": f"{base}/bhs-run-blockers.json",
        "blockers_ref_sha256": _digest("d"),
        "blockers": [
            "external blocker closure acceptance remains unauthenticated",
            "independent manual reviewed score remains unauthenticated",
        ],
    }
    payload["product_live_smoke_refs"] = _ref_section(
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
    )
    payload["production_live_artifact_matrix"] = {
        "status": "production_live_matrix_refs_supplied",
        "matrix_ref": f"{base}/production-live-artifact-matrix.json",
        "matrix_sha256": _digest("e"),
        "environment_ref": f"{base}/production-live-environment.json",
        "environment_sha256": _digest("f"),
        "production_live_artifact_refs": [],
    }
    for evidence_class, spec in sorted(PRODUCTION_EVIDENCE_REQUIREMENTS.items()):
        payload["production_live_artifact_matrix"]["production_live_artifact_refs"].append(
            {
                "evidence_class": evidence_class,
                "env_var": spec["env"],
                "artifact_kind": spec["kind"],
                "artifact_ref": f"{base}/production/{evidence_class}.json",
                "artifact_sha256": _digest("1"),
                "review_ref": f"{base}/production/{evidence_class}-review.json",
                "review_sha256": _digest("2"),
            }
        )
    payload["external_reviewer_authority"] = _ref_section(
        "external_reviewer_refs_supplied",
        {
            "identity_ref": f"{base}/external-reviewer-identity.json",
            "authority_ref": f"{base}/external-reviewer-authority.json",
            "authority_scope_ref": f"{base}/external-reviewer-authority-scope.json",
            "independence_ref": f"{base}/external-reviewer-independence.json",
            "separation_ref": f"{base}/external-reviewer-separation.json",
            "acceptance_decision_ref": f"{base}/external-reviewer-decision.json",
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
    payload["blocker_closure_acceptance"] = _ref_section(
        "blocker_closure_acceptance_refs_supplied",
        {
            "blocker_inventory_ref": f"{base}/blocker-inventory.json",
            "still_open_blockers_ref": f"{base}/still-open-blockers.json",
            "closure_acceptance_matrix_ref": f"{base}/closure-acceptance-matrix.json",
            "external_closure_review_ref": f"{base}/external-closure-review.json",
        },
        {
            "accepted_blocker_classes": sorted(REQUIRED_BLOCKER_CLASSES),
            "unaccepted_blocker_classes": [],
            "accepted_closure_refs": [
                {
                    "blocker_class": blocker_class,
                    "blocker_ref": f"{base}/blockers/{blocker_class}.json",
                    "blocker_sha256": _digest("3"),
                    "closure_acceptance_ref": (
                        f"{base}/closures/{blocker_class}-acceptance.json"
                    ),
                    "closure_acceptance_sha256": _digest("4"),
                    "closure_evidence_ref": (
                        f"{base}/closures/{blocker_class}-evidence.json"
                    ),
                    "closure_evidence_sha256": _digest("5"),
                    "external_review_ref": (
                        f"{base}/closures/{blocker_class}-external-review.json"
                    ),
                    "external_review_sha256": _digest("6"),
                }
                for blocker_class in sorted(REQUIRED_BLOCKER_CLASSES)
            ],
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
            "aggregate_official_bhs_score": 0,
            "aggregate_claimable_100": False,
        },
    )
    payload["pr_check_refs"] = _ref_section(
        "pr_check_refs_supplied",
        {
            "pr_ref": "https://github.com/acme/edc-translation/pull/30",
            "branch_ref": "refs/heads/codex/bhs-lowest-30-25-27-39-45",
            "hosted_ci_check_ref": f"{base}/hosted-ci-checks.json",
            "check_suite_ref": f"{base}/check-suite.json",
            "pr_body_ref": f"{base}/pr-body-validation.json",
            "strict_bhk_gate_ref": f"{base}/strict-bhk-gate.json",
            "review_ref": f"{base}/pr-check-review.json",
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
    )
    payload["independent_manual_reviewed_score"] = _ref_section(
        "manual_reviewed_score_refs_supplied",
        {
            "score_artifact_ref": f"{base}/manual-reviewed-score-artifact.json",
            "review_record_ref": f"{base}/manual-reviewed-score-record.json",
            "manual_review_transcript_ref": f"{base}/manual-review-transcript.txt",
            "reviewer_authority_ref": f"{base}/manual-review-authority.json",
            "reviewer_separation_ref": f"{base}/manual-review-separation.json",
        },
        {
            "reviewer_id": reviewer_id,
            "candidate_implementer_id": IMPLEMENTER_ID,
            "score_artifact_current_head_sha": HEAD_SHA,
            "score_artifact_reviewed_commit_range": COMMIT_RANGE,
            "reviewed_official_bhs_score": 0,
            "reviewed_claimable_100": False,
        },
    )
    payload["command_transcripts"] = _ref_section(
        "transcripts_supplied",
        {
            "strict_bhs_run_transcript_ref": f"{base}/strict-bhs-run.txt",
            "product_live_smoke_transcript_ref": f"{base}/product-live-smoke.txt",
            "production_live_matrix_validation_transcript_ref": (
                f"{base}/production-live-matrix-validation.txt"
            ),
            "blocker_closure_validation_transcript_ref": (
                f"{base}/blocker-closure-validation.txt"
            ),
            "manual_reviewed_score_validation_transcript_ref": (
                f"{base}/manual-reviewed-score-validation.txt"
            ),
            "aggregate_recompute_transcript_ref": f"{base}/aggregate-recompute.txt",
            "pr_check_transcript_ref": f"{base}/pr-checks.txt",
            "retention_source_tier_transcript_ref": f"{base}/retention-validation.txt",
        },
    )
    payload["digest_coverage"] = {
        "status": "digest_coverage_supplied",
        "algorithm": "sha256",
        "digest_manifest_ref": f"{base}/digest-coverage.json",
        "digest_manifest_sha256": _digest("7"),
        "covered_ref_count": 96,
        "required_digest_fields": [
            "strict_current_bhs_run.manifest_sha256",
            "blocker_closure_acceptance.closure_acceptance_matrix_sha256",
            "independent_manual_reviewed_score.score_artifact_sha256",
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
        "helper_claims_product_live_smoke": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_external_blocker_closure": False,
        "helper_claims_independent_manual_reviewed_score": False,
        "helper_claims_external_reviewer_acceptance": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "requires_real_current_strict_bhs_run": True,
        "requires_product_live_smoke": True,
        "requires_production_live_artifact_matrix": True,
        "requires_external_reviewer_authority_separation": True,
        "requires_accepted_blocker_closure_for_each_open_blocker": True,
        "requires_current_aggregate_ledger_refs": True,
        "requires_current_pr_check_refs": True,
        "requires_source_tier_retention_refs": True,
        "requires_independent_manual_reviewed_score": True,
        "no_official_bhs_movement": True,
        "no_global_scorecard_update": True,
        "no_aggregate_json_update": True,
        "no_ledger_update": True,
        "no_pr_body_update": True,
        "template_is_not_evidence": True,
        "synthetic_packet_only": True,
    }
    payload["remaining_blockers"] = [
        "external authentication remains required",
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
