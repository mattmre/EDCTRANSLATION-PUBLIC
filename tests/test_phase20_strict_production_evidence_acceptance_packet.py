from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase20_strict_production_evidence_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase20_strict_production_evidence_acceptance_packet_template,
    phase20_strict_production_evidence_acceptance_packet_blockers,
    phase20_strict_production_evidence_acceptance_packet_contract,
    validate_phase20_strict_production_evidence_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase20-strict-production-evidence-acceptance-packet.template.json"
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


def test_phase20_strict_production_evidence_contract_metadata() -> None:
    contract = phase20_strict_production_evidence_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_production_evidence_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["requires_typed_production_artifacts"] is True
    assert contract["requires_artifact_transcript_review_digests"] is True
    assert contract["requires_signatures_and_reviewer_attestations"] is True
    assert contract["requires_freshness_redaction_retention_records"] is True
    assert contract["requires_strict_bhs_validation"] is True
    assert contract["requires_aggregate_ledger_linkage"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_current_commit_range_refs"] is True
    assert contract["requires_manual_reviewed_score_artifact"] is True
    assert contract["requires_external_artifact_review_acceptance"] is True
    assert (
        contract["requires_independent_reviewer_identity_authority_separation"] is True
    )
    assert contract["requires_review_decision_digest_refs"] is True
    assert (
        contract["requires_digest_coverage_redaction_and_blocker_inventory_refs"]
        is True
    )
    assert contract["rejects_placeholder_local_mock_proofs"] is True
    assert contract["rejects_score_100_overclaims"] is True
    assert contract["rejects_same_agent_or_self_review"] is True
    assert contract["rejects_external_acceptance_open_blockers"] is True
    assert contract["helper_claims_production_or_live_evidence"] is False
    assert contract["helper_claims_official_bhs_movement"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase20_strict_production_evidence_acceptance_packet_blockers()
    )


def test_phase20_strict_production_evidence_template_file_is_valid() -> None:
    result = load_phase20_strict_production_evidence_acceptance_packet_template(
        TEMPLATE
    )

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_strict_evidence_complete"] is False
    assert result["validated_production_evidence_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase20_strict_production_evidence_accepts_synthetic_complete_shape() -> None:
    result = _validate(_valid_packet())

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_strict_evidence_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["strict_bhs_manifest_ref"] == (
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
    assert result["external_review_reviewer_id"] == "phase20-external-reviewer"
    assert result["external_review_decision_ref"] == (
        "s3://edc-prod-evidence/phase20/current/external-review/decision.json"
    )
    assert result["external_review_artifact_bundle_ref"] == (
        "s3://edc-prod-evidence/phase20/current/external-review/artifact-bundle.zip"
    )
    assert result["validated_production_evidence_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


def test_phase20_strict_production_evidence_rejects_stale_or_mismatched_commit() -> (
    None
):
    payload = _valid_packet()
    stale_sha = "e" * 40
    payload["review_subject"]["current_commit_sha"] = stale_sha
    payload["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["strict_bhs_validation"]["reviewed_commit_sha"] = stale_sha
    payload["aggregate_ledger_linkage"]["reviewed_commit_range"] = (
        f"{BASE_SHA}..{stale_sha}"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "review_subject.reviewed_commit_sha does not match current HEAD"
        in (result["rejected"])
    )
    assert (
        "review_subject.reviewed_commit_range does not match current range"
        in (result["rejected"])
    )
    assert (
        "strict_bhs_validation.reviewed_commit_sha does not match current HEAD"
        in (result["rejected"])
    )
    assert (
        "aggregate_ledger_linkage.reviewed_commit_range does not match current range"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_strict_production_evidence_rejects_placeholder_local_and_mock_proofs() -> (
    None
):
    payload = _valid_packet()
    first = payload["production_evidence_acceptance"][0]
    first["typed_artifact"]["artifact_ref"] = "<path-to-production-artifact>"
    first["digest_refs"]["transcript_ref"] = "http://localhost:9000/transcript.txt"
    first["signatures"]["signer_attestation_ref"] = "mock://phase20/signer.json"
    payload["strict_bhs_validation"]["manifest_ref"] = (
        "docs/evidence-templates/phase20-strict-production-evidence-acceptance-packet.template.json"
    )
    payload["manual_review_score_artifact"]["score_artifact_ref"] = (
        "local://phase20/manual-score.json"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any(
        "typed_artifact.artifact_ref must reference a real production artifact" in item
        for item in result["rejected"]
    )
    assert any(
        "digest_refs.transcript_ref must not reference local/mock/dev/localhost" in item
        for item in result["rejected"]
    )
    assert any(
        "signatures.signer_attestation_ref must not reference local/mock/dev/localhost"
        in item
        for item in result["rejected"]
    )
    assert (
        "strict_bhs_validation.manifest_ref must not reference a template"
        in (result["rejected"])
    )
    assert any(
        "manual_review_score_artifact.score_artifact_ref must not reference "
        "local/mock/dev/localhost" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_strict_production_evidence_rejects_missing_artifact_classes() -> None:
    payload = _valid_packet()
    removed = payload["production_evidence_acceptance"].pop()

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        f"production_evidence_acceptance.{removed['evidence_class']}"
        in (result["missing"])
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_strict_production_evidence_rejects_invalid_signature_freshness_and_retention() -> (
    None
):
    payload = _valid_packet()
    first = payload["production_evidence_acceptance"][0]
    first["signatures"]["artifact_signature_sha256"] = "not-a-digest"
    first["signatures"]["signature_status"] = "approved"
    first["reviewer_attestation"]["independent"] = False
    first["freshness_record"]["fresh_as_of"] = "2026-04-01T00:00:00Z"
    first["freshness_record"]["max_age_hours"] = 24
    first["freshness_record"]["expires_at"] = "2026-05-23T00:00:00Z"
    first["redaction_record"]["scan_passed"] = False
    first["retention_record"]["retention_policy_sha256"] = "0" * 64
    first["retention_record"]["legal_hold_required"] = False

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any(
        "signatures.artifact_signature_sha256 must be SHA-256" in item
        for item in result["rejected"]
    )
    assert any(
        "signatures.signature_status is not an allowed value" in item
        for item in result["rejected"]
    )
    assert any(
        "reviewer_attestation.independent must be true" in item
        for item in result["rejected"]
    )
    assert any(
        "freshness_record.fresh_as_of is stale" in item for item in result["rejected"]
    )
    assert any(
        "freshness_record.expires_at must be after validation time" in item
        for item in result["rejected"]
    )
    assert any(
        "redaction_record.scan_passed must be true" in item
        for item in result["rejected"]
    )
    assert any(
        "retention_record.retention_policy_sha256 must be SHA-256" in item
        for item in result["rejected"]
    )
    assert any(
        "retention_record.legal_hold_required must be true" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_strict_production_evidence_rejects_score_100_overclaim() -> None:
    payload = _valid_packet()
    payload["strict_bhs_validation"]["claimable_100"] = True
    payload["strict_bhs_validation"]["official_bhs_score"] = 100
    payload["manual_review_score_artifact"]["official_bhs_score"] = 100
    payload["manual_review_score_artifact"]["claimable_100"] = True
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["operator_statement"] = "approved score100 claimable"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "strict_bhs_validation.claimable_100 must be false" in result["rejected"]
    assert (
        "strict_bhs_validation.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "manual_review_score_artifact.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "manual_review_score_artifact.claimable_100 must be false"
        in (result["rejected"])
    )
    assert "claimability_guardrails.claimable_100 must be false" in (result["rejected"])
    assert (
        "claimability_guardrails.claimable_bhs_100 must be false"
        in (result["rejected"])
    )
    assert any(
        "operator_statement must not contain fake accepted, approved, score100" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


def test_phase20_strict_production_evidence_rejects_missing_external_review_lane() -> (
    None
):
    payload = _valid_packet()
    del payload["external_artifact_review_acceptance"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "external_artifact_review_acceptance" in result["missing"]
    assert "external_artifact_review_acceptance.status must be one of" in " ".join(
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_strict_production_evidence_rejects_bad_external_review_acceptance() -> (
    None
):
    payload = _valid_packet()
    external = payload["external_artifact_review_acceptance"]
    external["reviewer_id"] = external["candidate_implementer_id"]
    external["reviewer_separation"] = "self-review"
    external["acceptance_decision_ref"] = "docs/evidence-templates/fake.template.json"
    external["artifact_bundle_sha256"] = "not-a-digest"
    external["decision_timestamp"] = "2026-04-01T00:00:00Z"
    external["decision_claims_official_bhs"] = True
    external["decision_claims_claimable_100"] = True
    external["open_blockers"] = ["manual score acceptance still missing"]
    external["reviewed_commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "external_artifact_review_acceptance.reviewer_id must differ from "
        "candidate_implementer_id"
    ) in result["rejected"]
    assert any(
        "external_artifact_review_acceptance.reviewer_separation" in item
        and "self-review" in item
        for item in result["rejected"]
    )
    assert (
        "external_artifact_review_acceptance.acceptance_decision_ref must not "
        "reference a template"
    ) in result["rejected"]
    assert (
        "external_artifact_review_acceptance.artifact_bundle_sha256 must be SHA-256"
    ) in result["rejected"]
    assert any(
        "external_artifact_review_acceptance.decision_timestamp is stale" in item
        for item in result["rejected"]
    )
    assert (
        "external_artifact_review_acceptance.decision_claims_official_bhs must be false"
    ) in result["rejected"]
    assert (
        "external_artifact_review_acceptance.decision_claims_claimable_100 must be false"
    ) in result["rejected"]
    assert (
        "external_artifact_review_acceptance.open_blockers must be empty"
        in (result["rejected"])
    )
    assert (
        "external_artifact_review_acceptance.reviewed_commit_range does not "
        "match current range"
    ) in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase20_strict_production_evidence_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        now=NOW,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    strict_manifest_ref = "s3://edc-prod-evidence/phase20/current/bhs-run/manifest.json"
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "supplied_shape_only"
    payload["template_notice"] = (
        "This supplied packet is local shape validation only and cannot raise "
        "official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-36-41-18-19-20",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T11:00:00Z",
        "binding_status": "current_head_range_bound",
    }
    payload["production_evidence_acceptance"] = [
        _evidence_entry(evidence_class, spec)
        for evidence_class, spec in sorted(PRODUCTION_EVIDENCE_REQUIREMENTS.items())
    ]
    payload["strict_bhs_validation"] = {
        "status": "real_ref_supplied",
        "manifest_ref": strict_manifest_ref,
        "manifest_sha256": f"sha256:{SHA_A}",
        "result_ref": "s3://edc-prod-evidence/phase20/current/bhs-run/result.json",
        "result_sha256": f"sha256:{SHA_B}",
        "command_transcript_ref": (
            "s3://edc-prod-evidence/phase20/current/bhs-run/command.txt"
        ),
        "command_transcript_sha256": f"sha256:{SHA_C}",
        "review_ref": "s3://edc-prod-evidence/phase20/current/bhs-run/review.json",
        "review_sha256": f"sha256:{SHA_D}",
        "exit_code": 1,
        "official_bhs_score": 0,
        "claimable_100": False,
        "blockers_present": True,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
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
        "strict_bhs_manifest_ref": strict_manifest_ref,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["pr_check_refs"] = {
        "status": "real_ref_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/20",
        "head_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "pr_body_ref": "s3://edc-prod-evidence/phase20/current/pr/body.md",
        "pr_body_sha256": f"sha256:{SHA_A}",
        "hosted_ci_ref": "https://github.com/acme/edc-translation/actions/runs/20",
        "hosted_ci_sha256": f"sha256:{SHA_B}",
        "check_run_summary_ref": (
            "s3://edc-prod-evidence/phase20/current/pr/check-summary.json"
        ),
        "check_run_summary_sha256": f"sha256:{SHA_C}",
        "checks": [
            {
                "name": "strict-phase20-production-evidence-pytest",
                "status": "real_ref_supplied",
                "check_ref": (
                    "s3://edc-prod-evidence/phase20/current/pr/checks/pytest.txt"
                ),
                "check_sha256": f"sha256:{SHA_D}",
                "exit_code": 0,
            }
        ],
    }
    payload["manual_review_score_artifact"] = {
        "status": "real_ref_supplied",
        "score_artifact_ref": (
            "s3://edc-prod-evidence/phase20/current/manual-review/score.json"
        ),
        "score_artifact_sha256": f"sha256:{SHA_A}",
        "review_packet_ref": (
            "s3://edc-prod-evidence/phase20/current/manual-review/packet.json"
        ),
        "review_packet_sha256": f"sha256:{SHA_B}",
        "reviewer_id": "phase20-independent-reviewer",
        "reviewer_independence_ref": (
            "s3://edc-prod-evidence/phase20/current/manual-review/independence.json"
        ),
        "reviewer_independence_sha256": f"sha256:{SHA_C}",
        "official_bhs_score": 0,
        "claimable_100": False,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["external_artifact_review_acceptance"] = {
        "status": "external_review_refs_supplied",
        "reviewer_id": "phase20-external-reviewer",
        "reviewer_identity_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/identity.json"
        ),
        "reviewer_identity_sha256": f"sha256:{SHA_A}",
        "reviewer_authority_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/authority.json"
        ),
        "reviewer_authority_sha256": f"sha256:{SHA_B}",
        "reviewer_independence_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/independence.json"
        ),
        "reviewer_independence_sha256": f"sha256:{SHA_C}",
        "reviewer_separation": "human",
        "reviewer_separation_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/separation.json"
        ),
        "reviewer_separation_sha256": f"sha256:{SHA_D}",
        "candidate_implementer_id": "codex-worker-phase20",
        "acceptance_decision_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/decision.json"
        ),
        "acceptance_decision_sha256": f"sha256:{SHA_E}",
        "decision_rationale_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/rationale.md"
        ),
        "decision_rationale_sha256": f"sha256:{SHA_A}",
        "decision_timestamp": "2026-05-24T10:45:00Z",
        "decision_claims_official_bhs": False,
        "decision_claims_claimable_100": False,
        "strict_packet_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/strict-packet.json"
        ),
        "strict_packet_sha256": f"sha256:{SHA_B}",
        "artifact_bundle_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/artifact-bundle.zip"
        ),
        "artifact_bundle_sha256": f"sha256:{SHA_C}",
        "digest_manifest_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/digest-manifest.json"
        ),
        "digest_manifest_sha256": f"sha256:{SHA_D}",
        "redaction_scan_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/redaction-scan.json"
        ),
        "redaction_scan_sha256": f"sha256:{SHA_E}",
        "blocker_inventory_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/blockers.json"
        ),
        "blocker_inventory_sha256": f"sha256:{SHA_A}",
        "unresolved_blockers_ref": (
            "s3://edc-prod-evidence/phase20/current/external-review/unresolved.json"
        ),
        "unresolved_blockers_sha256": f"sha256:{SHA_B}",
        "open_blockers": [],
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["remaining_blockers"] = [
        "external production artifact authentication pending",
        "independent manual score acceptance pending",
        "official BHS score remains 0 and claimable_100 remains false",
    ]
    return payload


def _evidence_entry(evidence_class: str, spec: dict) -> dict:
    base_ref = f"s3://edc-prod-evidence/phase20/current/production/{evidence_class}"
    return {
        "evidence_class": evidence_class,
        "env_var": spec["env"],
        "artifact_kind": spec["kind"],
        "required_controls": list(spec["controls"]),
        "status": "pending_external_acceptance",
        "typed_artifact": {
            "artifact_ref": f"{base_ref}/artifact.json",
            "artifact_type": "edc_translation_production_evidence",
            "artifact_requirement": evidence_class,
            "environment": "approved_staging",
        },
        "digest_refs": {
            "artifact_sha256": f"sha256:{SHA_A}",
            "transcript_ref": f"{base_ref}/validation-transcript.txt",
            "transcript_sha256": f"sha256:{SHA_B}",
            "review_ref": f"{base_ref}/review.json",
            "review_sha256": f"sha256:{SHA_C}",
        },
        "signatures": {
            "artifact_signature_ref": f"{base_ref}/artifact.sigstore.json",
            "artifact_signature_sha256": f"sha256:{SHA_D}",
            "signer_attestation_ref": f"{base_ref}/signer-attestation.json",
            "signer_attestation_sha256": f"sha256:{SHA_E}",
            "signature_status": "pending_external_signature_validation",
        },
        "reviewer_attestation": {
            "reviewer_id": f"phase20-independent-reviewer-{evidence_class}",
            "independent": True,
            "separation": "different-platform",
            "reviewed_at": "2026-05-24T10:15:00Z",
            "attestation_ref": f"{base_ref}/reviewer-attestation.json",
            "attestation_sha256": f"sha256:{SHA_A}",
        },
        "freshness_record": {
            "freshness_ref": f"{base_ref}/freshness.json",
            "freshness_sha256": f"sha256:{SHA_B}",
            "fresh_as_of": "2026-05-24T10:30:00Z",
            "max_age_hours": 168,
            "expires_at": "2026-05-31T10:30:00Z",
        },
        "redaction_record": {
            "redaction_ref": f"{base_ref}/redaction.json",
            "redaction_sha256": f"sha256:{SHA_C}",
            "secret_scan_ref": f"{base_ref}/secret-scan.json",
            "secret_scan_sha256": f"sha256:{SHA_D}",
            "contains_secret_values": False,
            "scan_passed": True,
        },
        "retention_record": {
            "retention_ref": f"{base_ref}/retention.json",
            "retention_sha256": f"sha256:{SHA_E}",
            "retention_policy_ref": f"{base_ref}/retention-policy.json",
            "retention_policy_sha256": f"sha256:{SHA_A}",
            "legal_hold_ref": f"{base_ref}/legal-hold.json",
            "legal_hold_sha256": f"sha256:{SHA_B}",
            "legal_hold_required": True,
            "retained_artifact_ref": f"{base_ref}/retained-artifact.sha256",
        },
        "current_commit": {
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
        },
    }
