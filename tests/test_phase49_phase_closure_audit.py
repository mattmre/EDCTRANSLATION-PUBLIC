from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.final_bhs_phase_closure_audit import (
    ARTIFACT_TYPE,
    EXPECTED_PHASE_IDS,
    PHASE_ID,
    REQUIRED_CLOSURE_SECTIONS,
    REQUIRED_PR_CHECK_REFS,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase49_phase_closure_audit_blockers,
    phase49_phase_closure_audit_contract,
    phase49_phase_closure_audit_summary,
    validate_phase49_phase_closure_audit,
    validate_phase49_phase_closure_audit_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "final-bhs-phase-closure-audit.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase49"
CLOSURE_MODE = "final_bhs_100"


def test_phase49_closure_contract_is_shape_only_and_nonclaiming() -> None:
    contract = phase49_phase_closure_audit_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["claims_current_repo_bhs_100"] is False
    assert contract["creates_live_or_production_evidence"] is False
    assert contract["expected_phase_ids"] == list(EXPECTED_PHASE_IDS)
    assert contract["required_closure_sections"] == list(REQUIRED_CLOSURE_SECTIONS)
    assert contract["required_pr_check_refs"] == list(REQUIRED_PR_CHECK_REFS)
    assert "auth-provider" in contract["production_requirements"]


def test_phase49_closure_template_file_has_valid_non_evidence_shape() -> None:
    result = validate_phase49_phase_closure_audit_template(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["validated_sections"] == list(REQUIRED_CLOSURE_SECTIONS)
    assert result["helper_claims_current_repo_bhs_100"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase49_closure_template_rejects_claimability_and_secret_keys() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["sections"]["strict_bhs_run"]["status"] = "passed"
    payload["sections"]["strict_bhs_run"]["artifact_ref"] = "out/bhs-manifest.final.json"
    payload["sections"]["manual_review"]["reviewed_by"] = "auto-approved"
    payload["sections"]["production_artifacts"]["client_secret"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100

    result = validate_phase49_phase_closure_audit_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "sections.strict_bhs_run.status must not claim evidence" in result["rejected"]
    assert (
        "sections.strict_bhs_run.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in result["rejected"]
    assert any("client_secret must not appear in template" in item for item in result["rejected"])
    assert any("reviewed_by must not be a fake approval identity" in item for item in result["rejected"])


def test_current_repo_summary_without_audit_remains_nonclaimable() -> None:
    summary = phase49_phase_closure_audit_summary(
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["status"] == "blocked"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False
    assert summary["helper_claims_current_repo_bhs_100"] is False
    assert summary["audit_validation"]["closure_shape_valid"] is False
    assert "phase closure audit must be a JSON object" in summary["audit_validation"]["rejected"]
    assert summary["remaining_blockers_for_bhs_100"] == phase49_phase_closure_audit_blockers()


def test_synthetic_complete_phase_closure_audit_validates_as_shape_only() -> None:
    result = _validate(_valid_closure_audit())

    assert result["closure_shape_valid"] is True
    assert result["closure_shape_only"] is True
    assert result["closure_shape_score"] == 100
    assert result["closure_mode"] == CLOSURE_MODE
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_current_repo_bhs_100"] is False


def test_closure_audit_rejects_missing_phase_and_any_score_below_100() -> None:
    payload = _valid_closure_audit()
    payload["phase_rows"] = payload["phase_rows"][:-1]
    payload["phase_rows"][0]["score"] = 99
    payload["phase_rows"][1]["scores"][CLOSURE_MODE] = 99
    payload["aggregate_refs"]["production_live_score"] = 99
    payload["strict_bhs_run"]["manifest"]["product_e2e_score"] = 99

    result = _validate(payload)

    assert result["closure_shape_valid"] is False
    assert any("phase_rows missing phases: PHASE-49" in item for item in result["missing"])
    assert "phase_rows.PHASE-01.score must be 100" in result["rejected"]
    assert f"phase_rows.PHASE-02.scores.{CLOSURE_MODE} must be 100" in result["rejected"]
    assert "aggregate_refs.production_live_score must be 100" in result["rejected"]
    assert "strict_bhs_run.manifest.product_e2e_score must be 100" in result["rejected"]


def test_closure_audit_rejects_stale_refs_and_nonclaimable_bhs_run() -> None:
    payload = _valid_closure_audit()
    payload["review_subject"]["commit_sha"] = "e" * 40
    payload["strict_bhs_run"]["repository_revision"] = "e" * 40
    payload["strict_bhs_run"]["manifest"]["claimable_100"] = False
    payload["strict_bhs_run"]["blockers"] = ["production evidence missing"]
    payload["ledger_delta"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"
    payload["pr_check_refs"]["head_sha"] = "e" * 40
    payload["manual_review"]["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = _validate(payload)

    assert result["closure_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "strict_bhs_run.repository_revision must match current HEAD" in result["rejected"]
    assert "strict_bhs_run.manifest.claimable_100 must be true" in result["rejected"]
    assert "strict_bhs_run.blockers must be empty" in result["rejected"]
    assert "ledger_delta.commit_range must match reviewed range" in result["rejected"]
    assert "ledger_delta.commit_range must match review_subject.commit_range" in result["rejected"]
    assert "pr_check_refs.head_sha must match current HEAD" in result["rejected"]
    assert any("manual_review: review_subject.commit_range does not match reviewed range" in item for item in result["rejected"])


def test_closure_audit_rejects_overclaims_fake_approvals_and_secret_keys() -> None:
    payload = _valid_closure_audit()
    payload["official_bhs_score"] = 100
    payload["claimable_bhs_100"] = True
    payload["final_claimable"] = True
    payload["ledger_delta"]["reviewer_agent"] = "self-approved"
    payload["pr_check_refs"]["approvals"][0]["reviewer"] = IMPLEMENTER_ID
    payload["production_artifacts"]["artifacts"][0]["api_key"] = "redacted"

    result = _validate(payload)

    assert result["closure_shape_valid"] is False
    assert "top-level official_bhs_score must not overclaim current repo BHS 100" in result["rejected"]
    assert "top-level claimable_bhs_100 must not claim the current repo" in result["rejected"]
    assert "final_claimable must not be true in a shape-only helper" in result["rejected"]
    assert "ledger_delta.reviewer_agent must be a real reviewer identity" in result["rejected"]
    assert "pr_check_refs.approvals[0].reviewer must differ from implementer_id" in result["rejected"]
    assert any("api_key must not appear in phase closure audit" in item for item in result["rejected"])


def _validate(payload: dict) -> dict:
    return validate_phase49_phase_closure_audit(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _valid_closure_audit() -> dict:
    aggregate_ref = "out/bhs-aggregate-breakdown.json"
    ledger_ref = "out/bhs-ledger.jsonl"
    bhs_run_ref = "out/bhs-manifest.final.json"
    source_tier_ref = "out/research-source-ledger.jsonl:12"
    product_smoke_ref = "out/product-live-smoke.json"
    production_artifacts = _production_artifacts()
    production_refs = [artifact["artifact_ref"] for artifact in production_artifacts]
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "closure_mode": CLOSURE_MODE,
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {"version": "3.7.1"},
        "phase_rows": [
            {
                "phase_id": phase_id,
                "closure_mode": CLOSURE_MODE,
                "score": 100,
                "scores": {
                    CLOSURE_MODE: 100,
                    "local": 100,
                    "product_e2e": 100,
                    "production_live": 100,
                },
                "status": "passed",
                "evidence_refs": {
                    "aggregate_breakdown": aggregate_ref,
                    "bhs_ledger": ledger_ref,
                    "source_tier_backing": source_tier_ref,
                },
            }
            for phase_id in EXPECTED_PHASE_IDS
        ],
        "aggregate_refs": {
            "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-24.md",
            "aggregate_breakdown_ref": aggregate_ref,
            "aggregate_local": 100,
            "aggregate_production": 100,
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "lowest_relevant_score": {
                "category_id": "program_complete",
                "score": 100,
            },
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
        },
        "strict_bhs_run": {
            "manifest_ref": bhs_run_ref,
            "command": "python -m edc_translation.cli bhs-run --out out/bhs-manifest.final.json",
            "strict_mode": True,
            "repository_revision": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "exit_code": 0,
            "claimable_100": True,
            "aggregate_breakdown_ref": aggregate_ref,
            "bhs_ledger_ref": ledger_ref,
            "blockers": [],
            "evidence_refs": {
                "product_live_smoke": product_smoke_ref,
            },
            "manifest": {
                "claimable_100": True,
                "official_score": 100,
                "local_score": 100,
                "product_e2e_score": 100,
                "production_live_score": 100,
                "blockers": [],
            },
        },
        "ledger_delta": {
            "ledger_ref": ledger_ref,
            "line_number": 42,
            "validator_exit_code": 0,
            "record_kind": "score_raise",
            "criterion": "bhs_official",
            "delta_from": 90,
            "delta_to": 100,
            "evidence_kind": "rubric_recompute",
            "evidence_ref": bhs_run_ref,
            "reviewer_agent": "tier-b-reviewer-phase49",
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "product_live_smoke": {
            "artifact_ref": product_smoke_ref,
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
        "pr_check_refs": _pr_check_refs(),
        "source_tier_backing": _source_tier_backing(source_tier_ref),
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
                "Checked closure audit rows, aggregate refs, strict bhs-run, "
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


def _pr_check_refs() -> dict:
    return {
        "pr_ref": "mattmre/EDC_TRANSLATION#49",
        "head_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "pr_body_ref": "out/phase49/current-pr-body.md",
        "pr_body_validator_ref": "out/phase49/pr-body-validator.txt",
        "pr_body_validator_exit_code": 0,
        "hosted_ci_ref": (
            "https://github.com/mattmre/"
            "EDC_TRANSLATION/actions/runs/49"
        ),
        "hosted_ci_status": "passed",
        "checks": [
            {
                "name": name,
                "status": "passed",
                "exit_code": 0,
                "output_ref": f"out/phase49/{name}.txt",
                "artifact_ref": f"out/phase49/{name}.json",
            }
            for name in REQUIRED_PR_CHECK_REFS
        ],
        "approvals": [
            {
                "reviewer": "tier-b-reviewer-phase49",
                "status": "approved",
                "independent": True,
                "approval_ref": (
                    "https://github.com/mattmre/"
                    "EDC_TRANSLATION/pull/49#review"
                ),
            }
        ],
    }


def _source_tier_backing(source_tier_ref: str) -> dict:
    return {
        "rule_ref": "source-tier-backing-rule.yaml",
        "research_source_ledger_ref": source_tier_ref,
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
