from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION
from edc_translation.manual_score_independent_attestation_packet import (
    ARTIFACT_TYPE,
    PHASE_ID,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_manual_score_independent_attestation_packet_template,
    phase45_manual_score_independent_attestation_packet_blockers,
    phase45_manual_score_independent_attestation_packet_contract,
    phase45_manual_score_independent_attestation_packet_summary,
    validate_manual_score_independent_attestation_packet,
    validate_manual_score_independent_attestation_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase45"
REVIEWER_ID = "reviewer:phase45-independent-attestor-20260524"
TEMPLATE_PATH = (
    ROOT
    / "docs/evidence-templates/manual-score-independent-attestation-packet.template.json"
)


def test_contract_metadata_is_nonclaiming_and_complete() -> None:
    contract = phase45_manual_score_independent_attestation_packet_contract()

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
    assert "reviewed_score_artifact" in contract["required_fields"]
    assert "reviewer_authority" in contract["required_fields"]
    assert "score_100_ledger_row" in contract["required_fields"]
    assert "phase45_independent_attestation_packet_tests" in (
        contract["required_command_names"]
    )
    assert "score-100 ledger row" in " ".join(contract["required_before_completeness"])
    assert "placeholder, local, mock" in " ".join(contract["rejections"])
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase45_manual_score_independent_attestation_packet_blockers()
    )


