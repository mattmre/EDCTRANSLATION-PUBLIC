from __future__ import annotations

from copy import deepcopy

from edc_translation.product_e2e_evidence import (
    product_e2e_evidence_contract,
    remaining_product_e2e_bhs_100_blockers,
    validate_deployed_demo_product_artifact,
    validate_product_e2e_evidence_bundle,
    validate_product_live_smoke_artifact,
)


def _accepted_deployed_demo_artifact(**overrides):
    payload = {
        "artifact_type": "edc_translation_product_e2e",
        "status": "passed",
        "environment": "local_stack",
        "reviewed_by": "product-reviewer",
        "timestamp": "2026-05-24T00:00:00Z",
        "dataset": {
            "name": "EDC_TRANSLATION CC0 smoke phrases",
            "license": "CC0-1.0",
            "source": "examples/e2e-demo/edc-translation-cc0-smoke.json",
            "license_approval": {
                "approved": True,
                "dataset_name": "EDC_TRANSLATION CC0 smoke phrases",
                "license": "CC0-1.0",
                "evidence_ref": "docs/phase29-product-e2e-evidence.md",
            },
        },
        "surfaces": [
            "api",
            "cli",
            "mcp",
            "python_client",
            "custody_evidence",
            "bhs_product_e2e",
        ],
        "commands": ["python -m pytest tests/test_e2e_demo.py tests/test_bhs_rubric.py"],
        "deployment": {
            "mode": "local_stack",
            "stack_ref": ".local-stack/docker-compose.yml",
            "base_url": "http://127.0.0.1:8080",
            "artifact_ref": "examples/e2e-demo/product-e2e-artifact.local.json",
        },
    }
    payload.update(overrides)
    return payload


def _accepted_live_smoke_artifact(**overrides):
    payload = {
        "artifact_type": "edc_translation_live_smoke",
        "status": "passed",
        "environment": "local_non_mock",
        "reviewed_by": "runtime-reviewer",
        "timestamp": "2026-05-24T00:00:00Z",
        "smoke": {
            "provider_id": "local_openai_compat",
            "success": True,
            "model_id": "approved-local-gpu-model",
        },
        "runtime": {
            "runtime_kind": "local_openai_compatible_gpu",
            "approved_runtime": True,
            "mock_runtime": False,
            "model_provenance_ref": "evidence://model-registry/approved-local-gpu-model",
        },
    }
    payload.update(overrides)
    return payload


def _accepted_bundle(**overrides):
    payload = {
        "artifact_type": "edc_translation_product_e2e_bundle",
        "status": "passed",
        "environment": "local_stack",
        "reviewed_by": "phase29-reviewer",
        "timestamp": "2026-05-24T00:00:00Z",
        "deployed_demo_artifact": _accepted_deployed_demo_artifact(),
        "live_smoke_artifact": _accepted_live_smoke_artifact(),
    }
    payload.update(overrides)
    return payload


def test_phase29_contract_is_structured_and_nonclaiming():
    contract = product_e2e_evidence_contract()

    assert contract["phase"] == "PHASE-29"
    assert contract["scope"] == "local_product_e2e_evidence_contract"
    assert contract["production_or_live_bhs_claimed"] is False
    assert contract["artifact_type"] == "edc_translation_product_e2e_bundle"
    assert "deployed_demo_artifact" in contract["required_fields"]["bundle"]
    assert "live_smoke_artifact" in contract["required_fields"]["bundle"]
    assert contract["surface_coverage"]["all_required"] is True
    assert contract["live_smoke_artifact_requirements"]["runtime.mock_runtime"] is False
    assert "production_or_live_bhs_claimed=true is rejected" in contract["rejection_rules"]


def test_phase29_contract_lists_explicit_remaining_blockers():
    blockers = remaining_product_e2e_bhs_100_blockers()

    assert any("deployed/demo artifact" in blocker for blocker in blockers)
    assert any("non-mock live-smoke artifact" in blocker for blocker in blockers)
    assert any("bhs-run" in blocker for blocker in blockers)
    assert any("Production/live BHS" in blocker for blocker in blockers)


