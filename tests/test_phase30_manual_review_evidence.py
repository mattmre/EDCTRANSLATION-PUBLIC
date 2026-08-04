from __future__ import annotations

from copy import deepcopy

from edc_translation.manual_review_evidence import (
    REQUIRED_BHK_VERSION,
    phase30_bhs_100_blockers,
    phase30_manual_review_evidence_contract,
    validate_manual_review_score_artifact,
)

HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase30"


def _valid_manual_review_payload(**overrides):
    payload = {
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
            "id": "tier-b-reviewer-phase30",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T00:00:00Z",
            "disproof_attempted": True,
            "disproof_summary": (
                "Reviewed score sources, production-live blockers, and current "
                "commit binding before approving the score."
            ),
        },
        "production_live": {
            "score": 100,
            "artifact_refs": [
                "evidence://production/cluster",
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
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(payload.get(key), dict):
            payload[key].update(value)
        else:
            payload[key] = value
    return payload


def _validate(payload):
    return validate_manual_review_score_artifact(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def test_phase30_contract_is_structured_and_fail_closed_without_artifact():
    contract = phase30_manual_review_evidence_contract()

    assert contract["artifact_type"] == "edc_translation_manual_review_score"
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["official_bhs_without_valid_artifact"] == 0
    assert "review_subject" in contract["required_fields"]
    assert "reviewer" in contract["required_fields"]
    assert contract["aggregate_score_binding"]["aggregate.official_score"] == 100
    assert contract["reviewer_independence"]["accepted_bhs_100_separations"] == [
        "different-model",
        "different-platform",
    ]
    assert contract["production_live_artifact_gate"]["production_live.blocked_artifacts"] == (
        "must be empty"
    )


def test_missing_manual_review_artifact_keeps_official_bhs_zero():
    result = _validate(None)

    assert result["valid"] is False
    assert result["claimable_100"] is False
    assert result["official_bhs_score"] == 0
    assert result["blockers"] == ["manual review artifact must be a JSON object"]
    assert any("current HEAD SHA" in blocker for blocker in result["bhs_100_blockers"])


def test_accepts_complete_independent_manual_review_artifact():
    result = _validate(_valid_manual_review_payload())

    assert result["valid"] is True
    assert result["claimable_100"] is True
    assert result["official_bhs_score"] == 100
    assert result["bhk_version"] == "3.7.1"
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["reviewer"] == "tier-b-reviewer-phase30"
    assert result["reviewer_separation"] == "different-model"
    assert result["aggregate_score"] == 100
    assert result["production_live_score"] == 100
    assert result["blocked_production_live_artifacts"] == []
    assert result["bhs_100_blockers"] == []


def test_rejects_stale_commit_binding_and_wrong_bhk_version():
    payload = _valid_manual_review_payload(
        review_subject={
            "commit_sha": "e" * 40,
            "commit_range": f"{BASE_SHA}..{'e' * 40}",
        },
        brutal_honesty_kit={"version": "3.7.0"},
    )

    result = _validate(payload)

    assert result["valid"] is False
    assert result["official_bhs_score"] == 0
    assert "review_subject.commit_sha does not match current HEAD" in result["blockers"]
    assert "review_subject.commit_range does not match reviewed range" in result["blockers"]
    assert "brutal_honesty_kit.version must be 3.7.1" in result["blockers"]


def test_rejects_self_review_and_insufficient_reviewer_separation():
    payload = _valid_manual_review_payload(
        reviewer={
            "id": IMPLEMENTER_ID,
            "independent": False,
            "separation": "same-platform-fresh-agent",
            "disproof_attempted": False,
            "disproof_summary": "too short",
        }
    )

    result = _validate(payload)

    assert result["valid"] is False
    assert result["official_bhs_score"] == 0
    assert "reviewer.id must differ from implementer_id" in result["blockers"]
    assert "reviewer.independent must be true" in result["blockers"]
    assert "reviewer.separation must be different-model or different-platform" in (
        result["blockers"]
    )
    assert "reviewer.disproof_attempted must be true" in result["blockers"]
    assert (
        "reviewer.disproof_summary must describe the adversarial checks"
        in result["blockers"]
    )


def test_rejects_incomplete_aggregate_and_blocked_production_live_artifacts():
    payload = _valid_manual_review_payload()
    payload["aggregate"] = deepcopy(payload["aggregate"])
    payload["production_live"] = deepcopy(payload["production_live"])
    payload["aggregate"]["official_score"] = 99
    payload["aggregate"]["product_e2e_score"] = 50
    payload["aggregate"]["claimable_100"] = False
    payload["production_live"]["score"] = 0
    payload["production_live"]["blocked_artifacts"] = [
        "TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE",
    ]

    result = _validate(payload)

    assert result["valid"] is False
    assert result["claimable_100"] is False
    assert result["official_bhs_score"] == 0
    assert "aggregate.official_score must be 100" in result["blockers"]
    assert "aggregate.product_e2e_score must be 100" in result["blockers"]
    assert "aggregate.claimable_100 must be true" in result["blockers"]
    assert "production_live.score must be 100" in result["blockers"]
    assert "production_live.blocked_artifacts must be empty" in result["blockers"]


def test_rejects_missing_required_evidence_refs_and_production_refs():
    payload = _valid_manual_review_payload()
    payload["evidence_refs"] = {
        "aggregate_breakdown": "",
        "bhs_ledger": "out/bhs-ledger.jsonl",
        "bhs_run_manifest": "",
    }
    payload["production_live"] = {
        "score": 100,
        "artifact_refs": [],
        "blocked_artifacts": [],
    }

    result = _validate(payload)

    assert result["valid"] is False
    assert result["official_bhs_score"] == 0
    assert "production_live.artifact_refs must be non-empty" in result["blockers"]
    assert "evidence_refs.aggregate_breakdown must be non-empty" in result["blockers"]
    assert "evidence_refs.bhs_run_manifest must be non-empty" in result["blockers"]


def test_phase30_bhs_100_blockers_name_manual_and_production_requirements():
    blockers = phase30_bhs_100_blockers()

    assert any("manual reviewed score artifact" in blocker for blocker in blockers)
    assert any("production_live score must be 100" in blocker for blocker in blockers)
    assert any("reviewer must be independent" in blocker for blocker in blockers)
