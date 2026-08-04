from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.final_bhs_claim_governance_acceptance_packet import (
    ARTIFACT_TYPE,
    EXPECTED_PHASE_IDS,
    PHASE_ID,
    REQUIRED_NONCLAIMABLE_FLAGS,
    REQUIRED_PACKET_SECTIONS,
    REQUIRED_PR_CHECK_REFS,
    REQUIRED_RETENTION_REFS,
    REQUIRED_STRICT_BHS_RUN_REFS,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase49_final_bhs_claim_governance_acceptance_packet_blockers,
    phase49_final_bhs_claim_governance_acceptance_packet_contract,
    phase49_final_bhs_claim_governance_acceptance_packet_summary,
    validate_final_bhs_claim_governance_acceptance_packet,
    validate_final_bhs_claim_governance_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "final-bhs-claim-governance-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase49"


def test_phase49_claim_governance_contract_is_local_only_and_nonclaiming() -> None:
    contract = phase49_final_bhs_claim_governance_acceptance_packet_contract()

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
    assert contract["required_strict_bhs_run_refs"] == list(REQUIRED_STRICT_BHS_RUN_REFS)
    assert contract["required_pr_check_refs"] == list(REQUIRED_PR_CHECK_REFS)
    assert contract["required_retention_refs"] == list(REQUIRED_RETENTION_REFS)
    assert contract["required_nonclaimable_flags"] == list(REQUIRED_NONCLAIMABLE_FLAGS)
    assert "auth-provider" in contract["production_requirements"]


def test_phase49_claim_governance_template_file_has_valid_non_evidence_shape() -> None:
    result = validate_final_bhs_claim_governance_acceptance_packet_template(
        _template_payload()
    )

    assert result["template_shape_valid"] is True
    assert result["validated_sections"] == list(REQUIRED_PACKET_SECTIONS)
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_current_repo_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_template_rejects_claiming_status_real_ref_fake_approval_and_secret_key() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["sections"]["strict_bhs_run_refs"]["status"] = "passed"
    payload["sections"]["strict_bhs_run_refs"]["artifact_ref"] = (
        "evidence://bhs-run/final"
    )
    payload["sections"]["independent_manual_review_refs"]["reviewer_id"] = (
        "auto-approved"
    )
    payload["sections"]["production_evidence_bundle_refs"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 1

    result = validate_final_bhs_claim_governance_acceptance_packet_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "sections.strict_bhs_run_refs.status must not claim evidence" in result[
        "rejected"
    ]
    assert (
        "sections.strict_bhs_run_refs.artifact_ref must be a placeholder, "
        "not a real evidence ref"
    ) in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert any("api_key must not appear" in item for item in result["rejected"])
    assert any("reviewer_id must not be a fake approval identity" in item for item in result["rejected"])


def test_current_repo_without_claim_governance_packet_remains_nonclaimable() -> None:
    summary = phase49_final_bhs_claim_governance_acceptance_packet_summary(
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["status"] == "blocked"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False
    assert summary["helper_claims_current_repo_bhs_100"] is False
    assert summary["packet_validation"]["governance_shape_valid"] is False
    assert "claim governance packet must be a JSON object" in summary[
        "packet_validation"
    ]["rejected"]
    assert (
        summary["remaining_blockers_for_bhs_100"]
        == phase49_final_bhs_claim_governance_acceptance_packet_blockers()
    )


def test_synthetic_complete_claim_governance_packet_validates_shape_only() -> None:
    result = _validate(_valid_packet())

    assert result["governance_shape_valid"] is True
    assert result["local_only_governance_evidence"] is True
    assert result["governance_shape_score"] == 100
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_current_repo_bhs_100"] is False
    assert result["production_or_live_evidence_claimed_by_helper"] is False


def test_packet_rejects_missing_phase_and_any_phase_below_100() -> None:
    payload = _valid_packet()
    payload["phase_score_rows"] = payload["phase_score_rows"][:-1]
    payload["phase_score_rows"][0]["score"] = 99
    payload["phase_score_rows"][1]["local_score"] = 99

    result = _validate(payload)

    assert result["governance_shape_valid"] is False
    assert any(
        "phase_score_rows missing phases: PHASE-49" in item
        for item in result["missing"]
    )
    assert "phase_score_rows.PHASE-01.score must be 100" in result["rejected"]
    assert "phase_score_rows.PHASE-02.local_score must be 100" in result["rejected"]


def test_packet_rejects_stale_commit_and_range_bindings() -> None:
    payload = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    payload["review_subject"]["commit_sha"] = stale_sha
    payload["ledger_aggregate_refs"]["head_sha"] = stale_sha
    payload["ledger_aggregate_refs"]["commit_range"] = stale_range
    payload["strict_bhs_run_refs"]["repository_revision"] = stale_sha
    payload["strict_bhs_run_refs"]["commit_range"] = stale_range
    payload["independent_manual_review_refs"]["reviewed_commit_sha"] = stale_sha
    payload["independent_manual_review_refs"]["reviewed_commit_range"] = stale_range
    payload["pr_check_refs"]["head_sha"] = stale_sha
    payload["merge_decision_refs"]["commit_range"] = stale_range

    result = _validate(payload)

    assert result["governance_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "ledger_aggregate_refs.head_sha must match current HEAD" in result["rejected"]
    assert "ledger_aggregate_refs.commit_range must match reviewed range" in result[
        "rejected"
    ]
    assert "strict_bhs_run_refs.repository_revision must match current HEAD" in result[
        "rejected"
    ]
    assert "strict_bhs_run_refs.commit_range must match reviewed range" in result[
        "rejected"
    ]
    assert (
        "independent_manual_review_refs.reviewed_commit_sha must match current HEAD"
        in result["rejected"]
    )
    assert "pr_check_refs.head_sha must match current HEAD" in result["rejected"]
    assert "merge_decision_refs.commit_range must match reviewed range" in result[
        "rejected"
    ]


def test_packet_rejects_templates_local_refs_secrets_self_review_and_overclaims() -> None:
    payload = _valid_packet()
    payload["template_only"] = True
    payload["official_bhs_score"] = 1
    payload["claimable_100"] = True
    payload["strict_bhs_run_refs"]["claimable_100"] = True
    payload["phase_score_rows"][0]["evidence_refs"]["aggregate_breakdown"] = (
        "<aggregate>"
    )
    payload["product_live_refs"]["artifact_ref"] = "http://localhost:8000/smoke"
    payload["production_evidence_bundle_refs"]["client_secret"] = "redacted"
    payload["source_tier_retention_refs"]["source_tier_ref"] = (
        "ghp_123456789012345678901234"
    )
    payload["independent_manual_review_refs"]["reviewer_id"] = IMPLEMENTER_ID
    payload["pr_check_refs"]["approvals"][0]["reviewer"] = IMPLEMENTER_ID
    payload["merge_decision_refs"]["decided_by"] = IMPLEMENTER_ID
    payload["merge_decision_refs"]["notes"] = "BHS_100 approved and claimable_100"

    result = _validate(payload)

    assert result["governance_shape_valid"] is False
    assert "claim governance packet must not be marked template_only" in result[
        "rejected"
    ]
    assert "official_bhs_score must not claim official score > 0" in result["rejected"]
    assert "claimable_100 must not overclaim BHS 100" in result["rejected"]
    assert "strict_bhs_run_refs.claimable_100 must not overclaim BHS 100" in result[
        "rejected"
    ]
    assert "phase_score_rows[0].evidence_refs.aggregate_breakdown must not be a placeholder" in result["rejected"]
    assert "product_live_refs.artifact_ref must not use local/mock/dev/localhost refs" in result["rejected"]
    assert any("client_secret must not appear" in item for item in result["rejected"])
    assert any("secret-looking material" in item for item in result["rejected"])
    assert (
        "independent_manual_review_refs.reviewer_id must differ from implementer_id"
        in result["rejected"]
    )
    assert "pr_check_refs.approvals[0].reviewer must differ from implementer_id" in result[
        "rejected"
    ]
    assert "merge_decision_refs.decided_by must differ from implementer_id" in result[
        "rejected"
    ]
    assert any("BHS 100 overclaim language" in item for item in result["rejected"])


def test_packet_rejects_missing_required_refs_and_nonclaimable_boundary_flags() -> None:
    payload = _valid_packet()
    payload["strict_bhs_run_refs"].pop("command_ref")
    payload["production_evidence_bundle_refs"]["requirements"] = payload[
        "production_evidence_bundle_refs"
    ]["requirements"][:-1]
    payload["source_tier_retention_refs"]["retention_refs"].pop(
        "zero_retention_attestation_ref"
    )
    payload["pr_check_refs"]["checks"] = payload["pr_check_refs"]["checks"][:-1]
    payload["nonclaimable_boundary"]["helper_claims_current_repo_bhs_100"] = True
    payload["nonclaimable_boundary"]["official_bhs_score"] = 1

    result = _validate(payload)

    assert result["governance_shape_valid"] is False
    assert "strict_bhs_run_refs.command_ref" in result["missing"]
    assert any(
        item.startswith("production_evidence_bundle_refs.missing_requirements")
        for item in result["missing"]
    )
    assert (
        "source_tier_retention_refs.retention_refs.zero_retention_attestation_ref"
        in result["missing"]
    )
    assert any(
        item.startswith("pr_check_refs.missing_checks")
        for item in result["missing"]
    )
    assert (
        "nonclaimable_boundary.helper_claims_current_repo_bhs_100 must be false"
        in result["rejected"]
    )
    assert "nonclaimable_boundary.official_bhs_score must be null or 0" in result[
        "rejected"
    ]


def _validate(payload: dict) -> dict:
    return validate_final_bhs_claim_governance_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _valid_packet() -> dict:
    aggregate_ref = "evidence://aggregate/final-claim-governance/phase49"
    ledger_ref = "evidence://bhs-ledger/final-claim-governance/phase49"
    ledger_delta_ref = "evidence://bhs-ledger/final-claim-governance/phase49#line-42"
    strict_ref = "evidence://bhs-run/final-claim-governance/phase49"
    product_live_ref = "evidence://product-live/final-claim-governance/phase49"
    production_bundle_ref = "evidence://production-bundle/final-claim-governance/phase49"
    manual_review_ref = "evidence://manual-review/final-claim-governance/phase49"
    source_tier_ref = "evidence://source-tier/final-claim-governance/phase49"
    retention_ref = "evidence://retention/legal-bundle/final-claim-governance/phase49"
    pr_checks_ref = "evidence://pr-checks/final-claim-governance/phase49"
    decision_ref = "https://github.com/mattmre/EDC_TRANSLATION/pull/49#decision"
    production_requirements = _production_requirements()
    production_refs = [item["artifact_ref"] for item in production_requirements]
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {"version": "3.7.1"},
        "phase_score_rows": [
            {
                "phase_id": phase_id,
                "score": 100,
                "local_score": 100,
                "status": "passed",
                "evidence_refs": {
                    "aggregate_breakdown": aggregate_ref,
                    "bhs_ledger": ledger_ref,
                    "strict_bhs_run": strict_ref,
                    "manual_review": manual_review_ref,
                    "production_evidence_bundle": production_bundle_ref,
                },
            }
            for phase_id in EXPECTED_PHASE_IDS
        ],
        "strict_bhs_run_refs": {
            "manifest_ref": strict_ref,
            "command_ref": "evidence://commands/bhs-run/final-claim-governance",
            "output_ref": "evidence://outputs/bhs-run/final-claim-governance",
            "repository_revision": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "strict_mode": True,
            "exit_code": 1,
            "aggregate_breakdown_ref": aggregate_ref,
            "bhs_ledger_ref": ledger_ref,
            "evidence_refs": {
                "product_live": product_live_ref,
                "production_evidence_bundle": production_bundle_ref,
            },
        },
        "product_live_refs": {
            "artifact_ref": product_live_ref,
            "smoke_ref": "evidence://product-live/smoke/final-claim-governance",
            "review_ref": "evidence://product-live/review/final-claim-governance",
            "status": "approved",
            "reviewed_by": "tier-b-reviewer-phase49",
        },
        "production_evidence_bundle_refs": {
            "bundle_ref": production_bundle_ref,
            "review_ref": "evidence://production-bundle/review/final-claim-governance",
            "status": "approved",
            "reviewed_by": "tier-b-reviewer-phase49",
            "requirements": production_requirements,
        },
        "independent_manual_review_refs": {
            "artifact_ref": manual_review_ref,
            "reviewer_id": "tier-b-reviewer-phase49",
            "independent": True,
            "separation": "different-platform",
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "production_evidence_refs": production_refs,
            "evidence_refs": {
                "aggregate_breakdown": aggregate_ref,
                "bhs_ledger": ledger_ref,
                "strict_bhs_run": strict_ref,
                "product_live": product_live_ref,
                "production_evidence_bundle": production_bundle_ref,
                "source_tier": source_tier_ref,
                "retention": retention_ref,
                "merge_decision": decision_ref,
            },
        },
        "source_tier_retention_refs": {
            "source_tier_ref": source_tier_ref,
            "source_tier_check_ref": (
                "evidence://source-tier/check/final-claim-governance"
            ),
            "retention_refs": {
                "legal_retention_artifact_bundle_ref": retention_ref,
                "zero_retention_attestation_ref": (
                    "evidence://retention/zero/final-claim-governance"
                ),
                "baa_or_equivalent_review_ref": (
                    "evidence://retention/baa/final-claim-governance"
                ),
                "retention_policy_review_ref": (
                    "evidence://retention/policy/final-claim-governance"
                ),
                "status": "approved",
                "reviewed_by": "tier-b-reviewer-phase49",
            },
        },
        "ledger_aggregate_refs": {
            "aggregate_breakdown_ref": aggregate_ref,
            "bhs_ledger_ref": ledger_ref,
            "ledger_delta_ref": ledger_delta_ref,
            "aggregate_validator_ref": "evidence://checks/aggregate-validator/phase49",
            "ledger_validator_ref": "evidence://checks/ledger-validator/phase49",
            "head_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "aggregate_local": 100,
            "lowest_relevant_score": {
                "category_id": "program_complete",
                "score": 100,
            },
            "official_score": 0,
        },
        "pr_check_refs": {
            "pr_ref": "mattmre/EDC_TRANSLATION#49",
            "head_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "checks": [
                {
                    "name": name,
                    "status": "passed",
                    "exit_code": 0,
                    "artifact_ref": f"evidence://checks/{name}/final-claim-governance",
                }
                for name in REQUIRED_PR_CHECK_REFS
            ],
            "approvals": [
                {
                    "reviewer": "tier-b-reviewer-phase49",
                    "status": "approved",
                    "independent": True,
                    "approval_ref": (
                        "https://github.com/mattmre/EDC_TRANSLATION/pull/49#review"
                    ),
                }
            ],
        },
        "merge_decision_refs": {
            "decision_ref": decision_ref,
            "decision": "hold_until_external_claim_evidence",
            "decided_by": "tier-b-reviewer-phase49",
            "head_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "evidence_refs": {
                "strict_bhs_run": strict_ref,
                "ledger_aggregate": ledger_delta_ref,
                "manual_review": manual_review_ref,
                "pr_checks": pr_checks_ref,
                "nonclaimable_boundary": "evidence://boundary/final-claim-governance",
            },
        },
        "nonclaimable_boundary": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "bhs_100_claimed": False,
            "current_repo_claimable": False,
            "final_claimable": False,
            "helper_claims_current_repo_bhs_100": False,
            "production_live_evidence_claimed_by_helper": False,
            "official_bhs_score": 0,
            "local_only_governance_evidence": True,
            "requires_external_production_attestation": True,
            "reject_template_as_evidence": True,
        },
    }


def _production_requirements() -> list[dict]:
    return [
        {
            "requirement": requirement,
            "artifact_ref": (
                f"evidence://production/{requirement}/final-claim-governance"
            ),
            "status": "approved",
            "reviewed_by": "tier-b-reviewer-phase49",
        }
        for requirement in PRODUCTION_EVIDENCE_REQUIREMENTS
    ]
