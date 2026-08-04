from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.manual_review_evidence import REQUIRED_BHK_VERSION
from edc_translation.manual_review_independence_attestation import (
    ARTIFACT_TYPE,
    PHASE_ID,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_manual_review_independence_attestation_template,
    phase45_manual_review_independence_attestation_blockers,
    phase45_manual_review_independence_attestation_contract,
    phase45_manual_review_independence_attestation_summary,
    validate_manual_review_independence_attestation,
    validate_manual_review_independence_attestation_template,
)


ROOT = Path(__file__).resolve().parents[1]
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase45"
TEMPLATE_PATH = (
    ROOT
    / "docs/evidence-templates/manual-review-independence-attestation.template.json"
)


def test_contract_is_nonclaiming_and_requires_independence_attestation() -> None:
    contract = phase45_manual_review_independence_attestation_contract()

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
    assert "conflict_of_interest" in contract["required_fields"]
    assert "ledger_delta_linkage" in contract["required_fields"]
    assert "score_claim_boundaries" in contract["required_fields"]
    assert "strict_bhs_run_expected_fail" in contract["required_command_names"]
    assert "secret-like keys" in contract["rejections"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase45_manual_review_independence_attestation_blockers()
    )


def test_template_file_validates_as_template_only_not_evidence() -> None:
    result = load_manual_review_independence_attestation_template(TEMPLATE_PATH)

    assert result["template_shape_valid"] is True
    assert result["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert result["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert sorted(result["validated_sections"]) == sorted(
        [
            "review_subject",
            "reviewer",
            "evidence_refs",
            "command_transcript_refs",
            "disproof_attempts",
            "conflict_of_interest",
            "blockers_acknowledged",
            "ledger_delta_linkage",
            "score_claim_boundaries",
        ]
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_missing_attestation_fails_closed() -> None:
    result = _validate(None)

    assert result["attestation_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["real_independent_review_authenticated"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["rejected"] == [
        "manual review independence attestation must be a JSON object"
    ]


def test_accepts_synthetic_current_shape_but_never_makes_bhs_claimable() -> None:
    result = _validate(_valid_attestation())

    assert result["attestation_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["real_independent_review_authenticated"] is False
    assert result["reviewer_id"] == "reviewer:phase45-independent-20260524"
    assert result["reviewer_role"] == "tier-b-reviewer"
    assert result["reviewer_source"] == "different-model-agent"
    assert result["reviewer_separation"] == "different-model"
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["acknowledged_blockers"]
    assert result["suggested_local_score_ceiling"] == 65
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_self_review_fake_reviewer_and_missing_separation() -> None:
    self_review = _valid_attestation()
    self_review["reviewer"]["id"] = IMPLEMENTER_ID
    self_review["reviewer"]["separation"] = ""
    self_result = _validate(self_review)

    fake = _valid_attestation()
    fake["reviewer"]["id"] = "fake-reviewer"
    fake["reviewer"]["role"] = ""
    fake["reviewer"]["source"] = ""
    fake_result = _validate(fake)

    assert self_result["attestation_shape_valid"] is False
    assert "reviewer.id must differ from implementer_id" in self_result["rejected"]
    assert "reviewer.separation" in self_result["missing"]
    assert (
        "reviewer.separation must be different-model, different-platform, "
        "or human-independent-reviewer"
    ) in self_result["rejected"]
    assert fake_result["attestation_shape_valid"] is False
    assert (
        "reviewer.id must be a real independent reviewer identity"
        in fake_result["rejected"]
    )
    assert "reviewer.role" in fake_result["missing"]
    assert "reviewer.source" in fake_result["missing"]


def test_rejects_stale_sha_and_range() -> None:
    attestation = _valid_attestation()
    attestation["review_subject"]["commit_sha"] = "e" * 40
    attestation["review_subject"]["commit_range"] = f"{BASE_SHA}..{'e' * 40}"

    result = _validate(attestation)

    assert result["attestation_shape_valid"] is False
    assert "review_subject.commit_sha does not match current HEAD" in result["rejected"]
    assert "review_subject.commit_range does not match reviewed range" in (
        result["rejected"]
    )


def test_rejects_fake_approved_score100_and_claimable() -> None:
    attestation = _valid_attestation()
    attestation["evidence_status"] = "approved"
    attestation["status"] = "score100"
    attestation["score_claim_boundaries"]["suggested_local_score_ceiling"] = 100
    attestation["score_claim_boundaries"]["official_bhs_score"] = 100
    attestation["score_claim_boundaries"]["claimable_100"] = True
    attestation["score_claim_boundaries"]["score_claimed"] = True
    attestation["score_claim_boundaries"]["bhs_100_claimed"] = True
    attestation["score_claim_boundaries"]["review_approved"] = True
    attestation["score_claim_boundaries"]["attestation_can_raise_score"] = True
    attestation["ledger_delta_linkage"]["delta_to"] = 100

    result = _validate(attestation)

    assert result["attestation_shape_valid"] is False
    assert (
        "evidence_status must be external_independence_attestation_shape_only "
        "or synthetic_independence_shape_only"
    ) in result["rejected"]
    assert "evidence_status must not claim current evidence" in result["rejected"]
    assert "status must not claim current evidence" in result["rejected"]
    assert (
        "score_claim_boundaries.suggested_local_score_ceiling must be below 100"
        in result["rejected"]
    )
    assert (
        "score_claim_boundaries.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "score_claim_boundaries.claimable_100 must be false" in result["rejected"]
    assert "score_claim_boundaries.claimable_100 must not be true" in (
        result["rejected"]
    )
    assert "ledger_delta_linkage.delta_to must be below 100" in result["rejected"]


def test_rejects_template_used_as_evidence() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    result = _validate(template_payload)

    assert result["attestation_shape_valid"] is False
    assert "template files must not be used as attestation evidence" in (
        result["rejected"]
    )
    assert "template_notice is not allowed in attestation evidence" in (
        result["rejected"]
    )

    attestation = _valid_attestation()
    attestation["evidence_refs"]["manual_score_artifact_ref"] = str(TEMPLATE_PATH)

    ref_result = _validate(attestation)

    assert ref_result["attestation_shape_valid"] is False
    assert (
        "evidence_refs.manual_score_artifact_ref must not reference a template "
        "as evidence"
    ) in ref_result["rejected"]


def test_rejects_missing_disproofs_and_blockers() -> None:
    attestation = _valid_attestation()
    attestation["disproof_attempts"] = []
    attestation["blockers_acknowledged"]["acknowledged"] = False
    attestation["blockers_acknowledged"]["blockers"] = []

    result = _validate(attestation)

    assert result["attestation_shape_valid"] is False
    assert "disproof_attempts must be a non-empty list" in result["rejected"]
    assert "blockers_acknowledged.acknowledged must be true" in result["rejected"]
    assert "blockers_acknowledged.blockers must be non-empty" in result["rejected"]


def test_rejects_conflict_of_interest_and_ledger_mismatch() -> None:
    attestation = _valid_attestation()
    attestation["conflict_of_interest"]["reviewer_has_conflict"] = True
    attestation["conflict_of_interest"]["statement"] = "too short"
    attestation["ledger_delta_linkage"]["reviewer_agent"] = "other-reviewer"
    attestation["ledger_delta_linkage"]["delta_to"] = 80

    result = _validate(attestation)

    assert result["attestation_shape_valid"] is False
    assert (
        "conflict_of_interest.reviewer_has_conflict must be false"
        in result["rejected"]
    )
    assert (
        "conflict_of_interest.statement must describe independence and conflicts"
        in result["rejected"]
    )
    assert (
        "ledger_delta_linkage.reviewer_agent must match reviewer.id"
        in result["rejected"]
    )
    assert "ledger_delta_linkage delta must not exceed 10" in result["rejected"]


def test_rejects_secret_like_keys() -> None:
    attestation = _valid_attestation()
    attestation["reviewer"]["api_key"] = "not-a-real-value"

    result = _validate(attestation)

    assert result["attestation_shape_valid"] is False
    assert (
        "reviewer.api_key must not appear in independence attestation data"
        in result["rejected"]
    )


def test_template_validator_rejects_template_overclaims() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_payload["claimability_guardrails"]["claimable_100"] = True
    template_payload["claimability_guardrails"]["official_bhs_score"] = 100
    template_payload["sections"]["reviewer"]["status"] = "approved"

    result = validate_manual_review_independence_attestation_template(
        template_payload
    )

    assert result["template_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "sections.reviewer.status must not claim evidence" in result["rejected"]


def test_summary_remains_nonclaimable_even_for_complete_shape() -> None:
    summary = phase45_manual_review_independence_attestation_summary(
        _valid_attestation(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "shape_only_valid"
    assert summary["helper_claims_manual_review"] is False
    assert summary["helper_claims_production_or_live_evidence"] is False
    assert summary["real_independent_review_authenticated"] is False
    assert summary["attestation_validation"]["shape_only_valid"] is True
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False


def _validate(attestation):
    return validate_manual_review_independence_attestation(
        attestation,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _valid_attestation() -> dict:
    reviewer_id = "reviewer:phase45-independent-20260524"
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "evidence_status": "synthetic_independence_shape_only",
        "review_subject": {
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
        },
        "brutal_honesty_kit": {
            "version": REQUIRED_BHK_VERSION,
        },
        "reviewer": {
            "id": reviewer_id,
            "role": "tier-b-reviewer",
            "source": "different-model-agent",
            "independent": True,
            "separation": "different-model",
            "reviewed_at": "2026-05-24T10:00:00Z",
            "identity_ref": "review-log://phase45/independent-reviewer-20260524",
        },
        "evidence_refs": {
            "manual_review_contract_ref": "edc_translation/manual_review_evidence.py",
            "manual_score_artifact_ref": (
                "edc_translation/manual_score_artifact_evidence.py"
            ),
            "manual_score_review_package_ref": (
                "edc_translation/manual_score_review_package.py"
            ),
            "aggregate_breakdown_ref": "out/bhs-aggregate-breakdown.json",
            "bhs_ledger_ref": "out/bhs-ledger.jsonl",
            "strict_bhs_run_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
        },
        "command_transcript_refs": [
            _command_result(
                "strict_bhs_run_expected_fail",
                "python -m edc_translation.cli bhs-run",
                expected_exit_code=1,
                actual_exit_code=1,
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
        ],
        "disproof_attempts": [
            {
                "claim_checked": "The attestation proves current BHS 100 claimability",
                "method": (
                    "Compared the supplied shape with PHASE-30/45 blockers, "
                    "scorecard rows, ledger linkage, and command transcript refs."
                ),
                "evidence_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
                "outcome": "confirmed_blocker",
            }
        ],
        "conflict_of_interest": {
            "statement": (
                "Reviewer declares no implementation ownership, score ownership, "
                "credential access, or unreviewed conflict for this attestation."
            ),
            "reviewer_has_conflict": False,
            "source_ref": "review-log://phase45/conflict-check-20260524",
        },
        "blockers_acknowledged": {
            "acknowledged": True,
            "blockers": deepcopy(
                phase45_manual_review_independence_attestation_blockers()
            ),
            "source_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-45",
        },
        "ledger_delta_linkage": {
            "path": "out/bhs-ledger.jsonl",
            "line": 15,
            "criterion": "bhs_official",
            "delta_from": 60,
            "delta_to": 65,
            "evidence_ref": "docs/phase45-manual-review-independence-attestation.md",
            "pr_ref": "branch:codex/phase45-independence-attestation",
            "reviewer_agent": reviewer_id,
            "crc32": "abcd1234",
        },
        "score_claim_boundaries": {
            "current_scorecard_phase45_score": 60,
            "suggested_local_score_ceiling": 65,
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
            "bhs_100_claimed": False,
            "review_approved": False,
            "attestation_can_raise_score": False,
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
        "transcript_ref": f"out/phase45/manual-review-independence/{name}.txt",
        "expected_exit_code": expected_exit_code,
        "actual_exit_code": actual_exit_code,
        "redacted": True,
    }
