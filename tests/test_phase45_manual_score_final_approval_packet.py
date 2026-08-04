from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION
from edc_translation.manual_score_final_approval_packet import (
    ARTIFACT_TYPE,
    PHASE_ID,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_manual_score_final_approval_packet_template,
    phase45_manual_score_final_approval_packet_blockers,
    phase45_manual_score_final_approval_packet_contract,
    phase45_manual_score_final_approval_packet_summary,
    validate_manual_score_final_approval_packet,
    validate_manual_score_final_approval_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase45"
REVIEWER_ID = "reviewer:phase45-final-approver-20260524"
TEMPLATE_PATH = (
    ROOT
    / "docs/evidence-templates/manual-score-final-approval-packet.template.json"
)


def test_contract_is_nonclaiming_and_requires_final_approval_packet() -> None:
    contract = phase45_manual_score_final_approval_packet_contract()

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
    assert contract["claimable_100_without_real_independent_review"] is False
    assert "reviewed_score_artifact_refs" in contract["required_fields"]
    assert "redaction_scan_refs" in contract["required_fields"]
    assert "strict_bhs_run_refs" in contract["required_fields"]
    assert "score_movement_ledger_refs" in contract["required_fields"]
    assert "phase45_final_approval_packet_tests" in contract["required_command_names"]
    assert "secret-like keys" in contract["rejections"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase45_manual_score_final_approval_packet_blockers()
    )


def test_template_file_validates_as_template_only_not_evidence() -> None:
    result = load_manual_score_final_approval_packet_template(TEMPLATE_PATH)

    assert result["template_shape_valid"] is True
    assert result["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert result["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert sorted(result["validated_sections"]) == sorted(
        [
            "review_subject",
            "reviewed_score_artifact_refs",
            "reviewer",
            "reviewer_authority",
            "conflict_of_interest",
            "disproof_attempts",
            "score_rationale_refs",
            "command_transcripts",
            "redaction_scan_refs",
            "blockers_acknowledged",
            "aggregate_refs",
            "ledger_refs",
            "strict_bhs_run_refs",
            "pr_check_refs",
            "retention_source_tier_refs",
            "score_movement_ledger_refs",
            "final_approval",
        ]
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_missing_packet_fails_closed() -> None:
    result = _validate(None)

    assert result["packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["real_independent_manual_score_artifact_authenticated"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["rejected"] == [
        "manual score final approval packet must be a JSON object"
    ]


def test_accepts_valid_local_packet_but_never_makes_bhs_claimable() -> None:
    result = _validate(_valid_packet())

    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["real_independent_manual_score_artifact_authenticated"] is False
    assert result["reviewer_id"] == REVIEWER_ID
    assert result["reviewer_role"] == "tier-b-reviewer"
    assert result["reviewer_separation"] == "different-model"
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["final_approval_status"] == "synthetic_shape_only_nonclaiming"
    assert result["acknowledged_blockers"]
    assert result["score_delta_to"] == 70
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


def test_summary_remains_nonclaiming_for_complete_shape() -> None:
    summary = phase45_manual_score_final_approval_packet_summary(
        _valid_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "shape_only_valid"
    assert summary["real_independent_manual_score_artifact_authenticated"] is False
    assert summary["final_approval_packet_validation"]["shape_only_valid"] is True
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_missing_reviewer_authority_separation_score_artifact_coi_and_disproof_refs() -> None:
    packet = _valid_packet()
    packet["reviewer"]["identity_ref"] = ""
    packet["reviewer"]["separation_ref"] = ""
    packet["reviewer_authority"]["authority_ref"] = ""
    packet["reviewed_score_artifact_refs"]["artifact_ref"] = ""
    packet["conflict_of_interest"]["source_ref"] = ""
    packet["disproof_attempts"][0]["evidence_ref"] = ""

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "reviewer.identity_ref" in result["missing"]
    assert "reviewer.separation_ref" in result["missing"]
    assert "reviewer_authority.authority_ref" in result["missing"]
    assert "reviewed_score_artifact_refs.artifact_ref" in result["missing"]
    assert "conflict_of_interest.source_ref" in result["missing"]
    assert "disproof_attempts[0].evidence_ref" in result["missing"]


def test_rejects_template_as_evidence() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    result = _validate(template_payload)

    assert result["packet_shape_valid"] is False
    assert "template files must not be used as final approval evidence" in (
        result["rejected"]
    )
    assert "template_notice is not allowed in final approval evidence" in (
        result["rejected"]
    )

    packet = _valid_packet()
    packet["reviewed_score_artifact_refs"]["artifact_ref"] = str(TEMPLATE_PATH)

    ref_result = _validate(packet)

    assert ref_result["packet_shape_valid"] is False
    assert (
        "reviewed_score_artifact_refs.artifact_ref must not reference a template as evidence"
        in ref_result["rejected"]
    )


def test_rejects_fake_claimable_approved_score100_language() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "approved"
    packet["final_approval"]["status"] = "score100"
    packet["final_approval"]["official_bhs_score"] = 100
    packet["final_approval"]["claimable_100"] = True
    packet["final_approval"]["score_claimed"] = True
    packet["final_approval"]["bhs_100_claimed"] = True
    packet["final_approval"]["review_approved"] = True
    packet["final_approval"]["approval_can_raise_score"] = True
    packet["score_movement_ledger_refs"]["delta_to"] = 100

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "evidence_status must be external_final_approval_shape_only "
        "or synthetic_final_approval_shape_only"
    ) in result["rejected"]
    assert "evidence_status must not claim current evidence" in result["rejected"]
    assert "final_approval.status must be a nonclaiming shape-only status" in (
        result["rejected"]
    )
    assert "final_approval.status must not claim current evidence" in (
        result["rejected"]
    )
    assert "final_approval.claimable_100 must be false" in result["rejected"]
    assert "final_approval.claimable_100 must not be true" in result["rejected"]
    assert "score_movement_ledger_refs.delta_to must be below 100" in (
        result["rejected"]
    )
    assert "score_movement_ledger_refs.delta_to must not be 100" in (
        result["rejected"]
    )


def test_rejects_self_review_same_agent_and_stale_commit_range() -> None:
    packet = _valid_packet()
    packet["reviewer"]["id"] = IMPLEMENTER_ID
    packet["reviewer"]["separation"] = "same-agent"
    packet["review_subject"]["commit_sha"] = "e" * 40
    packet["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "reviewer.id must differ from implementer_id" in result["rejected"]
    assert (
        "reviewer.separation must be different-model, different-platform, "
        "or human-independent-reviewer"
    ) in result["rejected"]
    assert "reviewer.separation must not be a placeholder or TBD value" in (
        result["rejected"]
    )
    assert "review_subject.commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.commit_range does not match reviewed range" in (
        result["rejected"]
    )


def test_rejects_bad_digest_and_secret_like_keys() -> None:
    packet = _valid_packet()
    packet["command_transcripts"][0]["digest"] = "sha256:not-hex"
    packet["strict_bhs_run_refs"]["digest"] = "not-a-digest"
    packet["reviewer"]["api_key"] = "not-a-real-value"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "command_transcripts[0].digest must be sha256:<64 hex>" in (
        result["rejected"]
    )
    assert "strict_bhs_run_refs.digest must be sha256:<64 hex>" in (
        result["rejected"]
    )
    assert (
        "reviewer.api_key must not appear in final approval packet data"
        in result["rejected"]
    )


def test_template_validator_rejects_template_overclaims() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_payload["claimability_guardrails"]["claimable_100"] = True
    template_payload["claimability_guardrails"]["official_bhs_score"] = 100
    template_payload["sections"]["final_approval"]["status"] = "approved"

    result = validate_manual_score_final_approval_packet_template(template_payload)

    assert result["template_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "sections.final_approval.status must not claim evidence" in (
        result["rejected"]
    )


def _validate(packet):
    return validate_manual_score_final_approval_packet(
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
        "evidence_status": "synthetic_final_approval_shape_only",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "current_commit_ref": f"git://HEAD/{HEAD_SHA}",
            "reviewed_range_ref": f"git://range/{COMMIT_RANGE}",
        },
        "brutal_honesty_kit": {
            "version": REQUIRED_BHK_VERSION,
        },
        "reviewed_score_artifact_refs": {
            "artifact_ref": "review-log://phase45/manual-score-artifact-20260524",
            "artifact_digest": "sha256:" + ("b" * 64),
            "artifact_reviewed_at": "2026-05-24T10:00:00Z",
            "reviewer_identity_ref": "review-log://phase45/final-reviewer-identity",
            "reviewer_authority_ref": "review-log://phase45/final-reviewer-authority",
            "reviewer_separation_ref": "review-log://phase45/final-reviewer-separation",
            "current_commit_ref": f"git://HEAD/{HEAD_SHA}",
            "reviewed_range_ref": f"git://range/{COMMIT_RANGE}",
            "score_rationale_ref": "docs/phase45-manual-score-final-approval-packet.md",
            "human_or_tier_b_review_policy_ref": (
                "docs/phase45-manual-review-independence-attestation.md"
            ),
        },
        "reviewer": {
            "id": REVIEWER_ID,
            "role": "tier-b-reviewer",
            "source": "different-model-agent",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T10:30:00Z",
            "identity_ref": "review-log://phase45/final-approver-identity",
            "authority_ref": "review-log://phase45/final-approver-authority",
            "separation_ref": "review-log://phase45/final-approver-separation",
        },
        "reviewer_authority": {
            "authority_type": "tier-b-review-authority",
            "authority_ref": "review-log://phase45/final-approver-authority",
            "review_policy_ref": "docs/phase45-manual-score-final-approval-packet.md",
            "scope": ["PHASE-45", "manual-score-final-approval"],
            "granted_by": "review-board:phase45",
            "can_approve_phase45_final_packet": True,
        },
        "conflict_of_interest": {
            "statement": (
                "Reviewer declares no implementation ownership, score ownership, "
                "credential access, or unreviewed conflict for this final approval."
            ),
            "reviewer_has_conflict": False,
            "source_ref": "review-log://phase45/final-approval-coi-20260524",
        },
        "disproof_attempts": [
            {
                "claim_checked": "The final approval packet makes PHASE-45 BHS 100 claimable",
                "method": (
                    "Checked score artifact refs, current HEAD/range, blockers, "
                    "strict bhs-run refs, ledger refs, and final approval flags."
                ),
                "evidence_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
                "outcome": "confirmed_blocker",
            }
        ],
        "score_rationale_refs": {
            "scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md",
            "score_rationale_ref": "docs/phase45-manual-score-final-approval-packet.md",
            "manual_score_rationale_ref": (
                "docs/phase45-manual-score-adjudication-packet.md"
            ),
            "blocker_rationale_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
            "unchanged_score_ref": "out/bhs-ledger.jsonl:unchanged=PHASE-30",
        },
        "command_transcripts": _command_results(),
        "redaction_scan_refs": {
            "scan_ref": "out/phase45/manual-score-final-approval/redaction-scan.txt",
            "scan_digest": "sha256:" + ("c" * 64),
            "transcript_bundle_ref": "out/phase45/manual-score-final-approval/",
            "reviewer_ref": "review-log://phase45/final-approver-identity",
            "result": "passed",
            "reviewed_by": REVIEWER_ID,
        },
        "blockers_acknowledged": {
            "acknowledged": True,
            "blockers": deepcopy(phase45_manual_score_final_approval_packet_blockers()),
            "source_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
            "reviewed_by": REVIEWER_ID,
        },
        "aggregate_refs": {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "weakest_phase_ref": "out/bhs-aggregate-breakdown.json:weakest=PHASE-45",
            "aggregate_local_ref": "out/bhs-aggregate-breakdown.json:aggregate_local",
        },
        "ledger_refs": {
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "ledger_line": 45,
            "criterion": "bhs_official",
            "evidence_ref": "docs/phase45-manual-score-final-approval-packet.md",
            "pr_ref": "branch:codex/bhs-lowest-30-25-39-45-18",
            "reviewer_agent": REVIEWER_ID,
            "crc32": "abcd1234",
        },
        "strict_bhs_run_refs": {
            "manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "transcript_ref": "out/phase45/manual-score-final-approval/strict-bhs-run.txt",
            "digest": "sha256:" + ("d" * 64),
            "expected_status": "failed",
            "expected_exit_code": 1,
            "actual_exit_code": 1,
        },
        "pr_check_refs": {
            "pr_ref": "branch:codex/bhs-lowest-30-25-39-45-18",
            "required_checks_ref": "checks://phase45/manual-score-final-approval",
            "bhs_run_check_ref": "checks://phase45/strict-bhs-run-expected-fail",
            "check_suite_ref": "checks://phase45/manual-score-final-approval-suite",
        },
        "retention_source_tier_refs": {
            "retention_policy_ref": "docs/phase42-legal-retention-runtime-attestation.md",
            "source_tier_ref": "docs/conventions/brutal-honesty-kit/v3.5",
            "tier_b_review_policy_ref": (
                "docs/phase45-manual-review-independence-attestation.md"
            ),
            "artifact_retention_ref": "docs/phase42-legal-retention-artifact-bundle.md",
        },
        "score_movement_ledger_refs": {
            "score_movement_ref": "out/bhs-ledger.jsonl:phase45-delta-65-70",
            "unchanged_ledger_ref": "out/bhs-ledger.jsonl:unchanged-other-phases",
            "delta_from": 65,
            "delta_to": 70,
            "unchanged_phase_refs": [
                "out/bhs-ledger.jsonl:unchanged=PHASE-30",
                "out/bhs-ledger.jsonl:unchanged=PHASE-44",
            ],
            "rationale_ref": "docs/phase45-manual-score-final-approval-packet.md",
            "reviewed_by": REVIEWER_ID,
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
        },
        "final_approval": {
            "status": "synthetic_shape_only_nonclaiming",
            "approved_at": "2026-05-24T11:00:00Z",
            "approver_id": REVIEWER_ID,
            "status_ref": "docs/phase45-manual-score-final-approval-packet.md",
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
            "bhs_100_claimed": False,
            "review_approved": False,
            "approval_can_raise_score": False,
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
            "phase45_final_approval_packet_tests",
            "python -m pytest tests/test_phase45_manual_score_final_approval_packet.py",
        ),
        _command_result(
            "phase45_adjudication_packet_tests",
            "python -m pytest tests/test_phase45_manual_score_adjudication_packet.py",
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
        _command_result(
            "redaction_scan",
            "python scripts/scan_redactions.py out/phase45/manual-score-final-approval",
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
        "transcript_ref": f"out/phase45/manual-score-final-approval/{name}.txt",
        "digest": "sha256:" + ("a" * 64),
        "expected_exit_code": expected_exit_code,
        "actual_exit_code": actual_exit_code,
        "redacted": True,
        "reviewed_by": REVIEWER_ID,
    }
