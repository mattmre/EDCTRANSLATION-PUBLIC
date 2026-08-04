from __future__ import annotations

from pathlib import Path

from edc_translation.contracts import canonical_json_sha256, validate_payload
from edc_translation.jobs import FileTranslationJobRepository
from edc_translation.service import (
    get_evidence_bundle,
    get_translation_job_bundle,
    get_translation_job_status,
    list_translation_jobs,
    submit_text_job,
    validate_custody_payload,
)


def test_phase05_file_backed_job_bundle_evidence_survives_repository_reload(
    tmp_path: Path,
):
    repository = FileTranslationJobRepository(tmp_path / "jobs")

    submitted = submit_text_job(
        "The source bundle and custody evidence must survive reload.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="phase05-local",
        repository=repository,
    )
    job_id = submitted["job_id"]

    reloaded = FileTranslationJobRepository(tmp_path / "jobs")
    status = get_translation_job_status(job_id, repository=reloaded)
    bundle = get_translation_job_bundle(job_id, repository=reloaded)
    evidence = get_evidence_bundle(job_id, repository=reloaded)
    custody = validate_custody_payload(bundle)

    validate_payload(bundle, "translation-bundle-v1")
    assert status["status"] == "succeeded"
    assert status["translation_bundle_available"] is True
    assert status["metadata"]["persistence"] == "local_json_file"
    assert status["metadata"]["input_contract"] == "document-bundle-v1"
    assert status["metadata"]["output_contract"] == "translation-bundle-v1"

    assert bundle["schema_version"] == "translation-bundle-v1"
    assert bundle["document_id"] == status["document_id"]
    assert bundle["engine_provider"]["id"] == "deterministic_ci"
    assert bundle["translated_spans"][0]["translated_text"].endswith("[en->fr]")

    assert custody["valid"] is True
    assert custody["missing"] == []
    assert custody["translation_bundle_sha256"] == canonical_json_sha256(bundle)

    assert evidence["schema_version"] == "translation-evidence-bundle-v1"
    assert evidence["job_id"] == job_id
    assert evidence["status"] == "succeeded"
    assert evidence["source_bundle_sha256"] == bundle["source_bundle_sha256"]
    assert evidence["translation_bundle_sha256"] == canonical_json_sha256(bundle)
    assert evidence["custody_chain_head"] == bundle["custody_chain_head"]
    assert evidence["job_metadata"]["persistence"] == "local_json_file"
    assert {
        artifact["artifact_id"]
        for artifact in evidence["artifacts"]
        if isinstance(artifact, dict)
    } == {"source_document_bundle", "translation_bundle"}

    listed = list_translation_jobs(repository=reloaded)
    assert [job["job_id"] for job in listed] == [job_id]
    assert listed[0]["translation_bundle_available"] is True


def test_phase05_file_backed_failed_job_survives_reload_without_bundle(
    tmp_path: Path,
    monkeypatch,
):
    for name in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(name, raising=False)
    repository = FileTranslationJobRepository(tmp_path / "jobs")

    submitted = submit_text_job(
        "This requires an unavailable auto route.",
        source_language="en",
        target_language="fr",
        provider_id="auto",
        tenant_id="phase05-local",
        repository=repository,
    )
    reloaded = FileTranslationJobRepository(tmp_path / "jobs")
    status = get_translation_job_status(submitted["job_id"], repository=reloaded)
    evidence = get_evidence_bundle(submitted["job_id"], repository=reloaded)

    assert status["status"] == "failed"
    assert status["translation_bundle_available"] is False
    assert status["metadata"]["persistence"] == "local_json_file"
    assert status["error"]["code"] == "auto_route_unavailable"
    assert evidence["status"] == "failed"
    assert evidence["translation_bundle_sha256"] is None
    assert evidence["custody_chain_head"] is None
