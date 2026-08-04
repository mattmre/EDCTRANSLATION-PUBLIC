from __future__ import annotations

from edc_translation.review_evidence import (
    APPROVED_SEPARATION_BASES,
    APPROVED_SIGNATURE_ALGORITHMS,
    SCHEMA_VERSION,
    describe_review_bhs_100_blockers,
    phase28_review_evidence_requirements,
    validate_review_certification_artifact,
)


SHA256_A = "a" * 64
SHA256_B = "b" * 64
GIT_SHA = "1" * 40


def _valid_review_payload(**overrides):
    payload = {
        "schema_version": SCHEMA_VERSION,
        "artifact_id": "review-artifact-2026-05-24-001",
        "subject": {
            "kind": "phase-remediation-pr",
            "ref": "branch:codex/bhs-phases-28-32",
            "head_sha": GIT_SHA,
            "evidence_refs": [
                "docs/phase28-review-evidence.md",
                "tests/test_phase28_review_evidence.py",
            ],
            "command_refs": [
                "python -m pytest tests/test_phase28_review_evidence.py -q"
            ],
        },
        "durability": {
            "storage_backend_ref": "repo:out/reviews/review-artifact-2026-05-24-001.json",
            "artifact_sha256": SHA256_A,
            "immutability_ref": "git-commit:pending",
            "retention_policy_ref": "docs/conventions/brutal-honesty-kit/v3.5/tables/evidence-retention.yaml",
        },
        "reviewer": {
            "identity": "tier-b-fresh-agent-28",
            "identity_provider_ref": "local-test-identity:agent-session",
            "role": "tier-b-reviewer",
            "independence": {
                "implementer_identities": ["phase-28-implementer"],
                "separation_basis": "tier-b-fresh-agent",
                "no_self_review": True,
                "no_shared_session": True,
            },
        },
        "decision": "certified",
        "signature": {
            "algorithm": "repository-hash-chain",
            "signature": "repo-local-signed-review-fixture",
            "signed_at": "2026-05-24T14:00:00Z",
            "payload_sha256": SHA256_A,
        },
        "audit_binding": {
            "audit_event_ref": "audit-log:review.certification.decided:000001",
            "audit_log_ref": "repo:out/audit/review-events.jsonl",
            "audit_event_type": "review.certification.decided",
            "audit_event_sha256": SHA256_B,
        },
        "certification": {
            "scope": "PHASE-28 local evidence contract",
            "bhs_lane": "local",
            "score_before": 70,
            "score_after": 82,
            "remaining_blockers": [
                "production/live runtime evidence is still required outside this local contract"
            ],
        },
        "production_or_live_evidence_claimed": False,
        "bhs_100_claimed": False,
    }
    payload.update(overrides)
    return payload


def test_phase28_contract_is_local_only_and_structured():
    contract = phase28_review_evidence_requirements()

    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["scope"] == "local_offline_evidence_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert "durability" in contract["artifact_required_fields"]
    assert "reviewer_independence" in contract["artifact_required_fields"]
    assert "audit_binding" in contract["artifact_required_fields"]
    assert "certification" in contract["artifact_required_fields"]
    assert "certified" in contract["allowed_decisions"]
    assert set(APPROVED_SIGNATURE_ALGORITHMS).issuperset(
        contract["approved_signature_algorithms"]
    )
    assert set(APPROVED_SEPARATION_BASES).issuperset(
        contract["approved_reviewer_separation_bases"]
    )

    blockers = contract["remaining_blockers_for_bhs_100"]
    assert any("production/live runtime evidence" in item for item in blockers)
    assert any("signature cryptographic verification" in item for item in blockers)
    assert any("production audit log" in item for item in blockers)