def test_accepts_bundle_with_deployed_demo_and_non_mock_live_smoke_shapes():
    result = validate_product_e2e_evidence_bundle(_accepted_bundle())

    assert result["valid"] is True
    assert result["product_e2e_lane_ready"] is True
    assert result["production_or_live_bhs_claimed"] is False
    assert result["reviewer"] == "phase29-reviewer"
    assert result["product_reviewer"] == "product-reviewer"
    assert result["live_smoke_reviewer"] == "runtime-reviewer"
    assert result["missing_surfaces"] == []
    assert result["dataset_license"] == "CC0-1.0"
    assert result["live_provider_id"] == "local_openai_compat"
    assert result["live_model_id"] == "approved-local-gpu-model"
    assert result["blockers"] == []
    assert result["bhs_100_blockers"]


def test_rejects_live_smoke_substitution_for_product_surface_artifact():
    result = validate_product_e2e_evidence_bundle(
        _accepted_bundle(deployed_demo_artifact=_accepted_live_smoke_artifact())
    )

    assert result["valid"] is False
    assert result["product_e2e_lane_ready"] is False
    assert any(
        "deployed_demo_artifact.artifact_type must be edc_translation_product_e2e"
        in blocker
        for blocker in result["blockers"]
    )
    assert any(
        "deployed_demo_artifact.surfaces missing required surfaces" in blocker
        for blocker in result["blockers"]
    )


def test_rejects_product_surface_artifact_without_live_smoke():
    result = validate_product_e2e_evidence_bundle(
        _accepted_bundle(live_smoke_artifact=None)
    )

    assert result["valid"] is False
    assert (
        "live_smoke_artifact is required; deployed/demo E2E cannot substitute for non-mock live smoke"
        in result["blockers"]
    )


def test_rejects_mock_live_smoke_runtime_and_fixture_model():
    live = _accepted_live_smoke_artifact()
    live["smoke"]["model_id"] = "edc-local-smoke"
    live["runtime"]["mock_runtime"] = True

    result = validate_product_live_smoke_artifact(live)

    assert result["valid"] is False
    assert "mock live-smoke model is not product E2E 100 evidence" in result["blockers"]
    assert "live_smoke_artifact.runtime.mock_runtime must be false" in result["blockers"]


def test_rejects_missing_surface_coverage_and_review_metadata():
    product = _accepted_deployed_demo_artifact(reviewed_by="")
    product["surfaces"] = ["api", "cli"]
    product["commands"] = []

    result = validate_deployed_demo_product_artifact(product)

    assert result["valid"] is False
    assert result["missing_surfaces"] == [
        "bhs_product_e2e",
        "custody_evidence",
        "mcp",
        "python_client",
    ]
    assert "deployed_demo_artifact.reviewed_by is required" in result["blockers"]
    assert "deployed_demo_artifact.commands must be a non-empty list" in result["blockers"]
    assert any(
        "deployed_demo_artifact.surfaces missing required surfaces" in blocker
        for blocker in result["blockers"]
    )


def test_rejects_dataset_license_binding_mismatch():
    product = _accepted_deployed_demo_artifact()
    product = deepcopy(product)
    product["dataset"]["license_approval"]["license"] = "MIT"
    product["dataset"]["license_approval"]["dataset_name"] = "other dataset"

    result = validate_deployed_demo_product_artifact(product)

    assert result["valid"] is False
    assert (
        "deployed_demo_artifact.dataset.license_approval.license must match dataset.license"
        in result["blockers"]
    )
    assert (
        "deployed_demo_artifact.dataset.license_approval.dataset_name must match dataset.name"
        in result["blockers"]
    )


def test_rejects_production_environment_and_production_claims():
    result = validate_product_e2e_evidence_bundle(
        _accepted_bundle(environment="production", production_or_live_bhs_claimed=True)
    )

    assert result["valid"] is False
    assert result["production_or_live_bhs_claimed"] is False
    assert (
        "bundle.environment must be local_demo, local_stack, local_non_mock, or approved_staging_demo; production is not accepted"
        in result["blockers"]
    )
    assert "bundle.production_or_live_bhs_claimed must not be true" in result["blockers"]
