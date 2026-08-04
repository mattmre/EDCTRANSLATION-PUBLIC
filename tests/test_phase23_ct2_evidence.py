from __future__ import annotations

import json

from edc_translation.ct2_evidence import (
    CT2_MODEL_DIR_ENV_VARS,
    CT2_REQUIRED_FILES,
    CT2_REQUIRED_PROVENANCE_FIELDS,
    CT2_REQUIRED_REGISTRY_BINDING_FIELDS,
    ct2_model_directory_evidence_requirements,
    validate_ct2_model_directory_evidence,
)


def _complete_provenance(**overrides):
    payload = {
        "weights_sha256": "1" * 64,
        "license": "Apache-2.0",
        "runtime_version": "ctranslate2-local-test",
        "slsa_provenance_uri": "https://models.example/slsa.intoto.jsonl",
        "intoto_attestation_sha256": "2" * 64,
        "sbom_sha256": "3" * 64,
    }
    payload.update(overrides)
    return payload


def _complete_registry_binding(**overrides):
    payload = {
        "model_id": "madlad-local-test",
        "engine_id": "local_ct2_madlad",
        "engine_family": "ct2_nmt",
        "cache_location": "local-test-cache/madlad-local-test",
        "quality_evidence_ref": "local-test-quality-ref",
    }
    payload.update(overrides)
    return payload


def _write_minimal_model_dir(path, *, provenance=None):
    path.mkdir()
    for filename in CT2_REQUIRED_FILES:
        if filename == "provenance.json":
            continue
        (path / filename).write_text(filename, encoding="utf-8")
    (path / "provenance.json").write_text(
        json.dumps(provenance or _complete_provenance()),
        encoding="utf-8",
    )


def test_ct2_evidence_requirements_are_structured_and_offline():
    requirements = ct2_model_directory_evidence_requirements()

    assert (
        requirements["scope"]
        == "local_offline_ct2_model_directory_evidence_contract"
    )
    assert requirements["production_or_live_evidence_claimed"] is False
    assert requirements["required_files"] == list(CT2_REQUIRED_FILES)
    assert requirements["env_vars"] == dict(CT2_MODEL_DIR_ENV_VARS)
    assert requirements["provenance"]["required_fields"] == list(
        CT2_REQUIRED_PROVENANCE_FIELDS
    )
    assert requirements["model_registry_binding"]["required_fields"] == list(
        CT2_REQUIRED_REGISTRY_BINDING_FIELDS
    )
    assert (
        requirements["runtime_load_acceptance_packet"]["artifact_type"]
        == "phase23_ct2_model_directory_runtime_acceptance_packet"
    )
    assert (
        requirements["runtime_load_acceptance_packet"][
            "requires_command_transcripts_and_digests"
        ]
        is True
    )
    assert (
        requirements["runtime_load_acceptance_packet"]["helper_claims_bhs_100"]
        is False
    )


def test_ct2_evidence_requirements_cover_fail_closed_license_and_blockers():
    requirements = ct2_model_directory_evidence_requirements()

    assert any(
        "model.bin and config.json" in item
        for item in requirements["fail_closed_checks"]
    )
    assert any(
        "non-commercial licenses" in item
        for item in requirements["fail_closed_checks"]
    )
    assert any(
        "placeholder provenance" in item
        for item in requirements["fail_closed_checks"]
    )
    assert any(
        "secret-like provenance" in item
        for item in requirements["fail_closed_checks"]
    )
    assert (
        requirements["license_policy"][
            "non_commercial_allowed_for_production_approval"
        ]
        is False
    )
    blockers = requirements["remaining_blockers_for_bhs_100"]
    assert any("no approved CT2 model directory" in item for item in blockers)
    assert any("runtime/load acceptance packet" in item for item in blockers)
    assert any("no production deployment evidence" in item for item in blockers)
    assert any("non-commercial model licenses" in item for item in blockers)


