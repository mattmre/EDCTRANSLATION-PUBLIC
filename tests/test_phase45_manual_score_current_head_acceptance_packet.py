from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION
from edc_translation.manual_score_current_head_acceptance_packet import (
    ARTIFACT_TYPE,
    PHASE_ID,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_manual_score_current_head_acceptance_packet_template,
    phase45_manual_score_current_head_acceptance_packet_blockers,
    phase45_manual_score_current_head_acceptance_packet_contract,
    phase45_manual_score_current_head_acceptance_packet_summary,
    validate_manual_score_current_head_acceptance_packet,
    validate_manual_score_current_head_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase45"
REVIEWER_ID = "reviewer:phase45-current-head-acceptor-20260524"
TEMPLATE_PATH = (
    ROOT
    / "docs/evidence-templates/"
    / "manual-score-current-head-acceptance-packet.template.json"
)


def test_contract_is_nonclaiming_and_requires_current_head_review_packet() -> None:
    contract = phase45_manual_score_current_head_acceptance_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["required_bhk_version"] == REQUIRED_BHK_VERSION
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["authenticates_real_reviewer"] is False
    assert contract["official_bhs_without_real_current_head_review"] == 0
    assert contract["claimable_100_without_real_current_head_review"] is False
    assert "review_subject" in contract["required_fields"]["top_level"]
    assert "reviewed_score_artifact_refs" in contract["required_fields"]["top_level"]
    assert "final_boundary" in contract["required_fields"]["top_level"]
    assert "current_head_resolution" in contract["required_command_names"]
    assert "raw credential" in " ".join(contract["rejections"])
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase45_manual_score_current_head_acceptance_packet_blockers()
    )


