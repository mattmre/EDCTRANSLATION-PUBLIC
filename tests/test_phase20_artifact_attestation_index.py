from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase20_artifact_attestation_index import (
    BRUTAL_HONESTY_KIT_VERSION,
    INDEX_ARTIFACT_TYPE,
    INDEX_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase20_artifact_attestation_index_template,
    phase20_artifact_attestation_index_contract,
    validate_phase20_artifact_attestation_index,
    validate_phase20_artifact_attestation_index_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "production-artifact-attestation-index.template.json"
)
NOW = datetime(2026, 5, 24, 12, 0, tzinfo=UTC)
SHA_A = "1234567890abcdef" * 4
SHA_B = "abcdef0123456789" * 4
SHA_C = "fedcba9876543210" * 4
SHA_D = "0123456789abcdef" * 4
HEAD_SHA = "1234567890abcdef1234567890abcdef12345678"
BASE_SHA = "abcdef0123456789abcdef0123456789abcdef01"


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def test_phase20_artifact_attestation_template_is_valid_non_evidence() -> None:
    result = load_phase20_artifact_attestation_index_template(TEMPLATE)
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


def test_phase20_attestation_contract_requires_all_artifact_controls() -> None:
    contract = phase20_artifact_attestation_index_contract()

    assert contract["required_bhk_version"] == BRUTAL_HONESTY_KIT_VERSION
    assert contract["template_must_be_non_evidence"] is True
    assert contract["synthetic_supplied_shape_can_validate"] is True
    assert contract["reject_dev_or_local_artifact_refs"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert contract["required_production_evidence_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert set(contract["required_env_vars"]) == {
        spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
    }
    for field in (
        "artifact_ref",
        "artifact_sha256",
        "signer_ref",
        "reviewer_ref",
        "command_transcript_ref",
        "freshness",
        "redaction_scan_ref",
        "retention_binding",
        "manual_review_linkage",
    ):
        assert field in contract["required_attestation_fields"]


def test_phase20_attestation_rejects_template_as_evidence() -> None:
    result = validate_phase20_artifact_attestation_index(_template_payload(), now=NOW)

    assert result["supplied_index_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert f"artifact_type must be {INDEX_ARTIFACT_TYPE}" in result["rejected"]
    assert "template artifact_type must not be supplied as evidence" in result["rejected"]
    assert f"schema_version must be {INDEX_SCHEMA_VERSION}" in result["rejected"]
    assert "template_only must be false for a supplied index" in result["rejected"]
    assert "evidence_status must be supplied_shape_only" in result["rejected"]
    assert any("must reference a real artifact" in item for item in result["rejected"])


def test_phase20_attestation_rejects_missing_production_class() -> None:
    payload = _template_payload()
    removed = payload["production_artifact_attestations"].pop()

    result = validate_phase20_artifact_attestation_index_template(payload)

    assert result["template_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert (
        f"production_artifact_attestations.{removed['evidence_class']}"
        in result["missing"]
    )


def test_phase20_attestation_rejects_fake_complete_and_claimability() -> None:
    payload = _template_payload()
    payload["complete"] = True
    payload["approved"] = True
    payload["score100"] = True
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["current_repo_claimable"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["production_live_score"] = 100
    payload["production_artifact_attestations"][0]["status"] = "complete"

    result = validate_phase20_artifact_attestation_index_template(payload)

    assert result["template_shape_valid"] is False
    assert "complete must not be true" in result["rejected"]
    assert "approved must not be true" in result["rejected"]
    assert "score100 must not be true" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.current_repo_claimable must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert any("must not claim current evidence" in item for item in result["rejected"])


def test_phase20_attestation_accepts_synthetic_shape_only() -> None:
    result = validate_phase20_artifact_attestation_index(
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


def test_phase20_attestation_rejects_stale_freshness_window() -> None:
    payload = _synthetic_supplied_index()
    first = payload["production_artifact_attestations"][0]
    first["freshness"]["fresh_as_of"] = "2026-04-01T00:00:00Z"
    first["freshness"]["max_age_hours"] = 24
    first["freshness"]["expires_at"] = "2026-05-23T00:00:00Z"

    result = validate_phase20_artifact_attestation_index(payload, now=NOW)

    assert result["supplied_index_shape_valid"] is False
    assert any("freshness.fresh_as_of is stale" in item for item in result["rejected"])
    assert any(
        "freshness.expires_at must be after validation time" in item
        for item in result["rejected"]
    )


def test_phase20_attestation_rejects_bad_refs_digests_and_secrets() -> None:
    payload = _synthetic_supplied_index()
    first = payload["production_artifact_attestations"][0]
    first["artifact_ref"] = "out/local/dev-artifact.json"
    first["artifact_sha256"] = "sha1:1234"
    first["signer_ref"] = "<signature-or-signer-attestation-ref>"
    first["reviewer_ref"] = "s3://prod-evidence/Authorization: Bearer abc123"
    first["command_transcript_ref"] = (
        "docs/evidence-templates/production-artifact-attestation-index.template.json"
    )
    first["redaction_scan_sha256"] = "0" * 64
    first["api_key"] = "redacted"

    result = validate_phase20_artifact_attestation_index(payload, now=NOW)

    assert result["supplied_index_shape_valid"] is False
    assert any("artifact_ref must not reference dev/local" in item for item in result["rejected"])
    assert any("artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("signer_ref must reference a real artifact" in item for item in result["rejected"])
    assert any("command_transcript_ref must not reference a template" in item for item in result["rejected"])
    assert any("redaction_scan_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("api_key must not appear" in item for item in result["rejected"])
    assert any("reviewer_ref must not contain secret-like values" in item for item in result["rejected"])


def _synthetic_supplied_index() -> dict:
    payload = copy.deepcopy(_template_payload())
    payload["artifact_type"] = INDEX_ARTIFACT_TYPE
    payload["schema_version"] = INDEX_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "supplied_shape_only"
    payload["generated_at"] = "2026-05-24T11:45:00Z"
    payload["current_revision"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/phase20-artifact-attestation-index",
        "commit_sha": HEAD_SHA,
        "generated_at": "2026-05-24T11:45:00Z",
        "binding_status": "current_revision_recorded",
    }
    for item in payload["production_artifact_attestations"]:
        evidence_class = item["evidence_class"]
        base_ref = f"s3://prod-evidence-bucket/phase20/{evidence_class}"
        item["status"] = "attested_shape_only"
        item["artifact_ref"] = f"{base_ref}/artifact.json"
        item["artifact_sha256"] = f"sha256:{SHA_A}"
        item["signer_ref"] = f"{base_ref}/signature.sigstore.json"
        item["reviewer_ref"] = f"{base_ref}/reviewer-attestation.json"
        item["command_transcript_ref"] = (
            f"{base_ref}/command-transcript.redacted.txt"
        )
        item["command_transcript_sha256"] = f"sha256:{SHA_B}"
        item["freshness"] = {
            "fresh_as_of": "2026-05-24T10:45:00Z",
            "max_age_hours": 168,
            "expires_at": "2026-05-31T10:45:00Z",
        }
        item["redaction_scan_ref"] = f"{base_ref}/redaction-scan.json"
        item["redaction_scan_sha256"] = f"sha256:{SHA_C}"
        item["retention_binding"] = {
            "retention_class": "external-artifact",
            "retention_policy_ref": (
                "docs/conventions/brutal-honesty-kit/v3.5/tables/"
                "evidence-retention.yaml"
            ),
            "retained_artifact_ref": (
                f"s3://prod-evidence-retention/phase20/{evidence_class}/artifact.sha256"
            ),
        }
        item["manual_review_linkage"] = {
            "manual_review_ref": (
                f"s3://prod-evidence-reviews/phase20/{evidence_class}/"
                "manual-review.json"
            ),
            "manual_review_sha256": f"sha256:{SHA_D}",
            "score_artifact_ref": (
                "s3://prod-evidence-reviews/phase20/manual-score-artifact.json"
            ),
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": f"{BASE_SHA}..{HEAD_SHA}",
            "linkage_status": "pending_manual_review_validation",
        }
    return payload
