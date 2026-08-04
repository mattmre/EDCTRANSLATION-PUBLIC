from __future__ import annotations

import copy
import json
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase20_production_bhs_bundle import (
    BRUTAL_HONESTY_KIT_VERSION,
    load_phase20_production_bhs_bundle,
    phase20_production_bhs_bundle_contract,
    validate_phase20_production_bhs_bundle,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "docs" / "evidence-templates" / "production-bhs-evidence-bundle.template.json"


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def test_phase20_production_bhs_bundle_template_is_valid_non_evidence() -> None:
    result = load_phase20_production_bhs_bundle(TEMPLATE)
    payload = _template_payload()

    expected_classes = sorted(PRODUCTION_EVIDENCE_REQUIREMENTS)

    assert result["bundle_shape_valid"] is True
    assert result["supplied_shape_complete"] is False
    assert result["claimable_bhs_100"] is False
    assert result["official_bhs_score"] == 0
    assert sorted(result["validated_classes"]) == expected_classes
    assert payload["template_only"] is True
    assert payload["evidence_status"] == "template_non_evidence"
    assert payload["brutal_honesty_kit"]["version"] == BRUTAL_HONESTY_KIT_VERSION


def test_phase20_contract_enumerates_required_envs_and_classes() -> None:
    contract = phase20_production_bhs_bundle_contract()

    assert contract["required_bhk_version"] == BRUTAL_HONESTY_KIT_VERSION
    assert contract["template_must_be_non_evidence"] is True
    assert contract["rejects_current_claimability"] is True
    assert contract["fail_closed"] is True
    assert contract["required_production_evidence_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert set(contract["required_env_vars"]) == {
        spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
    }


def test_phase20_bundle_rejects_missing_production_class() -> None:
    payload = _template_payload()
    removed = payload["production_evidence_classes"].pop()

    result = validate_phase20_production_bhs_bundle(payload)

    assert result["bundle_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert f"production_evidence_classes.{removed['evidence_class']}" in result["missing"]


def test_phase20_bundle_rejects_fake_current_claimability() -> None:
    payload = _template_payload()
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["current_repo_claimable"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["production_evidence_classes"][0]["status"] = "passed"

    result = validate_phase20_production_bhs_bundle(payload)

    assert result["bundle_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert any("claimable_100 must be false" in item for item in result["rejected"])
    assert any("current_repo_claimable must be false" in item for item in result["rejected"])
    assert any("official_bhs_score must be null or 0" in item for item in result["rejected"])
    assert any("must not claim current evidence" in item for item in result["rejected"])


def test_phase20_bundle_accepts_synthetic_fully_supplied_shape_but_not_claimability() -> None:
    payload = copy.deepcopy(_template_payload())
    payload["current_revision"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-20-30-42-44",
        "commit_sha": "0123456789abcdef0123456789abcdef01234567",
        "generated_at": "2026-05-24T00:00:00Z",
        "binding_status": "current_revision_recorded",
    }
    for item in payload["production_evidence_classes"]:
        item["status"] = "pending_external_validation"
        item["artifact_ref"] = f"evidence/production/{item['evidence_class']}.json"

    result = validate_phase20_production_bhs_bundle(payload)

    assert result["bundle_shape_valid"] is True
    assert result["supplied_shape_complete"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["claimable_bhs_100"] is False
    assert result["official_bhs_score"] == 0