def test_template_file_validates_as_template_only_not_evidence() -> None:
    result = load_manual_score_current_head_acceptance_packet_template(TEMPLATE_PATH)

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
            "command_transcripts",
            "blockers",
            "aggregate_refs",
            "ledger_refs",
            "pr_check_refs",
            "final_boundary",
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
    assert result["real_current_head_manual_score_review_authenticated"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["rejected"] == [
        "manual score current-head acceptance packet must be a JSON object"
    ]


def test_accepts_valid_local_packet_but_never_makes_bhs_claimable() -> None:
    result = _validate(_valid_packet())

    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["real_current_head_manual_score_review_authenticated"] is False
    assert result["reviewer_id"] == REVIEWER_ID
    assert result["reviewer_role"] == "tier-b-reviewer"
    assert result["reviewer_separation"] == "different-model"
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["reviewed_artifact_count"] == 1
    assert result["final_boundary_status"] == "synthetic_shape_only_nonclaiming"
    assert result["acknowledged_blockers"]
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


def test_summary_remains_nonclaiming_for_complete_shape() -> None:
    summary = phase45_manual_score_current_head_acceptance_packet_summary(
        _valid_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "shape_only_valid"
    assert summary["helper_claims_manual_review"] is False
    assert summary["helper_claims_production_or_live_evidence"] is False
    assert summary["real_current_head_manual_score_review_authenticated"] is False
    assert summary["current_head_acceptance_packet_validation"]["shape_only_valid"]
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_stale_and_mismatched_current_head_binding() -> None:
    packet = _valid_packet()
    packet["review_subject"]["commit_sha"] = "e" * 40
    packet["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"
    packet["reviewed_score_artifact_refs"][0]["reviewed_commit_sha"] = "e" * 40
    packet["reviewed_score_artifact_refs"][0]["reviewed_commit_range"] = (
        f"{BASE_SHA}..{'e' * 40}"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "review_subject.commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert (
        "reviewed_score_artifact_refs[0].reviewed_commit_sha does not match current HEAD"
        in result["rejected"]
    )
    assert (
        "reviewed_score_artifact_refs[0].reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )


def test_rejects_self_review_missing_authority_and_missing_separation() -> None:
    packet = _valid_packet()
    packet["reviewer"]["id"] = IMPLEMENTER_ID
    packet["reviewer"]["separation"] = "same-agent"
    packet["reviewer"]["separation_ref"] = ""
    packet["reviewer_authority"]["can_accept_current_head_manual_score"] = False
    packet["reviewer_authority"]["scope"] = ["PHASE-30"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "reviewer.id must differ from implementer_id" in result["rejected"]
    assert (
        "reviewer.separation must be different-model, different-platform, "
        "or human-independent-reviewer"
    ) in result["rejected"]
    assert "reviewer.separation_ref" in result["missing"]
    assert "reviewer_authority.scope must include PHASE-45" in result["rejected"]
    assert (
        "reviewer_authority.can_accept_current_head_manual_score must be true"
        in result["rejected"]
    )


def test_rejects_missing_required_refs_and_bad_digests() -> None:
    packet = _valid_packet()
    packet["reviewed_score_artifact_refs"][0]["artifact_ref"] = ""
    packet["reviewed_score_artifact_refs"][0]["artifact_digest"] = "not-a-digest"
    packet["command_transcripts"][0]["digest"] = "sha256:not-hex"
    packet["ledger_refs"]["crc32"] = "not-crc"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "reviewed_score_artifact_refs[0].artifact_ref" in result["missing"]
    assert (
        "reviewed_score_artifact_refs[0].artifact_digest must be sha256:<64 hex>"
        in result["rejected"]
    )
    assert "command_transcripts[0].digest must be sha256:<64 hex>" in (
        result["rejected"]
    )
    assert "ledger_refs.crc32 must be 8 hex characters" in result["rejected"]


def test_rejects_template_placeholder_local_mock_and_dev_refs() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_result = _validate(template_payload)

    assert template_result["packet_shape_valid"] is False
    assert "template files must not be used as acceptance evidence" in (
        template_result["rejected"]
    )
    assert "template_notice is not allowed in acceptance evidence" in (
        template_result["rejected"]
    )

    packet = _valid_packet()
    packet["reviewed_score_artifact_refs"][0]["artifact_ref"] = "mock://score"
    packet["reviewer"]["identity_ref"] = "<reviewer-identity-ref>"
    packet["command_transcripts"][0]["transcript_ref"] = "local://pytest-output"
    packet["aggregate_refs"]["aggregate_breakdown_ref"] = str(TEMPLATE_PATH)
    packet["pr_check_refs"]["branch_ref"] = "dev://phase45"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "reviewed_score_artifact_refs[0].artifact_ref must be a real reference, "
        "not a placeholder/local/mock/dev ref"
    ) in result["rejected"]
    assert (
        "reviewer.identity_ref must be a real reference, "
        "not a placeholder/local/mock/dev ref"
    ) in result["rejected"]
    assert (
        "command_transcripts[0].transcript_ref must be a real reference, "
        "not a placeholder/local/mock/dev ref"
    ) in result["rejected"]
    assert (
        "aggregate_refs.aggregate_breakdown_ref must not reference a template as evidence"
        in result["rejected"]
    )
    assert (
        "pr_check_refs.branch_ref must be a real reference, "
        "not a placeholder/local/mock/dev ref"
    ) in result["rejected"]


def test_rejects_raw_credentials_and_secret_like_values() -> None:
    packet = _valid_packet()
    packet["reviewer"]["api_key"] = "not-used"
    packet["command_transcripts"][0]["command"] = (
        "python scripts/check.py --header REDACTED_TEST_MARKER"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "reviewer.api_key must not appear in acceptance packet data"
        in result["rejected"]
    )
    assert (
        "command_transcripts[0].command must not contain raw credentials "
        "or secret-looking values"
    ) in result["rejected"]


def test_rejects_official_bhs_and_bhs_100_overclaims() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "approved"
    packet["reviewed_score_artifact_refs"][0]["local_score"] = 100
    packet["reviewed_score_artifact_refs"][0]["official_bhs_score"] = 1
    packet["reviewed_score_artifact_refs"][0]["claimable_100"] = True
    packet["reviewed_score_artifact_refs"][0]["score_claimed"] = True
    packet["reviewed_score_artifact_refs"][0]["accepted_for_claim"] = True
    packet["final_boundary"]["status"] = "bhs100"
    packet["final_boundary"]["official_bhs_score"] = 100
    packet["final_boundary"]["claimable_100"] = True
    packet["final_boundary"]["bhs_100_claimed"] = True
    packet["final_boundary"]["acceptance_can_raise_score"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "evidence_status must be external_current_head_acceptance_shape_only "
        "or synthetic_current_head_acceptance_shape_only"
    ) in result["rejected"]
    assert "evidence_status must not claim current evidence" in result["rejected"]
    assert (
        "reviewed_score_artifact_refs[0].local_score must be below 100"
        in result["rejected"]
    )
    assert (
        "reviewed_score_artifact_refs[0].official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert (
        "reviewed_score_artifact_refs[0].claimable_100 must be false"
        in result["rejected"]
    )
    assert "final_boundary.status must be a nonclaiming shape-only status" in (
        result["rejected"]
    )
    assert "final_boundary.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "final_boundary.claimable_100 must be false" in result["rejected"]
    assert "final_boundary.bhs_100_claimed must be false" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_template_validator_rejects_template_overclaims() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_payload["claimability_guardrails"]["claimable_100"] = True
    template_payload["claimability_guardrails"]["official_bhs_score"] = 100
    template_payload["sections"]["final_boundary"]["status"] = "approved"

    result = validate_manual_score_current_head_acceptance_packet_template(
        template_payload
    )

    assert result["template_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "sections.final_boundary.status must not claim evidence" in (
        result["rejected"]
    )


def _validate(packet):
    return validate_manual_score_current_head_acceptance_packet(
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
        "evidence_status": "synthetic_current_head_acceptance_shape_only",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "current_commit_ref": f"git://HEAD/{HEAD_SHA}",
            "reviewed_range_ref": f"git://range/{COMMIT_RANGE}",
        },
        "brutal_honesty_kit": {
            "version": REQUIRED_BHK_VERSION,
        },
        "reviewed_score_artifact_refs": [
            {
                "artifact_ref": (
                    "review-log://phase45/current-head-score-artifact-20260524"
                ),
                "artifact_digest": "sha256:" + ("b" * 64),
                "artifact_reviewed_at": "2026-05-24T15:00:00Z",
                "reviewed_commit_sha": HEAD_SHA,
                "reviewed_commit_range": COMMIT_RANGE,
                "reviewer_identity_ref": (
                    "review-log://phase45/current-head-reviewer-identity"
                ),
                "reviewer_authority_ref": (
                    "review-log://phase45/current-head-reviewer-authority"
                ),
                "reviewer_separation_ref": (
                    "review-log://phase45/current-head-reviewer-separation"
                ),
                "scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md",
                "score_rationale_ref": (
                    "docs/phase45-manual-score-current-head-acceptance-packet.md"
                ),
                "local_score": 78,
                "official_bhs_score": 0,
                "claimable_100": False,
                "score_claimed": False,
                "accepted_for_claim": False,
            }
        ],
        "reviewer": {
            "id": REVIEWER_ID,
            "role": "tier-b-reviewer",
            "source": "different-model-agent",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T15:05:00Z",
            "identity_ref": "review-log://phase45/current-head-reviewer-identity",
            "authority_ref": "review-log://phase45/current-head-reviewer-authority",
            "separation_ref": "review-log://phase45/current-head-reviewer-separation",
        },
        "reviewer_authority": {
            "authority_type": "tier-b-review-authority",
            "authority_ref": "review-log://phase45/current-head-reviewer-authority",
            "review_policy_ref": (
                "docs/phase45-manual-score-current-head-acceptance-packet.md"
            ),
            "scope": ["PHASE-45", "current-head-manual-score-review"],
            "granted_by": "review-board:phase45",
            "can_accept_current_head_manual_score": True,
        },
        "conflict_of_interest": {
            "statement": (
                "Reviewer declares no implementation ownership, score ownership, "
                "or unreviewed conflict for this current-head acceptance packet."
            ),
            "reviewer_has_conflict": False,
            "implementer_id": IMPLEMENTER_ID,
            "source_ref": "review-log://phase45/current-head-coi-20260524",
        },
        "disproof_attempts": [
            {
                "claim_checked": (
                    "PHASE-45 can claim BHS 100 from current-head packet shape alone"
                ),
                "method": (
                    "Compared current HEAD, reviewed range, score artifact refs, "
                    "ledger, aggregate, PR/check refs, and final boundary flags."
                ),
                "evidence_ref": "review-log://phase45/current-head-disproof-20260524",
                "outcome": "confirmed_blocker",
            }
        ],
        "command_transcripts": _command_transcripts(),
        "blockers": {
            "acknowledged": True,
            "blockers": deepcopy(
                phase45_manual_score_current_head_acceptance_packet_blockers()
            ),
            "source_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
            "reviewed_by": REVIEWER_ID,
            "unresolved": True,
        },
        "aggregate_refs": {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "weakest_phase_ref": "out/bhs-aggregate-breakdown.json:weakest=PHASE-45",
            "aggregate_local_ref": "out/bhs-aggregate-breakdown.json:aggregate_local",
        },
        "ledger_refs": {
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "latest_phase45_ledger_ref": "out/bhs-ledger.jsonl:phase=PHASE-45",
            "official_score_ledger_ref": "out/bhs-ledger.jsonl:official-bhs",
            "reviewer_agent": REVIEWER_ID,
            "crc32": "abcd1234",
        },
        "pr_check_refs": {
            "pr_ref": "branch:codex/bhs-lowest-45-49-36-41-17",
            "branch_ref": "git://branch/codex-bhs-lowest-45-49-36-41-17",
            "head_sha_ref": f"git://HEAD/{HEAD_SHA}",
            "required_checks_ref": "checks://phase45/current-head-required-checks",
            "bhs_run_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "check_suite_ref": "checks://phase45/current-head-acceptance-suite",
        },
        "final_boundary": {
            "status": "synthetic_shape_only_nonclaiming",
            "boundary_ref": (
                "docs/phase45-manual-score-current-head-acceptance-packet.md"
            ),
            "reviewer_id": REVIEWER_ID,
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
            "bhs_100_claimed": False,
            "review_approved": False,
            "acceptance_can_raise_score": False,
            "production_live_claimed": False,
            "template_used_as_evidence": False,
        },
    }


def _command_transcripts() -> list[dict]:
    return [
        _command_transcript(
            "current_head_resolution",
            "git rev-parse HEAD",
        ),
        _command_transcript(
            "strict_bhs_run_expected_fail",
            "python -m edc_translation.cli bhs-run",
            expected_exit_code=1,
            actual_exit_code=1,
        ),
        _command_transcript(
            "phase45_current_head_acceptance_packet_tests",
            (
                "python -m pytest "
                "tests/test_phase45_manual_score_current_head_acceptance_packet.py"
            ),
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
        _command_transcript(
            "redaction_and_secret_scan",
            "python scripts/scan_evidence_secrets.py --format json",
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
        "transcript_ref": f"out/phase45/current-head-acceptance/{name}.txt",
        "digest": "sha256:" + ("a" * 64),
        "expected_exit_code": expected_exit_code,
        "actual_exit_code": actual_exit_code,
        "redacted": True,
        "reviewed_by": REVIEWER_ID,
    }
