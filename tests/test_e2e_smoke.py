from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import scripts.smoke_pipeline as smoke_pipeline
from edc_translation.api import app
from edc_translation.service import translate_document_bundle
from scripts.smoke_pipeline import (
    FIXTURE_PRIMARY,
    _validate_translation_linkage,
    run_ceiling_smoke,
    run_floor_smoke,
)


def test_e2e_smoke_surface_boots():
    client = TestClient(app)

    ready = client.get("/readyz")
    engines = client.get("/api/v1/translation/engines")
    bhs = client.get("/api/v1/translation/bhs/evidence-status")

    assert ready.status_code == 200
    assert ready.json()["status"] == "healthy"
    assert engines.status_code == 200
    assert engines.json()["engines"]
    assert bhs.status_code == 200
    assert bhs.json()["bhs"]["kit"]["version"] == "3.7.1"


def test_release_smoke_imports_configured_product_surface():
    assert run_floor_smoke() == 0


def test_release_smoke_translates_document_bundle_through_cli():
    assert run_ceiling_smoke() == 0


def test_release_smoke_rejects_schema_valid_output_from_unrelated_document():
    source = json.loads(FIXTURE_PRIMARY.read_text(encoding="utf-8"))
    translated = translate_document_bundle(
        source,
        target_language="fr",
        provider_id="deterministic_ci",
    )
    translated["document_id"] = "unrelated-document"

    with pytest.raises(ValueError, match="document_id"):
        _validate_translation_linkage(source, translated)


def test_release_smoke_rejects_fabricated_span_content():
    source = json.loads(FIXTURE_PRIMARY.read_text(encoding="utf-8"))
    translated = translate_document_bundle(
        source,
        target_language="fr",
        provider_id="deterministic_ci",
    )
    translated["translated_spans"][0]["source_text"] = "not from the input"

    with pytest.raises(ValueError, match="source_text"):
        _validate_translation_linkage(source, translated)


def test_release_smoke_rejects_duplicate_output_span_ids():
    source = json.loads(FIXTURE_PRIMARY.read_text(encoding="utf-8"))
    translated = translate_document_bundle(
        source,
        target_language="fr",
        provider_id="deterministic_ci",
    )
    translated["translated_spans"].append(translated["translated_spans"][0].copy())

    with pytest.raises(ValueError, match="duplicate span ids"):
        _validate_translation_linkage(source, translated)


def test_release_smoke_rejects_ceiling_for_different_configured_module(
    monkeypatch,
    tmp_path,
):
    config = tmp_path / "smoke.config.json"
    config.write_text(
        json.dumps(
            {
                "language": "python",
                "production_module": "json",
                "production_exports": ["loads"],
                "ceiling_command": [
                    "{python}",
                    "-m",
                    "edc_translation.cli",
                    "translate",
                    "{fixture}",
                    "--out",
                    "{output}",
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(smoke_pipeline, "CONFIG_PATH", config)

    assert run_floor_smoke() == 0
    assert run_ceiling_smoke() == 1
