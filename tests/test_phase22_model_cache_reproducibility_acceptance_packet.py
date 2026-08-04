from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.model_cache_reproducibility_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_model_cache_reproducibility_acceptance_packet_template,
    model_cache_reproducibility_acceptance_packet_template,
    phase22_model_cache_reproducibility_acceptance_packet_blockers,
    phase22_model_cache_reproducibility_acceptance_packet_contract,
    validate_model_cache_reproducibility_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "model-cache-reproducibility-acceptance-packet.template.json"
)
HEAD_SHA = "1234567890abcdef1234567890abcdef12345678"
BASE_SHA = "abcdef0123456789abcdef0123456789abcdef01"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64


def test_phase22_model_cache_contract_is_nonclaiming_and_bhk_371() -> None:
    contract = phase22_model_cache_reproducibility_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-22"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["local_shape_only"] is True
    assert contract["helper_verifies_artifact_existence"] is False
    assert contract["helper_verifies_digest_contents"] is False
    assert contract["helper_reproduces_model_cache"] is False
    assert contract["helper_claims_production_or_live_evidence"] is False
    assert contract["helper_claims_official_bhs_movement"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["rejects_live_production_or_official_bhs_claims"] is True
    assert (
        contract["remaining_blockers_for_bhs_100"]
        == phase22_model_cache_reproducibility_acceptance_packet_blockers()
    )


def test_template_file_is_valid_non_evidence_shape() -> None:
    result = load_model_cache_reproducibility_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_model_cache_acceptance_shape_valid"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_generated_template_matches_checked_in_contract() -> None:
    template = model_cache_reproducibility_acceptance_packet_template()
    checked_in = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    assert template["artifact_type"] == checked_in["artifact_type"]
    assert template["schema_version"] == checked_in["schema_version"]
    assert template["brutal_honesty_kit"]["version"] == "3.7.1"
    assert template["claimability_guardrails"]["official_bhs_score"] == 0
    assert template["claimability_guardrails"]["claimable_100"] is False
    assert sorted(template["acceptance_rules"]) == sorted(
        checked_in["acceptance_rules"]
    )


def test_synthetic_complete_packet_shape_stays_score_zero() -> None:
    result = _validate(_packet())

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_model_cache_acceptance_shape_valid"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_official_bhs_movement"] is False
    assert result["summary"] == {
        "local_shape_only": True,
        "packet_shape_valid": True,
        "requires_real_approved_model_cache_manifest": True,
        "requires_real_cache_reproduction": True,
        "requires_real_license_approval": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
    }


def test_rejects_template_used_as_supplied_evidence() -> None:
    payload = _packet()
    payload["template_only"] = True
    payload["evidence_status"] = "template_non_evidence"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "template_only must be false" in result["rejected"]
    assert any("evidence_status must be one of" in item for item in result["rejected"])


