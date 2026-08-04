from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.phase19_fail_closed_dependency_probe_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase19_fail_closed_dependency_probe_packet_template,
    phase19_fail_closed_dependency_probe_packet_blockers,
    phase19_fail_closed_dependency_probe_packet_contract,
    validate_phase19_fail_closed_dependency_probe_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase19-fail-closed-dependency-probe-packet.template.json"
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


def test_phase19_fail_closed_probe_contract_is_nonclaimable() -> None:
    contract = phase19_fail_closed_dependency_probe_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_endpoint_paths"] == [
        "/readyz",
        "/api/v1/translation/readiness/auto-route",
    ]
    assert contract["expected_failure_http_status"] == 503
    assert contract["required_dependency_families"] == [
        "database",
        "kafka",
        "auth",
        "model_cache",
        "gpu_runtime",
        "live_provider",
    ]
    assert contract["reject_templates_as_evidence"] is True
    assert contract["reject_all_green_probes_as_final_failure_proof"] is True
    assert contract["reject_local_mock_dev_localhost_only_refs_as_production_proof"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert (
        contract["remaining_blockers_for_bhs_100"]
        == phase19_fail_closed_dependency_probe_packet_blockers()
    )


def test_phase19_fail_closed_probe_template_file_is_valid_non_evidence() -> None:
    result = load_phase19_fail_closed_dependency_probe_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_shape_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["validated_dependency_families"] == [
        "database",
        "kafka",
        "auth",
        "model_cache",
        "gpu_runtime",
        "live_provider",
    ]


def test_phase19_fail_closed_probe_accepts_valid_local_shape_packet() -> None:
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
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["summary"] == {
        "local_shape_only": True,
        "requires_real_reviewed_staging_or_production_failure_probes": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
    }


def test_phase19_fail_closed_probe_rejects_missing_family_probe_ref_and_review_ref() -> None:
    payload = _synthetic_packet()
    removed = payload["dependency_failure_probes"].pop()
    payload["dependency_failure_probes"][0]["endpoint_probes"][0]["endpoint_ref"] = ""
    payload["manual_review_refs"]["manual_review_ref"] = ""

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert f"dependency_failure_probes.{removed['dependency_family']}" in result["missing"]
    assert any(".endpoint_ref" in item for item in result["missing"])
    assert "manual_review_refs.manual_review_ref" in result["missing"]
    assert removed["dependency_family"] not in result["validated_dependency_families"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_fail_closed_probe_rejects_template_as_evidence() -> None:
    result = _validate(_template_payload())

    assert result["packet_shape_valid"] is False
    assert "dependency probe packet template must not be used as evidence" in result["rejected"]
    assert f"artifact_type must be {PACKET_ARTIFACT_TYPE}" in result["rejected"]
    assert f"schema_version must be {PACKET_SCHEMA_VERSION}" in result["rejected"]
    assert "template_only must be false" in result["rejected"]
    assert "evidence_status must be supplied_shape_only" in result["rejected"]
    assert any("must not be a placeholder/TBD" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_fail_closed_probe_rejects_fake_claimable_language() -> None:
    payload = _synthetic_packet()
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["score100"] = True
    payload["dependency_failure_probes"][0]["status"] = "healthy"
    payload["dependency_failure_probes"][0]["endpoint_probes"][0]["probe_result"] = "passed"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be null or 0" in result["rejected"]
    assert any("score100 must not be true" in item for item in result["rejected"])
    assert any("must not claim ready, healthy, passed" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_fail_closed_probe_rejects_all_green_probe_as_failure_proof() -> None:
    payload = _synthetic_packet()
    for dependency in payload["dependency_failure_probes"]:
        for endpoint in dependency["endpoint_probes"]:
            endpoint["observed_http_status"] = 200

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("all-green probe cannot be final failure proof" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_fail_closed_probe_rejects_local_only_proof_refs() -> None:
    payload = _synthetic_packet()
    payload["environment_identity"]["deployment_ref"] = "file:///tmp/deployment.json"
    payload["dependency_failure_probes"][0]["endpoint_probes"][0]["endpoint_ref"] = (
        "http://localhost:8080/readyz"
    )
    payload["dependency_failure_probes"][0]["endpoint_probes"][0]["review_ref"] = (
        "s3://edc-prod-evidence/phase19/mock/review.json"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("local/mock/dev/localhost-only proof" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_fail_closed_probe_rejects_bad_digest() -> None:
    payload = _synthetic_packet()
    payload["dependency_failure_probes"][0]["endpoint_probes"][0][
        "command_transcript_sha256"
    ] = "sha256:not-a-digest"
    payload["aggregate_ledger_linkage"]["bhs_ledger_sha256"] = f"sha256:{'0' * 64}"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("command_transcript_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "aggregate_ledger_linkage.bhs_ledger_sha256 must be SHA-256" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_fail_closed_probe_rejects_stale_commit_and_range() -> None:
    payload = _synthetic_packet()
    payload["generated_at"] = "2026-04-01T00:00:00Z"
    payload["current_revision"]["commit_sha"] = OTHER_SHA
    payload["current_revision"]["commit_range"] = f"{BASE_SHA}..{OTHER_SHA}"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "generated_at is stale" in result["rejected"]
    assert "current_revision.commit_sha does not match current HEAD" in result["rejected"]
    assert "current_revision.commit_range does not match current range" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase19_fail_closed_probe_rejects_secret_like_keys_and_values() -> None:
    payload = _synthetic_packet()
    payload["manual_review_refs"]["api_key"] = "redacted"
    payload["dependency_failure_probes"][0]["endpoint_probes"][0]["review_ref"] = (
        "s3://edc-prod-evidence/phase19/Authorization: Bearer abc123"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("manual_review_refs.api_key must not appear" in item for item in result["rejected"])
    assert any("review_ref must not contain secret-like values" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase19_fail_closed_dependency_probe_packet(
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
    payload["template_notice"] = "Supplied shape-only packet; not production evidence or BHS movement."
    payload["current_revision"] = {
        "repository": "https://example.invalid/repo/edc-translation",
        "branch": "codex/bhs-lowest-30-19-20-33-42",
        "commit_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T11:40:00Z",
        "binding_status": "current_revision_recorded",
    }
    payload["environment_identity"] = {
        "environment_id": "approved-staging-use1-phase19",
        "environment_type": "approved_staging",
        "deployment_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/environment/deployment.json",
        "deployment_sha256": f"sha256:{SHA_A}",
        "cluster_or_runtime_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/environment/runtime.json",
        "namespace_or_service_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/environment/service.json",
        "readiness_base_url_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/environment/base-url.redacted.txt",
        "identity_review_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/environment/review.json",
        "identity_review_sha256": f"sha256:{SHA_B}",
    }
    payload["redaction_scan_refs"] = {
        "redaction_scan_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/redaction/scan.json",
        "redaction_scan_sha256": f"sha256:{SHA_C}",
        "redaction_review_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/redaction/review.json",
        "redaction_review_sha256": f"sha256:{SHA_D}",
        "scan_passed": True,
        "contains_secret_values": False,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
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
        "aggregate_breakdown_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": f"sha256:{SHA_A}",
        "bhs_ledger_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": f"sha256:{SHA_B}",
        "ledger_row_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/ledger/row-1919.json",
        "ledger_row_sha256": f"sha256:{SHA_C}",
        "ledger_review_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/ledger/review.json",
        "ledger_review_sha256": f"sha256:{SHA_D}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["manual_review_refs"] = {
        "manual_review_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/manual/review.json",
        "manual_review_sha256": f"sha256:{SHA_A}",
        "review_packet_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/manual/packet.json",
        "review_packet_sha256": f"sha256:{SHA_B}",
        "reviewer_identity_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/manual/reviewer.json",
        "independence_attestation_ref": "s3://edc-prod-evidence/phase19-fail-closed/current/manual/independence.json",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "review_status": "review_ref_supplied",
    }

    for dependency in payload["dependency_failure_probes"]:
        family = dependency["dependency_family"]
        base_ref = f"s3://edc-prod-evidence/phase19-fail-closed/current/{family}"
        dependency["dependency_injection_ref"] = f"{base_ref}/failure-injection/dependency.json"
        dependency["dependency_injection_sha256"] = f"sha256:{SHA_E}"
        dependency["status"] = "shape_only_local_packet"
        dependency["manual_review_ref"] = f"{base_ref}/manual/review.json"
        dependency["manual_review_sha256"] = f"sha256:{SHA_A}"
        dependency["reviewer_identity_ref"] = f"{base_ref}/manual/reviewer.json"
        dependency["independence_attestation_ref"] = f"{base_ref}/manual/independence.json"
        dependency["reviewed_commit_sha"] = HEAD_SHA
        dependency["reviewed_commit_range"] = COMMIT_RANGE
        dependency["review_status"] = "review_ref_supplied"
        for endpoint in dependency["endpoint_probes"]:
            endpoint_id = endpoint["endpoint_id"]
            endpoint_base = f"{base_ref}/{endpoint_id}"
            endpoint["observed_http_status"] = 503
            endpoint["endpoint_ref"] = f"{endpoint_base}/endpoint.json"
            endpoint["command_transcript_ref"] = f"{endpoint_base}/command.redacted.txt"
            endpoint["command_transcript_sha256"] = f"sha256:{SHA_B}"
            endpoint["response_ref"] = f"{endpoint_base}/response.json"
            endpoint["response_sha256"] = f"sha256:{SHA_C}"
            endpoint["failure_injection_ref"] = f"{endpoint_base}/failure-injection.json"
            endpoint["failure_injection_sha256"] = f"sha256:{SHA_D}"
            endpoint["redaction_scan_ref"] = f"{endpoint_base}/redaction-scan.json"
            endpoint["redaction_scan_sha256"] = f"sha256:{SHA_E}"
            endpoint["redaction_review_ref"] = f"{endpoint_base}/redaction-review.json"
            endpoint["redaction_review_sha256"] = f"sha256:{SHA_A}"
            endpoint["scan_passed"] = True
            endpoint["contains_secret_values"] = False
            endpoint["review_ref"] = f"{endpoint_base}/review.json"
            endpoint["review_sha256"] = f"sha256:{SHA_B}"
    return payload
