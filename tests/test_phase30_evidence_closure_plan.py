from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_evidence_closure_plan import (
    CLOSURE_ACTIONS,
    PLAN_ARTIFACT_TYPE,
    PLAN_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_evidence_closure_plan_template,
    phase30_evidence_closure_plan_blockers,
    phase30_evidence_closure_plan_contract,
    validate_phase30_evidence_closure_plan,
    validate_phase30_evidence_closure_plan_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-evidence-closure-plan.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"


def test_phase30_closure_plan_contract_is_fail_closed() -> None:
    contract = phase30_evidence_closure_plan_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["plan_artifact_type"] == PLAN_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["plan_schema_version"] == PLAN_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_closure_actions"] == list(CLOSURE_ACTIONS)
    assert contract["required_production_live_inputs"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["template_must_be_non_evidence"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_score_100_overclaims"] is True
    assert contract["rejects_secret_like_keys"] is True
    assert contract["official_bhs_without_real_current_evidence"] == 0
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert "approved" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_evidence_closure_plan_blockers()
    )


def test_phase30_closure_plan_template_file_is_valid_non_evidence() -> None:
    result = load_phase30_evidence_closure_plan_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["plan_shape_valid"] is False
    assert result["supplied_action_shape_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_strict_bhs_run"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["validated_actions"] == list(CLOSURE_ACTIONS)
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["remaining_blockers_for_bhs_100"]


def test_phase30_closure_template_rejects_fake_current_claims() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "current"
    payload["review_subject"]["binding_status"] = "current"
    payload["review_subject"]["commit_sha"] = HEAD_SHA
    payload["closure_actions"][0]["status"] = "approved"
    payload["closure_actions"][0]["artifact_ref"] = "out/phase30/bhs-run.json"
    payload["closure_actions"][1]["status"] = "complete"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["strict_bhs_run_claimed"] = True
    payload["closure_actions"][2]["api_key"] = "redacted"

    result = validate_phase30_evidence_closure_plan_template(payload)

    assert result["template_shape_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "review_subject.binding_status must be template_placeholder" in (
        result["rejected"]
    )
    assert "template review_subject.commit_sha must remain a placeholder" in (
        result["rejected"]
    )
    assert (
        "closure_actions.strict_bhs_run.artifact_ref must be a placeholder in the template"
        in result["rejected"]
    )
    assert any("status must not claim completion or approval" in item for item in result["rejected"])
    assert any("must not be true in a PHASE-30 closure template" in item for item in result["rejected"])
    assert any("must not be 100 in a PHASE-30 closure template" in item for item in result["rejected"])
    assert any("api_key must not appear" in item for item in result["rejected"])


def test_phase30_closure_template_rejects_wrong_sequence_and_missing_blockers() -> None:
    payload = _template_payload()
    payload["closure_actions"][0], payload["closure_actions"][1] = (
        payload["closure_actions"][1],
        payload["closure_actions"][0],
    )
    payload["closure_actions"][2]["blockers"] = []
    payload["remaining_blockers"] = []

    result = validate_phase30_evidence_closure_plan_template(payload)

    assert result["template_shape_valid"] is False
    assert "closure_actions[0].action_id must be strict_bhs_run" in result["rejected"]
    assert "closure_actions[1].action_id must be production_live_artifacts" in (
        result["rejected"]
    )
    assert "closure_actions must follow the exact PHASE-30 closure order" in (
        result["rejected"]
    )
    assert (
        "closure_actions.manual_review_artifact.blockers must be a non-empty list until externally closed"
        in result["rejected"]
    )
    assert "remaining_blockers must be a non-empty list" in result["rejected"]


def test_phase30_closure_plan_accepts_synthetic_real_action_shape_only() -> None:
    result = validate_phase30_evidence_closure_plan(
        _synthetic_real_action_plan(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["plan_shape_valid"] is True
    assert result["supplied_action_shape_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_strict_bhs_run"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["validated_actions"] == list(CLOSURE_ACTIONS)
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert "Local closure-plan validation is shape-only" in (
        result["remaining_blockers_for_bhs_100"][-1]
    )


def test_phase30_closure_plan_rejects_template_as_evidence_and_stale_head() -> None:
    template_result = validate_phase30_evidence_closure_plan(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert template_result["plan_shape_valid"] is False
    assert "closure plan template must not be used as evidence" in (
        template_result["rejected"]
    )

    payload = _synthetic_real_action_plan()
    payload["review_subject"]["commit_sha"] = "e" * 40
    payload["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = validate_phase30_evidence_closure_plan(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["plan_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "review_subject.commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase30_closure_plan_rejects_overclaims_missing_blockers_and_secret_keys() -> None:
    payload = _synthetic_real_action_plan()
    payload["closure_actions"][2]["status"] = "approved"
    payload["closure_actions"][3]["blockers"] = []
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["remaining_blockers"] = []
    payload["closure_actions"][0]["access_token"] = "redacted"

    result = validate_phase30_evidence_closure_plan(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["plan_shape_valid"] is False
    assert "closure_actions.manual_review_artifact.status must be one of" in " ".join(
        result["rejected"]
    )
    assert any("status must not claim completion or approval" in item for item in result["rejected"])
    assert (
        "closure_actions.ledger_aggregate_refs.blockers must be a non-empty list until externally closed"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "remaining_blockers must be a non-empty list" in result["rejected"]
    assert any("access_token must not appear" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _synthetic_real_action_plan() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PLAN_ARTIFACT_TYPE
    payload["schema_version"] = PLAN_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "shape_only_not_official"
    payload["template_notice"] = (
        "This supplied closure plan has real-looking refs, but local shape "
        "validation cannot raise official BHS or prove claimable BHS 100."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/phase30-evidence-closure-plan",
        "commit_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_revision_recorded",
    }
    for action in payload["closure_actions"]:
        action_id = action["action_id"]
        action["status"] = "real_action_refs_supplied"
        action["artifact_ref"] = f"out/phase30/{action_id}.json"
        action["command_ref"] = f"out/phase30/{action_id}-commands.txt"
        action["review_ref"] = f"out/phase30/{action_id}-review.json"
        action["blockers"] = [
            "external acceptance remains pending; local helper is shape-only"
        ]
    payload["remaining_blockers"] = [
        "external strict evidence review must accept all refs before PHASE-30 can close"
    ]
    return payload
