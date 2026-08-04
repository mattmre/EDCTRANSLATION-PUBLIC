from __future__ import annotations

import json
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.final_bhs_claim_evidence import (
    PHASE_ID,
    SCHEMA_VERSION,
    final_bhs_claimability_summary,
    phase49_final_claim_contract,
)


ROOT = Path(__file__).resolve().parents[1]
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase49"


def test_phase49_contract_is_fail_closed_and_lists_required_evidence_classes():
    contract = phase49_final_claim_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["creates_live_or_production_evidence"] is False
    assert contract["fail_closed"] is True
    assert contract["required_evidence_classes"] == [
        "scorecard",
        "aggregate_breakdown",
        "bhs_run_manifest",
        "manual_review",
        "live_smoke",
        "production_evidence",
    ]
    assert "auth-provider" in contract["production_requirements"]


def test_current_repo_remains_nonclaimable_without_real_final_artifacts():
    summary = final_bhs_claimability_summary(root=ROOT)

    assert summary["claimable_bhs_100"] is False
    assert summary["official_bhs_score"] == 0
    assert summary["evidence_classes"]["scorecard"]["valid"] is False
    assert summary["evidence_classes"]["aggregate_breakdown"]["valid"] is False
    assert summary["evidence_classes"]["bhs_run_manifest"]["valid"] is False
    assert summary["evidence_classes"]["manual_review"]["valid"] is False
    assert summary["evidence_classes"]["live_smoke"]["valid"] is False
    assert summary["evidence_classes"]["production_evidence"]["valid"] is False
    assert any("scorecard explicitly declares" in blocker for blocker in summary["blockers"])
    assert any("aggregate_local must be 100" in blocker for blocker in summary["blockers"])


def test_missing_artifacts_fail_closed_with_named_blockers(tmp_path: Path):
    summary = final_bhs_claimability_summary(
        root=tmp_path,
        bhs_run_manifest="missing-bhs-run.json",
        manual_review_artifact="missing-manual.json",
        live_smoke_artifact="missing-live.json",
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["claimable_bhs_100"] is False
    assert summary["official_bhs_score"] == 0
    assert "scorecard: scorecard file is missing" in summary["blockers"]
    assert "aggregate_breakdown: aggregate breakdown file is missing" in summary["blockers"]
    assert "bhs_run_manifest: bhs-run manifest file is missing" in summary["blockers"]
    assert "manual_review: manual review artifact file is missing" in summary["blockers"]
    assert "live_smoke: live smoke artifact file does not exist" in summary["blockers"]
    assert any("production_evidence:" in blocker for blocker in summary["blockers"])


def test_fully_satisfied_synthetic_fixture_is_claimable(tmp_path: Path):
    _write_text(tmp_path / "docs/bhs-phase-scorecard-2026-05-23.md", _scorecard_100())
    _write_json(tmp_path / "out/bhs-aggregate-breakdown.json", _aggregate_100())
    _write_json(tmp_path / "out/bhs-run-manifest.json", {"claimable_100": True})
    _write_json(tmp_path / "out/manual-review.json", _manual_review_payload())
    _write_json(tmp_path / "out/live-smoke.json", _live_smoke_payload())
    production_env = _write_production_evidence(tmp_path)

    summary = final_bhs_claimability_summary(
        root=tmp_path,
        bhs_run_manifest="out/bhs-run-manifest.json",
        manual_review_artifact="out/manual-review.json",
        live_smoke_artifact="out/live-smoke.json",
        production_env=production_env,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["claimable_bhs_100"] is True
    assert summary["official_bhs_score"] == 100
    assert summary["blockers"] == []
    assert summary["remaining_blockers_for_bhs_100"] == []
    assert all(status["valid"] for status in summary["evidence_classes"].values())


def _scorecard_100() -> str:
    rows = [
        "# Synthetic BHS Phase Scorecard",
        "",
        "| Phase | Title | BHS score | Status | Decisive evidence | Blocker for 100 |",
        "|---|---|---:|---|---|---|",
    ]
    for number in range(1, 50):
        phase_id = f"PHASE-{number:02d}"
        rows.append(
            f"| {phase_id} | Synthetic phase {number} | 100 | satisfied | typed evidence | None |"
        )
    return "\n".join(rows) + "\n"


def _aggregate_100() -> dict:
    phases = [
        {
            "phase_id": f"PHASE-{number:02d}",
            "phase_name": f"Synthetic phase {number}",
            "local_score": 100,
            "production_score": 100,
            "threshold": 100,
            "in_scope": True,
            "pass_status": "passed",
        }
        for number in range(1, 50)
    ]
    categories = [
        {
            "category_id": category_id,
            "score": 100,
            "threshold": 100,
            "in_scope": True,
            "controlling": category_id == "program_complete",
        }
        for category_id in (
            "program_complete",
            "local_ready",
            "product_e2e_ready",
            "production_live_ready",
            "pr_ready",
        )
    ]
    return {
        "phases": phases,
        "weakest_local_phase_id": "PHASE-01",
        "weakest_production_phase_id": "PHASE-01",
        "aggregate_local": 100,
        "aggregate_production": 100,
        "controlling_score_id": "program_complete",
        "cap_reason": "all_thresholds_satisfied",
        "categories": categories,
        "lowest_relevant_score": {"category_id": "program_complete", "score": 100},
    }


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
            "id": "tier-b-reviewer-phase49",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T00:00:00Z",
            "disproof_attempted": True,
            "disproof_summary": (
                "Checked aggregate, bhs-run, live smoke, production evidence, "
                "manual review binding, and blocker closure."
            ),
        },
        "production_live": {
            "score": 100,
            "artifact_refs": ["evidence://production/all-controls"],
            "blocked_artifacts": [],
        },
        "evidence_refs": {
            "aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
            "bhs_ledger": "out/bhs-ledger.jsonl",
            "bhs_run_manifest": "out/bhs-run-manifest.json",
        },
    }


