from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase20_production_evidence_review_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase20_production_evidence_review_packet_template,
    phase20_production_evidence_review_packet_blockers,
    phase20_production_evidence_review_packet_contract,
    validate_phase20_production_evidence_review_packet,
    validate_phase20_production_evidence_review_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase20-production-evidence-review-packet.template.json"
)
NOW = datetime(2026, 5, 24, 12, 0, tzinfo=UTC)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
SHA_A = "1234567890abcdef" * 4
SHA_B = "abcdef0123456789" * 4
SHA_C = "fedcba9876543210" * 4
SHA_D = "0123456789abcdef" * 4
SHA_E = "89abcdef01234567" * 4


def test_phase20_review_packet_contract_is_fail_closed() -> None:
    contract = phase20_production_evidence_review_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_production_evidence_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert set(contract["required_env_vars"]) == {
        spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
    }
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_fake_approved_score100_claimability"] is True
    assert contract["rejects_placeholder_refs_in_supplied_packets"] is True
    assert contract["rejects_local_mock_dev_localhost_refs"] is True
    assert contract["rejects_secret_like_keys"] is True
    assert contract["requires_exact_reviewed_commit"] is True
    assert contract["requires_exact_reviewed_range"] is True
    assert contract["requires_strict_bhs_run_output"] is True
    assert contract["requires_aggregate_ledger_linkage"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase20_production_evidence_review_packet_blockers()
    )


