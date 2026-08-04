from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.api import production_readiness_endpoint_contract
from edc_translation.phase19_readiness_dependency_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase19_readiness_dependency_acceptance_packet_template,
    phase19_readiness_dependency_acceptance_packet_blockers,
    phase19_readiness_dependency_acceptance_packet_contract,
    validate_phase19_readiness_dependency_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase19-readiness-dependency-acceptance-packet.template.json"
)
NOW = datetime(2026, 5, 24, 12, 0, tzinfo=UTC)
HEAD_SHA = "1234567890abcdef1234567890abcdef12345678"
BASE_SHA = "abcdef0123456789abcdef0123456789abcdef01"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
SHA_A = "1" * 64
SHA_B = "2" * 64
SHA_C = "3" * 64
SHA_D = "4" * 64


def test_phase19_readiness_dependency_contract_metadata_is_nonclaiming() -> None:
    contract = phase19_readiness_dependency_acceptance_packet_contract()
    readiness_contract = production_readiness_endpoint_contract()
    api_categories = {
        item["id"]: item["configured_by"]
        for item in readiness_contract["dependency_categories"]
    }

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_dependency_families"] == list(api_categories)
    assert contract["required_dependency_configuration"] == api_categories
    assert contract["required_endpoint_paths"] == [
        "/readyz",
        "/api/v1/translation/readiness/auto-route",
    ]
    assert contract["expected_failure_http_status"] == 503
    assert contract["reject_invalid_readiness_state"] is True
    assert contract["reject_score100_or_claimable_language"] is True
    assert contract["helper_claims_production_or_live_evidence"] is False
    assert contract["helper_claims_official_bhs_movement"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert (
        contract["remaining_blockers_for_bhs_100"]
        == phase19_readiness_dependency_acceptance_packet_blockers()
    )


def test_phase19_readiness_dependency_template_file_is_valid_non_evidence() -> None:
    result = load_phase19_readiness_dependency_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_shape_complete"] is False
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
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


def test_phase19_readiness_dependency_accepts_synthetic_complete_shape_only() -> None:
    result = _validate(_synthetic_packet())

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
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
    assert result["summary"] == {
        "local_shape_only": True,
        "requires_real_reviewed_staging_or_production_failure_probes": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
    }


def test_phase19_readiness_dependency_rejects_stale_and_mismatched_commit() -> None:
    payload = _synthetic_packet()
    payload["generated_at"] = "2026-04-01T00:00:00Z"
    payload["current_revision"]["generated_at"] = "2026-04-01T00:00:00Z"
    payload["current_revision"]["commit_sha"] = OTHER_SHA
    payload["current_revision"]["commit_range"] = f"{BASE_SHA}..{OTHER_SHA}"
    payload["manual_review_artifacts"]["reviewed_commit_sha"] = OTHER_SHA

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "generated_at is stale" in result["rejected"]
    assert "current_revision.generated_at is stale" in result["rejected"]
    assert "current_revision.commit_sha does not match current HEAD" in result["rejected"]
    assert "current_revision.commit_range does not match current range" in result["rejected"]
    assert any(
        "reviewed_commit_sha does not match current_revision.commit_sha" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_readiness_dependency_rejects_placeholder_local_and_mock_proof() -> None:
    payload = _synthetic_packet()
    payload["environment_identity"]["deployment_ref"] = "file:///tmp/deployment.json"
    payload["environment_identity"]["readiness_base_url_ref"] = (
        "http://localhost:8080/readyz"
    )
    dependency = payload["readiness_dependency_acceptance"][0]
    dependency["dependency_review_ref"] = "<dependency-review-ref>"
    dependency["fail_closed_probe_refs"][0]["command_transcript_ref"] = (
        "docs/evidence-templates/phase19-readiness-dependency-acceptance-packet.template.json"
    )
    dependency["fail_closed_probe_refs"][0]["probe_review_ref"] = (
        "s3://edc-prod-evidence/phase19/mock/review.json"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("local/mock/dev/localhost-only proof" in item for item in result["rejected"])
    assert any("must not reference a template" in item for item in result["rejected"])
    assert any(
        "must not be a placeholder in a supplied packet" in item
        for item in result["rejected"]
    )
    assert result["claimable_100"] is False


def test_phase19_readiness_dependency_rejects_missing_dependency_family() -> None:
    payload = _synthetic_packet()
    removed = payload["readiness_dependency_acceptance"].pop()

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert f"readiness_dependency_acceptance.{removed['dependency_family']}" in (
        result["missing"]
    )
    assert removed["dependency_family"] not in result["validated_dependency_families"]
    assert result["claimable_100"] is False


def test_phase19_readiness_dependency_rejects_invalid_readiness_state() -> None:
    payload = _synthetic_packet()
    payload["readiness_dependency_acceptance"][0]["readiness_state"] = "ready"
    payload["readiness_dependency_acceptance"][0]["manual_review_status"] = "approved"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("readiness_state must be one of" in item for item in result["rejected"])
    assert any("manual_review_status must be one of" in item for item in result["rejected"])
    assert any("must not claim ready/approved/score100/claimable" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def test_phase19_readiness_dependency_rejects_score_100_overclaim() -> None:
    payload = _synthetic_packet()
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["score100"] = True

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in result["rejected"]
    assert any("score100 must not be true" in item for item in result["rejected"])
    assert any("official_bhs_score must not be 100" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase19_readiness_dependency_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        now=NOW,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _synthetic_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "supplied_shape_only"
    payload["generated_at"] = "2026-05-24T11:45:00Z"
    payload["template_notice"] = "Synthetic packet validates local shape only."
    payload["current_revision"] = {
        "repository": "https://example.invalid/edc-translation",
        "branch": "codex/phase19-readiness-dependency-acceptance",
        "commit_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T11:45:00Z",
        "binding_status": "current_revision_recorded",
    }
    payload["environment_identity"] = {
        "environment_id": "approved-staging-use1-phase19",
        "environment_type": "approved_staging",
        "deployment_ref": "s3://edc-prod-evidence/phase19-readiness/current/environment/deployment.json",
        "deployment_sha256": f"sha256:{SHA_A}",
        "cluster_or_runtime_ref": "s3://edc-prod-evidence/phase19-readiness/current/environment/runtime.json",
        "namespace_or_service_ref": "s3://edc-prod-evidence/phase19-readiness/current/environment/service.json",
        "readiness_base_url_ref": "s3://edc-prod-evidence/phase19-readiness/current/environment/base-url.redacted.txt",
        "identity_review_ref": "s3://edc-prod-evidence/phase19-readiness/current/environment/review.json",
        "identity_review_sha256": f"sha256:{SHA_B}",
    }
    payload["pr_check_refs"] = {
        "pull_request_ref": "https://example.invalid/pr/1919",
        "pull_request_review_ref": "https://example.invalid/review/1919",
        "check_run_ref": "https://example.invalid/run/1919",
        "ci_workflow_ref": "https://example.invalid/workflow/bhs",
        "branch_protection_ref": "https://example.invalid/rules/phase19",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["aggregate_ledger_linkage"] = {
        "aggregate_breakdown_ref": "s3://edc-prod-evidence/phase19-readiness/current/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": f"sha256:{SHA_A}",
        "bhs_ledger_ref": "s3://edc-prod-evidence/phase19-readiness/current/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": f"sha256:{SHA_B}",
        "ledger_row_ref": "s3://edc-prod-evidence/phase19-readiness/current/ledger/row-1919.json",
        "ledger_row_sha256": f"sha256:{SHA_C}",
        "ledger_review_ref": "s3://edc-prod-evidence/phase19-readiness/current/ledger/review.json",
        "ledger_review_sha256": f"sha256:{SHA_D}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["manual_review_artifacts"] = {
        "manual_review_ref": "s3://edc-prod-evidence/phase19-readiness/current/manual/review.json",
        "manual_review_sha256": f"sha256:{SHA_A}",
        "review_packet_ref": "s3://edc-prod-evidence/phase19-readiness/current/manual/packet.json",
        "review_packet_sha256": f"sha256:{SHA_B}",
        "reviewer_identity_ref": "s3://edc-prod-evidence/phase19-readiness/current/manual/reviewer.json",
        "independence_attestation_ref": "s3://edc-prod-evidence/phase19-readiness/current/manual/independence.json",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "review_status": "review_ref_supplied",
    }

    for dependency in payload["readiness_dependency_acceptance"]:
        family = dependency["dependency_family"]
        base_ref = f"s3://edc-prod-evidence/phase19-readiness/current/{family}"
        dependency["readiness_state"] = "shape_only_acceptance_complete"
        dependency["dependency_review_ref"] = f"{base_ref}/manual/dependency-review.json"
        dependency["dependency_review_sha256"] = f"sha256:{SHA_C}"
        dependency["reviewed_commit_sha"] = HEAD_SHA
        dependency["reviewed_commit_range"] = COMMIT_RANGE
        dependency["manual_review_status"] = "review_ref_supplied"
        for probe in dependency["fail_closed_probe_refs"]:
            endpoint_id = probe["endpoint_id"]
            endpoint_base = f"{base_ref}/{endpoint_id}"
            probe["environment_type"] = "approved_staging"
            probe["observed_http_status"] = 503
            probe["dependency_injection_ref"] = (
                f"{endpoint_base}/dependency-injection.json"
            )
            probe["dependency_injection_sha256"] = f"sha256:{SHA_A}"
            probe["command_transcript_ref"] = (
                f"{endpoint_base}/command-transcript.redacted.txt"
            )
            probe["command_transcript_sha256"] = f"sha256:{SHA_B}"
            probe["response_ref"] = f"{endpoint_base}/response.json"
            probe["response_sha256"] = f"sha256:{SHA_C}"
            probe["probe_review_ref"] = f"{endpoint_base}/review.json"
            probe["probe_review_sha256"] = f"sha256:{SHA_D}"
            probe["reviewed_commit_sha"] = HEAD_SHA
            probe["reviewed_commit_range"] = COMMIT_RANGE
    return payload