def test_accepts_durable_signed_independent_review_shape_without_bhs_100_claim():
    result = validate_review_certification_artifact(_valid_review_payload())

    assert result.accepted is True
    assert result.status == "accepted_local_shape"
    assert result.decision == "certified"
    assert result.reviewer_identity == "tier-b-fresh-agent-28"
    assert result.certification_scope == "PHASE-28 local evidence contract"
    assert result.blockers == []
    assert result.bhs_100_claimable is False
    assert result.production_or_live_evidence_claimed is False
    assert any("production/live" in item for item in result.bhs_100_blockers)
    assert "local contract only" in result.warnings[0]


def test_rejects_missing_durable_artifact_fields_and_placeholder_signature():
    payload = _valid_review_payload(
        durability={
            "storage_backend_ref": "",
            "artifact_sha256": "not-a-sha",
            "immutability_ref": "",
            "retention_policy_ref": "",
        },
        signature={
            "algorithm": "unsigned",
            "signature": "pending",
            "signed_at": "",
            "payload_sha256": "bad",
        },
    )

    result = validate_review_certification_artifact(payload)

    assert result.accepted is False
    assert "durability.storage_backend_ref is required" in result.blockers
    assert "durability.artifact_sha256 must be a SHA-256 hex digest" in result.blockers
    assert "signature.algorithm is not approved for review evidence" in result.blockers
    assert "signature.signature must be present and non-placeholder" in result.blockers
    assert "signature.payload_sha256 must be a SHA-256 hex digest" in result.blockers


def test_rejects_self_review_and_unapproved_reviewer_separation():
    payload = _valid_review_payload(
        reviewer={
            "identity": "phase-28-implementer",
            "identity_provider_ref": "local-test-identity:agent-session",
            "role": "implementer",
            "independence": {
                "implementer_identities": ["phase-28-implementer"],
                "separation_basis": "same-session",
                "no_self_review": False,
                "no_shared_session": False,
            },
        }
    )

    result = validate_review_certification_artifact(payload)

    assert "reviewer.identity must be distinct from implementers" in result.blockers
    assert "reviewer.independence.no_self_review must be true" in result.blockers
    assert "reviewer.independence.no_shared_session must be true" in result.blockers
    assert "reviewer.independence.separation_basis is not approved" in result.blockers


def test_rejects_missing_or_wrong_audit_binding():
    payload = _valid_review_payload(
        audit_binding={
            "audit_event_ref": "",
            "audit_log_ref": "",
            "audit_event_type": "review.created",
            "audit_event_sha256": "bad",
        }
    )

    result = validate_review_certification_artifact(payload)

    assert "audit_binding.audit_event_ref is required" in result.blockers
    assert "audit_binding.audit_log_ref is required" in result.blockers
    assert (
        "audit_binding.audit_event_type must be review.certification.decided"
        in result.blockers
    )
    assert (
        "audit_binding.audit_event_sha256 must be a SHA-256 hex digest"
        in result.blockers
    )


def test_rejects_production_live_and_bhs_100_claims_from_local_helper():
    payload = _valid_review_payload(
        production_or_live_evidence_claimed=True,
        bhs_100_claimed=True,
        certification={
            "scope": "PHASE-28 local evidence contract",
            "bhs_lane": "production_live",
            "score_before": 99,
            "score_after": 100,
            "remaining_blockers": [
                "production/live runtime evidence is still required outside this local contract"
            ],
        },
    )

    result = validate_review_certification_artifact(payload)

    assert (
        "production_or_live_evidence_claimed must be false for PHASE-28 local evidence"
        in result.blockers
    )
    assert "BHS 100 cannot be claimed by this local review helper" in result.blockers
    assert (
        "certification.score_after must be between 0 and 99 for local evidence"
        in result.blockers
    )
    assert result.bhs_100_claimable is False


def test_describes_bhs_100_blockers_even_for_accepted_local_shape():
    blockers = describe_review_bhs_100_blockers()

    assert len(blockers) >= 6
    assert any("approved immutable store" in item for item in blockers)
    assert any("approved production identity controls" in item for item in blockers)
    assert any("manual score review artifact" in item for item in blockers)
