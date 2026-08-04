from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase30_review_readiness_matrix import (
    MATRIX_ARTIFACT_TYPE,
    MATRIX_SCHEMA_VERSION,
    PHASE_ID,
    REQUIRED_GATE_INPUTS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase30_review_readiness_matrix_template,
    phase30_review_readiness_matrix_blockers,
    phase30_review_readiness_matrix_contract,
    validate_phase30_review_readiness_matrix,
    validate_phase30_review_readiness_matrix_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase30-review-readiness-matrix.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40


def test_phase30_readiness_matrix_contract_is_fail_closed() -> None:
    contract = phase30_review_readiness_matrix_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["matrix_artifact_type"] == MATRIX_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["matrix_schema_version"] == MATRIX_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_gate_inputs"] == list(REQUIRED_GATE_INPUTS)
    assert contract["required_production_live_inputs"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["template_must_be_non_evidence"] is True
    assert contract["rejects_fake_current_claimability"] is True
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["official_bhs_without_real_current_evidence"] == 0
    assert "approved" in contract["claiming_statuses_rejected_in_templates"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase30_review_readiness_matrix_blockers()
    )


def test_phase30_readiness_template_file_is_valid_non_evidence() -> None:
    result = load_phase30_review_readiness_matrix_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["matrix_shape_valid"] is False
    assert result["supplied_shape_complete"] is False
    assert result["claimable_bhs_100"] is False
    assert result["official_bhs_score"] == 0
    assert result["helper_claims_strict_bhs_run"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["validated_gate_inputs"] == list(REQUIRED_GATE_INPUTS)
    assert result["validated_production_live_inputs"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_readiness_template_rejects_fake_current_claims() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "current"
    payload["current_revision"]["binding_status"] = "current"
    payload["required_inputs"]["strict_bhs_run"]["status"] = "approved"
    payload["required_inputs"]["strict_bhs_run"]["artifact_ref"] = (
        "out/phase30/bhs-run-manifest.json"
    )
    payload["production_live_inputs"][0]["status"] = "passed"
    payload["production_live_inputs"][0]["review_ref"] = (
        "out/phase30/production-review.json"
    )
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["strict_bhs_run_claimed"] = True
    payload["claimability_guardrails"]["manual_review_claimed"] = True
    payload["required_inputs"]["manual_review_score_artifact"]["credentials"] = (
        "redacted"
    )

    result = validate_phase30_review_readiness_matrix_template(payload)

    assert result["template_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "current_revision.binding_status must be template_placeholder" in (
        result["rejected"]
    )
    assert (
        "current_revision.binding_status must not claim current evidence in a PHASE-30 template"
        in result["rejected"]
    )
    assert "required_inputs.strict_bhs_run.status must not claim current evidence" in (
        result["rejected"]
    )
    assert (
        "required_inputs.strict_bhs_run.artifact_ref must be a placeholder in the template"
        in result["rejected"]
    )
    assert any("status must not claim current evidence" in item for item in result["rejected"])
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert any("must not be true in a PHASE-30 template" in item for item in result["rejected"])
    assert any("must not be 100 in a PHASE-30 template" in item for item in result["rejected"])
    assert any("credentials must not appear" in item for item in result["rejected"])


def test_phase30_readiness_template_rejects_missing_required_inputs() -> None:
    payload = _template_payload()
    del payload["required_inputs"]["manual_review_score_artifact"]
    removed = payload["production_live_inputs"].pop()

    result = validate_phase30_review_readiness_matrix_template(payload)

    assert result["template_shape_valid"] is False
    assert "required_inputs.manual_review_score_artifact" in result["missing"]
    assert f"production_live_inputs.{removed['evidence_class']}" in result["missing"]
    assert "manual_review_score_artifact" not in result["validated_gate_inputs"]


def test_phase30_readiness_matrix_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase30_review_readiness_matrix(_synthetic_real_matrix())

    assert result["template_shape_valid"] is False
    assert result["matrix_shape_valid"] is True
    assert result["supplied_shape_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_strict_bhs_run"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert "Local PHASE-30 readiness matrix validation is shape-only" in (
        result["remaining_blockers_for_bhs_100"][0]
    )
    assert result["validated_gate_inputs"] == list(REQUIRED_GATE_INPUTS)
    assert result["validated_production_live_inputs"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase30_readiness_matrix_rejects_local_shape_overclaims() -> None:
    payload = _synthetic_real_matrix()
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["required_inputs"]["manual_review_score_artifact"]["status"] = "approved"
    payload["production_live_inputs"][0]["artifact_ref"] = (
        "<path-to-production-artifact>"
    )

    result = validate_phase30_review_readiness_matrix(payload)

    assert result["matrix_shape_valid"] is False
    assert result["supplied_shape_complete"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert any("cannot be true because local shape validation" in item for item in result["rejected"])
    assert any("cannot be 100 because local shape validation" in item for item in result["rejected"])
    assert (
        "required_inputs.manual_review_score_artifact.status must not claim approval in local shape validation"
        in result["rejected"]
    )
    assert any("artifact_ref must reference a real artifact" in item for item in result["rejected"])


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _synthetic_real_matrix() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = MATRIX_ARTIFACT_TYPE
    payload["schema_version"] = MATRIX_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "shape_only_not_official"
    payload["template_notice"] = (
        "This matrix has complete local refs, but local shape validation cannot "
        "raise official BHS or prove claimable BHS 100."
    )
    payload["current_revision"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/phase30-review-readiness-matrix",
        "commit_sha": HEAD_SHA,
        "commit_range": f"{BASE_SHA}..{HEAD_SHA}",
        "generated_at": "2026-05-24T12:00:00Z",
        "binding_status": "current_revision_recorded",
    }
    for input_name, item in payload["required_inputs"].items():
        item["status"] = "real_artifact_ref_supplied"
        item["artifact_ref"] = f"out/phase30/{input_name}.json"
        item["review_ref"] = f"out/phase30/{input_name}-review.json"
        item["command_ref"] = f"out/phase30/{input_name}-commands.txt"
    for item in payload["production_live_inputs"]:
        evidence_class = item["evidence_class"]
        item["status"] = "pending_external_validation"
        item["artifact_ref"] = f"out/phase30/production/{evidence_class}.json"
        item["review_ref"] = f"out/phase30/production/{evidence_class}-review.json"
        item["command_ref"] = f"out/phase30/production/{evidence_class}-commands.txt"
    return payload
