from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from edc_translation.cloud_residency_provider_terms_acceptance_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase43_cloud_residency_provider_terms_acceptance_packet,
    phase43_cloud_residency_provider_terms_acceptance_packet_blockers,
    phase43_cloud_residency_provider_terms_acceptance_packet_contract,
    phase43_cloud_residency_provider_terms_acceptance_packet_template,
    validate_phase43_cloud_residency_provider_terms_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "cloud-residency-provider-terms-acceptance-packet.template.json"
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


def test_phase43_provider_terms_contract_is_nonclaiming() -> None:
    contract = phase43_cloud_residency_provider_terms_acceptance_packet_contract()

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
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase43_cloud_residency_provider_terms_acceptance_packet_blockers()
    )


def test_phase43_provider_terms_template_file_and_helper_are_valid() -> None:
    file_result = validate_phase43_cloud_residency_provider_terms_acceptance_packet(
        _template_payload()
    )
    helper_result = validate_phase43_cloud_residency_provider_terms_acceptance_packet(
        phase43_cloud_residency_provider_terms_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["provider_terms_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_bhs_100"] is False
        assert result["helper_summary"]["official_bhs_score"] == 0
        assert result["helper_summary"]["claimable_bhs_100"] is False
        assert result["validated_sections"] == list(REQUIRED_SECTIONS)
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase43_provider_terms_accepts_synthetic_complete_shape_only() -> None:
    result = validate_phase43_cloud_residency_provider_terms_acceptance_packet(
        _synthetic_provider_terms_packet(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["template_shape_valid"] is False
    assert result["provider_terms_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_legal_approval"] is False
    assert result["helper_claims_provider_approval"] is False
    assert result["helper_claims_reviewer_approval"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_provider_terms_loads_supplied_packet_file(tmp_path: Path) -> None:
    packet_path = tmp_path / "phase43-provider-terms.json"
    packet_path.write_text(
        json.dumps(_synthetic_provider_terms_packet()),
        encoding="utf-8",
    )

    result = load_phase43_cloud_residency_provider_terms_acceptance_packet(
        packet_path,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["provider_terms_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase43_provider_terms_template_is_not_evidence() -> None:
    result = validate_phase43_cloud_residency_provider_terms_acceptance_packet(
        _template_payload()
    )

    assert result["template_shape_valid"] is True
    assert result["provider_terms_packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_phase43_provider_terms_rejects_missing_required_slots() -> None:
    payload = _synthetic_provider_terms_packet()
    del payload["sections"]["aggregate_ledger_refs"]
    del payload["sections"]["provider_legal_artifacts"]["legal_terms_ref"]

    result = validate_phase43_cloud_residency_provider_terms_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "sections.aggregate_ledger_refs" in result["missing"]
    assert "sections.provider_legal_artifacts.legal_terms_ref" in result["missing"]
    assert "aggregate_ledger_refs" not in result["validated_sections"]


def test_phase43_provider_terms_rejects_production_legal_and_bhs_claims() -> None:
    payload = _synthetic_provider_terms_packet()
    payload["evidence_status"] = "score100"
    payload["phase43_bhs_score"] = 100
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["helper_summary"]["production_or_live_evidence_claimed"] = True
    payload["helper_summary"]["legal_approval_claimed"] = True
    payload["helper_summary"]["provider_approval_claimed"] = True
    payload["helper_summary"]["reviewer_approval_claimed"] = True
    boundaries = payload["sections"]["nonclaimable_boundaries"]
    boundaries["official_bhs_score"] = 100
    boundaries["claimable_100"] = True
    boundaries["legal_approval_claimed"] = True
    boundaries["provider_approval_claimed"] = True
    boundaries["reviewer_approval_claimed"] = True
    boundaries["production_or_live_evidence_claimed"] = True
    boundaries["shape_only_validation"] = False

    result = validate_phase43_cloud_residency_provider_terms_acceptance_packet(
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
    assert "claimability_guardrails.official_bhs_score must be 0" in result[
        "rejected"
    ]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in result[
        "rejected"
    ]
    assert "helper_summary.production_or_live_evidence_claimed must be false" in result[
        "rejected"
    ]
    assert "helper_summary.legal_approval_claimed must be false" in result[
        "rejected"
    ]
    assert "helper_summary.provider_approval_claimed must be false" in result[
        "rejected"
    ]
    assert "helper_summary.reviewer_approval_claimed must be false" in result[
        "rejected"
    ]
    assert (
        "sections.nonclaimable_boundaries.production_or_live_evidence_claimed "
        "must be false"
    ) in result["rejected"]
    assert (
        "sections.nonclaimable_boundaries.shape_only_validation must be true"
    ) in result["rejected"]


def test_phase43_provider_terms_rejects_local_mock_and_placeholders() -> None:
    payload = _synthetic_provider_terms_packet()
    payload["provider_id"] = "dev-provider"
    payload["provider_service"] = "mock-service"
    legal = payload["sections"]["provider_legal_artifacts"]
    legal["provider_id"] = "dev-provider"
    legal["provider_service"] = "mock-service"
    legal["provider_terms_ref"] = "<reviewed-provider-terms>"
    legal["legal_terms_ref"] = "docs/evidence-templates/provider.template.json"
    legal["provider_terms_sha256"] = "bad"
    legal["legal_approved"] = False
    zero_terms = payload["sections"]["zero_retention_no_training_terms"]
    zero_terms["zero_retention_confirmed"] = False
    zero_terms["retention_duration"] = "30d"
    smoke = payload["sections"]["production_smoke"]
    smoke["provider_id"] = "dev-provider"
    smoke["provider_service"] = "mock-service"
    smoke["production_endpoint_ref"] = "http://127.0.0.1:8080/v1"

    result = validate_phase43_cloud_residency_provider_terms_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "provider_id must not be local/mock/dev/provider placeholder" in result[
        "rejected"
    ]
    assert "provider_service must not be local/mock/dev/provider placeholder" in result[
        "rejected"
    ]
    assert (
        "sections.provider_legal_artifacts.provider_terms_ref must be a reviewed "
        "real artifact ref"
    ) in result["rejected"]
    assert (
        "sections.provider_legal_artifacts.legal_terms_ref must not point to a template"
    ) in result["rejected"]
    assert (
        "sections.provider_legal_artifacts.provider_terms_sha256 "
        "must be a SHA-256 digest"
    ) in result["rejected"]
    assert "sections.provider_legal_artifacts.legal_approved must be true" in result[
        "rejected"
    ]
    assert (
        "sections.zero_retention_no_training_terms.zero_retention_confirmed "
        "must be true"
    ) in result["rejected"]
    assert (
        "sections.zero_retention_no_training_terms.retention_duration "
        "must be zero retention"
    ) in result["rejected"]
    assert (
        "sections.production_smoke.production_endpoint_ref "
        "must not be localhost/local-url evidence"
    ) in result["rejected"]


def test_phase43_provider_terms_rejects_bad_residency_commit_and_checks() -> None:
    payload = _synthetic_provider_terms_packet()
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    routing = payload["sections"]["residency_routing_proof"]
    routing["requested_region"] = "eu-west-1"
    routing["data_processing_region"] = "eu-west-1"
    routing["data_storage_region"] = "eu-west-1"
    routing["no_cross_border_transfer"] = False
    current = payload["sections"]["current_commit_range"]
    current["current_commit_sha"] = "c" * 40
    current["current_commit_range"] = f"{BASE_COMMIT}..{'c' * 40}"
    current["range_includes_current_commit"] = False
    checks = payload["sections"]["pr_check_refs"]
    checks["pr_head_sha"] = "d" * 40
    checks["check_suite_conclusion"] = "failure"
    checks["checks_passed"] = False
    reviewer = payload["sections"]["reviewer_approval"]
    reviewer["reviewed_commit_sha"] = "e" * 40
    reviewer["reviewed_commit_range"] = f"{BASE_COMMIT}..{'e' * 40}"
    reviewer["independent_reviewer"] = False
    reviewer["no_self_review"] = False
    reviewer["disproof_attempt_summary"] = "short"

    result = validate_phase43_cloud_residency_provider_terms_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        current_time=CURRENT_TIME,
    )

    assert result["shape_only_valid"] is False
    assert "captured_at is stale for PHASE-43 provider terms packet" in result[
        "rejected"
    ]
    assert "sections.residency_routing_proof.requested_region must be approved" in (
        result["rejected"]
    )
    assert (
        "sections.residency_routing_proof.no_cross_border_transfer must be true"
        in result["rejected"]
    )
    assert "sections.current_commit_range.current_commit_sha is stale" in result[
        "rejected"
    ]
    assert "sections.current_commit_range.current_commit_range is stale" in result[
        "rejected"
    ]
    assert "sections.current_commit_range.range_includes_current_commit must be true" in (
        result["rejected"]
    )
    assert "sections.pr_check_refs.pr_head_sha must match current HEAD" in result[
        "rejected"
    ]
    assert "sections.pr_check_refs.check_suite_conclusion must pass" in result[
        "rejected"
    ]
    assert "sections.pr_check_refs.checks_passed must be true" in result["rejected"]
    assert "sections.reviewer_approval.reviewed_commit_sha is stale" in result[
        "rejected"
    ]
    assert "sections.reviewer_approval.reviewed_commit_range is stale" in result[
        "rejected"
    ]
    assert "sections.reviewer_approval.independent_reviewer must be true" in result[
        "rejected"
    ]
    assert "sections.reviewer_approval.no_self_review must be true" in result[
        "rejected"
    ]
    assert (
        "sections.reviewer_approval.disproof_attempt_summary "
        "must describe the review attempt"
    ) in result["rejected"]


def _template_payload() -> dict[str, object]:
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def _synthetic_provider_terms_packet() -> dict[str, object]:
    payload = phase43_cloud_residency_provider_terms_acceptance_packet_template()
    payload["artifact_type"] = REAL_ARTIFACT_TYPE
    payload["schema_version"] = REAL_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "synthetic_provider_terms_acceptance_packet_shape_only"
    payload["captured_at"] = "2026-05-24T11:30:00Z"
    payload["provider_id"] = "acme-llm-prod"
    payload["provider_family"] = "llm_cloud"
    payload["provider_service"] = "gpt-enterprise-residency"
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "phase43_claimable_100": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "reviewer_approval_claimed": False,
    }
    payload["helper_summary"] = {
        "phase": PHASE_ID,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "claimable_100": False,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "reviewer_approval_claimed": False,
        "statement": "Local shape-only acceptance packet; no official BHS claim.",
    }

    sections = deepcopy(payload["sections"])
    sections["provider_legal_artifacts"] = _section(
        "provider_legal_artifacts",
        "terms-reviewed",
        SHA256_A,
        {
            "provider_id": "acme-llm-prod",
            "provider_family": "llm_cloud",
            "provider_service": "gpt-enterprise-residency",
            "provider_account_ref": "legal/phase43/acme-provider-account.json",
            "provider_terms_ref": "legal/phase43/provider-terms.pdf",
            "provider_terms_sha256": SHA256_A,
            "legal_terms_ref": "legal/phase43/legal-approval.pdf",
            "legal_terms_sha256": SHA256_B,
            "provider_approval_ref": "approvals/phase43/provider-approval.json",
            "legal_approval_ref": "approvals/phase43/legal-approval.json",
            "provider_reviewed": True,
            "legal_reviewed": True,
            "security_reviewed": True,
            "operator_reviewed": True,
            "provider_approved": True,
            "legal_approved": True,
            "approved_at": "2026-05-24T10:00:00Z",
            "approved_by": "reviewer-phase43",
        },
    )
    sections["baa_legal_equivalent_proof"] = _section(
        "baa_legal_equivalent_proof",
        "terms-reviewed",
        SHA256_B,
        {
            "agreement_type": "baa",
            "agreement_ref": "legal/phase43/baa.pdf",
            "agreement_sha256": SHA256_C,
            "covered_entity_or_equivalent_ref": "legal/phase43/covered-scope.md",
            "effective_at": "2026-05-24T10:05:00Z",
            "signed_by_ref": "legal/phase43/signature-page.pdf",
            "baa_or_legal_equivalent_reviewed": True,
            "legal_reviewed": True,
            "legal_reviewed_at": "2026-05-24T10:06:00Z",
        },
    )
    sections["zero_retention_no_training_terms"] = _section(
        "zero_retention_no_training_terms",
        "terms-reviewed",
        SHA256_C,
        {
            "provider_policy_ref": "legal/phase43/zero-retention-policy.pdf",
            "provider_policy_sha256": SHA256_D,
            "zero_retention_confirmed": True,
            "no_training_confirmed": True,
            "log_retention_policy": "no prompt or completion retention",
            "retention_duration": "zero retention",
            "deletion_sla": "immediate",
            "security_reviewed": True,
            "reviewed_at": "2026-05-24T10:10:00Z",
        },
    )
    sections["dpa_subprocessor_terms"] = _section(
        "dpa_subprocessor_terms",
        "terms-reviewed",
        SHA256_D,
        {
            "dpa_ref": "legal/phase43/dpa.pdf",
            "dpa_sha256": SHA256_E,
            "subprocessor_list_ref": "legal/phase43/subprocessors.pdf",
            "subprocessor_list_sha256": SHA256_F,
            "dpa_reviewed": True,
            "subprocessors_reviewed": True,
            "data_transfer_terms_ref": "legal/phase43/data-transfer-terms.pdf",
            "breach_notification_terms_ref": "legal/phase43/breach-notice.pdf",
            "model_training_opt_out_ref": "legal/phase43/model-opt-out.pdf",
            "effective_at": "2026-05-24T10:15:00Z",
            "reviewed_at": "2026-05-24T10:16:00Z",
        },
    )
    sections["residency_routing_proof"] = _section(
        "residency_routing_proof",
        "route-reviewed",
        SHA256_E,
        {
            "requested_region": "us-east-1",
            "provider_region": "us-east-1",
            "data_processing_region": "us-east-1",
            "data_storage_region": "us-east-1",
            "approved_regions": ["us-east-1"],
            "routing_policy_ref": "evidence/phase43/routing-policy.json",
            "egress_policy_ref": "evidence/phase43/egress-policy.json",
            "processing_route_ref": "evidence/phase43/processing-route.json",
            "storage_route_ref": "evidence/phase43/storage-route.json",
            "routing_proof_ref": "evidence/phase43/routing-proof.json",
            "routing_proof_sha256": SHA256_G,
            "route_reviewed": True,
            "route_reviewed_at": "2026-05-24T10:20:00Z",
            "route_reviewed_by": "reviewer-phase43",
            "no_cross_border_transfer": True,
        },
    )
    sections["production_smoke"] = _section(
        "production_smoke",
        "passed-reviewed",
        SHA256_F,
        {
            "smoke_environment": "production",
            "provider_id": "acme-llm-prod",
            "provider_family": "llm_cloud",
            "provider_service": "gpt-enterprise-residency",
            "production_endpoint_ref": "https://llm.acme.invalid/v1/residency",
            "request_corpus_ref": "evidence/phase43/request-corpus.json",
            "result_artifact_ref": "evidence/phase43/production-smoke.json",
            "result_artifact_sha256": SHA256_H,
            "command_ref": "evidence/phase43/production-smoke-command.txt",
            "command_sha256": SHA256_I,
            "smoke_passed": True,
            "executed_at": "2026-05-24T10:25:00Z",
            "reviewed_by": "reviewer-phase43",
        },
    )
    sections["current_commit_range"] = _section(
        "current_commit_range",
        "current-reviewed",
        SHA256_G,
        {
            "current_commit_sha": CURRENT_COMMIT,
            "current_commit_range": CURRENT_RANGE,
            "binding_ref": "evidence/phase43/current-head-range.json",
            "binding_sha256": SHA256_J,
            "binding_status": "current-reviewed",
            "range_includes_current_commit": True,
            "repository_remote_ref": "ssh://github.example/org/repo.git",
            "git_status_ref": "evidence/phase43/git-status.txt",
        },
    )
    sections["aggregate_ledger_refs"] = _section(
        "aggregate_ledger_refs",
        "ledger-reviewed",
        SHA256_H,
        {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA256_A,
            "ledger_ref": "out/bhs-ledger.jsonl",
            "ledger_sha256": SHA256_B,
            "aggregate_reviewed": True,
            "ledger_reviewed": True,
            "reviewed_at": "2026-05-24T10:30:00Z",
        },
    )
    sections["pr_check_refs"] = _section(
        "pr_check_refs",
        "checks-reviewed",
        SHA256_I,
        {
            "pr_ref": "https://github.com/org/repo/pull/43",
            "pr_head_sha": CURRENT_COMMIT,
            "required_checks_ref": "evidence/phase43/required-checks.json",
            "checks_sha256": SHA256_C,
            "ci_run_ref": "https://github.com/org/repo/actions/runs/4300",
            "check_suite_conclusion": "success",
            "checks_passed": True,
            "pr_review_ref": "https://github.com/org/repo/pull/43#pullrequestreview-1",
            "reviewed_at": "2026-05-24T10:35:00Z",
        },
    )
    sections["reviewer_approval"] = _section(
        "reviewer_approval",
        "manual-reviewed",
        SHA256_J,
        {
            "reviewer_id": "reviewer-phase43",
            "independent_reviewer": True,
            "reviewed_commit_sha": CURRENT_COMMIT,
            "reviewed_commit_range": CURRENT_RANGE,
            "approval_ref": "reviews/phase43/provider-terms-approval.md",
            "approval_sha256": SHA256_D,
            "score_artifact_ref": "reviews/phase43/score-artifact.json",
            "score_artifact_sha256": SHA256_E,
            "disproof_attempt_summary": (
                "Reviewer attempted to disprove residency, legal terms, "
                "smoke, PR, and ledger bindings."
            ),
            "blockers_acknowledged": True,
            "no_self_review": True,
            "reviewed_at": "2026-05-24T10:40:00Z",
        },
    )
    sections["nonclaimable_boundaries"] = _section(
        "nonclaimable_boundaries",
        "nonclaimable-reviewed",
        SHA256_K,
        {
            "official_bhs_score": 0,
            "claimable_bhs_100": False,
            "claimable_100": False,
            "phase43_claimable_100": False,
            "production_or_live_evidence_claimed": False,
            "legal_approval_claimed": False,
            "provider_approval_claimed": False,
            "reviewer_approval_claimed": False,
            "statement": (
                "Local shape-only validation; production, legal, provider, "
                "reviewer, and official BHS claims remain blocked."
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
    digest: str,
    fields: dict[str, object],
) -> dict[str, object]:
    return {
        "slot_type": name,
        "status": status,
        "artifact_ref": f"evidence/phase43/{name}.json",
        "review_ref": f"reviews/phase43/{name}.md",
        "required_real_artifacts": [f"reviewed external PHASE-43 {name} artifact"],
        "acceptance_checks": [
            f"{name} reviewed shape is present",
            f"{name} digest is attached",
        ],
        "artifact_sha256": digest,
        **fields,
    }
