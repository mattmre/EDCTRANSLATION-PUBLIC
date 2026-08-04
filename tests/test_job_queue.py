from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from edc_translation.jobs import (
    IdempotencyConflictError,
    InMemoryTranslationJobRepository,
    LocalSynchronousWorkQueue,
    TranslationWorkItem,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "edc_contracts"


def _document_bundle() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def test_local_work_queue_runs_executor_and_persists_completed_job():
    repository = InMemoryTranslationJobRepository()
    queue = LocalSynchronousWorkQueue()
    document = _document_bundle()
    bundle = {
        "schema_version": "translation-bundle-v1",
        "document_id": document["document_id"],
    }

    job = queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            metadata={"persistence": "process_local_in_memory"},
        ),
        repository=repository,
        executor=lambda _work_item: bundle,
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )

    status = repository.get(job.job_id).status_payload()
    assert status["status"] == "succeeded"
    assert status["document_id"] == document["document_id"]
    assert status["translation_bundle_available"] is True
    assert status["metadata"]["persistence"] == "process_local_in_memory"
    assert repository.get(job.job_id).translation_bundle == bundle


def test_local_work_queue_maps_executor_failure_to_job_error():
    repository = InMemoryTranslationJobRepository()
    queue = LocalSynchronousWorkQueue()

    def fail(_work_item: TranslationWorkItem) -> dict[str, Any]:
        raise ValueError("boom")

    job = queue.submit(
        TranslationWorkItem(
            document_bundle=_document_bundle(),
            target_language="fr",
            provider_id="deterministic_ci",
        ),
        repository=repository,
        executor=fail,
        error_mapper=lambda exc: {"code": "mapped_failure", "message": str(exc)},
    )

    status = repository.get(job.job_id).status_payload()
    assert status["status"] == "failed"
    assert status["translation_bundle_available"] is False
    assert status["error"] == {"code": "mapped_failure", "message": "boom"}


def test_local_work_queue_same_idempotency_key_returns_same_job_id():
    repository = InMemoryTranslationJobRepository()
    queue = LocalSynchronousWorkQueue()
    document = _document_bundle()
    executions = {"count": 0}

    def execute(_work_item: TranslationWorkItem) -> dict[str, Any]:
        executions["count"] += 1
        return {
            "schema_version": "translation-bundle-v1",
            "document_id": document["document_id"],
        }

    first = queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="standalone",
            idempotency_key="local-retry-1",
        ),
        repository=repository,
        executor=execute,
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )
    second = queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="standalone",
            idempotency_key="local-retry-1",
        ),
        repository=repository,
        executor=execute,
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )

    assert first.job_id == second.job_id
    assert executions["count"] == 1
    assert len(repository.list()) == 1


def test_local_work_queue_idempotency_key_conflict_on_different_payload():
    repository = InMemoryTranslationJobRepository()
    queue = LocalSynchronousWorkQueue()
    document = _document_bundle()

    queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="standalone",
            idempotency_key="local-conflict-1",
        ),
        repository=repository,
        executor=lambda _w: {
            "schema_version": "translation-bundle-v1",
            "document_id": document["document_id"],
        },
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )

    with pytest.raises(IdempotencyConflictError):
        queue.submit(
            TranslationWorkItem(
                document_bundle=document,
                target_language="de",
                provider_id="deterministic_ci",
                tenant_id="standalone",
                idempotency_key="local-conflict-1",
            ),
            repository=repository,
            executor=lambda _w: {
                "schema_version": "translation-bundle-v1",
                "document_id": document["document_id"],
            },
            error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
        )


def test_local_work_queue_idempotency_is_tenant_scoped():
    repository = InMemoryTranslationJobRepository()
    queue = LocalSynchronousWorkQueue()
    document = _document_bundle()
    executions = {"count": 0}

    def execute(_work_item: TranslationWorkItem) -> dict[str, Any]:
        executions["count"] += 1
        return {
            "schema_version": "translation-bundle-v1",
            "document_id": document["document_id"],
        }

    first = queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="tenant-a",
            idempotency_key="shared-key",
        ),
        repository=repository,
        executor=execute,
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )
    second = queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="tenant-b",
            idempotency_key="shared-key",
        ),
        repository=repository,
        executor=execute,
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )

    assert first.job_id != second.job_id
    assert executions["count"] == 2