def test_template_file_validates_as_template_only_not_evidence() -> None:
    result = load_manual_score_independent_attestation_packet_template(TEMPLATE_PATH)

    assert result["template_shape_valid"] is True
    assert result["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert result["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert sorted(result["validated_sections"]) == sorted(
        [
            "review_subject",
            "reviewed_score_artifact",
            "reviewer",
            "reviewer_authority",
            "conflict_of_interest",
            "disproof_attempts",
            "command_transcripts",
            "blocker_decisions",
            "aggregate_refs",
            "ledger_refs",
            "pr_check_refs",
            "score_100_ledger_row",
            "final_attestation",
        ]
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


def test_accepts_synthetic_complete_packet_shape_but_never_claims_bhs_100() -> None:
    result = _validate(_valid_packet())

    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["real_independent_score_attestation_authenticated"] is False
    assert result["reviewer_id"] == REVIEWER_ID
    assert result["reviewer_role"] == "tier-b-reviewer"
    assert result["reviewer_separation"] == "different-model"
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["final_attestation_status"] == "synthetic_shape_only_nonclaiming"
    assert result["score_100_ledger_line"] == 100
    assert result["acknowledged_blockers"] == [
        "PHASE-45-independent-reviewed-score-artifact"
    ]
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


def test_summary_remains_nonclaiming_for_complete_shape() -> None:
    summary = phase45_manual_score_independent_attestation_packet_summary(
        _valid_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "shape_only_valid"
    assert summary["helper_claims_manual_review"] is False
    assert summary["helper_claims_production_or_live_evidence"] is False
    assert summary["real_independent_score_attestation_authenticated"] is False
    assert summary["attestation_packet_validation"]["shape_only_valid"] is True
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_stale_and_mismatched_commit_binding() -> None:
    packet = _valid_packet()
    packet["review_subject"]["commit_sha"] = "e" * 40
    packet["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"
    packet["reviewed_score_artifact"]["reviewed_commit_sha"] = "e" * 40
    packet["reviewed_score_artifact"]["reviewed_commit_range"] = (
        f"{BASE_SHA}..{'e' * 40}"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "review_subject.commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "reviewed_score_artifact.reviewed_commit_sha does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "reviewed_score_artifact.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )


def test_rejects_missing_independence_and_authority() -> None:
    packet = _valid_packet()
    packet["reviewer"]["independent"] = False
    packet["reviewer"]["separation"] = ""
    packet["reviewer_authority"]["can_attest_phase45_score"] = False
    packet["reviewer_authority"]["scope"] = ["PHASE-30"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "reviewer.independent must be true" in result["rejected"]
    assert "reviewer.separation" in result["missing"]
    assert (
        "reviewer.separation must be different-model, different-platform, "
        "or human-independent-reviewer"
    ) in result["rejected"]
    assert (
        "reviewer_authority.can_attest_phase45_score must be true"
        in result["rejected"]
    )
    assert "reviewer_authority.scope must include PHASE-45" in result["rejected"]


def test_rejects_self_review_and_conflict_of_interest() -> None:
    packet = _valid_packet()
    packet["reviewer"]["id"] = IMPLEMENTER_ID
    packet["conflict_of_interest"]["reviewer_has_conflict"] = True
    packet["conflict_of_interest"]["statement"] = "too short"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "reviewer.id must differ from implementer_id" in result["rejected"]
    assert (
        "conflict_of_interest.reviewer_has_conflict must be false"
        in result["rejected"]
    )
    assert (
        "conflict_of_interest.statement must describe independence and conflicts"
        in result["rejected"]
    )


def test_rejects_placeholder_local_mock_and_template_proofs() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_result = _validate(template_payload)

    assert template_result["packet_shape_valid"] is False
    assert "template files must not be used as attestation evidence" in (
        template_result["rejected"]
    )
    assert "template_notice is not allowed in attestation evidence" in (
        template_result["rejected"]
    )

    packet = _valid_packet()
    packet["reviewed_score_artifact"]["artifact_ref"] = "mock://score-artifact"
    packet["reviewer"]["identity_ref"] = "<independent-reviewer-ref>"
    packet["aggregate_refs"]["aggregate_breakdown_ref"] = str(TEMPLATE_PATH)
    packet["command_transcripts"][0]["transcript_ref"] = "local://pytest-output"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "reviewed_score_artifact.artifact_ref must be a real reference, "
        "not a placeholder/local/mock ref"
    ) in result["rejected"]
    assert (
        "reviewer.identity_ref must be a real reference, "
        "not a placeholder/local/mock ref"
    ) in result["rejected"]
    assert (
        "aggregate_refs.aggregate_breakdown_ref must not reference a template "
        "as evidence"
    ) in result["rejected"]
    assert (
        "command_transcripts[0].transcript_ref must be a real reference, "
        "not a placeholder/local/mock ref"
    ) in result["rejected"]


def test_rejects_score_100_overclaim() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "approved"
    packet["score_100_ledger_row"]["row_status"] = "approved"
    packet["score_100_ledger_row"]["official_bhs_score"] = 100
    packet["score_100_ledger_row"]["claimable_100"] = True
    packet["score_100_ledger_row"]["score_claimed"] = True
    packet["score_100_ledger_row"]["accepted_for_claim"] = True
    packet["final_attestation"]["status"] = "score100"
    packet["final_attestation"]["official_bhs_score"] = 100
    packet["final_attestation"]["claimable_100"] = True
    packet["final_attestation"]["score_claimed"] = True
    packet["final_attestation"]["bhs_100_claimed"] = True
    packet["final_attestation"]["review_approved"] = True
    packet["final_attestation"]["attestation_can_raise_score"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "evidence_status must be external_independent_score_attestation_shape_only "
        "or synthetic_independent_score_attestation_shape_only"
    ) in result["rejected"]
    assert "evidence_status must not claim current evidence" in result["rejected"]
    assert "score_100_ledger_row.row_status must remain nonclaiming" in (
        result["rejected"]
    )
    assert "score_100_ledger_row.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "score_100_ledger_row.claimable_100 must be false" in result["rejected"]
    assert "final_attestation.status must be a nonclaiming shape-only status" in (
        result["rejected"]
    )
    assert "final_attestation.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "final_attestation.claimable_100 must be false" in result["rejected"]
    assert "final_attestation.attestation_can_raise_score must be false" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_requires_score_100_ledger_row_for_complete_shape() -> None:
    packet = _valid_packet()
    packet["score_100_ledger_row"] = {}

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "score_100_ledger_row.ledger_ref" in result["missing"]
    assert "score_100_ledger_row.target_score" in result["missing"]
    assert "score_100_ledger_row.target_score must be 100" in result["rejected"]


def test_template_validator_rejects_template_overclaims() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_payload["claimability_guardrails"]["claimable_100"] = True
    template_payload["claimability_guardrails"]["official_bhs_score"] = 100
    template_payload["sections"]["final_attestation"]["status"] = "approved"

    result = validate_manual_score_independent_attestation_packet_template(
        template_payload
    )

    assert result["template_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "sections.final_attestation.status must not claim evidence" in (
        result["rejected"]
    )


def _validate(packet: dict | None) -> dict:
    return validate_manual_score_independent_attestation_packet(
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
        "evidence_status": "synthetic_independent_score_attestation_shape_only",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "current_commit_ref": "git://repo/head/f" + ("f" * 39),
            "reviewed_range_ref": "git://repo/range/a-to-f",
        },
        "brutal_honesty_kit": {
            "version": REQUIRED_BHK_VERSION,
        },
        "reviewed_score_artifact": {
            "artifact_ref": "review-log://phase45/score-artifact-20260524",
            "artifact_digest": "sha256:" + ("b" * 64),
            "artifact_reviewed_at": "2026-05-24T11:00:00Z",
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "reviewer_identity_ref": "review-log://phase45/identity-20260524",
            "reviewer_authority_ref": "review-log://phase45/authority-20260524",
            "reviewer_separation_ref": "review-log://phase45/separation-20260524",
            "score_rationale_ref": "review-log://phase45/score-rationale-20260524",
            "human_or_tier_b_review_policy_ref": (
                "docs/phase45-manual-score-independent-attestation-packet.md"
            ),
        },
        "reviewer": {
            "id": REVIEWER_ID,
            "role": "tier-b-reviewer",
            "source": "different-model-agent",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T11:05:00Z",
            "identity_ref": "review-log://phase45/identity-20260524",
            "authority_ref": "review-log://phase45/authority-20260524",
            "separation_ref": "review-log://phase45/separation-20260524",
        },
        "reviewer_authority": {
            "authority_type": "tier-b-review-authority",
            "authority_ref": "review-log://phase45/authority-20260524",
            "review_policy_ref": (
                "docs/phase45-manual-score-independent-attestation-packet.md"
            ),
            "scope": ["PHASE-45", "manual-score-independent-attestation"],
            "granted_by": "review-board:phase45",
            "can_attest_phase45_score": True,
        },
        "conflict_of_interest": {
            "statement": (
                "Reviewer declares no implementation ownership, score ownership, "
                "credential access, or unreviewed conflict for this attestation."
            ),
            "reviewer_has_conflict": False,
            "implementer_id": IMPLEMENTER_ID,
            "source_ref": "review-log://phase45/coi-20260524",
        },
        "disproof_attempts": [
            {
                "claim_checked": (
                    "PHASE-45 can claim BHS 100 from local packet shape alone"
                ),
                "method": (
                    "Compared current score artifact, ledger, aggregate, PR/check, "
                    "and strict bhs-run refs against BHS 3.7.1 requirements."
                ),
                "evidence_ref": "review-log://phase45/disproof-20260524",
                "outcome": "confirmed_blocker",
            }
        ],
        "command_transcripts": _command_transcripts(),
        "blocker_decisions": [
            {
                "blocker_id": "PHASE-45-independent-reviewed-score-artifact",
                "decision": "rejected_score_100_until_evidence",
                "decision_ref": "review-log://phase45/blocker-decision-20260524",
                "reviewed_by": REVIEWER_ID,
                "remains_blocking": True,
            }
        ],
        "aggregate_refs": {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "weakest_phase_ref": "out/bhs-aggregate-breakdown.json:weakest=PHASE-45",
            "aggregate_local_ref": "out/bhs-aggregate-breakdown.json:aggregate_local",
        },
        "ledger_refs": {
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "latest_phase45_ledger_ref": "out/bhs-ledger.jsonl:line-45",
            "official_score_ledger_ref": "out/bhs-ledger.jsonl:official-bhs",
            "reviewer_agent": REVIEWER_ID,
            "crc32": "abcd1234",
        },
        "pr_check_refs": {
            "pr_ref": "branch:codex/bhs-lowest-30-25-27-39-45",
            "required_checks_ref": "checks://phase45/required-checks",
            "bhs_run_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "check_suite_ref": "checks://phase45/independent-attestation-suite",
        },
        "score_100_ledger_row": {
            "ledger_ref": "out/bhs-ledger.jsonl:line-100",
            "ledger_line": 100,
            "criterion": "bhs_official",
            "phase_id": "PHASE-45",
            "target_score": 100,
            "row_status": "score_100_requested_nonclaiming",
            "evidence_ref": (
                "docs/phase45-manual-score-independent-attestation-packet.md"
            ),
            "pr_ref": "branch:codex/bhs-lowest-30-25-27-39-45",
            "reviewer_agent": REVIEWER_ID,
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
            "accepted_for_claim": False,
            "crc32": "1234abcd",
        },
        "final_attestation": {
            "status": "synthetic_shape_only_nonclaiming",
            "attested_at": "2026-05-24T11:10:00Z",
            "attestor_id": REVIEWER_ID,
            "status_ref": (
                "docs/phase45-manual-score-independent-attestation-packet.md"
            ),
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
            "bhs_100_claimed": False,
            "review_approved": False,
            "attestation_can_raise_score": False,
        },
    }


def _command_transcripts() -> list[dict]:
    return [
        _command_transcript(
            "strict_bhs_run_expected_fail",
            "python -m edc_translation.cli bhs-run",
            expected_exit_code=1,
            actual_exit_code=1,
        ),
        _command_transcript(
            "phase45_independent_attestation_packet_tests",
            (
                "python -m pytest "
                "tests/test_phase45_manual_score_independent_attestation_packet.py"
            ),
        ),
        _command_transcript(
            "phase45_adjudication_packet_tests",
            "python -m pytest tests/test_phase45_manual_score_adjudication_packet.py",
        ),
        _command_transcript(
            "phase45_final_approval_packet_tests",
            "python -m pytest tests/test_phase45_manual_score_final_approval_packet.py",
        ),
        _command_transcript(
            "aggregate_breakdown_validator",
            (
                "python scripts/validate_aggregate_breakdown.py "
                "--file out/bhs-aggregate-breakdown.json"
            ),
        ),
        _command_transcript(
            "bhs_ledger_validator",
            "python scripts/validate_bhs_ledger.py --file out/bhs-ledger.jsonl",
        ),
        _command_transcript(
            "pr_body_validator",
            "python scripts/validate_pr_brutal_honesty.py --body tmp/pr.md",
        ),
    ]


def _command_transcript(
    name: str,
    command: str,
    *,
    expected_exit_code: int = 0,
    actual_exit_code: int = 0,
) -> dict:
    return {
        "name": name,
        "command": command,
        "transcript_ref": f"out/phase45/independent-attestation/{name}.txt",
        "digest": "sha256:" + ("a" * 64),
        "expected_exit_code": expected_exit_code,
        "actual_exit_code": actual_exit_code,
        "redacted": True,
        "reviewed_by": REVIEWER_ID,
    }


def _mutated_packet() -> dict:
    return deepcopy(_valid_packet())
