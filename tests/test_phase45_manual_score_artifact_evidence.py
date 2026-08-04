from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from edc_translation.manual_score_artifact_evidence import (
    ARTIFACT_TYPE,
    PHASE_ID,
    REQUIRED_BHK_VERSION,
    SCHEMA_VERSION,
    phase45_bhs_100_blockers,
    phase45_manual_score_artifact_contract,
    phase45_manual_score_evidence_summary,
    inspect_phase45_manual_score_sources,
    validate_phase45_manual_score_artifact,
)


ROOT = Path(__file__).resolve().parents[1]
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase45"


def test_phase45_contract_wraps_phase30_and_stays_nonclaiming():
    contract = phase45_manual_score_artifact_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["required_bhk_version"] == REQUIRED_BHK_VERSION
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["human_or_tier_b_review_performed"] is False
    assert contract["official_bhs_without_authenticated_review"] == 0
    assert contract["shells_out"] is False
    assert "manual_review_artifact" in contract["required_fields"]["top_level"]
    assert "commands" in contract["required_fields"]["top_level"]
    assert "ledger_row" in contract["required_fields"]["top_level"]
    assert "strict_bhs_run" in contract["required_command_names"]
    assert (
        contract["phase30_manual_review_contract"]["artifact_type"]
        == "edc_translation_manual_review_score"
    )
    assert contract["remaining_blockers_for_bhs_100"] == phase45_bhs_100_blockers()


def test_phase45_source_inspection_finds_repo_local_surfaces():
    inspection = inspect_phase45_manual_score_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["human_or_tier_b_review_performed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["manual_review_evidence"].values())
    assert all(inspection["bhs_rubric_tests"].values())
    assert all(inspection["manual_review_tests"].values())
    assert all(inspection["ledger_validator"].values())
    assert all(inspection["aggregate_validator"].values())
    assert all(inspection["pr_validator"].values())
    assert inspection["aggregate_breakdown_shape"]["phase45_present"] is True
    assert inspection["aggregate_breakdown_shape"]["phase45_local_score"] < 100
    assert inspection["ledger_shape"]["official_row_count"] >= 1
    assert inspection["ledger_shape"]["last_official_has_required_fields"] is True
    assert inspection["source_blockers"] == []
    assert inspection["claimable_bhs_100"] is False


def test_phase45_source_inspection_fail_closes_for_missing_root(tmp_path: Path):
    inspection = inspect_phase45_manual_score_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["manual_review_evidence"].values())
    assert not any(inspection["pr_validator"].values())
    assert inspection["aggregate_breakdown_shape"]["phase45_present"] is False
    assert inspection["ledger_shape"]["official_row_count"] == 0
    assert any(
        "missing required source file: manual_review_evidence" in blocker
        for blocker in inspection["source_blockers"]
    )
    assert any(
        "manual_review_evidence.exposes_validator did not pass source inspection"
        in blocker
        for blocker in inspection["source_blockers"]
    )
    assert any(
        "aggregate_breakdown_shape.phase45_present is false" in blocker
        for blocker in inspection["source_blockers"]
    )


