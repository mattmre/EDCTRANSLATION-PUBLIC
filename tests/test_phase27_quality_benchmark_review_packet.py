from __future__ import annotations

import json
from pathlib import Path

import pytest

from edc_translation.quality_benchmark_review_packet import (
    ARTIFACT_TYPE,
    PHASE_ID,
    REQUIRED_COMMAND_NAMES,
    SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_quality_benchmark_review_packet_template,
    phase27_quality_benchmark_review_packet_contract,
    phase27_quality_benchmark_review_packet_summary,
    validate_quality_benchmark_review_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "quality-benchmark-review-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase27"
REVIEWER_ID = "reviewer:phase27-quality-benchmark-20260524"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64


def test_contract_is_nonclaiming_and_requires_quality_benchmark_refs() -> None:
    contract = phase27_quality_benchmark_review_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["authenticates_real_qe_provider_or_benchmark"] is False
    assert contract["official_bhs_without_real_qe_benchmark_artifacts"] == 0
    assert contract["claimable_100_without_real_qe_benchmark_artifacts"] is False
    assert "qe_provider_model_refs" in contract["required_fields"]
    assert "benchmark_corpus_refs" in contract["required_fields"]
    assert "dataset_license_refs" in contract["required_fields"]
    assert "threshold_policy_refs" in contract["required_fields"]
    assert "quality_report_artifact" in contract["required_fields"]
    assert sorted(contract["required_command_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert "secret-like keys" in contract["rejections"]


def test_template_file_validates_as_template_only_not_evidence() -> None:
    result = load_quality_benchmark_review_packet_template(TEMPLATE_PATH)

    assert result["template_shape_valid"] is True
    assert result["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert result["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_valid_local_packet_is_shape_only_and_summary_remains_nonclaiming() -> None:
    result = _validate(_valid_packet())
    summary = phase27_quality_benchmark_review_packet_summary(
        _valid_packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["real_approved_qe_benchmark_artifacts_authenticated"] is False
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["reviewer_id"] == REVIEWER_ID
    assert result["quality_report_artifact_refs"] == [
        "evidence://phase27/quality-report/clinical-en-fr-20260524"
    ]
    assert sorted(result["command_transcript_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False

    assert summary["status"] == "shape_only_valid"
    assert summary["real_approved_qe_benchmark_artifacts_authenticated"] is False
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


@pytest.mark.parametrize(
    ("mutate", "expected_missing"),
    [
        (
            lambda packet: packet["qe_provider_model_refs"].pop("provider_ref"),
            "qe_provider_model_refs.provider_ref",
        ),
        (
            lambda packet: packet["benchmark_corpus_refs"].pop("corpus_ref"),
            "benchmark_corpus_refs.corpus_ref",
        ),
        (
            lambda packet: packet["dataset_license_refs"].pop("dataset_license_ref"),
            "dataset_license_refs.dataset_license_ref",
        ),
        (
            lambda packet: packet["threshold_policy_refs"].pop("threshold_policy_ref"),
            "threshold_policy_refs.threshold_policy_ref",
        ),
        (
            lambda packet: packet.update({"quality_report_artifacts": []}),
            "quality_report_artifacts",
        ),
        (
            lambda packet: packet["reviewer_refs"].pop("identity_ref"),
            "reviewer_refs.identity_ref",
        ),
    ],
)
def test_rejects_missing_required_quality_benchmark_refs(
    mutate,
    expected_missing: str,
) -> None:
    packet = _valid_packet()
    mutate(packet)

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert expected_missing in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_template_as_evidence() -> None:
    template_payload = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))

    result = _validate(template_payload)

    assert result["packet_shape_valid"] is False
    assert "template files must not be used as quality benchmark evidence" in (
        result["rejected"]
    )
    assert "template_notice is not allowed in supplied review packets" in (
        result["rejected"]
    )
    assert any("must not be placeholder/TBD" in item for item in result["rejected"])


def test_rejects_fake_claimable_and_score100_language() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "passed"
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["final_quality_review"]["status"] = "score100"
    packet["final_quality_review"]["claimable_100"] = True
    packet["final_quality_review"]["quality_benchmark_can_raise_bhs"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("evidence_status" in item for item in result["rejected"])
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in result["rejected"]
    assert "final_quality_review.status must be a nonclaiming status" in (
        result["rejected"]
    )
    assert "final_quality_review.status must not claim current evidence" in (
        result["rejected"]
    )
    assert "final_quality_review.claimable_100 must be false" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_local_mock_dev_refs_as_final_quality_proof() -> None:
    packet = _valid_packet()
    packet["quality_report_artifacts"][0]["artifact_ref"] = (
        "local://mock/quality-report.json"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "quality_report_artifacts[0].artifact_ref must not use local/mock/dev "
        "refs as final quality proof"
    ) in result["rejected"]


def test_rejects_bad_digest() -> None:
    packet = _valid_packet()
    packet["quality_report_artifacts"][0]["digest"] = "sha256:not-hex"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "quality_report_artifacts[0].digest must be sha256:<64 hex> or 64 hex" in (
        result["rejected"]
    )


def test_rejects_secret_like_keys() -> None:
    packet = _valid_packet()
    packet["reviewer_refs"]["api_key"] = "redacted"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "reviewer_refs.api_key must not contain secret-like metadata" in (
        result["rejected"]
    )


def _validate(packet: dict) -> dict:
    return validate_quality_benchmark_review_packet(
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
        "template_only": False,
        "evidence_status": "local_quality_benchmark_packet_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "current_repository_refs": {
            "current_commit": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "branch_ref": "branch:codex/bhs-lowest-30-42-44-24-27",
            "git_status_ref": "evidence://phase27/git-status/20260524",
            "range_review_ref": "review-log://phase27/range-20260524",
        },
        "qe_provider_model_refs": {
            "provider_ref": "registry://qe-provider/acme-approved-qe",
            "model_ref": "registry://qe-model/acme-qe-clinical-v2",
            "model_version_ref": "registry://qe-model/acme-qe-clinical-v2@2026-05",
            "approval_status": "approved",
            "approval_ref": "approval://qe-provider-model/20260524",
            "approval_authority_ref": "review-board://qe-approvals/20260524",
            "calibration_summary_ref": "evidence://phase27/calibration/20260524",
            "quality_evidence_ref": "evidence://phase27/qe-provider-quality/20260524",
            "provider_model_digest": f"sha256:{SHA_A}",
        },
        "benchmark_corpus_refs": {
            "corpus_id": "edc-qe-clinical-en-fr-2026-05",
            "corpus_version": "2026.05",
            "corpus_ref": "benchmark://edc-qe-clinical-en-fr/2026-05",
            "corpus_digest": f"sha256:{SHA_B}",
            "sample_manifest_ref": "benchmark://edc-qe-clinical-en-fr/sample-manifest",
            "benchmark_run_ref": "benchmark://edc-qe-clinical-en-fr/run-20260524",
            "metrics_ref": "benchmark://edc-qe-clinical-en-fr/metrics-20260524",
            "reference_translation_policy_ref": (
                "policy://reference-translation/clinical-en-fr"
            ),
            "human_review_summary_ref": "review-log://phase27/human-review-summary",
        },
        "dataset_license_refs": {
            "dataset_license_ref": "license://benchmark-dataset/edc-qe-clinical",
            "license_review_ref": "review-log://phase27/dataset-license-review",
            "allowed_use_ref": "policy://dataset-use/qe-benchmark-approved",
            "data_origin_ref": "dataset://edc-qe-clinical/source-provenance",
            "redistribution_policy_ref": "policy://dataset-redistribution/restricted",
            "license_digest": f"sha256:{SHA_C}",
        },
        "threshold_policy_refs": {
            "threshold_policy_ref": "policy://phase27/quality-thresholds-v1",
            "threshold_policy_digest": f"sha256:{SHA_D}",
            "document_class_thresholds_ref": "policy://phase27/document-class-thresholds",
            "acceptance_policy_ref": "policy://phase27/acceptance-thresholds",
            "threshold_review_ref": "review-log://phase27/threshold-policy-review",
            "approved_by_ref": "review-board://phase27/threshold-approval",
        },
        "quality_report_artifacts": [
            {
                "artifact_ref": "evidence://phase27/quality-report/clinical-en-fr-20260524",
                "digest": f"sha256:{SHA_E}",
                "provider_model_ref": "registry://qe-model/acme-qe-clinical-v2@2026-05",
                "benchmark_corpus_ref": "benchmark://edc-qe-clinical-en-fr/2026-05",
                "dataset_license_ref": "license://benchmark-dataset/edc-qe-clinical",
                "threshold_policy_ref": "policy://phase27/quality-thresholds-v1",
                "report_schema_ref": "schema://phase27/quality-report-v1",
                "document_class": "clinical",
                "language_pair": "en-fr",
                "generated_at": "2026-05-24T12:00:00Z",
                "reviewed_by": REVIEWER_ID,
            }
        ],
        "command_transcripts": _command_transcripts(),
        "reviewer_refs": {
            "reviewer_id": REVIEWER_ID,
            "identity_ref": "review-log://phase27/reviewer-identity-20260524",
            "authority_ref": "review-board://phase27/quality-benchmark-authority",
            "review_policy_ref": "docs/phase27-quality-benchmark-review-packet.md",
            "separation": "different-model",
            "independent": True,
            "no_self_review": True,
            "reviewed_at": "2026-05-24T12:30:00Z",
        },
        "aggregate_ledger_refs": {
            "aggregate_ref": "out/bhs-aggregate-breakdown.json",
            "aggregate_digest": f"sha256:{SHA_A}",
            "ledger_ref": "out/bhs-ledger.jsonl",
            "ledger_digest": f"sha256:{SHA_B}",
            "ledger_line": 27,
            "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-24.md#PHASE-27",
            "bhs_run_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
            "refs_bind_current_commit": True,
        },
        "pr_check_refs": {
            "pr_ref": "https://github.com/acme/edc-translation/pull/27",
            "pr_body_ref": "review-log://phase27/pr-body-20260524",
            "required_checks_ref": "checks://phase27/required-checks",
            "check_suite_ref": "checks://phase27/quality-benchmark-suite",
            "bhs_run_manifest_ref": "out/bhs-run-manifest.nonclaimable.json",
        },
        "source_tier_refs": {
            "source_tier_rule_ref": "source-tier-backing-rule.yaml",
            "source_tier_rule_digest": f"sha256:{SHA_C}",
            "research_source_ledger_ref": "out/research-source-ledger.jsonl",
            "run_summary_ref": "out/research-source-ledger.jsonl#run_summary",
            "source_tier_backing_ref": "review-log://phase27/source-tier-backing",
            "public_benchmark_source_ref": "https://benchmarks.example.org/edc-qe",
            "authoritative_source_ref": "https://standards.example.org/qe-policy",
            "prod_tier_backing": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "score_claimed": False,
            "bhs_100_claimed": False,
            "quality_benchmark_approved": False,
            "helper_claims_official_quality_proof": False,
            "requires_real_approved_qe_benchmark_artifacts": True,
            "reject_template_as_evidence": True,
            "reject_local_mock_dev_final_proof": True,
        },
        "final_quality_review": {
            "status": "local_shape_only_nonclaiming",
            "status_ref": "docs/phase27-quality-benchmark-review-packet.md",
            "official_bhs_score": 0,
            "claimable_100": False,
            "score_claimed": False,
            "quality_benchmark_can_raise_bhs": False,
        },
    }


def _command_transcripts() -> list[dict]:
    return [
        _command_result(
            "phase27_quality_benchmark_packet_tests",
            "python -m pytest tests/test_phase27_quality_benchmark_review_packet.py",
        ),
        _command_result(
            "quality_report_schema_validation",
            "python scripts/validate_quality_report.py --artifact evidence://phase27/report",
        ),
        _command_result(
            "threshold_policy_validation",
            "python scripts/validate_threshold_policy.py --policy policy://phase27",
        ),
        _command_result(
            "source_tier_backing_validation",
            "python scripts/check_research_sources.py --ledger out/research-source-ledger.jsonl",
        ),
    ]


def _command_result(name: str, command: str) -> dict:
    return {
        "name": name,
        "command": command,
        "transcript_ref": f"out/phase27/quality-benchmark/{name}.txt",
        "digest": f"sha256:{SHA_F}",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "reviewed_by": REVIEWER_ID,
    }