def test_local_work_queue_idempotency_conflicts_on_document_body_change():
    repository = InMemoryTranslationJobRepository()
    queue = LocalSynchronousWorkQueue()
    document = _document_bundle()
    other = json.loads(json.dumps(document))
    other["spans"][0] = dict(other["spans"][0])
    other["spans"][0]["text"] = "different body under same digests"
    # Keep client digests identical so residual span/page blindness would fail.
    other["source_file_sha256"] = document["source_file_sha256"]
    other["source_ocr_sha256"] = document["source_ocr_sha256"]

    queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="standalone",
            idempotency_key="body-conflict-1",
        ),
        repository=repository,
        executor=lambda _w: {
            "schema_version": "translation-bundle-v1",
            "document_id": document["document_id"],
        },
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )

    with pytest.raises(IdempotencyConflictError):
        queue.submit(
            TranslationWorkItem(
                document_bundle=other,
                target_language="fr",
                provider_id="deterministic_ci",
                tenant_id="standalone",
                idempotency_key="body-conflict-1",
            ),
            repository=repository,
            executor=lambda _w: {
                "schema_version": "translation-bundle-v1",
                "document_id": document["document_id"],
            },
            error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
        )


def test_local_work_queue_idempotency_conflicts_on_pages_or_certified():
    repository = InMemoryTranslationJobRepository()
    queue = LocalSynchronousWorkQueue()
    document = _document_bundle()
    pages_changed = json.loads(json.dumps(document))
    pages_changed["pages"][0] = dict(pages_changed["pages"][0])
    pages_changed["pages"][0]["text"] = pages_changed["pages"][0]["text"] + " X"

    def _exec(_w: TranslationWorkItem) -> dict[str, Any]:
        return {
            "schema_version": "translation-bundle-v1",
            "document_id": document["document_id"],
        }

    queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="standalone",
            idempotency_key="pages-cert-1",
        ),
        repository=repository,
        executor=_exec,
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )
    with pytest.raises(IdempotencyConflictError):
        queue.submit(
            TranslationWorkItem(
                document_bundle=pages_changed,
                target_language="fr",
                provider_id="deterministic_ci",
                tenant_id="standalone",
                idempotency_key="pages-cert-1",
            ),
            repository=repository,
            executor=_exec,
            error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
        )

    repository2 = InMemoryTranslationJobRepository()
    queue2 = LocalSynchronousWorkQueue()
    queue2.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="standalone",
            idempotency_key="cert-1",
            certified=False,
        ),
        repository=repository2,
        executor=_exec,
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )
    with pytest.raises(IdempotencyConflictError):
        queue2.submit(
            TranslationWorkItem(
                document_bundle=document,
                target_language="fr",
                provider_id="deterministic_ci",
                tenant_id="standalone",
                idempotency_key="cert-1",
                certified=True,
            ),
            repository=repository2,
            executor=_exec,
            error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
        )