def test_missing_manual_score_artifact_fails_closed_with_exact_blocker():
    result = _validate(None)

    assert result["shape_valid"] is False
    assert result["manual_review_shape_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["rejected"] == ["manual score artifact must be a JSON object"]
    assert any("No current human" in blocker for blocker in result["remaining_blockers_for_bhs_100"])


def test_accepts_complete_hypothetical_shape_but_does_not_claim_bhs_100():
    result = _validate(_complete_phase45_artifact(), expected_ledger_line=11)

    assert result["shape_valid"] is True
    assert result["manual_review_shape_valid"] is True
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["manual_review_result"]["valid"] is True
    assert result["manual_review_result"]["official_bhs_score"] == 100
    assert result["official_bhs_score"] == 0
    assert result["helper_claims_human_or_tier_b_review"] is False
    assert result["claimable_bhs_100"] is False


def test_rejects_stale_commit_and_wrong_bhk_version():
    artifact = _complete_phase45_artifact()
    artifact["review_subject"]["commit_sha"] = "e" * 40
    artifact["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"
    artifact["manual_review_artifact"]["review_subject"]["commit_sha"] = "e" * 40
    artifact["manual_review_artifact"]["review_subject"]["commit_range"] = (
        f"{BASE_SHA}..{'e' * 40}"
    )
    artifact["brutal_honesty_kit"]["version"] = "3.7.0"
    artifact["manual_review_artifact"]["brutal_honesty_kit"]["version"] = "3.7.0"

    result = _validate(artifact, expected_ledger_line=11)

    assert result["shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "review_subject.commit_range does not match reviewed range" in result["rejected"]
    assert "brutal_honesty_kit.version must be 3.7.1" in result["rejected"]
    assert (
        "manual_review_artifact: review_subject.commit_sha does not match current HEAD"
        in result["rejected"]
    )


def test_rejects_command_gaps_blockers_and_ledger_mismatch():
    artifact = _complete_phase45_artifact()
    artifact["commands"] = artifact["commands"][:-1]
    artifact["commands"][0]["actual_exit_code"] = 1
    artifact["blockers"] = ["manual review still missing"]
    artifact["ledger_row"]["line"] = 12
    artifact["ledger_row"]["delta_from"] = 0

    result = _validate(artifact, expected_ledger_line=11)

    assert result["shape_valid"] is False
    assert "commands.strict_bhs_run" in result["missing"]
    assert "commands[0].actual_exit_code must equal expected_exit_code" in result["rejected"]
    assert "blockers must be empty for PHASE-45 BHS 100 closure" in result["rejected"]
    assert "ledger_row.line does not match expected ledger row" in result["rejected"]
    assert "ledger_row delta must not exceed BHS ledger max delta 10" in result["rejected"]


def test_rejects_nested_self_review_and_score_mismatch():
    artifact = _complete_phase45_artifact()
    artifact["score"]["official_score"] = 99
    artifact["manual_review_artifact"]["reviewer"]["id"] = IMPLEMENTER_ID
    artifact["manual_review_artifact"]["reviewer"]["independent"] = False
    artifact["manual_review_artifact"]["reviewer"]["separation"] = "same-agent"

    result = _validate(artifact, expected_ledger_line=11)

    assert result["shape_valid"] is False
    assert "score.official_score must be 100" in result["rejected"]
    assert (
        "manual_review_artifact: reviewer.id must differ from implementer_id"
        in result["rejected"]
    )
    assert (
        "manual_review_artifact: reviewer.independent must be true"
        in result["rejected"]
    )
    assert (
        "manual_review_artifact: reviewer.separation must be different-model or different-platform"
        in result["rejected"]
    )
    assert "manual_review_artifact aggregate score must mirror score" in result["rejected"]


def test_phase45_summary_remains_partial_and_nonclaimable_without_artifact():
    summary = phase45_manual_score_evidence_summary(
        root=ROOT,
        artifact=None,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["human_or_tier_b_review_performed"] is False
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False
    assert summary["source_inspection"]["source_blockers"] == []
    assert summary["artifact_validation"]["rejected"] == [
        "manual score artifact must be a JSON object"
    ]
    assert summary["strict_blockers"] == phase45_bhs_100_blockers()


def _validate(artifact, *, expected_ledger_line: int | None = None):
    return validate_phase45_manual_score_artifact(
        artifact,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        expected_ledger_line=expected_ledger_line,
    )


def _complete_phase45_artifact() -> dict:
    manual_review_artifact = _valid_manual_review_payload()
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {
            "version": REQUIRED_BHK_VERSION,
        },
        "score": {
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "claimable_100": True,
        },
        "manual_review_artifact": deepcopy(manual_review_artifact),
        "commands": [
            _command_result("bhs_rubric_tests", "python -m pytest tests/test_bhs_rubric.py"),
            _command_result(
                "manual_review_contract_tests",
                "python -m pytest tests/test_phase30_manual_review_evidence.py",
            ),
            _command_result(
                "bhs_ledger_validator",
                "python scripts/validate_bhs_ledger.py --file out/bhs-ledger.jsonl",
            ),
            _command_result(
                "aggregate_breakdown_validator",
                (
                    "python scripts/validate_aggregate_breakdown.py "
                    "--file out/bhs-aggregate-breakdown.json"
                ),
            ),
            _command_result(
                "pr_body_validator",
                "python scripts/validate_pr_brutal_honesty.py --body tmp/pr.md",
            ),
            _command_result("strict_bhs_run", "python -m edc_translation.cli bhs-run"),
        ],
        "evidence_refs": {
            "manual_review_contract": "edc_translation/manual_review_evidence.py",
            "bhs_rubric_tests": "tests/test_bhs_rubric.py",
            "manual_review_contract_tests": "tests/test_phase30_manual_review_evidence.py",
            "aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
            "bhs_ledger": "out/bhs-ledger.jsonl",
            "pr_body_validator": "scripts/validate_pr_brutal_honesty.py",
            "bhs_run_manifest": "out/bhs-run-manifest.json",
            "phase_criteria": "phase-criteria.yaml",
        },
        "blockers": [],
        "ledger_row": {
            "path": "out/bhs-ledger.jsonl",
            "line": 11,
            "criterion": "bhs_official",
            "delta_from": 90,
            "delta_to": 100,
            "evidence_ref": "docs/bhs-phase-scorecard-2026-05-23.md",
            "pr_ref": "branch:codex/bhs-phases-43-47",
            "reviewer_agent": "tier-b-reviewer",
            "crc32": "abcd1234",
        },
    }


def _valid_manual_review_payload() -> dict:
    return {
        "artifact_type": "edc_translation_manual_review_score",
        "schema_version": "phase30-manual-review-evidence-v1",
        "status": "approved",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {
            "version": REQUIRED_BHK_VERSION,
        },
        "aggregate": {
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "claimable_100": True,
        },
        "reviewer": {
            "id": "tier-b-reviewer-phase45",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T00:00:00Z",
            "disproof_attempted": True,
            "disproof_summary": (
                "Reviewed score sources, command results, ledger binding, "
                "evidence refs, blockers, and current commit binding."
            ),
        },
        "production_live": {
            "score": 100,
            "artifact_refs": [
                "evidence://production/live-score",
                "evidence://production/manual-review",
            ],
            "blocked_artifacts": [],
        },
        "evidence_refs": {
            "aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
            "bhs_ledger": "out/bhs-ledger.jsonl",
            "bhs_run_manifest": "out/bhs-run-manifest.json",
        },
    }


def _command_result(name: str, command: str) -> dict:
    return {
        "name": name,
        "command": command,
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "evidence_ref": f"out/phase45/{name}.txt",
    }
