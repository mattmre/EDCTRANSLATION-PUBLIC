from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.external_provider_current_head_smoke_closure_acceptance_packet import (
    CURRENT_PHASE26_SCORE_CONTEXT,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    external_provider_current_head_smoke_closure_acceptance_packet_template,
    load_external_provider_current_head_smoke_closure_acceptance_packet_template,
    phase26_external_provider_current_head_smoke_closure_acceptance_packet_blockers,
    phase26_external_provider_current_head_smoke_closure_acceptance_packet_contract,
    phase26_external_provider_current_head_smoke_closure_acceptance_packet_summary,
    validate_external_provider_current_head_smoke_closure_acceptance_packet,
    validate_external_provider_current_head_smoke_closure_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "external-provider-current-head-smoke-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
OTHER_SHA = "e" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase26"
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
SHA_7 = "76" * 32
SHA_8 = "87" * 32
SHA_9 = "98" * 32


def test_contract_is_fail_closed_current_head_and_nonclaiming() -> None:
    contract = (
        phase26_external_provider_current_head_smoke_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == "PHASE-26"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_secret_managed_credentials"] is True
    assert contract["requires_legal_residency_baa_or_equivalent_approval"] is True
    assert contract["requires_zero_retention_and_no_training_terms"] is True
    assert contract["requires_no_phi_corpus"] is True
    assert contract["requires_reviewed_live_smoke_evidence"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["requires_fresh_refs"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_reviewer_approval"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["rejects_official_bhs_or_bhs100_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["phase26_score_context"] == CURRENT_PHASE26_SCORE_CONTEXT
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase26_external_provider_current_head_smoke_closure_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = (
        load_external_provider_current_head_smoke_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = (
        validate_external_provider_current_head_smoke_closure_acceptance_packet_template(
            external_provider_current_head_smoke_closure_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["current_head_smoke_closure_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["phase26_score_context"] == CURRENT_PHASE26_SCORE_CONTEXT
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["local_shape_validation_can_raise_official_bhs"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_valid_current_head_packet_validates_shape_only() -> None:
    payload = _valid_packet()
    result = _validate(payload)
    summary = (
        phase26_external_provider_current_head_smoke_closure_acceptance_packet_summary(
            payload,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
            implementer_id=IMPLEMENTER_ID,
        )
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["current_head_smoke_closure_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["provider_id"] == "approved-external-translation-provider"
    assert result["provider_region"] == "us-east-1"
    assert result["secret_manager_ref"] == (
        "evidence://phase26/current-head/secrets/manager-ref.json"
    )
    assert result["no_phi_corpus_ref"] == (
        "evidence://phase26/current-head/corpus/no-phi-corpus.jsonl"
    )
    assert result["smoke_result_ref"] == (
        "evidence://phase26/current-head/smoke/result.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase26/current-head/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase26/current-head/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/26"
    assert result["reviewer_id"] == "phase26-independent-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False


def test_rejects_template_as_packet_placeholders_and_bad_refs() -> None:
    template_payload = _template_payload()
    template_result = _validate(template_payload)

    payload = _valid_packet()
    payload["reviewed_live_smoke_evidence"]["smoke_result_ref"] = "<placeholder>"
    payload["credential_secret_refs"]["provider_contract_ref"] = (
        "docs/evidence-templates/"
        "external-provider-current-head-smoke-closure-acceptance-packet.template.json"
    )
    payload["reviewed_live_smoke_evidence"]["provider_status_ref"] = (
        "http://localhost:9000/mock-provider-status.json"
    )

    result = _validate(payload)

    assert template_result["packet_shape_valid"] is False
    assert (
        "PHASE-26 current-HEAD smoke closure template must not be used as evidence"
        in template_result["rejected"]
    )
    assert result["packet_shape_valid"] is False
    assert any("must not contain placeholders" in item for item in result["rejected"])
    assert any("must not reference a template" in item for item in result["rejected"])
    assert any("localhost-only refs" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def test_rejects_missing_secret_legal_zero_retention_and_no_phi_controls() -> None:
    payload = _valid_packet()
    payload["credential_secret_refs"]["credentials_are_secret_managed"] = False
    payload["credential_secret_refs"]["no_plaintext_secret_values"] = False
    payload["credential_secret_refs"]["plaintext_secret_observed"] = True
    payload["legal_residency_baa_approval"]["provider_region"] = "eu-west-1"
    payload["legal_residency_baa_approval"]["legal_approved"] = False
    payload["legal_residency_baa_approval"]["residency_approved"] = False
    payload["legal_residency_baa_approval"]["baa_or_equivalent_approved"] = False
    payload["zero_retention_no_training_terms"]["zero_retention_enabled"] = False
    payload["zero_retention_no_training_terms"]["training_disabled"] = False
    payload["zero_retention_no_training_terms"]["data_used_for_training"] = True
    payload["zero_retention_no_training_terms"]["retention_window_hours"] = 24
    payload["no_phi_corpus"]["contains_phi"] = True
    payload["no_phi_corpus"]["contains_pii"] = True
    payload["no_phi_corpus"]["uses_real_customer_data"] = True

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "credential_secret_refs.credentials_are_secret_managed must be true"
        in result["rejected"]
    )
    assert (
        "credential_secret_refs.no_plaintext_secret_values must be true"
        in result["rejected"]
    )
    assert "credential_secret_refs.plaintext_secret_observed must be false" in (
        result["rejected"]
    )
    assert "legal_residency_baa_approval.provider_region must be approved" in (
        result["rejected"]
    )
    assert (
        "legal_residency_baa_approval.baa_or_equivalent_approved must be true"
        in result["rejected"]
    )
    assert (
        "zero_retention_no_training_terms.retention_window_hours must be 0"
        in result["rejected"]
    )
    assert "no_phi_corpus.contains_phi must be false" in result["rejected"]
    assert "no_phi_corpus.uses_real_customer_data must be false" in (
        result["rejected"]
    )


def test_rejects_stale_head_range_and_freshness_gaps() -> None:
    payload = _valid_packet()
    stale_range = f"{BASE_SHA}..{OTHER_SHA}"
    payload["review_subject"]["current_head_sha"] = OTHER_SHA
    payload["credential_secret_refs"]["reviewed_commit_range"] = stale_range
    payload["reviewed_live_smoke_evidence"]["current_head_sha"] = OTHER_SHA
    payload["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    payload["pr_check_refs"]["head_sha"] = OTHER_SHA
    payload["reviewer_approval_refs"]["current_head_sha"] = OTHER_SHA
    payload["freshness_policy"]["oldest_provider_artifact_at"] = (
        "2026-05-22T12:00:00Z"
    )
    payload["freshness_policy"]["stale_after"] = "2026-05-24T12:00:00Z"
    payload["freshness_policy"]["all_provider_refs_within_window"] = False
    payload["credential_secret_refs"]["status"] = "stale"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "credential_secret_refs.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert (
        "reviewed_live_smoke_evidence.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert "pr_check_refs.head_sha does not match current HEAD" in result["rejected"]
    assert "credential_secret_refs.status must be a nonclaiming packet status" in (
        result["rejected"]
    )
    assert "credential_secret_refs.status must not mark data stale or expired" in (
        result["rejected"]
    )
    assert "freshness_policy.stale_after must be after generated_at" in (
        result["rejected"]
    )
    assert "freshness_policy.all_provider_refs_within_window must be true" in (
        result["rejected"]
    )
    assert any("is stale for the configured freshness window" in item for item in result["rejected"])


def test_rejects_mock_live_smoke_and_secret_like_values() -> None:
    payload = _valid_packet()
    payload["reviewed_live_smoke_evidence"]["provider_id"] = "mock_openai"
    payload["reviewed_live_smoke_evidence"]["model_id"] = "fixture-model"
    payload["reviewed_live_smoke_evidence"]["mock_provider_used"] = True
    payload["reviewed_live_smoke_evidence"]["live_request_executed"] = False
    payload["reviewed_live_smoke_evidence"][
        "request_response_artifacts_reviewed"
    ] = False
    payload["credential_secret_refs"]["api_key"] = "redacted"
    payload["credential_secret_refs"]["credential_reference_name"] = (
        "sk-live-value-must-not-appear"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "reviewed_live_smoke_evidence.provider_id must not be mock/fake" in (
        result["rejected"]
    )
    assert "reviewed_live_smoke_evidence.model_id must not be mock/fixture" in (
        result["rejected"]
    )
    assert "reviewed_live_smoke_evidence.mock_provider_used must be false" in (
        result["rejected"]
    )
    assert "reviewed_live_smoke_evidence.live_request_executed must be true" in (
        result["rejected"]
    )
    assert any("api_key must not contain secret-like keys" in item for item in result["rejected"])
    assert any("secret-like values" in item for item in result["rejected"])


def test_rejects_aggregate_pr_and_reviewer_gaps() -> None:
    payload = _valid_packet()
    payload["aggregate_ledger_refs"]["refs_bind_current_commit"] = False
    payload["aggregate_ledger_refs"]["aggregate_claims_claimable_100"] = True
    payload["pr_check_refs"]["pr_ref"] = "https://example.com/pull/26"
    payload["pr_check_refs"]["checks_bind_current_commit"] = False
    payload["pr_check_refs"]["required_checks_passed"] = False
    payload["reviewer_approval_refs"]["reviewer_id"] = IMPLEMENTER_ID
    payload["reviewer_approval_refs"]["independent"] = False
    payload["reviewer_approval_refs"]["no_self_review"] = False
    payload["reviewer_approval_refs"]["reviewer_accepts_shape_only"] = False
    payload["reviewer_approval_refs"]["reviewer_approves_official_bhs"] = True

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "aggregate_ledger_refs.refs_bind_current_commit must be true" in (
        result["rejected"]
    )
    assert (
        "aggregate_ledger_refs.aggregate_claims_claimable_100 must be false"
        in result["rejected"]
    )
    assert "pr_check_refs.pr_ref must be a GitHub PR URL" in result["rejected"]
    assert "pr_check_refs.required_checks_passed must be true" in result["rejected"]
    assert "reviewer_approval_refs.reviewer_id must not match worker" in (
        result["rejected"]
    )
    assert "reviewer_approval_refs.independent must be true" in result["rejected"]
    assert "reviewer_approval_refs.no_self_review must be true" in result["rejected"]
    assert "reviewer_approval_refs.reviewer_accepts_shape_only must be true" in (
        result["rejected"]
    )
    assert "reviewer_approval_refs.reviewer_approves_official_bhs must be false" in (
        result["rejected"]
    )


def test_rejects_overclaims_and_incomplete_blocker_acknowledgements() -> None:
    payload = _valid_packet()
    payload["evidence_status"] = "passed"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["phase26_bhs_100_claimed"] = True
    payload["claimability_guardrails"]["helper_claims_live_smoke_success"] = True
    payload["claimability_guardrails"]["independent_review_accepted"] = True
    payload["claimability_guardrails"]["notes"] = "claimable_100=true"
    payload["remaining_blockers"] = ["secret-managed credentials only"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "evidence_status must be shape_only_not_official" in result["rejected"]
    assert "evidence_status must not claim PHASE-26 completion" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.phase26_bhs_100_claimed must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.helper_claims_live_smoke_success must be false"
        in result["rejected"]
    )
    assert "claimability_guardrails.independent_review_accepted must be false" in (
        result["rejected"]
    )
    assert any("claimable wording" in item for item in result["rejected"])
    assert "remaining_blockers must acknowledge legal approval" in result["rejected"]
    assert "remaining_blockers must acknowledge reviewed live-smoke evidence" in (
        result["rejected"]
    )
    assert "remaining_blockers must acknowledge official BHS nonclaiming boundary" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def _validate(payload: dict) -> dict:
    return validate_external_provider_current_head_smoke_closure_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    base = "evidence://phase26/current-head"
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "shape_only_not_official"
    payload["template_notice"] = (
        "Supplied PHASE-26 current-HEAD external provider refs are shape-only "
        "for external review and cannot raise official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-25-26-27-30-32",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:10:00Z",
        "current_commit_ref": "gh://acme/edc-translation/commit/current-head",
        "reviewed_range_ref": "gh://acme/edc-translation/range/current-head",
        "acceptance_scope": "PHASE-26 current-HEAD external provider smoke closure",
        "binding_status": "current_head_range_bound_shape_only",
    }
    payload["credential_secret_refs"] = {
        "status": "real_ref_supplied",
        "provider_id": "approved-external-translation-provider",
        "provider_contract_ref": f"{base}/contracts/provider-contract.json",
        "provider_contract_sha256": SHA_A,
        "secret_manager_ref": f"{base}/secrets/manager-ref.json",
        "secret_manager_sha256": SHA_B,
        "credential_reference_name": "vault:kv/edc/phase26/provider",
        "credential_scope_ref": f"{base}/secrets/scope.json",
        "credential_scope_sha256": SHA_C,
        "credential_rotation_policy_ref": f"{base}/secrets/rotation-policy.json",
        "credential_rotation_policy_sha256": SHA_D,
        "secret_scan_ref": f"{base}/secrets/secret-scan.json",
        "secret_scan_sha256": SHA_E,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "credentials_are_secret_managed": True,
        "no_plaintext_secret_values": True,
        "plaintext_secret_observed": False,
    }
    payload["legal_residency_baa_approval"] = {
        "status": "review_refs_supplied_shape_only",
        "legal_approval_ref": f"{base}/legal/approval.json",
        "legal_approval_sha256": SHA_F,
        "residency_approval_ref": f"{base}/legal/residency.json",
        "residency_approval_sha256": SHA_1,
        "baa_or_equivalent_ref": f"{base}/legal/baa.json",
        "baa_or_equivalent_sha256": SHA_2,
        "data_processing_terms_ref": f"{base}/legal/dpa.json",
        "data_processing_terms_sha256": SHA_3,
        "provider_region": "us-east-1",
        "approved_residency_regions": ["us-east-1", "us-east-2"],
        "approval_scope": "baa_or_equivalent",
        "approval_current_as_of": "2026-05-24T12:00:00Z",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "legal_approved": True,
        "residency_approved": True,
        "baa_or_equivalent_approved": True,
    }
    payload["zero_retention_no_training_terms"] = {
        "status": "review_refs_supplied_shape_only",
        "zero_retention_terms_ref": f"{base}/legal/zero-retention.json",
        "zero_retention_terms_sha256": SHA_4,
        "no_training_terms_ref": f"{base}/legal/no-training.json",
        "no_training_terms_sha256": SHA_5,
        "provider_policy_ref": f"{base}/legal/provider-policy.json",
        "provider_policy_sha256": SHA_6,
        "terms_current_as_of": "2026-05-24T12:01:00Z",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "zero_retention_enabled": True,
        "training_disabled": True,
        "data_used_for_training": False,
        "retention_window_hours": 0,
        "provider_logs_disabled": True,
    }
    payload["no_phi_corpus"] = {
        "status": "real_ref_supplied",
        "corpus_ref": f"{base}/corpus/no-phi-corpus.jsonl",
        "corpus_sha256": SHA_7,
        "corpus_card_ref": f"{base}/corpus/card.md",
        "corpus_card_sha256": SHA_8,
        "deidentification_review_ref": f"{base}/corpus/deidentification.json",
        "deidentification_review_sha256": SHA_9,
        "corpus_classification": "approved_internal_non_phi",
        "corpus_approved_at": "2026-05-24T12:02:00Z",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "allowed_for_external_provider_smoke": True,
        "contains_phi": False,
        "contains_pii": False,
        "uses_real_customer_data": False,
    }
    payload["reviewed_live_smoke_evidence"] = {
        "status": "real_ref_supplied",
        "provider_id": "approved-external-translation-provider",
        "model_id": "approved-provider-translation-model-202605",
        "smoke_result_ref": f"{base}/smoke/result.json",
        "smoke_result_sha256": SHA_A,
        "request_artifact_ref": f"{base}/smoke/request.redacted.json",
        "request_artifact_sha256": SHA_B,
        "response_artifact_ref": f"{base}/smoke/response.redacted.json",
        "response_artifact_sha256": SHA_C,
        "command_transcript_ref": f"{base}/smoke/command-transcript.txt",
        "command_transcript_sha256": SHA_D,
        "provider_status_ref": f"{base}/smoke/provider-status.json",
        "provider_status_sha256": SHA_E,
        "request_response_binding_ref": f"{base}/smoke/request-response-binding.json",
        "request_response_binding_sha256": SHA_F,
        "redaction_review_ref": f"{base}/smoke/redaction-review.json",
        "redaction_review_sha256": SHA_1,
        "reviewer_ref": f"{base}/review/live-smoke-review.json",
        "reviewer_sha256": SHA_2,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "executed_at": "2026-05-24T12:03:00Z",
        "live_request_executed": True,
        "mock_provider_used": False,
        "request_response_artifacts_reviewed": True,
        "corpus_bound_to_no_phi_review": True,
        "plaintext_secret_observed": False,
    }
    payload["current_commit_binding"] = {
        "status": "current_head_range_bound_shape_only",
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-25-26-27-30-32",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "current_commit_ref": "gh://acme/edc-translation/commit/current-head",
        "reviewed_range_ref": "gh://acme/edc-translation/range/current-head",
        "git_status_ref": f"{base}/git/status.txt",
        "git_status_sha256": SHA_3,
        "diffstat_ref": f"{base}/git/diffstat.txt",
        "diffstat_sha256": SHA_4,
        "branch_tip_checked_at": "2026-05-24T12:04:00Z",
        "range_head_matches_current_head": True,
    }
    payload["aggregate_ledger_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "aggregate_breakdown_ref": f"{base}/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": SHA_5,
        "aggregate_review_ref": f"{base}/aggregate/review.json",
        "aggregate_review_sha256": SHA_6,
        "bhs_ledger_ref": f"{base}/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_7,
        "phase26_ledger_entry_ref": f"{base}/ledger/phase26-entry.json",
        "phase26_ledger_entry_sha256": SHA_8,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "reviewed_at": "2026-05-24T12:05:00Z",
        "refs_bind_current_commit": True,
        "aggregate_claims_claimable_100": False,
    }
    payload["pr_check_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "pr_ref": "https://github.com/acme/edc-translation/pull/26",
        "branch_ref": "branch:codex/bhs-lowest-25-26-27-30-32",
        "head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "hosted_ci_check_ref": f"{base}/pr/hosted-ci.json",
        "hosted_ci_check_sha256": SHA_9,
        "focused_pytest_ref": f"{base}/pr/focused-pytest.txt",
        "focused_pytest_sha256": SHA_A,
        "ruff_check_ref": f"{base}/pr/ruff-check.txt",
        "ruff_check_sha256": SHA_B,
        "py_compile_ref": f"{base}/pr/py-compile.txt",
        "py_compile_sha256": SHA_C,
        "json_validation_ref": f"{base}/pr/json-validation.txt",
        "json_validation_sha256": SHA_D,
        "checks_bind_current_commit": True,
        "required_checks_passed": True,
    }
    payload["reviewer_approval_refs"] = {
        "status": "shape_only_reviewed_with_blockers",
        "reviewer_id": "phase26-independent-reviewer",
        "implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": f"{base}/reviewer/identity.json",
        "reviewer_identity_sha256": SHA_E,
        "reviewer_authority_ref": f"{base}/reviewer/authority.json",
        "reviewer_authority_sha256": SHA_F,
        "reviewer_independence_ref": f"{base}/reviewer/independence.json",
        "reviewer_independence_sha256": SHA_1,
        "reviewer_separation_ref": f"{base}/reviewer/separation.json",
        "reviewer_separation_sha256": SHA_2,
        "approval_ref": f"{base}/reviewer/approval.json",
        "approval_sha256": SHA_3,
        "authority_current_as_of": "2026-05-24T12:06:00Z",
        "reviewed_at": "2026-05-24T12:07:00Z",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "independent": True,
        "no_self_review": True,
        "reviewer_accepts_shape_only": True,
        "reviewer_approves_official_bhs": False,
    }
    payload["freshness_policy"] = {
        "generated_at": "2026-05-24T12:10:00Z",
        "max_artifact_age_hours": 24,
        "max_review_age_hours": 72,
        "oldest_provider_artifact_at": "2026-05-24T12:00:00Z",
        "newest_provider_artifact_at": "2026-05-24T12:07:00Z",
        "current_head_checked_at": "2026-05-24T12:09:00Z",
        "stale_after": "2026-05-25T12:10:00Z",
        "all_provider_refs_within_window": True,
        "all_review_refs_within_window": True,
    }
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "phase26_score_context": CURRENT_PHASE26_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase26_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_claims_secret_manager_authentication": False,
        "helper_claims_legal_approval_authentication": False,
        "helper_claims_live_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "external_provider_evidence_accepted_by_official_bhs": False,
        "independent_review_accepted": False,
    }
    payload["remaining_blockers"] = [
        "secret-managed credentials require external authentication",
        "legal, residency, and BAA or equivalent approvals require acceptance",
        "zero-retention and no-training terms require external acceptance",
        "no-PHI corpus review requires external acceptance",
        "reviewed live-smoke evidence requires external acceptance",
        "aggregate and ledger refs require official BHS acceptance",
        "PR/check refs require hosted review acceptance",
        "reviewer approval requires independent external authentication",
        "current HEAD binding and stale-data rejection require official review",
        "official BHS remains nonclaiming until real evidence is accepted",
    ]
    return payload