def test_phase20_review_packet_template_file_is_valid_non_evidence() -> None:
    result = load_phase20_production_evidence_review_packet_template(TEMPLATE)
    payload = _template_payload()

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_shape_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_official_bhs_movement"] is False
    assert result["validated_classes"] == sorted(PRODUCTION_EVIDENCE_REQUIREMENTS)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert payload["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert payload["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert payload["template_only"] is True
    assert payload["evidence_status"] == "template_non_evidence"


def test_phase20_review_packet_rejects_missing_required_production_class() -> None:
    payload = _template_payload()
    removed = payload["production_evidence_reviews"].pop()

    result = validate_phase20_production_evidence_review_packet_template(payload)

    assert result["template_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert f"production_evidence_reviews.{removed['evidence_class']}" in result["missing"]


def test_phase20_review_packet_rejects_template_as_evidence() -> None:
    result = validate_phase20_production_evidence_review_packet(
        _template_payload(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        now=NOW,
    )

    assert result["packet_shape_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert "production evidence review packet template must not be used as evidence" in (
        result["rejected"]
    )
    assert f"artifact_type must be {PACKET_ARTIFACT_TYPE}" in result["rejected"]
    assert f"schema_version must be {PACKET_SCHEMA_VERSION}" in result["rejected"]
    assert "template_only must be false" in result["rejected"]
    assert "evidence_status must be supplied_shape_only" in result["rejected"]
    assert any("must reference a real production artifact" in item for item in result["rejected"])


def test_phase20_review_packet_rejects_fake_approval_score100_and_claimability() -> None:
    payload = _template_payload()
    payload["approved"] = True
    payload["score100"] = True
    payload["strict_bhs_run"]["status"] = "approved"
    payload["strict_bhs_run"]["claimable_bhs_100"] = True
    payload["strict_bhs_run"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["current_repo_claimable"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100

    result = validate_phase20_production_evidence_review_packet_template(payload)

    assert result["template_shape_valid"] is False
    assert "strict_bhs_run.status must be one of" in " ".join(result["rejected"])
    assert "strict_bhs_run.status must not claim approval, score100, or BHS 100" in (
        result["rejected"]
    )
    assert "strict_bhs_run.claimable_bhs_100 must be false" in result["rejected"]
    assert "strict_bhs_run.official_bhs_score must be null or 0" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.current_repo_claimable must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert any("approved must not be true" in item for item in result["rejected"])
    assert any("score100 must not be true" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase20_review_packet_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase20_production_evidence_review_packet(
        _synthetic_complete_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        now=NOW,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_shape_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["strict_bhs_run_manifest_ref"] == (
        "s3://edc-prod-evidence/phase20/current/bhs-run/manifest.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "s3://edc-prod-evidence/phase20/current/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "s3://edc-prod-evidence/phase20/current/ledger/bhs-ledger.jsonl"
    )
    assert result["manual_review_score_artifact_ref"] == (
        "s3://edc-prod-evidence/phase20/current/manual-review/score.json"
    )
    assert result["validated_classes"] == sorted(PRODUCTION_EVIDENCE_REQUIREMENTS)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_official_bhs_movement"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase20_review_packet_rejects_stale_head_range_local_refs_and_placeholders() -> None:
    stale_sha = "e" * 40
    payload = _synthetic_complete_packet()
    payload["review_subject"]["current_commit_sha"] = stale_sha
    payload["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["strict_bhs_run"]["manifest_ref"] = (
        "docs/evidence-templates/phase20-production-evidence-review-packet.template.json"
    )
    first = payload["production_evidence_reviews"][0]
    first["typed_artifact"]["artifact_ref"] = "http://localhost:9000/evidence.json"
    first["signatures"]["signer_attestation_ref"] = "<path-to-signer-attestation>"
    first["redaction_secret_scan"]["secret_scan_ref"] = (
        "s3://edc-prod-evidence/phase20/mock/secret-scan.json"
    )

    result = validate_phase20_production_evidence_review_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        now=NOW,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match current range" in (
        result["rejected"]
    )
    assert "strict_bhs_run.manifest_ref must not reference a template" in (
        result["rejected"]
    )
    assert any(
        "typed_artifact.artifact_ref must not reference local/mock/dev/localhost"
        in item
        for item in result["rejected"]
    )
    assert any(
        "signatures.signer_attestation_ref must reference a real production artifact"
        in item
        for item in result["rejected"]
    )
    assert any(
        "redaction_secret_scan.secret_scan_ref must not reference local/mock/dev/localhost"
        in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase20_review_packet_rejects_stale_freshness_redaction_and_legal_hold_gaps() -> None:
    payload = _synthetic_complete_packet()
    first = payload["production_evidence_reviews"][0]
    first["reviewer_attestation"]["reviewed_at"] = "2026-04-01T00:00:00Z"
    first["freshness"]["fresh_as_of"] = "2026-04-01T00:00:00Z"
    first["freshness"]["max_age_hours"] = 24
    first["freshness"]["expires_at"] = "2026-05-23T00:00:00Z"
    first["redaction_secret_scan"]["contains_secret_values"] = True
    first["redaction_secret_scan"]["scan_passed"] = False
    first["retention_legal_hold"]["legal_hold_required"] = False

    result = validate_phase20_production_evidence_review_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        now=NOW,
    )

    assert result["packet_shape_valid"] is False
    assert any("reviewer_attestation.reviewed_at is stale" in item for item in result["rejected"])
    assert any("freshness.fresh_as_of is stale" in item for item in result["rejected"])
    assert any(
        "freshness.expires_at must be after validation time" in item
        for item in result["rejected"]
    )
    assert any("contains_secret_values must be false" in item for item in result["rejected"])
    assert any("scan_passed must be true" in item for item in result["rejected"])
    assert any("legal_hold_required must be true" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase20_review_packet_rejects_secret_like_keys_and_values() -> None:
    payload = _synthetic_complete_packet()
    payload["manual_review_refs"]["api_key"] = "redacted"
    payload["strict_bhs_run"]["review_ref"] = (
        "s3://edc-prod-evidence/phase20/current/Authorization: Bearer abc123"
    )

    result = validate_phase20_production_evidence_review_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        now=NOW,
    )

    assert result["packet_shape_valid"] is False
    assert any("manual_review_refs.api_key must not appear" in item for item in result["rejected"])
    assert any("strict_bhs_run.review_ref must not contain secret-like values" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _synthetic_complete_packet() -> dict:
    payload = deepcopy(_template_payload())
    strict_manifest_ref = "s3://edc-prod-evidence/phase20/current/bhs-run/manifest.json"
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "supplied_shape_only"
    payload["template_notice"] = (
        "This supplied packet is complete shape only and cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-20-44-45-19",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T11:45:00Z",
        "binding_status": "current_revision_recorded",
    }
    payload["strict_bhs_run"] = {
        "status": "real_ref_supplied",
        "manifest_ref": strict_manifest_ref,
        "manifest_sha256": f"sha256:{SHA_A}",
        "command_transcript_ref": (
            "s3://edc-prod-evidence/phase20/current/bhs-run/command.txt"
        ),
        "command_transcript_sha256": f"sha256:{SHA_B}",
        "review_ref": "s3://edc-prod-evidence/phase20/current/bhs-run/review.json",
        "review_sha256": f"sha256:{SHA_C}",
        "exit_code": 1,
        "claimable_bhs_100": False,
        "official_bhs_score": 0,
        "blockers_present": True,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    for item in payload["production_evidence_reviews"]:
        evidence_class = item["evidence_class"]
        base_ref = f"s3://edc-prod-evidence/phase20/current/production/{evidence_class}"
        item["status"] = "pending_external_validation"
        item["typed_artifact"] = {
            "artifact_ref": f"{base_ref}/artifact.json",
            "artifact_sha256": f"sha256:{SHA_A}",
            "artifact_type": "edc_translation_production_evidence",
            "artifact_requirement": evidence_class,
            "environment": "approved_staging",
            "validation_transcript_ref": f"{base_ref}/validation-transcript.txt",
            "validation_transcript_sha256": f"sha256:{SHA_B}",
        }
        item["signatures"] = {
            "artifact_signature_ref": f"{base_ref}/artifact.sigstore.json",
            "artifact_signature_sha256": f"sha256:{SHA_C}",
            "signer_attestation_ref": f"{base_ref}/signer-attestation.json",
            "signer_attestation_sha256": f"sha256:{SHA_D}",
        }
        item["reviewer_attestation"] = {
            "reviewer_id": f"phase20-independent-reviewer-{evidence_class}",
            "independent": True,
            "separation": "different-platform",
            "reviewed_at": "2026-05-24T10:30:00Z",
            "review_ref": f"{base_ref}/reviewer-attestation.json",
            "review_sha256": f"sha256:{SHA_E}",
        }
        item["freshness"] = {
            "fresh_as_of": "2026-05-24T10:45:00Z",
            "max_age_hours": 168,
            "expires_at": "2026-05-31T10:45:00Z",
        }
        item["redaction_secret_scan"] = {
            "redaction_status": "redacted",
            "contains_secret_values": False,
            "redaction_review_ref": f"{base_ref}/redaction-review.json",
            "redaction_review_sha256": f"sha256:{SHA_A}",
            "secret_scan_ref": f"{base_ref}/scan-output.json",
            "secret_scan_sha256": f"sha256:{SHA_B}",
            "scan_passed": True,
        }
        item["retention_legal_hold"] = {
            "retention_class": "external-artifact",
            "retention_policy_ref": f"{base_ref}/retention-policy.json",
            "retention_policy_sha256": f"sha256:{SHA_C}",
            "legal_hold_ref": f"{base_ref}/legal-hold-review.json",
            "legal_hold_sha256": f"sha256:{SHA_D}",
            "legal_hold_required": True,
            "retained_artifact_ref": f"{base_ref}/retained-artifact.sha256",
            "retention_review_ref": f"{base_ref}/retention-review.json",
            "retention_review_sha256": f"sha256:{SHA_E}",
        }
        item["manual_review_linkage"] = {
            "manual_review_ref": f"{base_ref}/manual-review.json",
            "manual_review_sha256": f"sha256:{SHA_A}",
            "score_artifact_ref": (
                "s3://edc-prod-evidence/phase20/current/manual-review/score.json"
            ),
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "linkage_status": "pending_manual_review_validation",
        }
    payload["aggregate_ledger_linkage"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": (
            "s3://edc-prod-evidence/phase20/current/aggregate/breakdown.json"
        ),
        "aggregate_breakdown_sha256": f"sha256:{SHA_A}",
        "bhs_ledger_ref": (
            "s3://edc-prod-evidence/phase20/current/ledger/bhs-ledger.jsonl"
        ),
        "bhs_ledger_sha256": f"sha256:{SHA_B}",
        "ledger_delta_ref": (
            "s3://edc-prod-evidence/phase20/current/ledger/delta.json"
        ),
        "ledger_delta_sha256": f"sha256:{SHA_C}",
        "ledger_review_ref": (
            "s3://edc-prod-evidence/phase20/current/ledger/review.json"
        ),
        "ledger_review_sha256": f"sha256:{SHA_D}",
        "strict_bhs_run_manifest_ref": strict_manifest_ref,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["manual_review_refs"] = {
        "status": "real_ref_supplied",
        "score_artifact_ref": (
            "s3://edc-prod-evidence/phase20/current/manual-review/score.json"
        ),
        "score_artifact_sha256": f"sha256:{SHA_A}",
        "review_packet_ref": (
            "s3://edc-prod-evidence/phase20/current/manual-review/packet.json"
        ),
        "review_packet_sha256": f"sha256:{SHA_B}",
        "reviewer_independence_ref": (
            "s3://edc-prod-evidence/phase20/current/manual-review/independence.json"
        ),
        "reviewer_independence_sha256": f"sha256:{SHA_C}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    return payload
