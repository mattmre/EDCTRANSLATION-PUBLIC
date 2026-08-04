from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.api import production_readiness_endpoint_contract
from edc_translation.phase19_readiness_dependency_runtime_acceptance_packet import (
    EXPECTED_RUNTIME_TYPES,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase19_readiness_dependency_runtime_acceptance_packet_template,
    phase19_readiness_dependency_runtime_acceptance_packet_blockers,
    phase19_readiness_dependency_runtime_acceptance_packet_contract,
    validate_phase19_readiness_dependency_runtime_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase19-readiness-dependency-runtime-acceptance-packet.template.json"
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


def test_phase19_runtime_acceptance_contract_is_fail_closed_and_nonclaiming() -> None:
    contract = phase19_readiness_dependency_runtime_acceptance_packet_contract()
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
    assert contract["required_runtime_dependency_types"] == EXPECTED_RUNTIME_TYPES
    assert contract["required_endpoint_paths"] == [
        "/readyz",
        "/api/v1/translation/readiness/auto-route",
    ]
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_baseline_runtime_refs"] is True
    assert contract["requires_fail_closed_runtime_refs"] is True
    assert contract["requires_readyz_and_auto_route_503"] is True
    assert contract["reject_non_production_environment"] is True
    assert contract["reject_all_green_probes_as_failure_proof"] is True
    assert contract["helper_claims_production_or_live_evidence"] is False
    assert contract["helper_claims_official_bhs_movement"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert (
        contract["remaining_blockers_for_bhs_100"]
        == phase19_readiness_dependency_runtime_acceptance_packet_blockers()
    )


def test_phase19_runtime_acceptance_template_file_is_valid_non_evidence() -> None:
    result = load_phase19_readiness_dependency_runtime_acceptance_packet_template(
        TEMPLATE
    )

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_runtime_acceptance_complete"] is False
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


def test_phase19_runtime_acceptance_accepts_synthetic_complete_shape_only() -> None:
    result = _validate(_synthetic_packet())

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_runtime_acceptance_complete"] is True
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
        "requires_real_reviewed_runtime_acceptance": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
    }


def test_phase19_runtime_acceptance_rejects_nonproduction_and_local_proof() -> None:
    payload = _synthetic_packet()
    payload["environment_identity"]["environment_type"] = "staging"
    payload["environment_identity"]["deployment_ref"] = "file:///tmp/deployment.json"
    dependency = payload["readiness_runtime_evidence"][0]
    dependency["baseline_runtime_ref"] = "<database-baseline-runtime-ref>"
    dependency["fail_closed_probe_refs"][0]["runtime_capture_ref"] = (
        "http://localhost:8080/readyz"
    )
    dependency["fail_closed_probe_refs"][0]["probe_review_ref"] = (
        "docs/evidence-templates/phase19-readiness-dependency-runtime-acceptance-packet.template.json"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "environment_identity.environment_type must be approved_staging or production" in (
        result["rejected"]
    )
    assert any("must not reference non-production/local/mock/dev proof" in item for item in result["rejected"])
    assert any("must not reference a template" in item for item in result["rejected"])
    assert any("must not be a placeholder in a supplied packet" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_runtime_acceptance_rejects_all_green_and_invalid_states() -> None:
    payload = _synthetic_packet()
    dependency = payload["readiness_runtime_evidence"][0]
    dependency["baseline_state"] = "ready"
    dependency["failure_state"] = "healthy"
    dependency["readiness_transition"] = "passed"
    dependency["observed_fail_closed"] = False
    dependency["no_secret_values_observed"] = False
    for probe in dependency["fail_closed_probe_refs"]:
        probe["observed_http_status"] = 200

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("baseline_state must be one of" in item for item in result["rejected"])
    assert any("failure_state must be one of" in item for item in result["rejected"])
    assert any("readiness_transition must be one of" in item for item in result["rejected"])
    assert any("must not claim ready/healthy/passed" in item for item in result["rejected"])
    assert any("all-green probe cannot be runtime failure proof" in item for item in result["rejected"])
    assert any("observed_fail_closed must be true" in item for item in result["rejected"])
    assert any("no_secret_values_observed must be true" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def test_phase19_runtime_acceptance_rejects_missing_family_and_command() -> None:
    payload = _synthetic_packet()
    removed = payload["readiness_runtime_evidence"].pop()
    removed_command = payload["command_transcripts_digests"]["items"].pop()

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert f"readiness_runtime_evidence.{removed['dependency_family']}" in result["missing"]
    assert (
        f"command_transcripts_digests.required_command.{removed_command['name']}"
        in result["missing"]
    )
    assert removed["dependency_family"] not in result["validated_dependency_families"]
    assert result["claimable_100"] is False


def test_phase19_runtime_acceptance_rejects_stale_mismatch_secrets_and_overclaims() -> None:
    payload = _synthetic_packet()
    payload["generated_at"] = "2026-04-01T00:00:00Z"
    payload["current_revision"]["generated_at"] = "2026-04-01T00:00:00Z"
    payload["current_revision"]["commit_sha"] = OTHER_SHA
    payload["current_revision"]["commit_range"] = f"{BASE_SHA}..{OTHER_SHA}"
    payload["manual_review_artifacts"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["production_complete"] = True
    payload["readiness_runtime_evidence"][0]["fail_closed_probe_refs"][0][
        "response_ref"
    ] = "s3://edc-prod-evidence/phase19-runtime/Authorization: Bearer abc123"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "generated_at is stale" in result["rejected"]
    assert "current_revision.generated_at is stale" in result["rejected"]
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
    return validate_phase19_readiness_dependency_runtime_acceptance_packet(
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
    payload["evidence_status"] = "supplied_runtime_acceptance_shape_only"
    payload["generated_at"] = "2026-05-24T11:45:00Z"
    payload["template_notice"] = "Synthetic runtime packet validates local shape only."
    payload["current_revision"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/phase19-runtime-acceptance",
        "commit_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T11:45:00Z",
        "binding_status": "current_revision_recorded",
    }
    payload["environment_identity"] = {
        "environment_id": "approved-staging-use1-phase19",
        "environment_type": "approved_staging",
        "deployment_ref": "s3://edc-prod-evidence/phase19-runtime/current/environment/deployment.json",
        "deployment_sha256": f"sha256:{SHA_A}",
        "cluster_or_runtime_ref": "s3://edc-prod-evidence/phase19-runtime/current/environment/runtime.json",
        "cluster_or_runtime_sha256": f"sha256:{SHA_B}",
        "namespace_or_service_ref": "s3://edc-prod-evidence/phase19-runtime/current/environment/service.json",
        "readiness_base_url_ref": "s3://edc-prod-evidence/phase19-runtime/current/environment/base-url.redacted.txt",
        "identity_review_ref": "s3://edc-prod-evidence/phase19-runtime/current/environment/review.json",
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
        "aggregate_breakdown_ref": "s3://edc-prod-evidence/phase19-runtime/current/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": f"sha256:{SHA_A}",
        "bhs_ledger_ref": "s3://edc-prod-evidence/phase19-runtime/current/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": f"sha256:{SHA_B}",
        "ledger_row_ref": "s3://edc-prod-evidence/phase19-runtime/current/ledger/row-1919.json",
        "ledger_row_sha256": f"sha256:{SHA_C}",
        "ledger_review_ref": "s3://edc-prod-evidence/phase19-runtime/current/ledger/review.json",
        "ledger_review_sha256": f"sha256:{SHA_D}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["manual_review_artifacts"] = {
        "manual_review_ref": "s3://edc-prod-evidence/phase19-runtime/current/manual/review.json",
        "manual_review_sha256": f"sha256:{SHA_A}",
        "review_packet_ref": "s3://edc-prod-evidence/phase19-runtime/current/manual/packet.json",
        "review_packet_sha256": f"sha256:{SHA_B}",
        "reviewer_identity_ref": "s3://edc-prod-evidence/phase19-runtime/current/manual/reviewer.json",
        "independence_attestation_ref": "s3://edc-prod-evidence/phase19-runtime/current/manual/independence.json",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "review_status": "review_ref_supplied",
    }

    for dependency in payload["readiness_runtime_evidence"]:
        family = dependency["dependency_family"]
        base_ref = f"s3://edc-prod-evidence/phase19-runtime/current/{family}"
        dependency["runtime_configuration_ref"] = f"{base_ref}/runtime/configuration.json"
        dependency["runtime_configuration_sha256"] = f"sha256:{SHA_A}"
        dependency["baseline_runtime_ref"] = f"{base_ref}/runtime/baseline.json"
        dependency["baseline_runtime_sha256"] = f"sha256:{SHA_B}"
        dependency["fail_closed_runtime_ref"] = f"{base_ref}/runtime/fail-closed.json"
        dependency["fail_closed_runtime_sha256"] = f"sha256:{SHA_C}"
        dependency["readiness_transition_ref"] = f"{base_ref}/runtime/transition.json"
        dependency["readiness_transition_sha256"] = f"sha256:{SHA_D}"
        dependency["baseline_state"] = "dependency_available_before_injection"
        dependency["failure_state"] = "dependency_unavailable"
        dependency["readiness_transition"] = "available_to_fail_closed_503"
        dependency["observed_fail_closed"] = True
        dependency["no_secret_values_observed"] = True
        dependency["runtime_review_ref"] = f"{base_ref}/runtime/review.json"
        dependency["runtime_review_sha256"] = f"sha256:{SHA_E}"
        dependency["reviewed_commit_sha"] = HEAD_SHA
        dependency["reviewed_commit_range"] = COMMIT_RANGE
        dependency["captured_at"] = "2026-05-24T11:46:00Z"
        dependency["review_status"] = "review_ref_supplied"
        for probe in dependency["fail_closed_probe_refs"]:
            endpoint_id = probe["endpoint_id"]
            endpoint_base = f"{base_ref}/{endpoint_id}"
            probe["environment_type"] = "approved_staging"
            probe["observed_http_status"] = 503
            probe["dependency_injection_ref"] = f"{endpoint_base}/dependency-injection.json"
            probe["dependency_injection_sha256"] = f"sha256:{SHA_A}"
            probe["runtime_capture_ref"] = f"{endpoint_base}/runtime-capture.json"
            probe["runtime_capture_sha256"] = f"sha256:{SHA_B}"
            probe["command_transcript_ref"] = f"{endpoint_base}/command.redacted.txt"
            probe["command_transcript_sha256"] = f"sha256:{SHA_C}"
            probe["response_ref"] = f"{endpoint_base}/response.json"
            probe["response_sha256"] = f"sha256:{SHA_D}"
            probe["probe_review_ref"] = f"{endpoint_base}/review.json"
            probe["probe_review_sha256"] = f"sha256:{SHA_E}"
            probe["captured_at"] = "2026-05-24T11:47:00Z"
            probe["reviewed_commit_sha"] = HEAD_SHA
            probe["reviewed_commit_range"] = COMMIT_RANGE

    for item in payload["command_transcripts_digests"]["items"]:
        command_name = item["name"]
        base_ref = f"s3://edc-prod-evidence/phase19-runtime/current/commands/{command_name}"
        item["command_ref"] = f"{base_ref}/command.json"
        item["command_sha256"] = f"sha256:{SHA_A}"
        item["transcript_ref"] = f"{base_ref}/transcript.redacted.txt"
        item["transcript_sha256"] = f"sha256:{SHA_B}"
        item["captured_at"] = "2026-05-24T11:48:00Z"

    return payload
