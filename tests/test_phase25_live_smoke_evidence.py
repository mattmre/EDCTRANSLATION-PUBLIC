from __future__ import annotations

from copy import deepcopy

from edc_translation.live_smoke_evidence import (
    local_live_smoke_artifact_contract,
    validate_local_live_smoke_artifact,
)


def _accepted_local_smoke_payload(**overrides):
    payload = {
        "artifact_type": "edc_translation_live_smoke",
        "status": "passed",
        "environment": "local_gpu_runtime",
        "reviewed_by": "runtime-reviewer",
        "timestamp": "2026-05-23T00:00:00Z",
        "smoke": {
            "provider_id": "local_openai_compat",
            "success": True,
            "model_id": "approved-local-model-id",
            "latency_ms": 412,
            "quality_score": 0.82,
        },
        "runtime": {
            "runtime_kind": "local_openai_compatible_gpu",
            "approved_runtime": True,
            "mock_runtime": False,
            "model_provenance_ref": "evidence://model-registry/approved-local-model-id",
            "gpu_readiness": {
                "probe": "nvidia-smi",
                "available": True,
                "gpu_count": 1,
                "gpus": [
                    {
                        "index": 0,
                        "name": "NVIDIA GeForce RTX 3090",
                        "memory_total_mib": 24576,
                        "driver_version": "recorded-driver-version",
                    }
                ],
            },
        },
    }
    payload.update(overrides)
    return payload


def test_local_live_smoke_contract_is_structured_and_nonclaiming():
    contract = local_live_smoke_artifact_contract()

    assert contract["scope"] == "local_non_mock_live_smoke_evidence_contract"
    assert contract["production_or_live_bhs_claimed"] is False
    assert contract["artifact_type"] == "edc_translation_live_smoke"
    assert "reviewed_by" in contract["required_fields"]["top_level"]
    assert contract["mock_runtime_rejection"]["runtime.mock_runtime"] is False
    assert contract["gpu_runtime_binding"]["runtime.gpu_readiness.gpu_count"] == ">= 1"
    assert contract["model_provenance_binding"]["runtime.model_provenance_ref"] == "required"
    assert contract["quality_score"]["smoke.quality_score"] == "numeric 0.0 through 1.0"


def test_local_live_smoke_contract_lists_bhs_100_blockers():
    blockers = local_live_smoke_artifact_contract()["remaining_blockers_for_bhs_100"]

    assert len(blockers) >= 4
    assert any("No production/live BHS score increase" in item for item in blockers)
    assert any("typed production evidence" in item for item in blockers)
    assert any("manual reviewed score artifact" in item for item in blockers)


def test_accepts_reviewed_non_mock_local_gpu_runtime_smoke_shape():
    result = validate_local_live_smoke_artifact(_accepted_local_smoke_payload())

    assert result["valid"] is True
    assert result["production_or_live_bhs_claimed"] is False
    assert result["provider_id"] == "local_openai_compat"
    assert result["model_id"] == "approved-local-model-id"
    assert result["quality_score"] == 0.82
    assert result["reviewer"] == "runtime-reviewer"
    assert result["blockers"] == []
    assert any("Production BHS still requires" in item for item in result["bhs_100_blockers"])


def test_rejects_mock_runtime_and_mock_model_fixture():
    payload = _accepted_local_smoke_payload()
    payload["smoke"]["model_id"] = "edc-local-smoke"
    payload["runtime"]["mock_runtime"] = True
    payload["runtime"]["model_provenance_ref"] = "evidence://model-registry/edc-local-smoke"

    result = validate_local_live_smoke_artifact(payload)

    assert result["valid"] is False
    assert "mock local smoke model is not approved local GPU/runtime evidence" in result["blockers"]
    assert "runtime.mock_runtime must be false" in result["blockers"]


def test_rejects_missing_review_even_when_runtime_shape_passes():
    payload = _accepted_local_smoke_payload(reviewed_by="")

    result = validate_local_live_smoke_artifact(payload)

    assert result["valid"] is False
    assert "reviewed_by is required" in result["blockers"]


def test_rejects_missing_gpu_runtime_and_model_provenance_binding():
    payload = _accepted_local_smoke_payload()
    payload["runtime"] = deepcopy(payload["runtime"])
    payload["runtime"]["model_provenance_ref"] = "evidence://model-registry/other-model"
    payload["runtime"]["gpu_readiness"]["available"] = False
    payload["runtime"]["gpu_readiness"]["gpu_count"] = 0
    payload["runtime"]["gpu_readiness"]["gpus"] = []

    result = validate_local_live_smoke_artifact(payload)

    assert result["valid"] is False
    assert "runtime.model_provenance_ref must bind to smoke.model_id" in result["blockers"]
    assert "runtime.gpu_readiness.available must be true" in result["blockers"]
    assert "runtime.gpu_readiness.gpu_count must be an integer >= 1" in result["blockers"]
    assert "runtime.gpu_readiness.gpus must be a non-empty list" in result["blockers"]


def test_rejects_production_environment_and_invalid_quality_score():
    payload = _accepted_local_smoke_payload(environment="production")
    payload["smoke"]["quality_score"] = 1.2

    result = validate_local_live_smoke_artifact(payload)

    assert result["valid"] is False
    assert (
        "environment must be local_non_mock, local_gpu_runtime, or approved_staging; production is not accepted"
        in result["blockers"]
    )
    assert "smoke.quality_score must be numeric 0.0 through 1.0" in result["blockers"]
