from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.external_provider_contract_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    external_provider_contract_acceptance_packet_contract,
    external_provider_contract_acceptance_packet_summary,
    external_provider_contract_acceptance_packet_template,
    load_external_provider_contract_acceptance_packet_template,
    phase26_external_provider_contract_acceptance_packet_blockers,
    validate_external_provider_contract_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "external-provider-contract-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
OTHER_SHA = "e" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
SHA_A = "a1" * 32
SHA_B = "b2" * 32
SHA_C = "c3" * 32
SHA_D = "d4" * 32
SHA_E = "e5" * 32
SHA_F = "f6" * 32
SHA_1 = "10" * 32
SHA_2 = "21" * 32
SHA_3 = "32" * 32
SHA_4 = "43" * 32
SHA_5 = "54" * 32
SHA_6 = "65" * 32


def test_contract_is_fail_closed_and_bhk_371() -> None:
    contract = external_provider_contract_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-26"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_secret_managed_credentials_ref"] is True
    assert contract["requires_legal_residency_baa_or_equivalent_approval"] is True
    assert contract["requires_zero_retention_and_no_training_terms"] is True
    assert contract["requires_no_phi_corpus"] is True
    assert contract["requires_live_smoke_evidence_refs"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_plaintext_secrets"] is True
    assert contract["rejects_phi_corpus_claims"] is True
    assert contract["rejects_official_bhs_or_claimable_100_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase26_external_provider_contract_acceptance_packet_blockers()
    )


def test_template_file_validates_as_non_evidence() -> None:
    result = load_external_provider_contract_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["credential_refs_complete"] is True
    assert result["legal_terms_refs_complete"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_generated_template_matches_checked_in_contract() -> None:
    generated = external_provider_contract_acceptance_packet_template()
    checked_in = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    assert generated["artifact_type"] == checked_in["artifact_type"]
    assert generated["schema_version"] == checked_in["schema_version"]
    assert generated["brutal_honesty_kit"]["version"] == "3.7.1"
    assert generated["claimability_guardrails"]["official_bhs_score"] == 0
    assert generated["claimability_guardrails"]["claimable_100"] is False
    assert sorted(generated["acceptance_rules"]) == sorted(
        checked_in["acceptance_rules"]
    )


def test_valid_local_packet_shape_stays_nonclaiming() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = external_provider_contract_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["credential_refs_complete"] is True
    assert result["legal_terms_refs_complete"] is True
    assert result["no_phi_corpus_shape_valid"] is True
    assert result["live_smoke_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["provider_id"] == "approved-external-translation-provider"
    assert result["provider_region"] == "us-east-1"
    assert result["smoke_result_ref"] == (
        "evidence://phase26-external/smoke/result.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase26-external/bhs/aggregate.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase26-external/bhs/ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/26"
    assert result["reviewer_id"] == "phase26-independent-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_external_provider_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_template_as_supplied_evidence() -> None:
    template_payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = _validate(template_payload)

    assert result["packet_shape_valid"] is False
    assert (
        "external provider acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_plaintext_secret_keys_and_values() -> None:
    packet = _valid_packet()
    packet["credential_secret_refs"]["api_key"] = "redacted"
    packet["credential_secret_refs"]["credential_reference_name"] = (
        "sk-live-value-must-not-appear"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "credential_secret_refs.api_key must not contain plaintext secret keys"
        in result["rejected"]
    )
    assert (
        "credential_secret_refs.credential_reference_name must not contain plaintext secret values"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_phi_or_customer_corpus_claims() -> None:
    packet = _valid_packet()
    packet["no_phi_corpus"]["corpus_classification"] = "contains_phi"
    packet["no_phi_corpus"]["contains_phi"] = True
    packet["no_phi_corpus"]["contains_pii"] = True
    packet["no_phi_corpus"]["uses_real_customer_data"] = True
    packet["no_phi_corpus"]["allowed_for_external_provider_smoke"] = False

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "no_phi_corpus.corpus_classification must be non-PHI" in (
        result["rejected"]
    )
    assert "no_phi_corpus.contains_phi must be false" in result["rejected"]
    assert "no_phi_corpus.contains_pii must be false" in result["rejected"]
    assert "no_phi_corpus.uses_real_customer_data must be false" in (
        result["rejected"]
    )
    assert (
        "no_phi_corpus.allowed_for_external_provider_smoke must be true"
        in result["rejected"]
    )


def test_rejects_missing_legal_zero_retention_or_no_training_approval() -> None:
    packet = _valid_packet()
    packet["legal_residency_approval"]["provider_region"] = "eu-west-1"
    packet["legal_residency_approval"]["legal_approved"] = False
    packet["legal_residency_approval"]["baa_or_equivalent_approved"] = False
    packet["zero_retention_no_training_terms"]["zero_retention_enabled"] = False
    packet["zero_retention_no_training_terms"]["training_disabled"] = False
    packet["zero_retention_no_training_terms"]["data_used_for_training"] = True
    packet["zero_retention_no_training_terms"]["retention_window_hours"] = 24

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "legal_residency_approval.provider_region must be approved" in (
        result["rejected"]
    )
    assert "legal_residency_approval.legal_approved must be true" in (
        result["rejected"]
    )
    assert (
        "legal_residency_approval.baa_or_equivalent_approved must be true"
        in result["rejected"]
    )
    assert (
        "zero_retention_no_training_terms.zero_retention_enabled must be true"
        in result["rejected"]
    )
    assert (
        "zero_retention_no_training_terms.training_disabled must be true"
        in result["rejected"]
    )
    assert (
        "zero_retention_no_training_terms.data_used_for_training must be false"
        in result["rejected"]
    )
    assert (
        "zero_retention_no_training_terms.retention_window_hours must be 0"
        in result["rejected"]
    )


def test_rejects_placeholder_template_mock_and_bad_live_smoke_refs() -> None:
    packet = _valid_packet()
    packet["live_smoke_evidence_refs"]["smoke_result_ref"] = (
        "docs/evidence-templates/external-provider-contract-acceptance-packet.template.json"
    )
    packet["live_smoke_evidence_refs"]["request_artifact_ref"] = (
        "<placeholder-request>"
    )
    packet["live_smoke_evidence_refs"]["command_transcript_ref"] = (
        "http://localhost:9000/mock-smoke.jsonl"
    )
    packet["live_smoke_evidence_refs"]["mock_provider_used"] = True
    packet["live_smoke_evidence_refs"]["plaintext_secret_observed"] = True
    packet["live_smoke_evidence_refs"]["corpus_bound_to_no_phi_review"] = False

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("must not reference a template" in item for item in result["rejected"])
    assert any("must not be a placeholder" in item for item in result["rejected"])
    assert any("local/mock/dev proof" in item for item in result["rejected"])
    assert "live_smoke_evidence_refs.mock_provider_used must be false" in (
        result["rejected"]
    )
    assert "live_smoke_evidence_refs.plaintext_secret_observed must be false" in (
        result["rejected"]
    )
    assert (
        "live_smoke_evidence_refs.corpus_bound_to_no_phi_review must be true"
        in result["rejected"]
    )


def test_rejects_stale_commit_range_and_pr_head() -> None:
    packet = _valid_packet()
    stale_range = f"{BASE_SHA}..{OTHER_SHA}"
    packet["current_commit_binding"]["commit_sha"] = OTHER_SHA
    packet["current_commit_binding"]["commit_range"] = stale_range
    packet["live_smoke_evidence_refs"]["current_commit_sha"] = OTHER_SHA
    packet["live_smoke_evidence_refs"]["reviewed_commit_range"] = stale_range
    packet["aggregate_ledger_refs"]["current_commit_sha"] = OTHER_SHA
    packet["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    packet["pr_check_refs"]["pr_head_sha"] = OTHER_SHA

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "current_commit_binding.commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "current_commit_binding.commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "live_smoke_evidence_refs.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.reviewed_commit_range does not match range" in (
        result["rejected"]
    )
    assert "pr_check_refs.pr_head_sha does not match current HEAD" in result["rejected"]


def test_rejects_official_bhs_production_live_and_claimable_overclaims() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "production_validated"
    packet["aggregate_ledger_refs"]["aggregate_claims_claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["phase26_claimable_100"] = True
    packet["claimability_guardrails"]["production_or_live_bhs_claimed"] = True
    packet["claimability_guardrails"]["external_provider_contract_reviewed_live"] = True
    packet["reviewer_approval"]["review_status"] = "approved"
    packet["reviewer_approval"]["review_notes_ref"] = (
        "evidence://phase26-external/review/official-bhs-100.md"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert f"evidence_status must be {PACKET_EVIDENCE_STATUS}" in result["rejected"]
    assert "evidence_status must not be claiming" in result["rejected"]
    assert "aggregate_ledger_refs.aggregate_claims_claimable_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.phase26_claimable_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.production_or_live_bhs_claimed must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.external_provider_contract_reviewed_live must be false"
        in result["rejected"]
    )
    assert "reviewer_approval.review_status must be nonclaiming" in result["rejected"]
    assert any("overclaim text" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_external_provider_contract_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    packet = deepcopy(_template_payload())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = PACKET_EVIDENCE_STATUS
    packet["template_notice"] = (
        "Supplied local shape only; this packet does not raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/bhs-lowest-26-27-32-39-40",
        "generated_at": "2026-05-24T18:00:00Z",
        "acceptance_scope": "PHASE-26 external provider contract shape review",
    }
    packet["credential_secret_refs"] = {
        "provider_id": "approved-external-translation-provider",
        "provider_contract_ref": (
            "evidence://phase26-external/contracts/provider-contract.json"
        ),
        "provider_contract_sha256": SHA_A,
        "secret_manager_ref": "evidence://phase26-external/secrets/manager-ref.json",
        "secret_manager_sha256": SHA_B,
        "credential_reference_name": "vault:kv/edc/phase26/provider",
        "credential_scope_ref": "evidence://phase26-external/secrets/scope.json",
        "credential_scope_sha256": SHA_C,
        "credential_rotation_policy_ref": (
            "evidence://phase26-external/secrets/rotation-policy.json"
        ),
        "credential_rotation_policy_sha256": SHA_D,
        "credentials_are_secret_managed": True,
        "no_plaintext_secret_values": True,
        "review_status": "reviewed_provider_contract_shape_only",
    }
    packet["legal_residency_approval"] = {
        "legal_approval_ref": "evidence://phase26-external/legal/approval.json",
        "legal_approval_sha256": SHA_E,
        "residency_approval_ref": "evidence://phase26-external/legal/residency.json",
        "residency_approval_sha256": SHA_F,
        "baa_or_equivalent_ref": "evidence://phase26-external/legal/baa.json",
        "baa_or_equivalent_sha256": SHA_1,
        "data_processing_terms_ref": "evidence://phase26-external/legal/dpa.json",
        "data_processing_terms_sha256": SHA_2,
        "provider_region": "us-east-1",
        "approved_residency_regions": ["us-east-1", "us-east-2"],
        "approval_scope": "baa_or_equivalent",
        "legal_approved": True,
        "residency_approved": True,
        "baa_or_equivalent_approved": True,
        "review_status": "reviewer_approval_refs_supplied",
    }
    packet["zero_retention_no_training_terms"] = {
        "zero_retention_terms_ref": (
            "evidence://phase26-external/legal/zero-retention.json"
        ),
        "zero_retention_terms_sha256": SHA_3,
        "no_training_terms_ref": "evidence://phase26-external/legal/no-training.json",
        "no_training_terms_sha256": SHA_4,
        "provider_policy_ref": "evidence://phase26-external/legal/provider-policy.json",
        "provider_policy_sha256": SHA_5,
        "zero_retention_enabled": True,
        "training_disabled": True,
        "data_used_for_training": False,
        "retention_window_hours": 0,
        "provider_logs_disabled": True,
        "review_status": "reviewer_approval_refs_supplied",
    }
    packet["no_phi_corpus"] = {
        "corpus_ref": "evidence://phase26-external/corpus/no-phi-corpus.jsonl",
        "corpus_sha256": SHA_6,
        "corpus_card_ref": "evidence://phase26-external/corpus/card.md",
        "corpus_card_sha256": SHA_A,
        "corpus_classification": "approved_internal_non_phi",
        "deidentification_review_ref": (
            "evidence://phase26-external/corpus/deidentification-review.json"
        ),
        "deidentification_review_sha256": SHA_B,
        "allowed_for_external_provider_smoke": True,
        "contains_phi": False,
        "contains_pii": False,
        "uses_real_customer_data": False,
        "review_status": "reviewed_provider_contract_shape_only",
    }
    packet["live_smoke_evidence_refs"] = {
        "smoke_result_ref": "evidence://phase26-external/smoke/result.json",
        "smoke_result_sha256": SHA_C,
        "request_artifact_ref": (
            "evidence://phase26-external/smoke/request.redacted.json"
        ),
        "request_artifact_sha256": SHA_D,
        "response_artifact_ref": (
            "evidence://phase26-external/smoke/response.redacted.json"
        ),
        "response_artifact_sha256": SHA_E,
        "command_transcript_ref": (
            "evidence://phase26-external/smoke/command-transcript.txt"
        ),
        "command_transcript_sha256": SHA_F,
        "provider_status_ref": "evidence://phase26-external/smoke/provider-status.json",
        "provider_status_sha256": SHA_1,
        "request_response_binding_ref": (
            "evidence://phase26-external/smoke/request-response-binding.json"
        ),
        "request_response_binding_sha256": SHA_2,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "live_request_executed": True,
        "mock_provider_used": False,
        "plaintext_secret_observed": False,
        "corpus_bound_to_no_phi_review": True,
        "review_status": "reviewed_provider_contract_shape_only",
    }
    packet["current_commit_binding"] = {
        "repository": "EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-26-27-32-39-40",
        "commit_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "git_status_ref": "evidence://phase26-external/git/status.txt",
        "git_status_sha256": SHA_3,
    }
    packet["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": "evidence://phase26-external/bhs/aggregate.json",
        "aggregate_breakdown_sha256": SHA_4,
        "bhs_ledger_ref": "evidence://phase26-external/bhs/ledger.jsonl",
        "bhs_ledger_sha256": SHA_5,
        "phase26_ledger_entry_ref": (
            "evidence://phase26-external/bhs/phase26-ledger-entry.json"
        ),
        "phase26_ledger_entry_sha256": SHA_6,
        "refs_bind_current_commit": True,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "aggregate_claims_claimable_100": False,
    }
    packet["pr_check_refs"] = {
        "pr_ref": "https://github.com/acme/edc-translation/pull/26",
        "pr_head_sha": HEAD_SHA,
        "required_checks_ref": "evidence://phase26-external/pr/required-checks.json",
        "required_checks_sha256": SHA_A,
        "hosted_checks_ref": "evidence://phase26-external/pr/hosted-checks.json",
        "hosted_checks_sha256": SHA_B,
        "focused_test_result_ref": (
            "evidence://phase26-external/pr/focused-test-result.txt"
        ),
        "focused_test_result_sha256": SHA_C,
        "checks_bind_current_commit": True,
    }
    packet["reviewer_approval"] = {
        "reviewer_id": "phase26-independent-reviewer",
        "reviewer_identity_ref": "evidence://phase26-external/review/identity.json",
        "reviewer_identity_sha256": SHA_D,
        "approval_ref": "evidence://phase26-external/review/approval.json",
        "approval_sha256": SHA_E,
        "review_notes_ref": "evidence://phase26-external/review/notes.md",
        "review_notes_sha256": SHA_F,
        "reviewed_at": "2026-05-24T18:01:00Z",
        "review_status": "reviewer_approval_refs_supplied",
        "independent_reviewer": True,
        "reviewer_not_author": True,
        "reviewer_accepts_shape_only": True,
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "phase26_claimable_100": False,
        "production_or_live_bhs_claimed": False,
        "helper_verifies_artifact_existence": False,
        "references_verified_by_helper": False,
        "local_shape_only": True,
        "template_is_evidence": False,
        "external_provider_contract_reviewed_live": False,
        "official_score_authority_attached": False,
    }
    return packet
