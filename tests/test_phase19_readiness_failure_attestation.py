from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.api import production_readiness_endpoint_contract
from edc_translation.phase19_readiness_failure_attestation import (
    ATTESTATION_ARTIFACT_TYPE,
    ATTESTATION_SCHEMA_VERSION,
    AUTO_ROUTE_PATH,
    PHASE_ID,
    READYZ_PATH,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase19_readiness_failure_attestation_template,
    phase19_readiness_failure_attestation_blockers,
    phase19_readiness_failure_attestation_contract,
    validate_phase19_readiness_failure_attestation,
    validate_phase19_readiness_failure_attestation_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase19-readiness-failure-attestation.template.json"
)
NOW = datetime(2026, 5, 24, 12, 0, tzinfo=UTC)
HEAD_SHA = "1234567890abcdef1234567890abcdef12345678"
BASE_SHA = "abcdef0123456789abcdef0123456789abcdef01"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
SHA_A = "1" * 64
SHA_B = "2" * 64
SHA_C = "3" * 64
SHA_D = "4" * 64


def test_phase19_readiness_failure_contract_matches_endpoint_contract() -> None:
    contract = phase19_readiness_failure_attestation_contract()
    readiness_contract = production_readiness_endpoint_contract()
    api_categories = {
        item["id"]: item["configured_by"]
        for item in readiness_contract["dependency_categories"]
    }

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["attestation_artifact_type"] == ATTESTATION_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["attestation_schema_version"] == ATTESTATION_SCHEMA_VERSION
    assert set(contract["required_dependency_families"]) == set(api_categories)
    assert contract["required_dependency_configuration"] == api_categories
    assert contract["required_endpoint_paths"] == [READYZ_PATH, AUTO_ROUTE_PATH]
    assert contract["expected_failure_http_status"] == 503
    assert contract["template_must_be_non_evidence"] is True
    assert contract["reject_templates_as_evidence"] is True
    assert contract["reject_placeholder_refs_in_supplied_packets"] is True
    assert contract["reject_local_mock_dev_probe_refs"] is True
    assert contract["synthetic_supplied_shape_can_validate"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_bhs_100"] is False
    assert (
        contract["remaining_blockers_for_bhs_100"]
        == phase19_readiness_failure_attestation_blockers()
    )


def test_phase19_readiness_failure_template_file_is_valid_non_evidence() -> None:
    result = load_phase19_readiness_failure_attestation_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["attestation_shape_valid"] is False
    assert result["supplied_shape_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_bhs_100"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_official_bhs_movement"] is False
    assert result["validated_dependency_families"] == [
        "database",
        "kafka",
        "auth",
        "model_cache",
        "gpu_runtime",
        "live_provider",
    ]
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase19_readiness_failure_rejects_template_as_evidence() -> None:
    result = validate_phase19_readiness_failure_attestation(
        _template_payload(),
        now=NOW,
    )

    assert result["attestation_shape_valid"] is False
    assert result["claimable_bhs_100"] is False
    assert f"artifact_type must be {ATTESTATION_ARTIFACT_TYPE}" in result["rejected"]
    assert "template artifact_type must not be supplied as evidence" in (
        result["rejected"]
    )
    assert f"schema_version must be {ATTESTATION_SCHEMA_VERSION}" in result["rejected"]
    assert "template_only must be false" in result["rejected"]
    assert "evidence_status must be supplied_shape_only" in result["rejected"]
    assert any(
        "must not be a placeholder in a supplied packet" in item
        for item in result["rejected"]
    )


def test_phase19_readiness_failure_accepts_synthetic_shape_only_packet() -> None:
    result = validate_phase19_readiness_failure_attestation(
        _synthetic_attestation(),
        now=NOW,
    )

    assert result["template_shape_valid"] is False
    assert result["attestation_shape_valid"] is True
    assert result["supplied_shape_complete"] is True
    assert result["validated_dependency_families"] == [
        "database",
        "kafka",
        "auth",
        "model_cache",
        "gpu_runtime",
        "live_provider",
    ]
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["summary"] == {
        "local_shape_only": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
    }


def test_phase19_readiness_failure_rejects_missing_dependency_family() -> None:
    payload = _synthetic_attestation()
    removed = payload["dependency_failure_probes"].pop()

    result = validate_phase19_readiness_failure_attestation(payload, now=NOW)

    assert result["attestation_shape_valid"] is False
    assert f"dependency_failure_probes.{removed['dependency_family']}" in (
        result["missing"]
    )
    assert removed["dependency_family"] not in result["validated_dependency_families"]


def test_phase19_readiness_failure_rejects_claims_local_refs_stale_ranges_and_secrets() -> None:
    payload = _synthetic_attestation()
    payload["current_revision"]["generated_at"] = "2026-04-01T00:00:00Z"
    payload["current_revision"]["commit_range"] = f"{BASE_SHA}..{OTHER_SHA}"
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["approved"] = True
    payload["score100"] = True

    dependency = payload["dependency_failure_probes"][0]
    dependency["status"] = "ready"
    dependency["api_key"] = "redacted"
    dependency["reviewed_commit_range"] = f"{BASE_SHA}..{HEAD_SHA}"
    endpoint = dependency["endpoint_probes"][0]
    endpoint["observed_http_status"] = 200
    endpoint["endpoint_ref"] = "http://localhost:8080/readyz"
    endpoint["command_transcript_ref"] = (
        "docs/evidence-templates/phase19-readiness-failure-attestation.template.json"
    )
    endpoint["response_ref"] = "<placeholder-response-ref>"
    endpoint["review_ref"] = "s3://prod-evidence/phase19/Authorization: Bearer abc123"

    result = validate_phase19_readiness_failure_attestation(payload, now=NOW)

    assert result["attestation_shape_valid"] is False
    assert "current_revision.generated_at is stale" in result["rejected"]
    assert "current_revision.commit_range head must match commit_sha" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be null or 0" in (
        result["rejected"]
    )
    assert "approved must not be true" in result["rejected"]
    assert "score100 must not be true" in result["rejected"]
    assert any("status must not claim readiness or approval" in item for item in result["rejected"])
    assert any("api_key must not appear" in item for item in result["rejected"])
    assert any("observed_http_status must be 503" in item for item in result["rejected"])
    assert any("must not reference local/mock/dev artifacts" in item for item in result["rejected"])
    assert any("must not reference a template" in item for item in result["rejected"])
    assert any(
        "must not be a placeholder in a supplied packet" in item
        for item in result["rejected"]
    )
    assert any("must not contain secret-like values" in item for item in result["rejected"])


def test_phase19_readiness_failure_template_rejects_fake_completion() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "approved"
    payload["dependency_failure_probes"][0]["status"] = "approved"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["production_live_score"] = 100

    result = validate_phase19_readiness_failure_attestation_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "evidence_status must not claim readiness or approval" in result["rejected"]
    assert any("status must not claim readiness or approval" in item for item in result["rejected"])
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.production_live_score must be null or 0" in (
        result["rejected"]
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _synthetic_attestation() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = ATTESTATION_ARTIFACT_TYPE
    payload["schema_version"] = ATTESTATION_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "supplied_shape_only"
    payload["generated_at"] = "2026-05-24T11:45:00Z"
    payload["template_notice"] = (
        "Synthetic packet validates local shape only and does not raise official BHS."
    )
    payload["current_revision"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-20-44-45-19",
        "commit_sha": HEAD_SHA,
        "commit_range": f"{BASE_SHA}..{HEAD_SHA}",
        "generated_at": "2026-05-24T11:45:00Z",
        "binding_status": "current_revision_recorded",
    }
    payload["environment_identity"] = {
        "environment_id": "approved-staging-use1-readiness",
        "environment_type": "approved_staging",
        "deployment_ref": "s3://prod-evidence-bucket/phase19/environment/deployment.json",
        "cluster_or_runtime_ref": "s3://prod-evidence-bucket/phase19/environment/runtime.json",
        "namespace_or_service_ref": "s3://prod-evidence-bucket/phase19/environment/service.json",
        "readiness_base_url_ref": "s3://prod-evidence-bucket/phase19/environment/base-url.redacted.txt",
        "identity_review_ref": "s3://prod-evidence-bucket/phase19/environment/review.json",
        "identity_review_sha256": f"sha256:{SHA_A}",
    }
    payload["pr_check_refs"] = {
        "pull_request_ref": "https://github.com/example/EDC_TRANSLATION/pull/1919",
        "pull_request_review_ref": (
            "https://github.com/example/"
            "EDC_TRANSLATION/pull/1919#review"
        ),
        "check_run_ref": (
            "https://github.com/example/"
            "EDC_TRANSLATION/actions/runs/1919"
        ),
        "ci_workflow_ref": (
            "https://github.com/example/"
            "EDC_TRANSLATION/actions/"
            "workflows/bhs.yml"
        ),
        "branch_protection_ref": (
            "https://github.com/example/"
            "EDC_TRANSLATION/rulesets/phase19"
        ),
    }
    payload["aggregate_ledger_linkage"] = {
        "aggregate_breakdown_ref": "s3://prod-evidence-bucket/phase19/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": f"sha256:{SHA_B}",
        "bhs_ledger_ref": "s3://prod-evidence-bucket/phase19/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": f"sha256:{SHA_C}",
        "ledger_row_ref": "s3://prod-evidence-bucket/phase19/ledger/row-1919.json",
        "ledger_review_ref": "s3://prod-evidence-bucket/phase19/ledger/review.json",
    }
    payload["manual_review_refs"] = {
        "manual_review_ref": "s3://prod-evidence-bucket/phase19/manual/review.json",
        "manual_review_sha256": f"sha256:{SHA_D}",
        "reviewer_identity_ref": "s3://prod-evidence-bucket/phase19/manual/reviewer.json",
        "independence_attestation_ref": "s3://prod-evidence-bucket/phase19/manual/independence.json",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": f"{BASE_SHA}..{HEAD_SHA}",
        "review_status": "review_ref_supplied",
    }

    for dependency in payload["dependency_failure_probes"]:
        family = dependency["dependency_family"]
        base_ref = f"s3://prod-evidence-bucket/phase19/{family}"
        dependency["status"] = "failure_probe_supplied"
        dependency["manual_review_ref"] = f"{base_ref}/manual-review.json"
        dependency["manual_review_sha256"] = f"sha256:{SHA_A}"
        dependency["reviewed_commit_sha"] = HEAD_SHA
        dependency["reviewed_commit_range"] = f"{BASE_SHA}..{HEAD_SHA}"
        dependency["review_status"] = "review_ref_supplied"
        for endpoint in dependency["endpoint_probes"]:
            endpoint_id = endpoint["endpoint_id"]
            endpoint_base = f"{base_ref}/{endpoint_id}"
            endpoint["observed_http_status"] = 503
            endpoint["endpoint_ref"] = f"{endpoint_base}/endpoint.json"
            endpoint["command_transcript_ref"] = (
                f"{endpoint_base}/command-transcript.redacted.txt"
            )
            endpoint["command_transcript_sha256"] = f"sha256:{SHA_B}"
            endpoint["response_ref"] = f"{endpoint_base}/response.json"
            endpoint["response_sha256"] = f"sha256:{SHA_C}"
            endpoint["failure_injection_ref"] = f"{endpoint_base}/failure-injection.json"
            endpoint["failure_injection_sha256"] = f"sha256:{SHA_D}"
            endpoint["review_ref"] = f"{endpoint_base}/review.json"
            endpoint["review_sha256"] = f"sha256:{SHA_A}"
    return payload