def test_rejects_missing_model_cache_manifest_section() -> None:
    payload = _packet()
    del payload["model_cache_manifest"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "model_cache_manifest" in result["missing"]
    assert "model_cache_manifest" not in result["validated_sections"]


def test_rejects_placeholders_template_refs_and_local_mock_proof() -> None:
    payload = _packet()
    payload["model_cache_manifest"]["manifest_ref"] = "<manifest-ref>"
    payload["reproduced_cache_evidence"]["reproduction_run_ref"] = (
        "docs/evidence-templates/model-cache-reproducibility-acceptance-packet.template.json"
    )
    payload["runtime_load_smoke_refs"]["command_transcript_ref"] = (
        "http://localhost:8080/mock-cache-smoke.json"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "model_cache_manifest.manifest_ref must not be a placeholder in a supplied packet"
        in result["rejected"]
    )
    assert any("must not reference a template" in item for item in result["rejected"])
    assert any("local/mock/dev proof" in item for item in result["rejected"])


def test_rejects_incomplete_model_cache_reproduction_and_license_review() -> None:
    payload = _packet()
    payload["model_cache_manifest"]["artifact_count"] = 0
    payload["reproduced_cache_evidence"]["reproduced_from_clean_checkout"] = False
    payload["reproduced_cache_evidence"]["hashes_match_manifest"] = False
    payload["approved_license_chain"]["approved_licenses"] = []
    payload["approved_license_chain"]["reviewer_approved"] = False
    payload["runtime_load_smoke_refs"]["model_loaded"] = False
    payload["runtime_load_smoke_refs"]["mock_provider_used"] = True

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "model_cache_manifest.artifact_count must be an integer >= 1" in (
        result["rejected"]
    )
    assert (
        "reproduced_cache_evidence.reproduced_from_clean_checkout must be true"
        in result["rejected"]
    )
    assert (
        "reproduced_cache_evidence.hashes_match_manifest must be true"
        in result["rejected"]
    )
    assert (
        "approved_license_chain.approved_licenses must be a non-empty list of license identifiers"
        in result["rejected"]
    )
    assert "approved_license_chain.reviewer_approved must be true" in (
        result["rejected"]
    )
    assert "runtime_load_smoke_refs.model_loaded must be true" in result["rejected"]
    assert "runtime_load_smoke_refs.mock_provider_used must be false" in (
        result["rejected"]
    )


def test_rejects_live_production_official_bhs_and_score_100_overclaims() -> None:
    payload = _packet()
    payload["evidence_status"] = "production_live_official_bhs_validated"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["phase22_claimable_100"] = True
    payload["claimability_guardrails"]["production_or_live_bhs_claimed"] = True
    payload["claimability_guardrails"]["helper_verifies_artifact_existence"] = True
    payload["reviewer_approval"]["review_status"] = "approved"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("evidence_status must be one of" in item for item in result["rejected"])
    assert any(
        "evidence_status must not claim official/live/production evidence" in item
        for item in result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.phase22_claimable_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.production_or_live_bhs_claimed must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.helper_verifies_artifact_existence must be false"
        in result["rejected"]
    )
    assert any("must not claim ready/approved/score100/claimable" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_stale_or_mismatched_commit_binding() -> None:
    payload = _packet()
    payload["current_commit_binding"]["commit_sha"] = OTHER_SHA
    payload["current_commit_binding"]["commit_range"] = f"{BASE_SHA}..{OTHER_SHA}"
    payload["model_digest_provenance"]["reviewed_commit_sha"] = OTHER_SHA
    payload["pr_check_refs"]["pr_head_sha"] = OTHER_SHA

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "current_commit_binding.commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "current_commit_binding.commit_range does not match current range" in (
        result["rejected"]
    )
    assert any("reviewed_commit_range must match current range" in item for item in result["rejected"])
    assert result["claimable_100"] is False


def test_rejects_invalid_sha256_digests() -> None:
    payload = _packet()
    payload["model_digest_provenance"]["weights_sha256"] = "not-a-digest"
    payload["approved_license_chain"]["license_chain_sha256"] = "sha256:abc"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "model_digest_provenance.weights_sha256 must be a SHA-256 digest" in (
        result["rejected"]
    )
    assert "approved_license_chain.license_chain_sha256 must be a SHA-256 digest" in (
        result["rejected"]
    )


def test_rejects_malformed_commit_range_structure() -> None:
    payload = _packet()
    # Structurally malformed range: ends are not 40-char git SHAs even though
    # the value contains the "..".
    payload["current_commit_binding"]["commit_range"] = "base..head"
    for section in (
        "model_cache_manifest",
        "reproduced_cache_evidence",
        "approved_license_chain",
        "model_digest_provenance",
        "runtime_load_smoke_refs",
    ):
        payload[section]["reviewed_commit_range"] = "base..head"

    # Validate against the packet's own (malformed) range so the failure is the
    # structural check, not the "does not match current range" check.
    result = validate_model_cache_reproducibility_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range="base..head",
    )

    assert result["packet_shape_valid"] is False
    assert any(
        "current_commit_binding.commit_range must be <base-sha>..<head-sha>" in item
        for item in result["rejected"]
    )


def test_rejects_commit_range_head_not_matching_commit_sha() -> None:
    payload = _packet()
    # Well-formed SHAs on both ends, but the range head is not the bound
    # commit_sha (a real local consistency defect).
    mismatched_range = f"{BASE_SHA}..{OTHER_SHA}"
    payload["current_commit_binding"]["commit_range"] = mismatched_range
    for section in (
        "model_cache_manifest",
        "reproduced_cache_evidence",
        "approved_license_chain",
        "model_digest_provenance",
        "runtime_load_smoke_refs",
    ):
        payload[section]["reviewed_commit_range"] = mismatched_range

    result = validate_model_cache_reproducibility_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=mismatched_range,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "current_commit_binding.commit_range head must equal commit_sha"
        in result["rejected"]
    )


