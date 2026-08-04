from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.final_bhs_release_package import (
    ARTIFACT_TYPE,
    EXPECTED_PHASE_IDS,
    PHASE_ID,
    REQUIRED_PR_CHECKS,
    REQUIRED_RELEASE_SECTIONS,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase49_final_release_package_blockers,
    phase49_final_release_package_contract,
    phase49_final_release_package_summary,
    validate_final_bhs_release_package,
    validate_final_bhs_release_package_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT / "docs" / "evidence-templates" / "final-bhs-release-package.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase49"


def test_phase49_release_contract_is_shape_only_and_nonclaiming() -> None:
    contract = phase49_final_release_package_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["claims_current_repo_bhs_100"] is False
    assert contract["creates_live_or_production_evidence"] is False
    assert contract["required_release_sections"] == list(REQUIRED_RELEASE_SECTIONS)
    assert contract["expected_phase_ids"] == list(EXPECTED_PHASE_IDS)
    assert "auth-provider" in contract["production_requirements"]
    assert contract["required_pr_checks"] == list(REQUIRED_PR_CHECKS)


def test_phase49_release_template_file_has_valid_non_evidence_shape() -> None:
    result = validate_final_bhs_release_package_template(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["validated_sections"] == list(REQUIRED_RELEASE_SECTIONS)
    assert result["helper_claims_current_repo_bhs_100"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase49_release_template_rejects_claimability_and_fake_approval() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["sections"]["strict_bhs_run"]["status"] = "passed"
    payload["sections"]["strict_bhs_run"]["artifact_ref"] = "out/bhs-manifest.final.json"
    payload["sections"]["manual_review"]["reviewed_by"] = "auto-approved"
    payload["sections"]["production_artifacts"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100

    result = validate_final_bhs_release_package_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "sections.strict_bhs_run.status must not claim evidence" in result["rejected"]
    assert (
        "sections.strict_bhs_run.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in result["rejected"]
    assert any("reviewed_by must not be a fake approval identity" in item for item in result["rejected"])
    assert any("api_key must not appear" in item for item in result["rejected"])


def test_current_repo_without_release_package_remains_nonclaimable() -> None:
    summary = phase49_final_release_package_summary(
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["status"] == "blocked"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False
    assert summary["helper_claims_current_repo_bhs_100"] is False
    assert summary["package_validation"]["release_shape_valid"] is False
    assert "final BHS release package must be a JSON object" in summary["package_validation"]["rejected"]
    assert summary["remaining_blockers_for_bhs_100"] == phase49_final_release_package_blockers()


def test_synthetic_fully_complete_release_package_validates_as_shape_only() -> None:
    result = _validate(_valid_release_package())

    assert result["release_shape_valid"] is True
    assert result["shape_only"] is True
    assert result["shape_complete_score"] == 100
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_current_repo_bhs_100"] is False
    assert result["remaining_blockers_for_bhs_100"] == phase49_final_release_package_blockers()


def test_release_package_rejects_missing_phase_and_any_phase_below_100() -> None:
    payload = _valid_release_package()
    payload["phase_scores"]["rows"] = payload["phase_scores"]["rows"][:-1]
    payload["phase_scores"]["rows"][0]["score"] = 99
    payload["aggregate_breakdown"]["phases"][1]["production_score"] = 99

    result = _validate(payload)

    assert result["release_shape_valid"] is False
    assert any("phase_scores.rows missing phases: PHASE-49" in item for item in result["missing"])
    assert "phase_scores.PHASE-01.score must be 100" in result["rejected"]
    assert "aggregate_breakdown.PHASE-02.production_score must be 100" in result["rejected"]


def test_release_package_rejects_top_level_official_score_overclaims() -> None:
    payload = _valid_release_package()
    payload["official_bhs_score"] = 100
    payload["official_score"] = 100
    payload["claimable_bhs_100"] = True
    payload["bhs_100_claimed"] = True
    payload["final_claimable"] = True

    result = _validate(payload)

    assert result["release_shape_valid"] is False
    assert "top-level official_bhs_score must not overclaim current repo BHS 100" in result["rejected"]
    assert "top-level official_score must not overclaim current repo BHS 100" in result["rejected"]
    assert "top-level claimable_bhs_100 must not claim the current repo" in result["rejected"]
    assert "bhs_100_claimed must not be true in a shape-only helper" in result["rejected"]
    assert "final_claimable must not be true in a shape-only helper" in result["rejected"]


def test_release_package_rejects_stale_head_fake_approval_and_secret_keys() -> None:
    payload = _valid_release_package()
    payload["review_subject"]["commit_sha"] = "e" * 40
    payload["pr_checks"]["head_sha"] = "e" * 40
    payload["manual_review"]["reviewer"]["id"] = "auto-approved"
    payload["production_artifacts"]["artifacts"][0]["client_secret"] = "redacted"

    result = _validate(payload)

    assert result["release_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "pr_checks.head_sha must match current HEAD" in result["rejected"]
    assert any("manual_review.reviewer.id must not be a fake approval identity" in item for item in result["rejected"])
    assert any("client_secret must not appear" in item for item in result["rejected"])


def test_release_package_rejects_incomplete_source_tier_backing() -> None:
    payload = _valid_release_package()
    summary = payload["source_tier_backing"]["run_summary"]
    summary["prod_tier_claims_unbacked_total"] = 1
    summary["dangling_source_id_total"] = 1
    summary["sources_by_tier"] = {
        "authoritative-spec": 0,
        "vendor-doc": 0,
        "peer-reviewed": 0,
        "blog-post": 3,
        "forum-thread": 0,
        "unknown": 0,
    }

    result = _validate(payload)

    assert result["release_shape_valid"] is False
    assert "source_tier_backing.run_summary.prod_tier_claims_unbacked_total must be 0" in result["rejected"]
    assert "source_tier_backing.run_summary.dangling_source_id_total must be 0" in result["rejected"]
    assert "source_tier_backing must include production-allowed source tiers" in result["rejected"]


def test_release_package_rejects_stale_manual_review_range() -> None:
    payload = _valid_release_package()
    payload["manual_review"]["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = _validate(payload)

    assert result["release_shape_valid"] is False
    assert any(
        "manual_review: review_subject.commit_range does not match reviewed range" in item
        for item in result["rejected"]
    )


def _validate(payload: dict) -> dict:
    return validate_final_bhs_release_package(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _valid_release_package() -> dict:
    aggregate_ref = "out/bhs-aggregate-breakdown.json"
    ledger_ref = "out/bhs-ledger.jsonl"
    bhs_run_ref = "out/bhs-manifest.final.json"
    production_artifacts = _production_artifacts()
    production_refs = [artifact["artifact_ref"] for artifact in production_artifacts]
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {"version": "3.7.1"},
        "phase_scores": {
            "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-24.md",
            "all_phases_closed": True,
            "rows": [
                {
                    "phase_id": phase_id,
                    "score": 100,
                    "local_score": 100,
                    "production_score": 100,
                    "status": "passed",
                }
                for phase_id in EXPECTED_PHASE_IDS
            ],
        },
        "aggregate_breakdown": {
            "aggregate_breakdown_ref": aggregate_ref,
            "phases": [
                {
                    "phase_id": phase_id,
                    "phase_name": f"Synthetic {phase_id}",
                    "local_score": 100,
                    "production_score": 100,
                    "threshold": 100,
                    "in_scope": True,
                    "pass_status": "passed",
                }
                for phase_id in EXPECTED_PHASE_IDS
            ],
            "weakest_local_phase_id": "PHASE-01",
            "weakest_production_phase_id": "PHASE-01",
            "aggregate_local": 100,
            "aggregate_production": 100,
            "controlling_score_id": "aggregate_production",
            "cap_reason": "all_thresholds_satisfied",
            "categories": [
                {
                    "category_id": category_id,
                    "score": 100,
                    "threshold": 100,
                    "in_scope": True,
                    "controlling": category_id == "program_complete",
                }
                for category_id in (
                    "program_complete",
                    "local_ready",
                    "product_e2e_ready",
                    "production_live_ready",
                    "pr_ready",
                )
            ],
            "lowest_relevant_score": {
                "category_id": "program_complete",
                "score": 100,
            },
        },
        "strict_bhs_run": {
            "manifest_ref": bhs_run_ref,
            "repository_revision": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "exit_code": 0,
            "claimable_100": True,
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "aggregate_breakdown_ref": aggregate_ref,
            "bhs_ledger_ref": ledger_ref,
            "blockers": [],
            "evidence_refs": {
                "product_live_smoke": "out/product-live-smoke.json",
            },
        },
        "ledger_delta": {
            "ledger_ref": ledger_ref,
            "official_score_ref": f"{ledger_ref}:42",
            "validator_exit_code": 0,
            "line_number": 42,
            "record_kind": "score_raise",
            "criterion": "bhs_official",
            "delta_from": 90,
            "delta_to": 100,
            "evidence_kind": "rubric_recompute",
            "evidence_ref": bhs_run_ref,
            "reviewer_agent": "tier-b-reviewer-phase49",
        },
        "product_live_smoke": {
            "artifact_ref": "out/product-live-smoke.json",
            "artifact_type": "edc_translation_live_smoke",
            "status": "passed",
            "reviewed_by": "tier-b-reviewer-phase49",
            "timestamp": "2026-05-24T00:00:00Z",
            "smoke": {
                "success": True,
                "provider_id": "approved_external_provider",
                "model_id": "approved-live-model",
            },
        },
        "production_artifacts": {
            "artifacts": production_artifacts,
        },
        "manual_review": _manual_review_payload(
            aggregate_ref=aggregate_ref,
            ledger_ref=ledger_ref,
            bhs_run_ref=bhs_run_ref,
            production_refs=production_refs,
        ),
        "pr_checks": _pr_checks(),
        "source_tier_backing": _source_tier_backing(),
    }


def _production_artifacts() -> list[dict]:
    artifacts: list[dict] = []
    for requirement, spec in PRODUCTION_EVIDENCE_REQUIREMENTS.items():
        artifacts.append(
            {
                "artifact_ref": f"evidence://production/{requirement}",
                "requirement": requirement,
                "environment": "approved_staging",
                "status": "approved",
                "reviewed_by": "tier-b-reviewer-phase49",
                "timestamp": "2026-05-24T00:00:00Z",
                "controls": [
                    {
                        "id": control,
                        "passed": True,
                        "evidence_ref": f"evidence://production/{requirement}/{control}",
                        "command": f"verify {requirement} {control}",
                    }
                    for control in spec["controls"]
                ],
            }
        )
    return artifacts


def _manual_review_payload(
    *,
    aggregate_ref: str,
    ledger_ref: str,
    bhs_run_ref: str,
    production_refs: list[str],
) -> dict:
    return {
        "artifact_type": "edc_translation_manual_review_score",
        "schema_version": "phase30-manual-review-evidence-v1",
        "status": "approved",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {"version": "3.7.1"},
        "aggregate": {
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "claimable_100": True,
        },
        "reviewer": {
            "id": "tier-b-reviewer-phase49",
            "independent": True,
            "separation": "different-platform",
            "reviewed_at": "2026-05-24T00:00:00Z",
            "disproof_attempted": True,
            "disproof_summary": (
                "Checked final release package shape, aggregate, strict bhs-run, "
                "ledger delta, production refs, PR checks, and source-tier backing."
            ),
        },
        "production_live": {
            "score": 100,
            "artifact_refs": production_refs,
            "blocked_artifacts": [],
        },
        "evidence_refs": {
            "aggregate_breakdown": aggregate_ref,
            "bhs_ledger": ledger_ref,
            "bhs_run_manifest": bhs_run_ref,
        },
    }


def _pr_checks() -> dict:
    return {
        "pr_ref": "mattmre/EDC_TRANSLATION#49",
        "head_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "pr_body_validator_exit_code": 0,
        "hosted_ci_status": "passed",
        "checks": [
            {
                "name": name,
                "status": "passed",
                "exit_code": 0,
                "output_ref": f"out/phase49/{name}.txt",
            }
            for name in REQUIRED_PR_CHECKS
        ],
        "approvals": [
            {
                "reviewer": "tier-b-reviewer-phase49",
                "status": "approved",
                "independent": True,
            }
        ],
    }


def _source_tier_backing() -> dict:
    return {
        "rule_ref": "source-tier-backing-rule.yaml",
        "research_source_ledger_ref": "out/research-source-ledger.jsonl:12",
        "check_exit_code": 0,
        "run_summary": {
            "kind": "run_summary",
            "sources_total": 3,
            "sources_by_tier": {
                "authoritative-spec": 1,
                "vendor-doc": 1,
                "peer-reviewed": 1,
                "blog-post": 0,
                "forum-thread": 0,
                "unknown": 0,
            },
            "claims_total": 2,
            "prod_tier_claims_total": 2,
            "prod_tier_claims_well_backed_total": 2,
            "prod_tier_claims_unbacked_total": 0,
            "dangling_source_id_total": 0,
            "rule_yaml_path": "source-tier-backing-rule.yaml",
        },
    }