def test_valid_ct2_model_directory_shape_passes_without_loading_ct2(tmp_path):
    model_dir = tmp_path / "madlad"
    _write_minimal_model_dir(model_dir)

    evidence = validate_ct2_model_directory_evidence(
        model_dir,
        engine_id="local_ct2_madlad",
        registry_binding=_complete_registry_binding(),
    )

    assert evidence.valid_local_shape is True
    assert evidence.production_or_live_evidence_claimed is False
    assert evidence.present_files == list(CT2_REQUIRED_FILES)
    assert evidence.missing_files == []
    assert evidence.provenance_fields["weights_sha256"] == "1" * 64
    assert evidence.registry_binding_fields["engine_family"] == "ct2_nmt"
    assert evidence.license_policy["production_approval_blocked"] is False
    assert evidence.fail_closed_errors == []
    assert evidence.to_dict()["schema_version"].startswith("phase23-ct2")


def test_missing_files_and_registry_binding_fail_closed(tmp_path):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    (model_dir / "source.spm").write_text("source", encoding="utf-8")

    evidence = validate_ct2_model_directory_evidence(
        model_dir,
        engine_id="local_ct2_opus",
    )

    assert evidence.valid_local_shape is False
    assert "model.bin" in evidence.missing_files
    assert "config.json" in evidence.missing_files
    assert "target.spm" in evidence.missing_files
    assert "provenance.json" in evidence.missing_files
    assert any("missing registry binding field: model_id" == item for item in evidence.fail_closed_errors)
    assert any("missing provenance field: weights_sha256" == item for item in evidence.fail_closed_errors)


def test_incomplete_or_bad_provenance_fails_closed(tmp_path):
    model_dir = tmp_path / "bad-provenance"
    _write_minimal_model_dir(
        model_dir,
        provenance=_complete_provenance(
            weights_sha256="not_loaded",
            sbom_sha256="",
        ),
    )

    evidence = validate_ct2_model_directory_evidence(
        model_dir,
        engine_id="local_ct2_madlad",
        registry_binding=_complete_registry_binding(),
    )

    assert evidence.valid_local_shape is False
    assert any("missing provenance field: sbom_sha256" == item for item in evidence.fail_closed_errors)
    assert any(
        "weights_sha256" in item and "SHA-256" in item
        for item in evidence.fail_closed_errors
    )


def test_placeholders_and_secret_like_metadata_fail_closed(tmp_path):
    model_dir = tmp_path / "placeholder-provenance"
    _write_minimal_model_dir(
        model_dir,
        provenance=_complete_provenance(
            runtime_version="TBD",
            api_key="redacted",
            notes="token=abc123",
        ),
    )

    evidence = validate_ct2_model_directory_evidence(
        model_dir,
        engine_id="local_ct2_madlad",
        registry_binding=_complete_registry_binding(
            quality_evidence_ref="<quality-ref>",
            password="redacted",
        ),
    )

    assert evidence.valid_local_shape is False
    assert any("runtime_version must not contain placeholder" in item for item in evidence.fail_closed_errors)
    assert any("api_key must not contain secret-like keys" in item for item in evidence.fail_closed_errors)
    assert any("notes must not contain secret-like values" in item for item in evidence.fail_closed_errors)
    assert any("quality_evidence_ref must not contain placeholder" in item for item in evidence.fail_closed_errors)
    assert any("password must not contain secret-like keys" in item for item in evidence.fail_closed_errors)


def test_non_commercial_license_blocks_production_approval(tmp_path):
    model_dir = tmp_path / "nllb"
    _write_minimal_model_dir(
        model_dir,
        provenance=_complete_provenance(license="CC-BY-NC-4.0"),
    )

    evidence = validate_ct2_model_directory_evidence(
        model_dir,
        engine_id="local_ct2_nllb",
        registry_binding=_complete_registry_binding(
            model_id="nllb-local-test",
            engine_id="local_ct2_nllb",
        ),
    )

    assert evidence.valid_local_shape is False
    assert evidence.license_policy["non_commercial"] is True
    assert evidence.license_policy["local_evidence_allowed"] is True
    assert evidence.license_policy["production_approval_blocked"] is True
    assert any(
        "non-commercial license blocks production approval" in item
        for item in evidence.fail_closed_errors
    )
