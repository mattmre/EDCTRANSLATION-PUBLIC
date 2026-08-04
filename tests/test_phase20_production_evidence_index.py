from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase20_production_evidence_index import (
    BRUTAL_HONESTY_KIT_VERSION,
    INDEX_ARTIFACT_TYPE,
    INDEX_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase20_production_evidence_index_template,
    phase20_production_evidence_index_contract,
    validate_phase20_production_evidence_index,
    validate_phase20_production_evidence_index_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "production-evidence-index.template.json"
)
NOW = datetime(2026, 5, 24, 12, 0, tzinfo=UTC)
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
HEAD_SHA = "f" * 40
BASE_SHA = "0" * 40


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def test_phase20_production_evidence_index_template_is_valid_non_evidence() -> None:
    result = load_phase20_production_evidence_index_template(TEMPLATE)
    payload = _template_payload()

    expected_classes = sorted(PRODUCTION_EVIDENCE_REQUIREMENTS)

    assert result["template_shape_valid"] is True
    assert result["supplied_index_shape_valid"] is False
    assert result["supplied_shape_complete"] is False
    assert result["claimable_bhs_100"] is False
    assert result["official_bhs_score"] == 0
    assert sorted(result["validated_classes"]) == expected_classes
    assert payload["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert payload["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert payload["template_only"] is True
    assert payload["evidence_status"] == "template_non_evidence"
    assert payload["brutal_honesty_kit"]["version"] == BRUTAL_HONESTY_KIT_VERSION


def test_phase20_production_evidence_index_contract_maps_required_envs() -> None:
    contract = phase20_production_evidence_index_contract()

    assert contract["required_bhk_version"] == BRUTAL_HONESTY_KIT_VERSION
    assert contract["template_must_be_non_evidence"] is True
    assert contract["synthetic_supplied_shape_can_validate"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert contract["required_production_evidence_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert set(contract["required_env_vars"]) == {
        spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
    }
    assert "manual_review_linkage" in contract["required_entry_fields"]
    assert "artifact_sha256" in contract["required_nested_fields"]["artifact"]
    assert "command_transcript_ref" in contract["required_nested_fields"]["capture"]
    assert "retention_class" in contract["required_nested_fields"]["retention"]


def test_phase20_production_evidence_index_rejects_missing_class() -> None:
    payload = _template_payload()
    removed = payload["production_evidence"].pop()

    result = validate_phase20_production_evidence_index_template(payload)

    assert result["template_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert f"production_evidence.{removed['evidence_class']}" in result["missing"]


def test_phase20_production_evidence_index_rejects_template_as_evidence() -> None:
    result = validate_phase20_production_evidence_index(_template_payload(), now=NOW)

    assert result["supplied_index_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert f"artifact_type must be {INDEX_ARTIFACT_TYPE}" in result["rejected"]
    assert "template artifact_type must not be supplied as evidence" in result["rejected"]
    assert f"schema_version must be {INDEX_SCHEMA_VERSION}" in result["rejected"]
    assert "template_only must be false for a supplied index" in result["rejected"]
    assert "evidence_status must be supplied_shape_only" in result["rejected"]
    assert any("must reference a real artifact" in item for item in result["rejected"])


def test_phase20_production_evidence_index_rejects_fake_score_and_claimability() -> None:
    payload = _template_payload()
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["current_repo_claimable"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["production_live_score"] = 100
    payload["production_evidence"][0]["status"] = "passed"

    result = validate_phase20_production_evidence_index_template(payload)

    assert result["template_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.current_repo_claimable must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.production_live_score must be null or 0"
        in result["rejected"]
    )
    assert any("must not claim current evidence" in item for item in result["rejected"])


def test_phase20_production_evidence_index_accepts_synthetic_shape_only() -> None:
    result = validate_phase20_production_evidence_index(
        _synthetic_supplied_index(),
        now=NOW,
    )

    assert result["template_shape_valid"] is False
    assert result["supplied_index_shape_valid"] is True
    assert result["supplied_shape_complete"] is True
    assert sorted(result["validated_classes"]) == sorted(PRODUCTION_EVIDENCE_REQUIREMENTS)
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["claimable_bhs_100"] is False
    assert result["official_bhs_score"] == 0
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase20_production_evidence_index_rejects_stale_timestamps() -> None:
    payload = _synthetic_supplied_index()
    first = payload["production_evidence"][0]
    first["capture"]["captured_at"] = "2026-04-01T00:00:00Z"
    first["reviewer"]["reviewed_at"] = "2026-04-01T00:00:00Z"
    first["freshness"]["fresh_as_of"] = "2026-04-01T00:00:00Z"
    first["freshness"]["max_age_hours"] = 24
    first["freshness"]["expires_at"] = "2026-05-23T00:00:00Z"

    result = validate_phase20_production_evidence_index(payload, now=NOW)

    assert result["supplied_index_shape_valid"] is False
    assert any("capture.captured_at is stale" in item for item in result["rejected"])
    assert any("reviewer.reviewed_at is stale" in item for item in result["rejected"])
    assert any("freshness.fresh_as_of is stale" in item for item in result["rejected"])
    assert any(
        "freshness.expires_at must be after validation time" in item
        for item in result["rejected"]
    )


def test_phase20_production_evidence_index_rejects_placeholder_and_secret_misuse() -> None:
    payload = _synthetic_supplied_index()
    first = payload["production_evidence"][0]
    first["artifact"]["artifact_ref"] = "<path-to-typed-production-evidence-json>"
    first["artifact"]["artifact_sha256"] = "<sha256-of-production-evidence-json>"
    first["capture"]["command"] = "curl -H 'Authorization: Bearer abc123'"
    first["capture"]["command_transcript_ref"] = (
        "docs/evidence-templates/production-evidence-index.template.json"
    )
    first["reviewer"]["api_key"] = "redacted"

    result = validate_phase20_production_evidence_index(payload, now=NOW)

    assert result["supplied_index_shape_valid"] is False
    assert any("artifact.artifact_ref must reference a real artifact" in item for item in result["rejected"])
    assert any("artifact.artifact_sha256 must be a real SHA-256 digest" in item for item in result["rejected"])
    assert any("command_transcript_ref must not reference a template" in item for item in result["rejected"])
    assert any("capture.command must not contain secret-like values" in item for item in result["rejected"])
    assert any("reviewer.api_key must not appear" in item for item in result["rejected"])


def _synthetic_supplied_index() -> dict:
    payload = copy.deepcopy(_template_payload())
    payload["artifact_type"] = INDEX_ARTIFACT_TYPE
    payload["schema_version"] = INDEX_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "supplied_shape_only"
    payload["generated_at"] = "2026-05-24T11:45:00Z"
    payload["current_revision"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/phase20-production-evidence-index",
        "commit_sha": HEAD_SHA,
        "generated_at": "2026-05-24T11:45:00Z",
        "binding_status": "current_revision_recorded",
    }
    for item in payload["production_evidence"]:
        evidence_class = item["evidence_class"]
        item["status"] = "pending_external_validation"
        item["artifact"] = {
            "artifact_ref": f"evidence/production/{evidence_class}.json",
            "artifact_sha256": f"sha256:{SHA_A}",
            "artifact_type": "edc_translation_production_evidence",
            "artifact_requirement": evidence_class,
            "environment": "approved_staging",
        }
        item["capture"] = {
            "captured_at": "2026-05-24T10:00:00Z",
            "command": f"validate-production-evidence --requirement {evidence_class}",
            "command_transcript_ref": f"evidence/production/{evidence_class}.transcript.txt",
            "command_transcript_sha256": f"sha256:{SHA_B}",
        }
        item["reviewer"] = {
            "reviewer_id": f"tier-b-reviewer-{evidence_class}",
            "independent": True,
            "separation": "different-platform",
            "reviewed_at": "2026-05-24T10:30:00Z",
            "review_ref": f"evidence/reviews/{evidence_class}.review.json",
            "review_sha256": f"sha256:{SHA_C}",
        }
        item["freshness"] = {
            "fresh_as_of": "2026-05-24T10:45:00Z",
            "max_age_hours": 168,
            "expires_at": "2026-05-31T10:45:00Z",
        }
        item["sensitivity"] = {
            "classification": "internal",
            "redaction_status": "redacted",
            "contains_secret_values": False,
            "redaction_review_ref": f"evidence/redaction/{evidence_class}.json",
        }
        item["retention"] = {
            "retention_class": "hash-only",
            "retention_policy_ref": "docs/conventions/brutal-honesty-kit/v3.5/tables/evidence-retention.yaml",
            "retained_artifact_ref": f"evidence/retention/{evidence_class}.sha256",
        }
        item["manual_review_linkage"] = {
            "manual_review_ref": f"evidence/manual-review/{evidence_class}.json",
            "manual_review_sha256": f"sha256:{SHA_D}",
            "score_artifact_ref": "evidence/manual-review/score-artifact.json",
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": f"{BASE_SHA}..{HEAD_SHA}",
            "linkage_status": "pending_manual_review_validation",
        }
    return payload
