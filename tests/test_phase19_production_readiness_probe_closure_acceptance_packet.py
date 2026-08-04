from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.api import production_readiness_endpoint_contract
from edc_translation.phase19_production_readiness_probe_closure_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase19_production_readiness_probe_closure_acceptance_packet_template,
    phase19_production_readiness_probe_closure_acceptance_packet_blockers,
    phase19_production_readiness_probe_closure_acceptance_packet_contract,
    validate_phase19_production_readiness_probe_closure_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase19-production-readiness-probe-closure-acceptance-packet.template.json"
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
SHA_E = "5" * 64


def test_phase19_probe_closure_contract_is_fail_closed_and_nonclaiming() -> None:
    contract = phase19_production_readiness_probe_closure_acceptance_packet_contract()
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
    assert contract["required_endpoint_id"] == "readyz"
    assert contract["required_endpoint_path"] == "/readyz"
    assert contract["expected_failure_http_status"] == 503
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_reviewed_readyz_503_for_each_dependency"] is True
    assert contract["reject_stale_data"] is True
    assert contract["reject_all_green_probes_as_failure_proof"] is True
    assert contract["reject_score100_or_claimable_language"] is True
    assert contract["helper_claims_production_or_live_evidence"] is False
    assert contract["helper_claims_official_bhs_movement"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert (
        contract["remaining_blockers_for_bhs_100"]
        == phase19_production_readiness_probe_closure_acceptance_packet_blockers()
    )


def test_phase19_probe_closure_template_file_is_valid_non_evidence() -> None:
    result = load_phase19_production_readiness_probe_closure_acceptance_packet_template(
        TEMPLATE
    )

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_probe_closure_complete"] is False
    assert result["validated_dependency_families"] == [
        "database",
        "kafka",
        "auth",
        "model_cache",
        "gpu_runtime",
        "live_provider",
    ]
    assert sorted(result["command_transcript_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_probe_closure_accepts_synthetic_complete_shape_only() -> None:
    result = _validate(_synthetic_packet())

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_probe_closure_complete"] is True
    assert result["validated_dependency_families"] == [
        "database",
        "kafka",
        "auth",
        "model_cache",
        "gpu_runtime",
        "live_provider",
    ]
    assert sorted(result["command_transcript_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["summary"] == {
        "local_shape_only": True,
        "requires_real_reviewed_probe_closure": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
    }


def test_phase19_probe_closure_rejects_nonproduction_local_template_and_placeholder() -> None:
    payload = _synthetic_packet()
    payload["environment_identity"]["environment_type"] = "staging"
    payload["environment_identity"]["deployment_ref"] = "file:///tmp/deployment.json"
    closure = payload["readyz_probe_closures"][0]
    closure["dependency_injection_ref"] = "<database-readyz-dependency-injection-ref>"
    closure["runtime_capture_ref"] = "http://localhost:8080/readyz"
    closure["probe_review_ref"] = (
        "docs/evidence-templates/phase19-production-readiness-probe-closure-acceptance-packet.template.json"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "environment_identity.environment_type must be approved_staging or production" in (
        result["rejected"]
    )
    assert any("must not reference local/mock/dev" in item for item in result["rejected"])
    assert any("must not reference a template" in item for item in result["rejected"])
    assert any("must not be a placeholder in a supplied packet" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_probe_closure_rejects_missing_family_command_and_all_green() -> None:
    payload = _synthetic_packet()
    removed = payload["readyz_probe_closures"].pop()
    removed_command = payload["command_transcripts_digests"]["items"].pop()
    closure = payload["readyz_probe_closures"][0]
    closure["closure_status"] = "ready"
    closure["observed_http_status"] = 200
    closure["observed_fail_closed"] = False
    closure["no_secret_values_observed"] = False

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert f"readyz_probe_closures.{removed['dependency_family']}" in result["missing"]
    assert (
        f"command_transcripts_digests.required_command.{removed_command['name']}"
        in result["missing"]
    )
    assert any("closure_status must be one of" in item for item in result["rejected"])
    assert any("must not claim ready/healthy/passed" in item for item in result["rejected"])
    assert any("all-green probe cannot be closure proof" in item for item in result["rejected"])
    assert any("observed_fail_closed must be true" in item for item in result["rejected"])
    assert any("no_secret_values_observed must be true" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def test_phase19_probe_closure_rejects_stale_mismatch_secrets_and_overclaims() -> None:
    payload = _synthetic_packet()
    payload["generated_at"] = "2026-05-01T00:00:00Z"
    payload["current_revision"]["generated_at"] = "2026-05-01T00:00:00Z"
    payload["current_revision"]["commit_sha"] = OTHER_SHA
    payload["current_revision"]["commit_range"] = f"{BASE_SHA}..{OTHER_SHA}"
    payload["manual_review_artifacts"]["reviewed_at"] = "2026-05-01T00:00:00Z"
    payload["manual_review_artifacts"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["production_complete"] = True
    payload["readyz_probe_closures"][0]["response_ref"] = (
        "s3://edc-prod-evidence/phase19-probe-closure/Authorization: Bearer abc123"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "generated_at is stale" in result["rejected"]
    assert "current_revision.generated_at is stale" in result["rejected"]
    assert "manual_review_artifacts.reviewed_at is stale" in result["rejected"]
    assert "current_revision.commit_sha does not match current HEAD" in result["rejected"]
    assert "current_revision.commit_range does not match current range" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in result["rejected"]
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert any("production_complete must not be true" in item for item in result["rejected"])
    assert any("manual_review_artifacts.api_key must not appear" in item for item in result["rejected"])
    assert any("response_ref must not contain secret-like values" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase19_production_readiness_probe_closure_acceptance_packet(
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
    payload["evidence_status"] = "supplied_probe_closure_shape_only"
    payload["generated_at"] = "2026-05-24T11:45:00Z"
    payload["template_notice"] = "Synthetic probe closure packet validates local shape only."
    payload["current_revision"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/phase19-probe-closure",
        "commit_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T11:45:00Z",
        "binding_status": "current_revision_recorded",
    }
    payload["environment_identity"] = {
        "environment_id": "approved-staging-use1-phase19",
        "environment_type": "approved_staging",
        "deployment_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/environment/deployment.json",
        "deployment_sha256": f"sha256:{SHA_A}",
        "cluster_or_runtime_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/environment/runtime.json",
        "cluster_or_runtime_sha256": f"sha256:{SHA_B}",
        "namespace_or_service_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/environment/service.json",
        "readiness_base_url_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/environment/base-url.redacted.txt",
        "identity_review_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/environment/review.json",
        "identity_review_sha256": f"sha256:{SHA_C}",
    }
    payload["pr_check_refs"] = {
        "pull_request_ref": "https://github.com/acme/edc-translation/pull/1919",
        "pull_request_review_ref": "https://github.com/acme/edc-translation/pull/1919#pullrequestreview-1",
        "check_run_ref": "https://github.com/acme/edc-translation/actions/runs/1919",
        "ci_workflow_ref": "https://github.com/acme/edc-translation/actions/workflows/bhs.yml",
        "branch_protection_ref": "https://github.com/acme/edc-translation/settings/branch_protection_rules/19",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["aggregate_ledger_linkage"] = {
        "aggregate_breakdown_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": f"sha256:{SHA_A}",
        "bhs_ledger_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": f"sha256:{SHA_B}",
        "ledger_row_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/ledger/row-1919.json",
        "ledger_row_sha256": f"sha256:{SHA_C}",
        "ledger_review_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/ledger/review.json",
        "ledger_review_sha256": f"sha256:{SHA_D}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["manual_review_artifacts"] = {
        "manual_review_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/manual/review.json",
        "manual_review_sha256": f"sha256:{SHA_A}",
        "review_packet_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/manual/packet.json",
        "review_packet_sha256": f"sha256:{SHA_B}",
        "reviewer_identity_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/manual/reviewer.json",
        "independence_attestation_ref": "s3://edc-prod-evidence/phase19-probe-closure/current/manual/independence.json",
        "reviewed_at": "2026-05-24T11:50:00Z",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "review_status": "review_ref_supplied",
    }

    for closure in payload["readyz_probe_closures"]:
        family = closure["dependency_family"]
        base_ref = f"s3://edc-prod-evidence/phase19-probe-closure/current/{family}/readyz"
        closure["closure_status"] = "readyz_fail_closed_probe_supplied"
        closure["observed_http_status"] = 503
        closure["observed_fail_closed"] = True
        closure["dependency_injection_ref"] = f"{base_ref}/dependency-injection.json"
        closure["dependency_injection_sha256"] = f"sha256:{SHA_A}"
        closure["runtime_capture_ref"] = f"{base_ref}/runtime-capture.json"
        closure["runtime_capture_sha256"] = f"sha256:{SHA_B}"
        closure["command_transcript_ref"] = f"{base_ref}/command.redacted.txt"
        closure["command_transcript_sha256"] = f"sha256:{SHA_C}"
        closure["response_ref"] = f"{base_ref}/response.json"
        closure["response_sha256"] = f"sha256:{SHA_D}"
        closure["redaction_scan_ref"] = f"{base_ref}/redaction-scan.json"
        closure["redaction_scan_sha256"] = f"sha256:{SHA_E}"
        closure["probe_review_ref"] = f"{base_ref}/review.json"
        closure["probe_review_sha256"] = f"sha256:{SHA_A}"
        closure["no_secret_values_observed"] = True
        closure["captured_at"] = "2026-05-24T11:46:00Z"
        closure["reviewed_commit_sha"] = HEAD_SHA
        closure["reviewed_commit_range"] = COMMIT_RANGE
        closure["review_status"] = "review_ref_supplied"

    for item in payload["command_transcripts_digests"]["items"]:
        command_name = item["name"]
        base_ref = f"s3://edc-prod-evidence/phase19-probe-closure/current/commands/{command_name}"
        item["command_ref"] = f"{base_ref}/command.json"
        item["command_sha256"] = f"sha256:{SHA_A}"
        item["transcript_ref"] = f"{base_ref}/transcript.redacted.txt"
        item["transcript_sha256"] = f"sha256:{SHA_B}"
        item["captured_at"] = "2026-05-24T11:48:00Z"
        item["reviewed_commit_sha"] = HEAD_SHA
        item["reviewed_commit_range"] = COMMIT_RANGE

    return payload