def test_inmemory_job_terminal_cas_force_fail_vs_success():
    repository = InMemoryTranslationJobRepository()
    job = repository.create(
        document_id="doc-1",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    repository.mark_running(job.job_id)
    bundle = {
        "schema_version": "translation-bundle-v1",
        "document_id": "doc-1",
    }
    fail_err = {"code": "operator_force_fail", "message": "stop"}

    failed = repository.mark_failed(job.job_id, error=fail_err)
    after_success = repository.mark_succeeded(
        job.job_id, translation_bundle=bundle
    )
    assert failed.status == "failed"
    assert after_success.status == "failed"
    assert after_success.error == fail_err
    assert after_success.translation_bundle is None

    job2 = repository.create(
        document_id="doc-2",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    repository.mark_running(job2.job_id)
    succeeded = repository.mark_succeeded(job2.job_id, translation_bundle=bundle)
    after_fail = repository.mark_failed(job2.job_id, error=fail_err)
    assert succeeded.status == "succeeded"
    assert after_fail.status == "succeeded"
    assert after_fail.error is None
    assert after_fail.translation_bundle == bundle


def test_file_job_terminal_cas_force_fail_vs_success(tmp_path: Path):
    from edc_translation.jobs import FileTranslationJobRepository

    repository = FileTranslationJobRepository(tmp_path / "jobs")
    job = repository.create(
        document_id="doc-1",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    repository.mark_running(job.job_id)
    bundle = {
        "schema_version": "translation-bundle-v1",
        "document_id": "doc-1",
    }
    fail_err = {"code": "operator_force_fail", "message": "stop"}

    repository.mark_failed(job.job_id, error=fail_err)
    after_success = repository.mark_succeeded(job.job_id, translation_bundle=bundle)
    assert after_success.status == "failed"
    assert after_success.error == fail_err
    assert after_success.translation_bundle is None

    # Reload from disk — sticky terminal must persist.
    reloaded = FileTranslationJobRepository(tmp_path / "jobs")
    disk = reloaded.get(job.job_id)
    assert disk.status == "failed"
    assert disk.error == fail_err

    job2 = repository.create(
        document_id="doc-2",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    repository.mark_running(job2.job_id)
    repository.mark_succeeded(job2.job_id, translation_bundle=bundle)
    after_fail = repository.mark_failed(job2.job_id, error=fail_err)
    assert after_fail.status == "succeeded"
    assert after_fail.translation_bundle == bundle


def test_inmemory_mark_running_does_not_revive_terminal():
    repository = InMemoryTranslationJobRepository()
    job = repository.create(
        document_id="doc-1",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    fail_err = {"code": "operator_force_fail", "message": "stop"}
    failed = repository.mark_failed(job.job_id, error=fail_err)
    revived = repository.mark_running(job.job_id)
    assert failed.status == "failed"
    assert revived.status == "failed"
    assert revived.error == fail_err
    after = repository.mark_succeeded(
        job.job_id,
        translation_bundle={
            "schema_version": "translation-bundle-v1",
            "document_id": "doc-1",
        },
    )
    assert after.status == "failed"
    assert after.translation_bundle is None

    job2 = repository.create(
        document_id="doc-2",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    bundle = {
        "schema_version": "translation-bundle-v1",
        "document_id": "doc-2",
    }
    repository.mark_running(job2.job_id)
    repository.mark_succeeded(job2.job_id, translation_bundle=bundle)
    revived_ok = repository.mark_running(job2.job_id)
    assert revived_ok.status == "succeeded"
    assert revived_ok.translation_bundle == bundle


def test_file_mark_running_does_not_revive_terminal(tmp_path: Path):
    from edc_translation.jobs import FileTranslationJobRepository

    repository = FileTranslationJobRepository(tmp_path / "jobs")
    job = repository.create(
        document_id="doc-1",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    fail_err = {"code": "operator_force_fail", "message": "stop"}
    repository.mark_failed(job.job_id, error=fail_err)
    revived = repository.mark_running(job.job_id)
    assert revived.status == "failed"
    assert revived.error == fail_err
    reloaded = FileTranslationJobRepository(tmp_path / "jobs").get(job.job_id)
    assert reloaded.status == "failed"


def test_local_queue_skips_executor_when_force_fail_before_mark_running():
    """force_fail between create and mark_running must not revive the job."""

    repository = InMemoryTranslationJobRepository()
    queue = LocalSynchronousWorkQueue()
    document = _document_bundle()
    executed: list[str] = []

    orig_create = repository.create

    def create_then_force_fail(**kwargs: Any):
        job = orig_create(**kwargs)
        repository.mark_failed(
            job.job_id,
            error={"code": "operator_force_fail", "message": "stop"},
        )
        return job

    repository.create = create_then_force_fail  # type: ignore[method-assign]

    def exec_should_not_run(_work_item: TranslationWorkItem) -> dict[str, Any]:
        executed.append("ran")
        return {
            "schema_version": "translation-bundle-v1",
            "document_id": document["document_id"],
        }

    job = queue.submit(
        TranslationWorkItem(
            document_bundle=document,
            target_language="fr",
            provider_id="deterministic_ci",
        ),
        repository=repository,
        executor=exec_should_not_run,
        error_mapper=lambda exc: {"code": "unexpected", "message": str(exc)},
    )
    assert job.status == "failed"
    assert job.error == {"code": "operator_force_fail", "message": "stop"}
    assert executed == []
    assert repository.get(job.job_id).status == "failed"


def test_mark_job_running_sql_refuses_terminal_statuses():
    from edc_translation.postgres_backend import MARK_JOB_RUNNING_SQL

    assert "status NOT IN ('succeeded', 'failed')" in MARK_JOB_RUNNING_SQL
