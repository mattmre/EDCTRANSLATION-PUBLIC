from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION
from edc_translation.manual_score_adjudication_packet import (
    ARTIFACT_TYPE,
    PHASE_ID,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_manual_score_adjudication_packet_template,
    phase45_manual_score_adjudication_packet_blockers,
    phase45_manual_score_adjudication_packet_contract,
    phase45_manual_score_adjudication_packet_summary,
    validate_manual_score_adjudication_packet,
    validate_manual_score_adjudication_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase45"
REVIEWER_ID = "reviewer:phase45-adjudicator-20260524"
TEMPLATE_PATH = (
    ROOT / "docs/evidence-templates/manual-score-adjudication-packet.template.json"
)


def test_contract_is_nonclaiming_and_requires_adjudication_packet() -> None:
    contract = phase45_manual_score_adjudication_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["required_bhk_version"] == REQUIRED_BHK_VERSION
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["authenticates_real_reviewer"] is False
    assert contract["official_bhs_without_real_independent_review"] == 0
    assert contract["claimable_bhs_100_without_real_independent_review"] is False
    assert "reviewer_authority" in contract["required_fields"]
    assert "conflict_of_interest" in contract["required_fields"]
    assert "reviewed_command_transcript" in contract["required_fields"]
    assert "retention_source_tier_refs" in contract["required_fields"]
    assert "final_adjudication" in contract["required_fields"]
    assert "phase45_adjudication_packet_tests" in contract["required_command_names"]
    assert "PHASE-45" in contract["required_scored_phase_ids"]
    assert "secret-like keys" in contract["rejections"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase45_manual_score_adjudication_packet_blockers()
    )


def test_template_file_validates_as_template_only_not_evidence() -> None:
    result = load_manual_score_adjudication_packet_template(TEMPLATE_PATH)

    assert result["template_shape_valid"] is True
    assert result["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert result["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert sorted(result["validated_sections"]) == sorted(
        [
            "review_subject",
            "reviewer",
            "reviewer_authority",
            "conflict_of_interest",
            "disproof_attempts",
            "reviewed_command_transcripts",
            "scored_phase_rows",
            "blockers_acknowledged",
            "score_delta",
            "ledger_refs",
            "aggregate_refs",
            "pr_check_refs",
            "retention_source_tier_refs",
            "final_adjudication",
        ]
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_missing_packet_fails_closed() -> None:
    result = _validate(None)

    assert result["packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["real_independent_adjudication_authenticated"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["rejected"] == [
        "manual score adjudication packet must be a JSON object"
    ]


def test_accepts_synthetic_current_shape_but_never_makes_bhs_claimable() -> None:
    result = _validate(_valid_packet())

    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["real_independent_adjudication_authenticated"] is False
    assert result["reviewer_id"] == REVIEWER_ID
    assert result["reviewer_role"] == "tier-b-reviewer"
    assert result["reviewer_source"] == "different-model-agent"
    assert result["reviewer_separation"] == "different-model"
    assert result["reviewer_authority_type"] == "tier-b-review-authority"
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["final_adjudication_status"] == "synthetic_shape_only_nonclaiming"
    assert result["acknowledged_blockers"]
    assert sorted(result["scored_phase_ids"]) == ["PHASE-30", "PHASE-45"]
    assert result["suggested_local_score_ceiling"] == 70
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_summary_remains_nonclaiming_for_complete_shape() -> None:
    summary = phase45_manual_score_adjudication_packet_summary(
        _valid_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "shape_only_valid"
    assert summary["helper_claims_manual_review"] is False
    assert summary["helper_claims_production_or_live_evidence"] is False
    assert summary["real_independent_adjudication_authenticated"] is False
    assert summary["adjudication_packet_validation"]["shape_only_valid"] is True
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False


def test_rejects_self_review_fake_reviewer_and_missing_authority() -> None:
    self_review = _valid_packet()
    self_review["reviewer"]["id"] = IMPLEMENTER_ID
    self_review["reviewer"]["separation"] = ""
    self_review["reviewer_authority"]["can_adjudicate_phase45"] = False
    self_review["reviewer_authority"]["scope"] = ["PHASE-30"]
    self_result = _validate(self_review)

    fake = _valid_packet()
    fake["reviewer"]["id"] = "fake-reviewer"
    fake["reviewer"]["role"] = ""
    fake["reviewer"]["source"] = ""
    fake_result = _validate(fake)

    assert self_result["packet_shape_valid"] is False
    assert "reviewer.id must differ from implementer_id" in self_result["rejected"]
    assert "reviewer.separation" in self_result["missing"]
    assert (
        "reviewer_authority.can_adjudicate_phase45 must be true"
        in self_result["rejected"]
    )
    assert "reviewer_authority.scope must include PHASE-45" in self_result["rejected"]
    assert fake_result["packet_shape_valid"] is False
    assert (
        "reviewer.id must be a real independent reviewer identity"
        in fake_result["rejected"]
    )
    assert "reviewer.role" in fake_result["missing"]
    assert "reviewer.source" in fake_result["missing"]


def test_rejects_stale_sha_and_range() -> None:
    packet = _valid_packet()
    packet["review_subject"]["commit_sha"] = "e" * 40
    packet["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "review_subject.commit_range does not match reviewed range" in (
        result["rejected"]
    )


def test_rejects_fake_approved_score100_and_claimable_flags() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "approved"
    packet["final_adjudication"]["status"] = "score100"
    packet["final_adjudication"]["official_bhs_score"] = 100
    packet["final_adjudication"]["claimable_100"] = True
    packet["final_adjudication"]["score_claimed"] = True
    packet["final_adjudication"]["bhs_100_claimed"] = True
    packet["final_adjudication"]["review_approved"] = True
    packet["final_adjudication"]["adjudication_can_raise_score"] = True
    packet["score_delta"]["delta_to"] = 100
    packet["score_delta"]["suggested_local_score_ceiling"] = 100

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "evidence_status must be external_adjudication_shape_only "
        "or synthetic_adjudication_shape_only"
    ) in result["rejected"]
    assert "evidence_status must not claim current evidence" in result["rejected"]
    assert (
        "final_adjudication.status must be a nonclaiming shape-only status"
        in result["rejected"]
    )
    assert (
        "final_adjudication.status must not claim current evidence"
        in result["rejected"]
    )
    assert "final_adjudication.claimable_100 must be false" in result["rejected"]
    assert "final_adjudication.claimable_100 must not be true" in result["rejected"]
    assert "score_delta.delta_to must be below 100" in result["rejected"]
    assert "score_delta.delta_to must not be 100" in result["rejected"]


def test_rejects_template_and_placeholder_refs_used_as_evidence() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    result = _validate(template_payload)

    assert result["packet_shape_valid"] is False
    assert "template files must not be used as adjudication evidence" in (
        result["rejected"]
    )
    assert "template_notice is not allowed in adjudication evidence" in (
        result["rejected"]
    )

    packet = _valid_packet()
    packet["reviewer"]["identity_ref"] = "<independent-reviewer-ref>"
    packet["aggregate_refs"]["aggregate_breakdown_ref"] = str(TEMPLATE_PATH)

    ref_result = _validate(packet)

    assert ref_result["packet_shape_valid"] is False
    assert (
        "reviewer.identity_ref must be a real reference, not a placeholder"
        in ref_result["rejected"]
    )
    assert (
        "aggregate_refs.aggregate_breakdown_ref must not reference a template "
        "as evidence"
    ) in ref_result["rejected"]


def test_rejects_missing_disproof_coi_and_blocker_refs() -> None:
    packet = _valid_packet()
    packet["disproof_attempts"][0]["evidence_ref"] = ""
    packet["conflict_of_interest"]["source_ref"] = ""
    packet["blockers_acknowledged"]["source_ref"] = ""
    packet["blockers_acknowledged"]["blockers"] = []

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "disproof_attempts[0].evidence_ref" in result["missing"]
    assert "conflict_of_interest.source_ref" in result["missing"]
    assert "blockers_acknowledged.source_ref" in result["missing"]
    assert "blockers_acknowledged.blockers must be non-empty" in result["rejected"]


def test_rejects_bad_command_digest_review_mismatch_and_secret_like_keys() -> None:
    packet = _valid_packet()
    packet["reviewed_command_transcripts"][0]["digest"] = "sha256:not-hex"
    packet["reviewed_command_transcripts"][0]["reviewed_by"] = "other-reviewer"
    packet["reviewer"]["api_key"] = "not-a-real-value"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "reviewed_command_transcripts[0].digest must be sha256:<64 hex>"
        in result["rejected"]
    )
    assert (
        "reviewed_command_transcripts[0].reviewed_by must match reviewer.id"
        in result["rejected"]
    )
    assert (
        "reviewer.api_key must not appear in adjudication packet data"
        in result["rejected"]
    )


def test_template_validator_rejects_template_overclaims() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_payload["claimability_guardrails"]["claimable_100"] = True
    template_payload["claimability_guardrails"]["official_bhs_score"] = 100
    template_payload["sections"]["final_adjudication"]["status"] = "approved"

    result = validate_manual_score_adjudication_packet_template(template_payload)

    assert result["template_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "sections.final_adjudication.status must not claim evidence"
        in result["rejected"]
    )


def _validate(packet):
    return validate_manual_score_adjudication_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _valid_packet() -> dict:
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "evidence_status": "synthetic_adjudication_shape_only",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {
            "version": REQUIRED_BHK_VERSION,
        },
        "reviewer": {
            "id": REVIEWER_ID,
            "role": "tier-b-reviewer",
            "source": "different-model-agent",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T10:00:00Z",
            "identity_ref": "review-log://phase45/adjudicator-identity-20260524",
        },
        "reviewer_authority": {
            "authority_type": "tier-b-review-authority",
            "authority_ref": "review-log://phase45/adjudicator-authority-20260524",
            "review_policy_ref": "docs/phase45-manual-score-adjudication-packet.md",
            "scope": ["PHASE-45", "manual-score-adjudication"],
            "granted_by": "review-board:phase45",
            "can_adjudicate_phase45": True,
        },
        "conflict_of_interest": {
            "statement": (
                "Reviewer declares no implementation ownership, score ownership, "
                "credential access, or unreviewed conflict for this adjudication."
            ),
            "reviewer_has_conflict": False,
            "source_ref": "review-log://phase45/coi-disclosure-20260524",
        },
        "disproof_attempts": [
            {
                "claim_checked": "The adjudication packet makes PHASE-45 BHS 100 claimable",
                "method": (
                    "Compared current HEAD/range binding, score rows, blockers, "
                    "ledger refs, aggregate refs, PR checks, and final status."
                ),
                "evidence_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
                "outcome": "confirmed_blocker",
            }
        ],
        "reviewed_command_transcripts": _command_results(),
        "scored_phase_rows": [
            _score_row("PHASE-45", local_score=65, official_score=65),
            _score_row("PHASE-30", local_score=65, official_score=65),
        ],
        "blockers_acknowledged": {
            "acknowledged": True,
            "blockers": deepcopy(phase45_manual_score_adjudication_packet_blockers()),
            "source_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
            "reviewed_by": REVIEWER_ID,
        },
        "score_delta": {
            "phase_id": "PHASE-45",
            "delta_from": 65,
            "delta_to": 70,
            "suggested_local_score_ceiling": 70,
            "rationale_ref": "docs/phase45-manual-score-adjudication-packet.md",
            "reviewed_by": REVIEWER_ID,
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
        },
        "ledger_refs": {
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "ledger_line": 45,
            "criterion": "bhs_official",
            "evidence_ref": "docs/phase45-manual-score-adjudication-packet.md",
            "pr_ref": "branch:codex/bhs-lowest-30-20-44-45-19",
            "reviewer_agent": REVIEWER_ID,
            "crc32": "abcd1234",
        },
        "aggregate_refs": {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "weakest_phase_ref": "out/bhs-aggregate-breakdown.json:weakest=PHASE-45",
            "aggregate_local_ref": "out/bhs-aggregate-breakdown.json:aggregate_local",
        },
        "pr_check_refs": {
            "pr_ref": "branch:codex/bhs-lowest-30-20-44-45-19",
            "required_checks_ref": "checks://phase45/manual-score-adjudication",
            "bhs_run_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "check_suite_ref": "checks://phase45/manual-score-adjudication-suite",
        },
        "retention_source_tier_refs": {
            "retention_policy_ref": "docs/phase42-legal-retention-runtime-attestation.md",
            "source_tier_ref": "docs/conventions/brutal-honesty-kit/v3.5",
            "tier_b_review_policy_ref": (
                "docs/phase45-manual-review-independence-attestation.md"
            ),
            "artifact_retention_ref": "docs/phase42-legal-retention-artifact-bundle.md",
        },
        "final_adjudication": {
            "status": "synthetic_shape_only_nonclaiming",
            "adjudicated_at": "2026-05-24T10:30:00Z",
            "adjudicator_id": REVIEWER_ID,
            "status_ref": "docs/phase45-manual-score-adjudication-packet.md",
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
            "bhs_100_claimed": False,
            "review_approved": False,
            "adjudication_can_raise_score": False,
        },
    }


def _command_results() -> list[dict]:
    return [
        _command_result(
            "strict_bhs_run_expected_fail",
            "python -m edc_translation.cli bhs-run",
            expected_exit_code=1,
            actual_exit_code=1,
        ),
        _command_result(
            "phase45_adjudication_packet_tests",
            "python -m pytest tests/test_phase45_manual_score_adjudication_packet.py",
        ),
        _command_result(
            "phase45_independence_attestation_tests",
            (
                "python -m pytest "
                "tests/test_phase45_manual_review_independence_attestation.py"
            ),
        ),
        _command_result(
            "phase45_manual_score_artifact_tests",
            "python -m pytest tests/test_phase45_manual_score_artifact_evidence.py",
        ),
        _command_result(
            "phase45_manual_score_review_package_tests",
            "python -m pytest tests/test_phase45_manual_score_review_package.py",
        ),
        _command_result(
            "phase30_manual_review_contract_tests",
            "python -m pytest tests/test_phase30_manual_review_evidence.py",
        ),
        _command_result(
            "aggregate_breakdown_validator",
            (
                "python scripts/validate_aggregate_breakdown.py "
                "--file out/bhs-aggregate-breakdown.json"
            ),
        ),
        _command_result(
            "bhs_ledger_validator",
            "python scripts/validate_bhs_ledger.py --file out/bhs-ledger.jsonl",
        ),
        _command_result(
            "pr_body_validator",
            "python scripts/validate_pr_brutal_honesty.py --body tmp/pr.md",
        ),
    ]


def _command_result(
    name: str,
    command: str,
    *,
    expected_exit_code: int = 0,
    actual_exit_code: int = 0,
) -> dict:
    return {
        "name": name,
        "command": command,
        "transcript_ref": f"out/phase45/manual-score-adjudication/{name}.txt",
        "digest": "sha256:" + ("a" * 64),
        "expected_exit_code": expected_exit_code,
        "actual_exit_code": actual_exit_code,
        "redacted": True,
        "reviewed_by": REVIEWER_ID,
    }


def _score_row(phase_id: str, *, local_score: int, official_score: int) -> dict:
    return {
        "phase_id": phase_id,
        "scorecard_ref": f"docs/bhs-phase-scorecard-2026-05-23.md#{phase_id}",
        "local_score": local_score,
        "product_e2e_score": 0,
        "production_live_score": 0,
        "official_score": official_score,
        "pass_status": "blocked",
        "evidence_ref": f"docs/bhs-phase-scorecard-2026-05-23.md#{phase_id}",
        "blocker_ref": f"docs/bhs-phase-scorecard-2026-05-23.md#{phase_id}",
        "reviewed_by": REVIEWER_ID,
    }