def _validate(payload: dict) -> dict:
    return validate_model_cache_reproducibility_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "supplied_shape_only"
    payload["generated_at"] = "2026-05-24T16:30:00Z"
    payload["template_notice"] = "Synthetic packet validates local shape only."
    payload["model_cache_manifest"] = {
        "manifest_ref": "s3://edc-prod-evidence/phase22/current/cache/manifest.json",
        "manifest_sha256": f"sha256:{SHA_A}",
        "manifest_version": "phase22-model-cache-manifest.v1",
        "artifact_count": 2,
        "approved_manifest_review_ref": (
            "s3://edc-prod-evidence/phase22/current/cache/manifest-review.json"
        ),
        "approved_manifest_review_sha256": f"sha256:{SHA_B}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "approval_status": "shape_only_reviewed",
    }
    payload["reproduced_cache_evidence"] = {
        "reproduction_run_ref": (
            "s3://edc-prod-evidence/phase22/current/cache/reproduction-run.json"
        ),
        "reproduction_run_sha256": f"sha256:{SHA_C}",
        "fresh_checkout_ref": (
            "s3://edc-prod-evidence/phase22/current/cache/fresh-checkout.json"
        ),
        "fresh_checkout_sha256": f"sha256:{SHA_D}",
        "regenerated_hashes_ref": (
            "s3://edc-prod-evidence/phase22/current/cache/regenerated-hashes.json"
        ),
        "regenerated_hashes_sha256": f"sha256:{SHA_E}",
        "cache_path_boundary_ref": (
            "s3://edc-prod-evidence/phase22/current/cache/cache-boundary.json"
        ),
        "cache_path_boundary_sha256": f"sha256:{SHA_F}",
        "reproduced_from_clean_checkout": True,
        "hashes_match_manifest": True,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "review_status": "shape_only_reviewed",
    }
    payload["approved_license_chain"] = {
        "license_chain_ref": (
            "s3://edc-prod-evidence/phase22/current/license/license-chain.json"
        ),
        "license_chain_sha256": f"sha256:{SHA_A}",
        "acquisition_evidence_ref": (
            "s3://edc-prod-evidence/phase22/current/license/acquisition.json"
        ),
        "acquisition_evidence_sha256": f"sha256:{SHA_B}",
        "license_review_ref": (
            "s3://edc-prod-evidence/phase22/current/license/review.json"
        ),
        "license_review_sha256": f"sha256:{SHA_C}",
        "approved_licenses": ["Apache-2.0", "MIT"],
        "reviewer_approved": True,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["model_digest_provenance"] = {
        "model_id": "nllb-200-distilled-600m-ct2-approved",
        "source_model_id": "facebook/nllb-200-distilled-600M",
        "revision": "8f987abcdef01234567890abcdef012345678901",
        "weights_sha256": f"sha256:{SHA_D}",
        "provenance_ref": (
            "s3://edc-prod-evidence/phase22/current/provenance/provenance.json"
        ),
        "provenance_sha256": f"sha256:{SHA_E}",
        "sbom_ref": "s3://edc-prod-evidence/phase22/current/provenance/sbom.json",
        "sbom_sha256": f"sha256:{SHA_F}",
        "slsa_provenance_ref": (
            "s3://edc-prod-evidence/phase22/current/provenance/slsa.json"
        ),
        "intoto_attestation_sha256": f"sha256:{SHA_A}",
        "digest_review_ref": (
            "s3://edc-prod-evidence/phase22/current/provenance/digest-review.json"
        ),
        "digest_review_sha256": f"sha256:{SHA_B}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["runtime_load_smoke_refs"] = {
        "smoke_result_ref": (
            "s3://edc-prod-evidence/phase22/current/runtime/load-smoke.json"
        ),
        "smoke_result_sha256": f"sha256:{SHA_C}",
        "runtime_config_ref": (
            "s3://edc-prod-evidence/phase22/current/runtime/config.json"
        ),
        "runtime_config_sha256": f"sha256:{SHA_D}",
        "command_transcript_ref": (
            "s3://edc-prod-evidence/phase22/current/runtime/transcript.txt"
        ),
        "command_transcript_sha256": f"sha256:{SHA_E}",
        "model_loaded": True,
        "response_bound_to_model_digest": True,
        "mock_provider_used": False,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "review_status": "shape_only_reviewed",
    }
    payload["current_commit_binding"] = {
        "repository": "EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-44-16-22-24-25",
        "commit_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "git_status_ref": "s3://edc-prod-evidence/phase22/current/git/status.txt",
        "git_status_sha256": f"sha256:{SHA_F}",
    }
    payload["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": (
            "s3://edc-prod-evidence/phase22/current/bhs/aggregate.json"
        ),
        "aggregate_breakdown_sha256": f"sha256:{SHA_A}",
        "bhs_ledger_ref": "s3://edc-prod-evidence/phase22/current/bhs/ledger.jsonl",
        "bhs_ledger_sha256": f"sha256:{SHA_B}",
        "phase22_ledger_entry_ref": (
            "s3://edc-prod-evidence/phase22/current/bhs/ledger-row-22.json"
        ),
        "phase22_ledger_entry_sha256": f"sha256:{SHA_C}",
        "refs_bind_current_commit": True,
    }
    payload["pr_check_refs"] = {
        "pr_ref": "https://example.invalid/pr/22",
        "pr_head_sha": HEAD_SHA,
        "required_checks_ref": "https://example.invalid/checks/required/22",
        "required_checks_sha256": f"sha256:{SHA_D}",
        "hosted_checks_ref": "https://example.invalid/checks/hosted/22",
        "hosted_checks_sha256": f"sha256:{SHA_E}",
        "focused_test_result_ref": "https://example.invalid/checks/focused/22",
        "focused_test_result_sha256": f"sha256:{SHA_F}",
    }
    payload["reviewer_approval"] = {
        "reviewer_id": "independent-reviewer-phase22",
        "reviewer_identity_ref": (
            "s3://edc-prod-evidence/phase22/current/review/reviewer.json"
        ),
        "reviewer_identity_sha256": f"sha256:{SHA_A}",
        "approval_ref": "s3://edc-prod-evidence/phase22/current/review/approval.json",
        "approval_sha256": f"sha256:{SHA_B}",
        "review_notes_ref": "s3://edc-prod-evidence/phase22/current/review/notes.md",
        "review_notes_sha256": f"sha256:{SHA_C}",
        "reviewed_at": "2026-05-24T16:31:00Z",
        "review_status": "reviewer_approval_refs_supplied",
        "independent_reviewer": True,
        "reviewer_not_author": True,
    }
    return payload
