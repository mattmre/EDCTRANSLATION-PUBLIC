from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.final_bhs_artifact_templates import (
    ARTIFACT_TYPE,
    PHASE_ID,
    REQUIRED_SECTIONS,
    SCHEMA_VERSION,
    phase49_bhs_100_blockers,
    phase49_final_artifact_template_contract,
    validate_final_bhs_claim_package_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT / "docs" / "evidence-templates" / "final-bhs-claim-package.template.json"
)


def test_phase49_contract_is_template_only_and_nonclaiming():
    contract = phase49_final_artifact_template_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["manual_review_claimed"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "passed" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == phase49_bhs_100_blockers()


def test_phase49_template_file_has_valid_non_evidence_shape():
    payload = _template_payload()
    result = validate_final_bhs_claim_package_template(payload)

    assert result["template_shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase49_template_rejects_missing_sections():
    payload = _template_payload()
    del payload["sections"]["manual_review"]
    del payload["sections"]["production_artifacts"]["acceptance_checks"]

    result = validate_final_bhs_claim_package_template(payload)

    assert result["template_shape_valid"] is False
    assert "sections.manual_review" in result["missing"]
    assert "sections.production_artifacts.acceptance_checks" in result["missing"]
    assert "manual_review" not in result["validated_sections"]


def test_phase49_template_rejects_filled_in_fake_current_claimability():
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "current"
    payload["sections"]["live_smoke"]["status"] = "passed"
    payload["sections"]["live_smoke"]["artifact_ref"] = "out/live-smoke.json"
    payload["sections"]["manual_review"]["status"] = "approved"
    payload["sections"]["production_artifacts"]["credentials"] = "redacted-but-still-invalid"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["bhs_100_claimed"] = True

    result = validate_final_bhs_claim_package_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "sections.live_smoke.status must not claim evidence" in result["rejected"]
    assert (
        "sections.live_smoke.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert "sections.manual_review.status must not claim evidence" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in result["rejected"]
    assert "bhs_100_claimed must not be true in a template" in result["rejected"]
    assert any("credentials must not appear in a template" in item for item in result["rejected"])


def test_phase49_template_rejects_wrong_bhk_version_and_real_ref():
    payload = _template_payload()
    payload["brutal_honesty_kit"]["version"] = "3.7.0"
    payload["sections"]["bhs_run_claimability"]["artifact_ref"] = "out/bhs-run.json"

    result = validate_final_bhs_claim_package_template(payload)

    assert result["template_shape_valid"] is False
    assert "brutal_honesty_kit.version must be 3.7.1" in result["rejected"]
    assert (
        "sections.bhs_run_claimability.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))