def _live_smoke_payload() -> dict:
    return {
        "artifact_type": "edc_translation_live_smoke",
        "status": "passed",
        "reviewed_by": "tier-b-reviewer-phase49",
        "timestamp": "2026-05-24T00:00:00Z",
        "smoke": {
            "success": True,
            "provider_id": "approved_external_provider",
            "model_id": "approved-live-model",
        },
    }


def _write_production_evidence(root: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    production_dir = root / "out/production"
    for requirement, spec in PRODUCTION_EVIDENCE_REQUIREMENTS.items():
        path = production_dir / f"{requirement}.json"
        payload = {
            "artifact_type": "edc_translation_production_evidence",
            "requirement": requirement,
            "environment": "approved_staging",
            "status": "approved",
            "reviewed_by": "tier-b-reviewer-phase49",
            "timestamp": "2026-05-24T00:00:00Z",
            "controls": [
                {
                    "id": control,
                    "passed": True,
                    "evidence_ref": f"evidence://{requirement}/{control}",
                    "command": f"verify {requirement} {control}",
                }
                for control in spec["controls"]
            ],
        }
        if requirement == "auth-provider":
            payload.update(
                {
                    "auth_mode": "oidc",
                    "mock": False,
                    "provider_detail": {"family": "oidc"},
                    "identity_decision": {
                        "status": "accepted",
                        "option": "A_oidc",
                        "record_ref": "evidence://identity/decision",
                        "record_sha256": "1" * 64,
                    },
                    "implementation": {
                        "runtime_path_exercised": True,
                        "source_revision": "2" * 40,
                        "dependency_license_approval_ref": (
                            "evidence://identity/dependency-license"
                        ),
                        "dependency_license_approval_sha256": "3" * 64,
                        "dependency_license_approval_status": "approved",
                        "dependency_license_approved_by": "security-reviewer",
                        "dependency_license_approval_authority": "security-governance",
                    },
                    "jwt_validation": {
                        "issuer": "https://issuer.example.test",
                        "audience": "edc-translation-api",
                        "token_use": "access",
                        "algorithm": "RS256",
                        "configured_algorithm_allowlist": ["RS256"],
                        "nbf": 1_900_000_000,
                        "observed_at": 1_950_000_000,
                        "exp": 2_000_000_000,
                        "signature_verified": True,
                        "issuer_verified": True,
                        "audience_verified": True,
                        "expiration_verified": True,
                        "not_before_verified": True,
                        "token_use_verified": True,
                        "algorithm_allowlist_verified": True,
                    },
                    "mapping": {
                        "mapping_ref": "secret-config://identity/mapping",
                        "mapping_sha256": "4" * 64,
                        "allowlist_enforced": True,
                        "positive_mapping_verified": True,
                        "unknown_tenant_rejected": True,
                        "unknown_role_granted_no_scopes": True,
                        "unknown_tenant_policy": "reject",
                        "unknown_role_policy": "no_scopes",
                    },
                }
            )
        _write_json(path, payload)
        env[spec["env"]] = str(path)
    return env


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
