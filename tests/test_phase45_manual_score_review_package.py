from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.manual_score_review_package import (
    ARTIFACT_TYPE,
    PHASE_ID,
    REQUIRED_BHK_VERSION,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_manual_score_review_package_template,
    phase45_manual_score_review_package_blockers,
    phase45_manual_score_review_package_contract,
    validate_manual_score_review_package,
    validate_manual_score_review_package_template,
)


ROOT = Path(__file__).resolve().parents[1]
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase45"
TEMPLATE_PATH = ROOT / "docs/evidence-templates/manual-score-review-package.template.json"


def test_contract_is_nonclaiming_and_requires_review_package_evidence() -> None:
    contract = phase45_manual_score_review_package_contract()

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
    assert "reviewer" in contract["required_fields"]
    assert "command_transcript" in contract["required_fields"]
    assert "phase_score_table_refs" in contract["required_fields"]
    assert "strict_bhs_run_expected_fail" in contract["required_command_names"]
    assert "secret-like keys" in contract["rejections"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase45_manual_score_review_package_blockers()
    )


def test_template_file_validates_as_template_only_not_evidence() -> None:
    result = load_manual_score_review_package_template(TEMPLATE_PATH)

    assert result["template_shape_valid"] is True
    assert result["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert result["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert sorted(result["validated_sections"]) == sorted(
        [
            "review_subject",
            "reviewer",
            "command_transcripts",
            "evidence_refs",
            "phase_score_table_refs",
            "disproof_attempts",
            "blockers_acknowledged",
        ]
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_missing_package_fails_closed() -> None:
    result = _validate(None)

    assert result["package_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["real_review_authenticated"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["rejected"] == [
        "manual score review package must be a JSON object"
    ]


def test_accepts_synthetic_current_shape_but_never_makes_bhs_claimable() -> None:
    result = _validate(_valid_package())

    assert result["package_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["real_review_authenticated"] is False
    assert result["reviewer_id"] == "reviewer:phase45-independent-20260524"
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["acknowledged_blockers"]
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_fake_reviewer_and_self_review() -> None:
    fake = _valid_package()
    fake["reviewer"]["id"] = "fake-reviewer"
    fake_result = _validate(fake)

    self_review = _valid_package()
    self_review["reviewer"]["id"] = IMPLEMENTER_ID
    self_result = _validate(self_review)

    assert fake_result["package_shape_valid"] is False
    assert "reviewer.id must be a real independent reviewer identity" in fake_result["rejected"]
    assert self_result["package_shape_valid"] is False
    assert "reviewer.id must differ from implementer_id" in self_result["rejected"]


def test_rejects_stale_sha_and_range() -> None:
    package = _valid_package()
    package["review_subject"]["commit_sha"] = "e" * 40
    package["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = _validate(package)

    assert result["package_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "review_subject.commit_range does not match reviewed range" in result["rejected"]


def test_rejects_score_100_and_claimable_true() -> None:
    package = _valid_package()
    package["score_claim"]["official_bhs_score"] = 100
    package["score_claim"]["claimable_100"] = True
    package["score_claim"]["score_claimed"] = True
    package["score_claim"]["review_package_can_raise_score"] = True

    result = _validate(package)

    assert result["package_shape_valid"] is False
    assert "score_claim.official_bhs_score must be below 100" in result["rejected"]
    assert "score_claim.claimable_100 must be false" in result["rejected"]
    assert "score_claim.score_claimed must be false" in result["rejected"]
    assert (
        "score_claim.review_package_can_raise_score must be false"
        in result["rejected"]
    )
    assert "score_claim.official_bhs_score must not be 100" in result["rejected"]
    assert "score_claim.claimable_100 must not be true" in result["rejected"]


def test_rejects_missing_blockers() -> None:
    package = _valid_package()
    package["blockers_acknowledged"]["acknowledged"] = False
    package["blockers_acknowledged"]["blockers"] = []

    result = _validate(package)

    assert result["package_shape_valid"] is False
    assert "blockers_acknowledged.acknowledged must be true" in result["rejected"]
    assert "blockers_acknowledged.blockers must be non-empty" in result["rejected"]


def test_rejects_template_used_as_evidence() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    result = _validate(template_payload)

    assert result["package_shape_valid"] is False
    assert "template files must not be used as review package evidence" in result["rejected"]
    assert "template_notice is not allowed in review package evidence" in result["rejected"]

    package = _valid_package()
    package["command_transcripts"][0]["transcript_ref"] = (
        "docs/evidence-templates/manual-score-review-package.template.json"
    )

    ref_result = _validate(package)

    assert ref_result["package_shape_valid"] is False
    assert (
        "command_transcripts[0].transcript_ref must not reference a template as evidence"
        in ref_result["rejected"]
    )


def test_rejects_secret_like_keys() -> None:
    package = _valid_package()
    package["reviewer"]["api_key"] = "not-a-real-value"

    result = _validate(package)

    assert result["package_shape_valid"] is False
    assert "reviewer.api_key must not appear in review package data" in result["rejected"]


def test_template_validator_rejects_template_overclaims() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_payload["claimability_guardrails"]["claimable_100"] = True
    template_payload["claimability_guardrails"]["official_bhs_score"] = 100
    template_payload["sections"]["reviewer"]["status"] = "approved"

    result = validate_manual_score_review_package_template(template_payload)

    assert result["template_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "sections.reviewer.status must not claim evidence" in result["rejected"]


def _validate(package):
    return validate_manual_score_review_package(
        package,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _valid_package() -> dict:
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "evidence_status": "synthetic_review_shape_only",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {
            "version": REQUIRED_BHK_VERSION,
        },
        "reviewer": {
            "id": "reviewer:phase45-independent-20260524",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T10:00:00Z",
            "identity_ref": "review-log://phase45/independent-reviewer-20260524",
        },
        "score_claim": {
            "official_bhs_score": 55,
            "claimable_100": False,
            "score_claimed": False,
            "review_package_can_raise_score": False,
        },
        "command_transcripts": [
            _command_result(
                "strict_bhs_run_expected_fail",
                "python -m edc_translation.cli bhs-run",
                expected_exit_code=1,
                actual_exit_code=1,
            ),
            _command_result(
                "phase45_package_tests",
                "python -m pytest tests/test_phase45_manual_score_review_package.py",
            ),
            _command_result(
                "phase30_manual_review_contract_tests",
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
                "phase_score_table_review",
                "manual review of docs/bhs-phase-scorecard-2026-05-23.md",
            ),
        ],
        "evidence_refs": {
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "strict_bhs_run_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "manual_review_contract_ref": "edc_translation/manual_review_evidence.py",
        },
        "phase_score_table_refs": {
            "scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md",
            "phase45_row_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
            "phase30_row_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-30",
        },
        "disproof_attempts": [
            {
                "claim_checked": "PHASE-45 can make BHS 100 claimable",
                "method": (
                    "Checked current scorecard, PHASE-30 contract, strict bhs-run "
                    "expectations, and missing production/manual evidence blockers."
                ),
                "evidence_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
                "outcome": "confirmed_blocker",
            }
        ],
        "blockers_acknowledged": {
            "acknowledged": True,
            "blockers": deepcopy(phase45_manual_score_review_package_blockers()),
            "source_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
        },
    }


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
        "transcript_ref": f"out/phase45/manual-score-review-package/{name}.txt",
        "expected_exit_code": expected_exit_code,
        "actual_exit_code": actual_exit_code,
        "redacted": True,
    }
