from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from edc_translation.cloud_residency_production_approval_current_head_acceptance_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase43_cloud_residency_production_approval_current_head_packet,
    phase43_cloud_residency_production_approval_current_head_packet_blockers,
    phase43_cloud_residency_production_approval_current_head_packet_contract,
    phase43_cloud_residency_production_approval_current_head_packet_template,
    validate_phase43_cloud_residency_production_approval_current_head_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "cloud-residency-production-approval-current-head-acceptance-packet.template.json"
)
CURRENT_TIME = datetime(2026, 5, 24, 12, 0, tzinfo=timezone.utc)
CURRENT_COMMIT = "b" * 40
BASE_COMMIT = "a" * 40
CURRENT_RANGE = f"{BASE_COMMIT}..{CURRENT_COMMIT}"
SHA256_A = "1" * 64
SHA256_B = "2" * 64
SHA256_C = "3" * 64
SHA256_D = "4" * 64
SHA256_E = "5" * 64
SHA256_F = "6" * 64
SHA256_G = "7" * 64
SHA256_H = "8" * 64
SHA256_I = "9" * 64
SHA256_J = "a" * 64
SHA256_K = "b" * 64
SHA256_L = "c" * 64


def test_phase43_production_approval_contract_is_nonclaiming() -> None:
    contract = (
        phase43_cloud_residency_production_approval_current_head_packet_contract()
    )

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["calls_cloud_provider"] is False
    assert contract["authenticates_legal_artifacts"] is False
    assert contract["verifies_production_smoke"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["updates_scorecard_or_ledger"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert "production_complete" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase43_cloud_residency_production_approval_current_head_packet_blockers()
    )


def test_phase43_production_approval_template_file_and_helper_are_valid() -> None:
    file_result = validate_phase43_cloud_residency_production_approval_current_head_packet(
        _template_payload()
    )
    helper_result = validate_phase43_cloud_residency_production_approval_current_head_packet(
        phase43_cloud_residency_production_approval_current_head_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["production_approval_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_bhs_100"] is False
        assert result["phase43_claimable_100"] is False
        assert result["validated_sections"] == list(REQUIRED_SECTIONS)
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase43_production_approval_accepts_synthetic_shape_only() -> None:
    result = validate_phase43_cloud_residency_production_approval_current_head_packet(
        _synthetic_packet(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["template_shape_valid"] is False
    assert result["production_approval_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_completion"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["helper_claims_reviewer_approval"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_production_approval_loads_supplied_packet_file(
    tmp_path: Path,
) -> None:
    packet_path = tmp_path / "phase43-production-approval-current-head.json"
    packet_path.write_text(json.dumps(_synthetic_packet()), encoding="utf-8")

    result = load_phase43_cloud_residency_production_approval_current_head_packet(
        packet_path,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["production_approval_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_production_approval_rejects_missing_required_artifacts() -> None:
    payload = _synthetic_packet()
    del payload["sections"]["provider_legal_approval"]["legal_approval_ref"]
    del payload["sections"]["baa_legal_equivalent_proof"]
    del payload["sections"]["production_smoke_evidence"]["command_ref"]
    del payload["sections"]["current_head_acceptance"]["range_review_ref"]
    del payload["sections"]["aggregate_ledger_refs"]["ledger_ref"]
    del payload["sections"]["pr_check_refs"]["required_checks_ref"]

    result = validate_phase43_cloud_residency_production_approval_current_head_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "sections.baa_legal_equivalent_proof" in result["missing"]
    assert "sections.provider_legal_approval.legal_approval_ref" in result["missing"]
    assert "sections.production_smoke_evidence.command_ref" in result["missing"]
    assert "sections.current_head_acceptance.range_review_ref" in result["missing"]
    assert "sections.aggregate_ledger_refs.ledger_ref" in result["missing"]
    assert "sections.pr_check_refs.required_checks_ref" in result["missing"]


def test_phase43_production_approval_rejects_claims_placeholders_and_secrets() -> None:
    payload = _synthetic_packet()
    payload["evidence_status"] = "production_complete"
    payload["phase43_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["helper_summary"]["production_completion_claimed"] = True
    payload["helper_summary"]["provider_approval_claimed"] = True
    payload["api_key"] = "sk-live-secret-value"
    provider = payload["sections"]["provider_legal_approval"]
    provider["provider_terms_ref"] = "<reviewed-provider-terms>"
    boundaries = payload["sections"]["nonclaimable_boundaries"]
    boundaries["official_bhs_score"] = 100
    boundaries["claimable_100"] = True
    boundaries["production_completion_claimed"] = True
    boundaries["shape_only_validation"] = False
    secret_review = payload["sections"]["secret_safe_metadata_review"]
    secret_review["contains_secret_values"] = True
    secret_review["credential_values_recorded"] = True

    result = validate_phase43_cloud_residency_production_approval_current_head_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "evidence_status must not claim PHASE-43 completion" in result["rejected"]
    assert "phase43_bhs_score must be 0 for local shape validation" in result[
        "rejected"
    ]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in result[
        "rejected"
    ]
    assert "helper_summary.production_completion_claimed must be false" in result[
        "rejected"
    ]
    assert "api_key must not contain secret-like metadata" in result["rejected"]
    assert "api_key must not contain secret-like values" in result["rejected"]
    assert (
        "sections.provider_legal_approval.provider_terms_ref "
        "must not be placeholder evidence"
    ) in result["rejected"]
    assert (
        "sections.secret_safe_metadata_review.contains_secret_values must be false"
    ) in result["rejected"]
    assert (
        "sections.nonclaimable_boundaries.production_completion_claimed must be false"
    ) in result["rejected"]
    assert (
        "sections.nonclaimable_boundaries.shape_only_validation must be true"
    ) in result["rejected"]


def test_phase43_production_approval_rejects_legal_route_and_smoke_gaps() -> None:
    payload = _synthetic_packet()
    baa = payload["sections"]["baa_legal_equivalent_proof"]
    baa["agreement_type"] = "msa"
    baa["legal_reviewed"] = False
    zero = payload["sections"]["zero_retention_no_training_terms"]
    zero["zero_retention_confirmed"] = False
    zero["no_training_confirmed"] = False
    zero["retention_duration"] = "30 days"
    zero["prompt_retention_policy"] = "retains prompts for support"
    dpa = payload["sections"]["dpa_subprocessor_terms"]
    dpa["dpa_reviewed"] = False
    dpa["subprocessors_reviewed"] = False
    route = payload["sections"]["residency_routing_proof"]
    route["requested_region"] = "eu-west-1"
    route["data_processing_region"] = "eu-west-1"
    route["no_cross_border_transfer"] = False
    smoke = payload["sections"]["production_smoke_evidence"]
    smoke["smoke_environment"] = "staging"
    smoke["production_endpoint_ref"] = "http://127.0.0.1:8080/v1"
    smoke["smoke_passed"] = False

    result = validate_phase43_cloud_residency_production_approval_current_head_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert (
        "sections.baa_legal_equivalent_proof.agreement_type must be BAA "
        "or legal_equivalent"
    ) in result["rejected"]
    assert "sections.baa_legal_equivalent_proof.legal_reviewed must be true" in result[
        "rejected"
    ]
    assert (
        "sections.zero_retention_no_training_terms.zero_retention_confirmed "
        "must be true"
    ) in result["rejected"]
    assert (
        "sections.zero_retention_no_training_terms.no_training_confirmed must be true"
    ) in result["rejected"]
    assert (
        "sections.zero_retention_no_training_terms.retention_duration "
        "must be zero retention"
    ) in result["rejected"]
    assert (
        "sections.zero_retention_no_training_terms.prompt_retention_policy "
        "must state no retention or zero retention"
    ) in result["rejected"]
    assert "sections.dpa_subprocessor_terms.dpa_reviewed must be true" in result[
        "rejected"
    ]
    assert (
        "sections.dpa_subprocessor_terms.subprocessors_reviewed must be true"
    ) in result["rejected"]
    assert "sections.residency_routing_proof.requested_region must be approved" in (
        result["rejected"]
    )
    assert (
        "sections.residency_routing_proof.no_cross_border_transfer must be true"
        in result["rejected"]
    )
    assert (
        "sections.production_smoke_evidence.smoke_environment must be production"
        in result["rejected"]
    )
    assert (
        "sections.production_smoke_evidence.production_endpoint_ref "
        "must not be localhost/local-url evidence"
    ) in result["rejected"]
    assert "sections.production_smoke_evidence.smoke_passed must be true" in result[
        "rejected"
    ]


def test_phase43_production_approval_rejects_stale_head_pr_and_self_review() -> None:
    payload = _synthetic_packet()
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    current = payload["sections"]["current_head_acceptance"]
    current["current_commit_sha"] = "c" * 40
    current["current_commit_range"] = f"{BASE_COMMIT}..{'c' * 40}"
    current["range_includes_current_commit"] = False
    aggregate = payload["sections"]["aggregate_ledger_refs"]
    aggregate["aggregate_reviewed"] = False
    pr = payload["sections"]["pr_check_refs"]
    pr["pr_head_sha"] = "d" * 40
    pr["check_suite_conclusion"] = "failure"
    pr["checks_passed"] = False
    review = payload["sections"]["independent_approval_review"]
    review["reviewer_id"] = "worker-phase43"
    review["implementer_id"] = "worker-phase43"
    review["independent_reviewer"] = False
    review["reviewed_commit_sha"] = "e" * 40
    review["reviewed_commit_range"] = f"{BASE_COMMIT}..{'e' * 40}"
    review["no_self_review"] = False
    review["disproof_attempt_summary"] = "short"

    result = validate_phase43_cloud_residency_production_approval_current_head_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "captured_at is stale for PHASE-43 production approval packet" in result[
        "rejected"
    ]
    assert "sections.current_head_acceptance.current_commit_sha is stale" in result[
        "rejected"
    ]
    assert "sections.current_head_acceptance.current_commit_range is stale" in result[
        "rejected"
    ]
    assert (
        "sections.current_head_acceptance.range_includes_current_commit must be true"
        in result["rejected"]
    )
    assert "sections.aggregate_ledger_refs.aggregate_reviewed must be true" in result[
        "rejected"
    ]
    assert "sections.pr_check_refs.pr_head_sha must match current HEAD" in result[
        "rejected"
    ]
    assert "sections.pr_check_refs.check_suite_conclusion must pass" in result[
        "rejected"
    ]
    assert "sections.pr_check_refs.checks_passed must be true" in result["rejected"]
    assert (
        "sections.independent_approval_review.reviewer_id must not match "
        "implementer_id"
    ) in result["rejected"]
    assert (
        "sections.independent_approval_review.independent_reviewer must be true"
        in result["rejected"]
    )
    assert (
        "sections.independent_approval_review.reviewed_commit_sha is stale"
        in result["rejected"]
    )
    assert (
        "sections.independent_approval_review.reviewed_commit_range is stale"
        in result["rejected"]
    )
    assert (
        "sections.independent_approval_review.no_self_review must be true"
        in result["rejected"]
    )
    assert (
        "sections.independent_approval_review.disproof_attempt_summary "
        "must describe the disproof review attempt"
    ) in result["rejected"]


def _template_payload() -> dict[str, object]:
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def _synthetic_packet() -> dict[str, object]:
    payload = (
        phase43_cloud_residency_production_approval_current_head_packet_template()
    )
    payload["artifact_type"] = REAL_ARTIFACT_TYPE
    payload["schema_version"] = REAL_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "synthetic_production_approval_current_head_shape_only"
    payload["captured_at"] = "2026-05-24T11:30:00Z"
    payload["environment"] = "production"
    payload["provider_id"] = "acme-llm-prod"
    payload["provider_family"] = "llm_cloud"
    payload["provider_service"] = "enterprise-residency-llm"
    payload["claimability_guardrails"] = _nonclaiming_guardrails()
    payload["helper_summary"] = {
        **_nonclaiming_guardrails(),
        "phase": PHASE_ID,
        "shape_only_validation": True,
        "statement": "Local shape-only packet; no official BHS claim.",
    }

    sections = deepcopy(payload["sections"])
    sections["provider_legal_approval"] = _section(
        "provider_legal_approval",
        "approval-reviewed",
        SHA256_A,
        SHA256_B,
        {
            "provider_id": "acme-llm-prod",
            "provider_family": "llm_cloud",
            "provider_service": "enterprise-residency-llm",
            "provider_account_ref": "legal/phase43/provider-account.json",
            "provider_terms_ref": "legal/phase43/provider-terms.pdf",
            "provider_terms_sha256": SHA256_C,
            "provider_approval_ref": "approvals/phase43/provider-approval.json",
            "provider_approval_sha256": SHA256_D,
            "legal_approval_ref": "approvals/phase43/legal-approval.json",
            "legal_approval_sha256": SHA256_E,
            "legal_reviewer_ref": "reviews/phase43/legal-reviewer.json",
            "security_reviewer_ref": "reviews/phase43/security-reviewer.json",
            "provider_reviewed": True,
            "legal_reviewed": True,
            "security_reviewed": True,
            "provider_approved": True,
            "legal_approved": True,
            "approved_at": "2026-05-24T10:00:00Z",
            "approved_by_ref": "reviews/phase43/approval-authority.json",
        },
    )
    sections["baa_legal_equivalent_proof"] = _section(
        "baa_legal_equivalent_proof",
        "terms-reviewed",
        SHA256_B,
        SHA256_C,
        {
            "agreement_type": "baa",
            "agreement_ref": "legal/phase43/baa.pdf",
            "agreement_sha256": SHA256_D,
            "covered_entity_or_equivalent_ref": "legal/phase43/covered-scope.md",
            "signed_by_ref": "legal/phase43/signature-page.pdf",
            "effective_at": "2026-05-24T10:05:00Z",
            "legal_review_ref": "reviews/phase43/baa-legal-review.md",
            "baa_or_legal_equivalent_reviewed": True,
            "legal_reviewed": True,
            "legal_reviewed_at": "2026-05-24T10:06:00Z",
        },
    )
    sections["zero_retention_no_training_terms"] = _section(
        "zero_retention_no_training_terms",
        "terms-reviewed",
        SHA256_C,
        SHA256_D,
        {
            "provider_policy_ref": "legal/phase43/zero-retention-policy.pdf",
            "provider_policy_sha256": SHA256_E,
            "zero_retention_confirmed": True,
            "no_training_confirmed": True,
            "prompt_retention_policy": "no prompt retention",
            "completion_retention_policy": "no completion retention",
            "log_retention_policy": "zero retention for prompts and completions",
            "retention_duration": "zero retention",
            "deletion_sla": "immediate",
            "model_training_opt_out_ref": "legal/phase43/model-training-opt-out.pdf",
            "security_review_ref": "reviews/phase43/zero-retention-security.md",
            "security_reviewed": True,
            "reviewed_at": "2026-05-24T10:10:00Z",
        },
    )
    sections["dpa_subprocessor_terms"] = _section(
        "dpa_subprocessor_terms",
        "terms-reviewed",
        SHA256_D,
        SHA256_E,
        {
            "dpa_ref": "legal/phase43/dpa.pdf",
            "dpa_sha256": SHA256_F,
            "subprocessor_list_ref": "legal/phase43/subprocessors.pdf",
            "subprocessor_list_sha256": SHA256_G,
            "data_transfer_terms_ref": "legal/phase43/data-transfer-terms.pdf",
            "breach_notification_terms_ref": "legal/phase43/breach-terms.pdf",
            "model_training_opt_out_ref": "legal/phase43/model-training-opt-out.pdf",
            "dpa_reviewed": True,
            "subprocessors_reviewed": True,
            "data_transfer_terms_reviewed": True,
            "breach_terms_reviewed": True,
            "reviewed_at": "2026-05-24T10:15:00Z",
        },
    )
    sections["residency_routing_proof"] = _section(
        "residency_routing_proof",
        "route-reviewed",
        SHA256_E,
        SHA256_F,
        {
            "requested_region": "us-east-1",
            "provider_region": "us-east-1",
            "data_processing_region": "us-east-1",
            "data_storage_region": "us-east-1",
            "approved_regions": ["us-east-1"],
            "residency_policy_ref": "evidence/phase43/residency-policy.json",
            "routing_policy_ref": "evidence/phase43/routing-policy.json",
            "egress_policy_ref": "evidence/phase43/egress-policy.json",
            "processing_route_ref": "evidence/phase43/processing-route.json",
            "storage_route_ref": "evidence/phase43/storage-route.json",
            "routing_proof_ref": "evidence/phase43/routing-proof.json",
            "routing_proof_sha256": SHA256_H,
            "residency_review_ref": "reviews/phase43/residency-review.md",
            "route_reviewed": True,
            "route_reviewed_at": "2026-05-24T10:20:00Z",
            "no_cross_border_transfer": True,
        },
    )
    sections["production_smoke_evidence"] = _section(
        "production_smoke_evidence",
        "passed-reviewed",
        SHA256_F,
        SHA256_G,
        {
            "smoke_environment": "production",
            "provider_id": "acme-llm-prod",
            "provider_family": "llm_cloud",
            "provider_service": "enterprise-residency-llm",
            "production_endpoint_ref": "https://llm.company.invalid/v1/residency",
            "request_corpus_ref": "evidence/phase43/request-corpus.json",
            "result_artifact_ref": "evidence/phase43/production-smoke.json",
            "result_artifact_sha256": SHA256_I,
            "command_ref": "evidence/phase43/production-smoke-command.txt",
            "command_sha256": SHA256_J,
            "smoke_review_ref": "reviews/phase43/production-smoke-review.md",
            "smoke_passed": True,
            "executed_at": "2026-05-24T10:25:00Z",
            "reviewed_by_ref": "reviews/phase43/smoke-reviewer.json",
        },
    )
    sections["secret_safe_metadata_review"] = _section(
        "secret_safe_metadata_review",
        "scan-reviewed",
        SHA256_G,
        SHA256_H,
        {
            "metadata_artifact_ref": "evidence/phase43/secret-safe-metadata.json",
            "metadata_artifact_sha256": SHA256_K,
            "redaction_review_ref": "reviews/phase43/redaction-review.md",
            "redaction_review_sha256": SHA256_L,
            "no_plaintext_secret_scan_ref": "evidence/phase43/no-plaintext-scan.json",
            "no_plaintext_secret_scan_sha256": SHA256_A,
            "contains_secret_values": False,
            "credential_values_recorded": False,
            "allowed_secret_reference_kinds": ["external_secret_manager_ref"],
            "secret_manager_ref": "vault://phase43/provider-credential-handle",
            "scan_passed": True,
            "reviewed_at": "2026-05-24T10:28:00Z",
            "reviewed_by_ref": "reviews/phase43/secret-reviewer.json",
        },
    )
    sections["current_head_acceptance"] = _section(
        "current_head_acceptance",
        "current-reviewed",
        SHA256_H,
        SHA256_I,
        {
            "current_commit_sha": CURRENT_COMMIT,
            "current_commit_range": CURRENT_RANGE,
            "binding_ref": "evidence/phase43/current-head-binding.json",
            "binding_sha256": SHA256_B,
            "range_review_ref": "reviews/phase43/current-range-review.md",
            "range_review_sha256": SHA256_C,
            "range_includes_current_commit": True,
            "repository_remote_ref": "https://github.com/acme/edc-translation",
            "git_status_ref": "evidence/phase43/git-status.txt",
            "git_status_sha256": SHA256_D,
            "reviewed_at": "2026-05-24T10:30:00Z",
        },
    )
    sections["aggregate_ledger_refs"] = _section(
        "aggregate_ledger_refs",
        "ledger-reviewed",
        SHA256_I,
        SHA256_J,
        {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA256_E,
            "ledger_ref": "out/bhs-ledger.jsonl",
            "ledger_sha256": SHA256_F,
            "ledger_entry_ref": "out/phase43-ledger-entry.json",
            "ledger_entry_sha256": SHA256_G,
            "aggregate_review_ref": "reviews/phase43/aggregate-review.md",
            "ledger_review_ref": "reviews/phase43/ledger-review.md",
            "aggregate_reviewed": True,
            "ledger_reviewed": True,
            "reviewed_at": "2026-05-24T10:35:00Z",
        },
    )
    sections["pr_check_refs"] = _section(
        "pr_check_refs",
        "checks-reviewed",
        SHA256_J,
        SHA256_K,
        {
            "pr_ref": "https://github.com/acme/edc-translation/pull/43",
            "pr_head_sha": CURRENT_COMMIT,
            "required_checks_ref": "evidence/phase43/required-checks.json",
            "required_checks_sha256": SHA256_H,
            "ci_run_ref": "https://github.com/acme/edc-translation/actions/runs/4300",
            "check_suite_conclusion": "success",
            "checks_passed": True,
            "pr_review_ref": "https://github.com/acme/edc-translation/pull/43#review",
            "pr_review_sha256": SHA256_I,
            "reviewed_at": "2026-05-24T10:40:00Z",
        },
    )
    sections["independent_approval_review"] = _section(
        "independent_approval_review",
        "manual-reviewed",
        SHA256_K,
        SHA256_L,
        {
            "reviewer_id": "reviewer-phase43",
            "implementer_id": "worker-phase43",
            "independent_reviewer": True,
            "reviewer_identity_ref": "reviews/phase43/reviewer-identity.json",
            "reviewer_authority_ref": "reviews/phase43/reviewer-authority.json",
            "separation_ref": "reviews/phase43/reviewer-separation.json",
            "reviewed_commit_sha": CURRENT_COMMIT,
            "reviewed_commit_range": CURRENT_RANGE,
            "approval_ref": "reviews/phase43/production-approval.md",
            "approval_sha256": SHA256_J,
            "score_artifact_ref": "reviews/phase43/nonclaiming-score.json",
            "score_artifact_sha256": SHA256_K,
            "disproof_attempt_summary": (
                "Reviewer attempted to disprove provider approval, legal terms, "
                "residency routing, smoke, PR, and ledger bindings."
            ),
            "blockers_acknowledged": True,
            "no_self_review": True,
            "reviewed_at": "2026-05-24T10:45:00Z",
        },
    )
    sections["nonclaimable_boundaries"] = _section(
        "nonclaimable_boundaries",
        "nonclaimable-reviewed",
        SHA256_L,
        SHA256_A,
        {
            **_nonclaiming_guardrails(),
            "statement": (
                "This packet is not production completion or BHS 100 evidence; "
                "external authentication and parent score integration remain blocked."
            ),
            "remaining_blockers_acknowledged": True,
            "shape_only_validation": True,
        },
    )
    payload["sections"] = sections
    return payload


def _section(
    name: str,
    status: str,
    artifact_sha256: str,
    review_sha256: str,
    fields: dict[str, object],
) -> dict[str, object]:
    return {
        "slot_type": name,
        "status": status,
        "artifact_ref": f"evidence/phase43/{name}.json",
        "artifact_sha256": artifact_sha256,
        "review_ref": f"reviews/phase43/{name}.md",
        "review_sha256": review_sha256,
        "required_real_artifacts": [f"reviewed external PHASE-43 {name} artifact"],
        "acceptance_checks": [
            f"{name} reviewed shape is present",
            f"{name} digest is attached",
        ],
        **fields,
    }


def _nonclaiming_guardrails() -> dict[str, bool | int]:
    return {
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "production_completion_claimed": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "reviewer_approval_claimed": False,
    }
