from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.final_bhs_merge_readiness_packet import (
    ARTIFACT_TYPE,
    EXPECTED_PHASE_IDS,
    PHASE_ID,
    REQUIRED_PACKET_SECTIONS,
    REQUIRED_PR_CHECK_REFS,
    REQUIRED_RETENTION_REFS,
    REQUIRED_STRICT_MANIFEST_REFS,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase49_merge_readiness_packet_blockers,
    phase49_merge_readiness_packet_contract,
    phase49_merge_readiness_packet_summary,
    validate_phase49_merge_readiness_packet,
    validate_phase49_merge_readiness_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "final-bhs-merge-readiness-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase49"
CLOSURE_MODE = "final_bhs_100"


def test_phase49_merge_readiness_contract_is_shape_only_and_nonclaiming() -> None:
    contract = phase49_merge_readiness_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["claims_current_repo_bhs_100"] is False
    assert contract["creates_live_or_production_evidence"] is False
    assert contract["expected_phase_ids"] == list(EXPECTED_PHASE_IDS)
    assert contract["required_packet_sections"] == list(REQUIRED_PACKET_SECTIONS)
    assert contract["required_pr_check_refs"] == list(REQUIRED_PR_CHECK_REFS)
    assert contract["required_strict_manifest_refs"] == list(REQUIRED_STRICT_MANIFEST_REFS)
    assert contract["required_retention_refs"] == list(REQUIRED_RETENTION_REFS)
    assert "auth-provider" in contract["production_requirements"]


def test_phase49_merge_readiness_template_file_has_valid_non_evidence_shape() -> None:
    result = validate_phase49_merge_readiness_packet_template(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["validated_sections"] == list(REQUIRED_PACKET_SECTIONS)
    assert result["helper_claims_current_repo_bhs_100"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_template_rejects_claiming_status_real_ref_fake_approval_and_secret_key() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["sections"]["strict_bhs_run_manifest"]["status"] = "passed"
    payload["sections"]["strict_bhs_run_manifest"]["artifact_ref"] = "evidence://bhs-run/final"
    payload["sections"]["independent_manual_review_refs"]["reviewed_by"] = "auto-approved"
    payload["sections"]["production_artifact_refs"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100

    result = validate_phase49_merge_readiness_packet_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "sections.strict_bhs_run_manifest.status must not claim evidence" in result["rejected"]
    assert (
        "sections.strict_bhs_run_manifest.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in result["rejected"]
    assert any("api_key must not appear" in item for item in result["rejected"])
    assert any(
        "reviewed_by must not be a fake approval identity" in item
        for item in result["rejected"]
    )


def test_current_repo_without_packet_remains_nonclaimable() -> None:
    summary = phase49_merge_readiness_packet_summary(
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["status"] == "blocked"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False
    assert summary["helper_claims_current_repo_bhs_100"] is False
    assert summary["packet_validation"]["merge_readiness_shape_valid"] is False
    assert "merge readiness packet must be a JSON object" in summary["packet_validation"]["rejected"]
    assert summary["remaining_blockers_for_bhs_100"] == phase49_merge_readiness_packet_blockers()


def test_synthetic_complete_merge_readiness_packet_validates_as_shape_only() -> None:
    result = _validate(_valid_packet())

    assert result["merge_readiness_shape_valid"] is True
    assert result["shape_only"] is True
    assert result["shape_complete_score"] == 100
    assert result["closure_mode"] == CLOSURE_MODE
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_current_repo_bhs_100"] is False


def test_packet_summary_for_synthetic_complete_packet_still_does_not_claim_bhs_100() -> None:
    summary = phase49_merge_readiness_packet_summary(
        packet=_valid_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["status"] == "shape-complete"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False
    assert summary["packet_validation"]["merge_readiness_shape_valid"] is True


def test_packet_rejects_missing_phase_and_any_score_below_100_in_closure_mode() -> None:
    payload = _valid_packet()
    payload["phase_rows"] = payload["phase_rows"][:-1]
    payload["phase_rows"][0]["score"] = 99
    payload["phase_rows"][1]["scores"][CLOSURE_MODE] = 99
    payload["aggregate_ledger_refs"]["aggregate_production"] = 99
    payload["strict_bhs_run_manifest"]["manifest"]["production_live_score"] = 99

    result = _validate(payload)

    assert result["merge_readiness_shape_valid"] is False
    assert any("phase_rows missing phases: PHASE-49" in item for item in result["missing"])
    assert "phase_rows.PHASE-01.score must be 100" in result["rejected"]
    assert f"phase_rows.PHASE-02.scores.{CLOSURE_MODE} must be 100" in result["rejected"]
    assert "aggregate_ledger_refs.aggregate_production must be 100" in result["rejected"]
    assert (
        "strict_bhs_run_manifest.manifest.production_live_score must be 100"
        in result["rejected"]
    )


def test_packet_rejects_stale_commit_range_and_missing_blockers() -> None:
    payload = _valid_packet()
    payload["review_subject"]["commit_sha"] = "e" * 40
    payload["strict_bhs_run_manifest"]["repository_revision"] = "e" * 40
    payload["strict_bhs_run_manifest"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"
    payload["strict_bhs_run_manifest"].pop("blockers")
    payload["strict_bhs_run_manifest"]["manifest"]["blockers"] = ["production missing"]
    payload["aggregate_ledger_refs"]["ledger_delta"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"
    payload["pr_check_refs"]["head_sha"] = "e" * 40
    payload["merge_readiness_decision_refs"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = _validate(payload)

    assert result["merge_readiness_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "strict_bhs_run_manifest.repository_revision must match current HEAD" in result["rejected"]
    assert "strict_bhs_run_manifest.commit_range must match reviewed range" in result["rejected"]
    assert "strict_bhs_run_manifest.blockers" in result["missing"]
    assert "strict_bhs_run_manifest.manifest.blockers must be empty" in result["rejected"]
    assert "aggregate_ledger_refs.ledger_delta.commit_range must match reviewed range" in result["rejected"]
    assert "pr_check_refs.head_sha must match current HEAD" in result["rejected"]
    assert "merge_readiness_decision_refs.commit_range must match reviewed range" in result["rejected"]


def test_packet_rejects_templates_placeholders_local_refs_overclaims_and_secrets() -> None:
    payload = _valid_packet()
    payload["template_only"] = True
    payload["claimable_bhs_100"] = True
    payload["official_bhs_score"] = 100
    payload["phase_rows"][0]["evidence_refs"]["aggregate_breakdown"] = "<aggregate>"
    payload["product_live_smoke_refs"]["artifact_ref"] = "http://localhost:8000/smoke"
    payload["merge_readiness_decision_refs"]["notes"] = "score100 approved and claimable100"
    payload["production_artifact_refs"]["artifacts"][0]["client_secret"] = "redacted"
    payload["pr_check_refs"]["approvals"][0]["reviewer"] = IMPLEMENTER_ID

    result = _validate(payload)

    assert result["merge_readiness_shape_valid"] is False
    assert "merge readiness packet must not be marked template_only" in result["rejected"]
    assert "top-level claimable_bhs_100 must not claim the current repo" in result["rejected"]
    assert "top-level official_bhs_score must not overclaim current repo BHS 100" in result["rejected"]
    assert "phase_rows[0].evidence_refs.aggregate_breakdown must not be a placeholder" in result["rejected"]
    assert (
        "product_live_smoke_refs.artifact_ref must not use local/mock/dev/localhost refs"
        in result["rejected"]
    )
    assert any("client_secret must not appear" in item for item in result["rejected"])
    assert any("fake score100/claimable language" in item for item in result["rejected"])
    assert "pr_check_refs.approvals[0].reviewer must differ from implementer_id" in result["rejected"]


def test_packet_rejects_missing_ledger_delta_retention_and_blocker_inventory() -> None:
    payload = _valid_packet()
    payload["aggregate_ledger_refs"].pop("ledger_delta")
    payload["source_tier_retention_refs"]["retention_refs"].pop("zero_retention_attestation_ref")
    payload["unresolved_blocker_inventory"].pop("blockers")

    result = _validate(payload)

    assert result["merge_readiness_shape_valid"] is False
    assert "aggregate_ledger_refs.ledger_delta" in result["missing"]
    assert (
        "source_tier_retention_refs.retention_refs.zero_retention_attestation_ref"
        in result["missing"]
    )
    assert "unresolved_blocker_inventory.blockers" in result["missing"]


def _validate(payload: dict) -> dict:
    return validate_phase49_merge_readiness_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _valid_packet() -> dict:
    aggregate_ref = "evidence://aggregate/bhs-breakdown/phase49"
    ledger_ref = "evidence://bhs-ledger/final/phase49"
    ledger_delta_ref = "evidence://bhs-ledger/final/phase49#line-42"
    bhs_run_ref = "evidence://bhs-run/final-manifest/phase49"
    source_tier_ref = "evidence://source-tier/run-summary/phase49"
    retention_ref = "evidence://retention/legal-bundle/phase49"
    product_smoke_ref = "evidence://product-live/smoke/phase49"
    blocker_inventory_ref = "evidence://blocker-inventory/phase49"
    decision_ref = "https://github.com/mattmre/EDC_TRANSLATION/pull/49#merge-readiness"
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
                    "strict_bhs_run_manifest": bhs_run_ref,
                    "source_tier_backing": source_tier_ref,
                    "retention_refs": retention_ref,
                },
            }
            for phase_id in EXPECTED_PHASE_IDS
        ],
        "aggregate_ledger_refs": {
            "phase_scorecard_ref": "evidence://scorecard/bhs-phase-scorecard/phase49",
            "aggregate_breakdown_ref": aggregate_ref,
            "bhs_ledger_ref": ledger_ref,
            "ledger_delta_ref": ledger_delta_ref,
            "ledger_validator_ref": "evidence://checks/bhs-ledger-validator/phase49",
            "ledger_validator_exit_code": 0,
            "aggregate_local": 100,
            "aggregate_production": 100,
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "lowest_relevant_score": {"category_id": "program_complete", "score": 100},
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
            "ledger_delta": {
                "ledger_ref": ledger_ref,
                "line_number": 42,
                "record_kind": "score_raise",
                "criterion": "bhs_official",
                "delta_from": 90,
                "delta_to": 100,
                "evidence_kind": "rubric_recompute",
                "evidence_ref": bhs_run_ref,
                "reviewer_agent": "tier-b-reviewer-phase49",
                "commit_sha": HEAD_SHA,
                "commit_range": COMMIT_RANGE,
                "validator_exit_code": 0,
            },
        },
        "strict_bhs_run_manifest": {
            "manifest_ref": bhs_run_ref,
            "command": "python -m edc_translation.cli bhs-run --strict --out evidence://bhs-run/final-manifest/phase49",
            "strict_mode": True,
            "repository_revision": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "exit_code": 0,
            "claimable_100": True,
            "aggregate_breakdown_ref": aggregate_ref,
            "bhs_ledger_ref": ledger_ref,
            "blockers": [],
            "evidence_refs": {
                "aggregate_breakdown": aggregate_ref,
                "bhs_ledger": ledger_ref,
                "product_live_smoke": product_smoke_ref,
                "production_artifacts": "evidence://production-artifacts/final/phase49",
                "manual_review": "evidence://manual-review/final/phase49",
                "source_tier_backing": source_tier_ref,
                "retention_refs": retention_ref,
                "merge_readiness_decision": decision_ref,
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
        "product_live_smoke_refs": {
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
        "production_artifact_refs": {
            "bundle_ref": "evidence://production-artifacts/final/phase49",
            "artifacts": production_artifacts,
        },
        "independent_manual_review_refs": _manual_review_payload(
            aggregate_ref=aggregate_ref,
            ledger_ref=ledger_ref,
            bhs_run_ref=bhs_run_ref,
            production_refs=production_refs,
        ),
        "pr_check_refs": _pr_check_refs(),
        "source_tier_retention_refs": _source_tier_retention_refs(
            source_tier_ref=source_tier_ref,
            retention_ref=retention_ref,
        ),
        "unresolved_blocker_inventory": {
            "inventory_ref": blocker_inventory_ref,
            "reviewed_by": "tier-b-reviewer-phase49",
            "reviewed_at": "2026-05-24T00:00:00Z",
            "blocker_count": 0,
            "blockers": [],
            "disposition": "none_open",
        },
        "merge_readiness_decision_refs": {
            "decision_ref": decision_ref,
            "readiness_decision": "ready_for_reviewed_merge",
            "merge_decision": "merge_when_all_refs_are_current",
            "decided_by": "tier-b-reviewer-phase49",
            "decided_at": "2026-05-24T00:00:00Z",
            "head_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "conditions": [],
            "evidence_refs": {
                "aggregate_ledger_refs": ledger_delta_ref,
                "strict_bhs_run_manifest": bhs_run_ref,
                "pr_check_refs": "evidence://pr-checks/phase49",
                "unresolved_blocker_inventory": blocker_inventory_ref,
            },
        },
    }


def _production_artifacts() -> list[dict]:
    artifacts: list[dict] = []
    for requirement, spec in PRODUCTION_EVIDENCE_REQUIREMENTS.items():
        artifacts.append(
            {
                "artifact_ref": f"evidence://production/{requirement}/phase49",
                "requirement": requirement,
                "environment": "approved_staging",
                "status": "approved",
                "reviewed_by": "tier-b-reviewer-phase49",
                "timestamp": "2026-05-24T00:00:00Z",
                "controls": [
                    {
                        "id": control,
                        "passed": True,
                        "evidence_ref": f"evidence://production/{requirement}/{control}/phase49",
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
        "artifact_ref": "evidence://manual-review/final/phase49",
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
                "Checked final merge readiness packet rows, aggregate refs, "
                "ledger delta, strict run refs, production refs, PR checks, "
                "source-tier and retention refs, blocker inventory, and decision refs."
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
        "pr_body_ref": "evidence://pr/body/phase49",
        "pr_body_validator_ref": "evidence://pr/body-validator/phase49",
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
                "output_ref": f"evidence://checks/{name}/output/phase49",
                "artifact_ref": f"evidence://checks/{name}/artifact/phase49",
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


def _source_tier_retention_refs(*, source_tier_ref: str, retention_ref: str) -> dict:
    return {
        "source_tier_backing": {
            "rule_ref": "evidence://source-tier/rule/phase49",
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
                "rule_yaml_path": "evidence://source-tier/rule/phase49",
            },
        },
        "retention_refs": {
            "legal_retention_artifact_bundle_ref": retention_ref,
            "zero_retention_attestation_ref": "evidence://retention/zero-retention/phase49",
            "baa_or_equivalent_review_ref": "evidence://retention/baa-review/phase49",
            "retention_policy_review_ref": "evidence://retention/policy-review/phase49",
            "status": "approved",
            "reviewed_by": "tier-b-reviewer-phase49",
            "reviewed_at": "2026-05-24T00:00:00Z",
        },
    }
