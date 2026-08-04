from __future__ import annotations

from copy import deepcopy

from edc_translation.phase30_final_review_package import (
    phase30_final_review_package_contract,
    phase30_final_review_package_summary,
    validate_phase30_final_review_package,
)


HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"


def _manual_review_payload() -> dict:
    return {
        "artifact_type": "edc_translation_manual_review_score",
        "schema_version": "phase30-manual-review-evidence-v1",
        "status": "approved",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {"version": "3.7.1"},
        "aggregate": {
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "claimable_100": True,
        },
        "reviewer": {
            "id": "tier-b-reviewer-phase30",
            "independent": True,
            "separation": "different-platform",
            "reviewed_at": "2026-05-24T00:00:00Z",
            "disproof_attempted": True,
            "disproof_summary": (
                "Reviewed strict bhs-run output, production-live refs, aggregate "
                "breakdown, ledger binding, and current commit range."
            ),
        },
        "production_live": {
            "score": 100,
            "artifact_refs": [
                "evidence://production/auth-provider",
                "evidence://production/rollout-smoke",
            ],
            "blocked_artifacts": [],
        },
        "evidence_refs": {
            "aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
            "bhs_ledger": "out/bhs-ledger.jsonl",
            "bhs_run_manifest": "out/bhs-run-manifest.json",
        },
    }


def _valid_package() -> dict:
    return {
        "artifact_type": "phase30_final_review_package",
        "schema_version": "phase30.final_review_package.v1",
        "phase_id": "PHASE-30",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {"version": "3.7.1"},
        "strict_bhs_run": {
            "manifest_ref": "out/bhs-run-manifest.json",
            "claimable_100": True,
            "exit_code": 0,
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "blockers": [],
        },
        "production_live": {
            "artifact_refs": [
                "evidence://production/auth-provider",
                "evidence://production/rollout-smoke",
            ],
            "blocked_artifacts": [],
        },
        "manual_review_artifact": _manual_review_payload(),
        "aggregate": {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "official_score": 100,
            "local_score": 100,
            "product_e2e_score": 100,
            "production_live_score": 100,
            "claimable_100": True,
        },
        "ledger": {
            "ledger_ref": "out/bhs-ledger.jsonl",
            "official_score_ref": "out/bhs-ledger.jsonl:100",
        },
        "blockers": [],
    }


def _validate(package):
    return validate_phase30_final_review_package(
        package,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def test_phase30_final_review_contract_is_fail_closed() -> None:
    contract = phase30_final_review_package_contract()

    assert contract["artifact_type"] == "phase30_final_review_package"
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["official_bhs_without_fully_satisfied_package"] == 0
    assert contract["creates_manual_review"] is False
    assert contract["creates_production_or_live_evidence"] is False
    assert "strict_bhs_run" in contract["required_fields"]
    assert contract["strict_bhs_run_gate"]["claimable_100"] is True


def test_current_repo_without_package_remains_nonclaimable() -> None:
    summary = phase30_final_review_package_summary(
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["status"] == "blocked"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["manual_review_claimed"] is False
    assert "final review package must be a JSON object" in summary["package_validation"]["blockers"]
    assert any("no valid independent manual" in blocker for blocker in summary["package_validation"]["blockers"])


def test_missing_fields_and_artifacts_keep_package_nonclaimable() -> None:
    package = _valid_package()
    del package["manual_review_artifact"]
    package["strict_bhs_run"] = {
        "manifest_ref": "",
        "claimable_100": False,
        "exit_code": 1,
        "official_score": 0,
        "local_score": 100,
        "product_e2e_score": 50,
        "production_live_score": 0,
        "blockers": ["manual review missing"],
    }
    package["production_live"] = {
        "artifact_refs": [],
        "blocked_artifacts": ["TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE"],
    }
    package["aggregate"] = {"aggregate_breakdown_ref": ""}
    package["ledger"] = {"ledger_ref": ""}
    package["blockers"] = ["current HEAD not independently reviewed"]

    result = _validate(package)

    assert result["package_valid"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert "manual_review_artifact" in result["missing"]
    assert "strict_bhs_run.manifest_ref" in result["missing"]
    assert "ledger.official_score_ref" in result["missing"]
    assert "manual_review_artifact must be a JSON object" in result["rejected"]
    assert "strict_bhs_run.claimable_100 must be true" in result["rejected"]
    assert "production_live.artifact_refs must be non-empty" in result["rejected"]
    assert "production_live.blocked_artifacts must be empty" in result["rejected"]
    assert "blockers must be empty for PHASE-30 final BHS 100 closure" in result["rejected"]


def test_rejects_stale_manual_review_or_mismatched_refs() -> None:
    package = _valid_package()
    package["manual_review_artifact"] = deepcopy(package["manual_review_artifact"])
    package["manual_review_artifact"]["review_subject"] = {
        "commit_sha": "e" * 40,
        "commit_range": f"{BASE_SHA}..{'e' * 40}",
    }
    package["production_live"] = {
        "artifact_refs": ["evidence://production/only-one-ref"],
        "blocked_artifacts": [],
    }

    result = _validate(package)

    assert result["package_valid"] is False
    assert result["official_bhs_score"] == 0
    assert any(
        blocker.startswith("manual_review_artifact: review_subject.commit_sha")
        for blocker in result["rejected"]
    )
    assert "manual_review_artifact commit SHA must mirror review_subject" in result["rejected"]
    assert "manual_review_artifact production refs must mirror production_live" in result["rejected"]


def test_accepts_fully_satisfied_synthetic_fixture_shape() -> None:
    result = _validate(_valid_package())

    assert result["package_valid"] is True
    assert result["manual_review_valid"] is True
    assert result["official_bhs_score"] == 100
    assert result["claimable_bhs_100"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["strict_bhs_run_manifest_ref"] == "out/bhs-run-manifest.json"
    assert result["production_live_artifact_refs"] == [
        "evidence://production/auth-provider",
        "evidence://production/rollout-smoke",
    ]
    assert result["aggregate_breakdown_ref"] == "out/bhs-aggregate-breakdown.json"
    assert result["ledger_ref"] == "out/bhs-ledger.jsonl"
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["remaining_blockers_for_bhs_100"] == []
