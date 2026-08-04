from __future__ import annotations

import json

from edc_translation.model_registry import (
    ModelBundleStatus,
    ModelRegistry,
    model_registry_swap_evidence,
)


def test_phase21_registry_evidence_records_candidate_active_and_blockers(tmp_path):
    model_dir = tmp_path / "ct2-candidate"
    model_dir.mkdir()
    (model_dir / "source.spm").write_text("", encoding="utf-8")
    (model_dir / "target.spm").write_text("", encoding="utf-8")
    (model_dir / "provenance.json").write_text(
        json.dumps(
            {
                "weights_sha256": "a" * 64,
                "license": "CC-BY-4.0",
                "runtime_version": "ctranslate2-local-test",
                "slsa_provenance_uri": "https://example.invalid/slsa.json",
                "intoto_attestation_sha256": "b" * 64,
                "sbom_sha256": "c" * 64,
            }
        ),
        encoding="utf-8",
    )

    registry = ModelRegistry()
    status = registry.validate_bundle(
        model_dir,
        model_id="ct2-candidate",
        engine_family="ctranslate2",
        vram_profile="gpu-16gb",
        cache_location="local-test-cache/ct2-candidate",
        quality_evidence_ref="local-test-quality-ref",
    )

    evidence = registry.model_swap_evidence(
        "ct2-candidate",
        active_model_id="ct2-candidate",
        rollback_model_id="ct2-previous",
    )

    assert status.valid is True
    assert status.approved is False
    assert status.lifecycle_state == "candidate"
    assert evidence.schema_version == "phase21-model-registry-swap-evidence-v1"
    assert evidence.candidate_model_id == "ct2-candidate"
    assert evidence.candidate_valid is True
    assert evidence.candidate_approved is False
    assert evidence.active_model_id == "ct2-candidate"
    assert evidence.active_matches_candidate is False
    assert evidence.rollback_model_id == "ct2-previous"
    assert evidence.rollback_available is False
    assert evidence.worker_refresh_expected is True
    assert evidence.worker_prewarm_expected is True
    assert evidence.provenance_fields == {
        "weights_sha256": "a" * 64,
        "license": "CC-BY-4.0",
        "runtime_version": "ctranslate2-local-test",
        "slsa_provenance_uri": "https://example.invalid/slsa.json",
        "intoto_attestation_sha256": "b" * 64,
        "sbom_sha256": "c" * 64,
    }
    assert evidence.validation_errors == []
    assert "candidate bundle validation status is recorded" in evidence.local_evidence
    assert "technical validation does not imply operator approval" in (
        evidence.local_evidence
    )
    assert "live production swap execution evidence is not attached" in (
        evidence.production_100_blockers
    )
    assert evidence.to_dict()["candidate_approved"] is False


def test_phase21_registry_evidence_marks_rollback_available_for_approved_status():
    candidate = ModelBundleStatus(
        model_id="model-new",
        path="/models/new",
        valid=True,
        approved=True,
        errors=[],
        lifecycle_state="approved",
        provenance={"license": "Apache-2.0", "weights_sha256": "d" * 64},
    )
    rollback = ModelBundleStatus(
        model_id="model-old",
        path="/models/old",
        valid=True,
        approved=True,
        errors=[],
        lifecycle_state="approved",
        provenance={"license": "Apache-2.0", "weights_sha256": "e" * 64},
    )

    evidence = model_registry_swap_evidence(
        candidate,
        active_model_id="model-old",
        rollback_status=rollback,
        worker_refresh_expected=False,
        worker_prewarm_expected=True,
    )

    assert evidence.active_matches_candidate is False
    assert evidence.rollback_model_id == "model-old"
    assert evidence.rollback_available is True
    assert evidence.worker_refresh_expected is False
    assert evidence.provenance_fields["license"] == "Apache-2.0"
    assert evidence.provenance_fields["runtime_version"] is None
