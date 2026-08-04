from __future__ import annotations

import pytest

from edc_translation.provenance import (
    MODEL_CACHE_RECIPE_ARTIFACT_FIELDS,
    MODEL_CACHE_RECIPE_MANIFEST_FIELDS,
    MODEL_CACHE_RECIPE_PATCH_FIELDS,
    ProvenanceMissingError,
    model_cache_provenance_recipe_requirements,
    validate_model_provenance,
)


def _complete_provenance(**overrides):
    payload = {
        "slsa_provenance_uri": "https://models.example/slsa.intoto.jsonl",
        "intoto_attestation_sha256": "1" * 64,
        "sbom_sha256": "2" * 64,
        "weights_sha256": "3" * 64,
        "license": "Apache-2.0",
        "runtime_version": "4.6.1",
    }
    payload.update(overrides)
    return payload


def test_model_cache_recipe_requirements_are_structured_and_offline():
    requirements = model_cache_provenance_recipe_requirements()

    assert requirements["scope"] == "local_offline_evidence_contract"
    assert requirements["production_or_live_evidence_claimed"] is False
    assert requirements["manifest"]["required_fields"] == list(
        MODEL_CACHE_RECIPE_MANIFEST_FIELDS
    )
    assert requirements["manifest"]["artifact_required_fields"] == list(
        MODEL_CACHE_RECIPE_ARTIFACT_FIELDS
    )
    assert requirements["manifest"]["patch_required_fields"] == list(
        MODEL_CACHE_RECIPE_PATCH_FIELDS
    )


def test_model_cache_recipe_requirements_cover_phase22_evidence_categories():
    requirements = model_cache_provenance_recipe_requirements()

    assert requirements["checksums"]["field"] == "hash_sha256"
    assert requirements["license_chain"]["field"] == "license"
    assert "dry_run" in requirements["reproducibility_mode"]
    assert "reproduce" in requirements["reproducibility_mode"]
    assert "mutated_local" in requirements["patch_log"]["required_when"]
    assert "gitignore" in requirements["gitignore_cache_boundary"][
        "expectation"
    ]


def test_model_cache_recipe_requirements_list_bhs_100_blockers():
    blockers = model_cache_provenance_recipe_requirements()[
        "remaining_blockers_for_bhs_100"
    ]

    assert len(blockers) >= 4
    assert any("approved model cache manifest" in item for item in blockers)
    assert any("cache reproduction" in item for item in blockers)
    assert any("license chain" in item for item in blockers)
    assert any("no live or production" in item for item in blockers)


def test_current_provenance_validation_allows_local_unloaded_weights_only_when_configured():
    record = validate_model_provenance(
        _complete_provenance(weights_sha256="not_loaded"),
        allow_unloaded_weights=True,
    )

    assert record.weights_sha256 == "not_loaded"

    with pytest.raises(ProvenanceMissingError, match="weights_sha256"):
        validate_model_provenance(
            _complete_provenance(weights_sha256="not_loaded"),
            allow_unloaded_weights=False,
        )


def test_current_provenance_validation_keeps_supply_chain_strict_by_default():
    payload = _complete_provenance()
    payload.pop("sbom_sha256")

    with pytest.raises(ProvenanceMissingError, match="sbom_sha256"):
        validate_model_provenance(payload)

    relaxed = validate_model_provenance(payload, enforce_supply_chain=False)
    assert relaxed.sbom_sha256 == "unverified"
