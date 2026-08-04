"""Public job/worker error sanitization (no host path leak).

Covers ARCH-AEP ERROR-JOB-WORKER-RAW-STR-EXC-PATH / c05-a05-error-san:
catch-all job.error must not embed absolute filesystem paths from str(exc).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from edc_translation.errors import (
    PUBLIC_OS_ERROR_MESSAGE,
    PUBLIC_TEXT_FILE_BATCH_FAILED_MESSAGE,
    PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE,
    PUBLIC_TRANSLATION_WORKER_FAILED_MESSAGE,
    TRANSLATION_JOB_FAILED,
    TRANSLATION_WORKER_FAILED,
    contains_filesystem_path,
    public_exception_message,
    public_job_error,
    redact_filesystem_paths,
)
from edc_translation.jobs import (
    InMemoryTranslationJobRepository,
    LocalSynchronousWorkQueue,
    TranslationWorkItem,
)
from edc_translation.service import _translation_job_error, submit_document_bundle_job
from edc_translation.text_batch import TextFileBatchRepository, submit_text_file_batch_job
from edc_translation.worker import TranslationWorker

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "edc_contracts"
SECRET_PATH = "/secret/host/path/model.bin"


def _document_bundle() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _governed_work_item(*, job_id: str = "trjob_path_san") -> TranslationWorkItem:
    from edc_translation.governance import (
        GlossaryRepository,
        InstructionSetRepository,
        TenantPolicyRepository,
        resolve_governance_snapshot,
    )

    policies = TenantPolicyRepository()
    instructions = InstructionSetRepository()
    glossaries = GlossaryRepository()
    snapshot = resolve_governance_snapshot(
        tenant_id="standalone",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    return TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id=job_id,
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="standalone",
        instruction_set_id=str(snapshot.instruction_set["instruction_set_id"]),
        governance_snapshot=snapshot.to_dict(),
    )


def test_redact_filesystem_paths_replaces_absolute_tokens() -> None:
    raw = f"missing artifact at {SECRET_PATH} and also C:\\Secret\\cache\\x"
    redacted = redact_filesystem_paths(raw)
    assert SECRET_PATH not in redacted
    assert "C:\\Secret\\cache\\x" not in redacted
    assert "[path]" in redacted
    assert contains_filesystem_path(raw) is True
    assert contains_filesystem_path(redacted) is False


def test_public_exception_message_never_passes_oserror_paths() -> None:
    exc = FileNotFoundError(2, "No such file or directory", SECRET_PATH)
    message = public_exception_message(
        exc, generic_message=PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE
    )
    assert message == PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE
    assert SECRET_PATH not in message
    assert "/secret" not in message


def test_public_exception_message_keeps_catalog_valueerror() -> None:
    exc = ValueError("provider family blocked by tenant policy: llm_cloud")
    message = public_exception_message(
        exc, generic_message=PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE
    )
    assert message == "provider family blocked by tenant policy: llm_cloud"


def test_public_exception_message_generic_for_runtime_error() -> None:
    exc = RuntimeError(f"boom at {SECRET_PATH}")
    message = public_exception_message(
        exc, generic_message=PUBLIC_TRANSLATION_WORKER_FAILED_MESSAGE
    )
    assert message == PUBLIC_TRANSLATION_WORKER_FAILED_MESSAGE
    assert SECRET_PATH not in message


def test_public_exception_message_redacts_path_bearing_valueerror() -> None:
    exc = ValueError(f"refusing to write through symlink path: {SECRET_PATH}")
    message = public_exception_message(
        exc, generic_message=PUBLIC_TEXT_FILE_BATCH_FAILED_MESSAGE
    )
    assert SECRET_PATH not in message
    assert "/secret" not in message


def test_public_exception_message_honors_public_message_attr() -> None:
    class CatalogError(ValueError):
        public_message = "idempotency key is already bound to a different request"

        def __init__(self) -> None:
            super().__init__(self.public_message)

    message = public_exception_message(
        CatalogError(), generic_message=PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE
    )
    assert message == "idempotency key is already bound to a different request"


def test_translation_job_error_mapper_strips_path_from_oserror() -> None:
    exc = FileNotFoundError(2, "No such file or directory", SECRET_PATH)
    payload = _translation_job_error(exc)
    assert payload["code"] == TRANSLATION_JOB_FAILED
    assert payload["message"] == PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE
    assert SECRET_PATH not in json.dumps(payload)
    assert payload.get("details", {}).get("error_type") == "FileNotFoundError"


def test_local_queue_status_payload_hides_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = InMemoryTranslationJobRepository()

    def boom(_work_item: TranslationWorkItem) -> dict[str, Any]:
        raise FileNotFoundError(2, "No such file or directory", SECRET_PATH)

    monkeypatch.setattr(
        "edc_translation.service._execute_translation_work_item",
        boom,
    )
    job = submit_document_bundle_job(
        _document_bundle(),
        target_language="fr",
        provider_id="deterministic_ci",
        repository=repository,
        work_queue=LocalSynchronousWorkQueue(),
    )
    body = json.dumps(job)
    assert job["status"] == "failed"
    assert job["error"]["code"] == TRANSLATION_JOB_FAILED
    assert SECRET_PATH not in body
    assert "/secret/host/path" not in body


def test_worker_failure_hides_path_in_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    item = _governed_work_item()

    def boom(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise FileNotFoundError(2, "No such file or directory", SECRET_PATH)

    monkeypatch.setattr("edc_translation.worker.translate_document_bundle", boom)
    result = TranslationWorker().process(item)
    assert result.status == "failed"
    assert result.error is not None
    assert result.error["code"] == TRANSLATION_WORKER_FAILED
    assert result.error["message"] == PUBLIC_TRANSLATION_WORKER_FAILED_MESSAGE
    assert SECRET_PATH not in json.dumps(result.error)
    assert result.error.get("details", {}).get("error_type") == "FileNotFoundError"


def test_text_file_batch_failed_status_hides_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "input"
    output = tmp_path / "output"
    source.mkdir()
    (source / "english.txt").write_text("Hello world.", encoding="utf-8")
    repository = TextFileBatchRepository()

    def boom(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise FileNotFoundError(2, "No such file or directory", SECRET_PATH)

    # Local import inside _run_text_file_batch; patch the service symbol.
    monkeypatch.setattr(
        "edc_translation.service.translate_document_bundle",
        boom,
    )
    job = submit_text_file_batch_job(
        source_path=source,
        output_dir=output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        repository=repository,
        run_async=False,
        continue_on_error=True,
    )
    body = json.dumps(job)
    assert SECRET_PATH not in body
    assert "/secret/host/path" not in body
    stored = repository.get(job["job_id"]).to_dict()
    stored_body = json.dumps(stored)
    assert SECRET_PATH not in stored_body
    # Per-file failure still records explicit path fields, not exception path.
    failed = [f for f in stored.get("files", []) if f.get("status") == "failed"]
    assert failed
    assert SECRET_PATH not in str(failed[0].get("error", ""))
    assert failed[0].get("error_type") == "FileNotFoundError"
    for entry in stored.get("logs", []):
        assert SECRET_PATH not in str(entry.get("message", ""))


def test_public_job_error_oserror_uses_generic_constant() -> None:
    payload = public_job_error(
        OSError(13, "Permission denied", SECRET_PATH),
        code="x",
        generic_message=PUBLIC_OS_ERROR_MESSAGE,
        use_structured=False,
    )
    assert payload["message"] == PUBLIC_OS_ERROR_MESSAGE
    assert SECRET_PATH not in json.dumps(payload)
