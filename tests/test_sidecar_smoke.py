"""ET-C3: SIDECAR / EDCOMMANDER-class attach on shipped API paths."""

from __future__ import annotations

from edc_translation.sidecar_smoke import (
    run_document_bundle_sidecar_smoke,
    run_sidecar_smoke,
)


def test_text_job_sidecar_smoke_on_shipped_api() -> None:
    result = run_sidecar_smoke()
    assert result.ok is True, result.to_dict()
    assert result.health_status == 200
    assert result.job_id
    assert result.final_status in {"succeeded", "completed", "accepted"}


def test_document_bundle_sidecar_smoke_on_shipped_api() -> None:
    result = run_document_bundle_sidecar_smoke()
    assert result.ok is True, result.to_dict()
    assert result.health_status == 200
    assert any(s.get("has_translation_bundle") for s in result.steps)
