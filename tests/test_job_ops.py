"""Tests for job ops helpers and shipped worker/API priority/resume paths."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from edc_translation.api import app
from edc_translation.job_ops import (
    assess_hang,
    clamp_priority,
    hang_error,
    priority_from_metadata,
    resource_pressure_event,
)
from edc_translation.jobs import InMemoryTranslationJobRepository
from edc_translation.service import (
    apply_job_correction,
    assess_job_hang,
    get_job_consumption,
    request_job_resume,
    set_job_priority,
)
from edc_translation.worker import LocalWorkQueue, TranslationWorker
from tests.test_worker import _governed_work_item


def test_clamp_priority_scale() -> None:
    assert clamp_priority(1) == 1
    assert clamp_priority(100) == 100
    assert clamp_priority(None) == 50
    with pytest.raises(ValueError):
        clamp_priority(0)
    with pytest.raises(ValueError):
        clamp_priority(101)
    # Non-finite / non-int types must be ValueError, never OverflowError (c14-a12).
    for bad in (float("inf"), float("-inf"), float("nan"), 1.5, True, False):
        with pytest.raises(ValueError, match="priority must be an integer"):
            clamp_priority(bad)


def test_local_queue_claims_higher_priority_first() -> None:
    low = _governed_work_item(job_id="trjob_prio_low")
    high = _governed_work_item(job_id="trjob_prio_high")
    object.__setattr__(low, "metadata", {**low.metadata, "priority": 10})
    object.__setattr__(high, "metadata", {**high.metadata, "priority": 90})
    queue = LocalWorkQueue([low, high])
    first = queue.poll()
    second = queue.poll()
    assert first is not None and second is not None
    assert first.item.resolved_job_id == "trjob_prio_high"
    assert second.item.resolved_job_id == "trjob_prio_low"


def test_worker_result_includes_consumption_stats() -> None:
    item = _governed_work_item(job_id="trjob_stats")
    object.__setattr__(item, "metadata", {**item.metadata, "priority": 75})
    result = TranslationWorker().process(item)
    assert result.status == "succeeded"
    assert "consumption" in result.metadata
    assert result.metadata["consumption"]["job_id"] == "trjob_stats"
    assert result.metadata["consumption"]["priority"] == 75


def test_hang_assessment_and_error() -> None:
    now = datetime.now(UTC)
    ok = assess_hang(
        last_progress_at=now - timedelta(seconds=10),
        now=now,
        window_seconds=60,
    )
    assert ok.hanging is False
    hung = assess_hang(
        last_progress_at=now - timedelta(seconds=120),
        now=now,
        window_seconds=60,
    )
    assert hung.hanging is True
    err = hang_error(job_id="j1", age_seconds=120, window_seconds=60)
    assert err["code"] == "job_hang_detected"
    assert err["retryable"] is True
    # Non-finite / bool windows must fail closed (never silent hanging=False).
    for bad in (float("inf"), float("-inf"), float("nan"), True, False, "60", None):
        with pytest.raises(ValueError, match="window_seconds must be a positive finite"):
            assess_hang(last_progress_at=now, now=now, window_seconds=bad)  # type: ignore[arg-type]


def test_service_priority_resume_correction_consumption() -> None:
    repo = InMemoryTranslationJobRepository()
    job = repo.create(
        document_id="doc-1",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone", "priority": 40},
    )
    payload = set_job_priority(
        job.job_id, 88, actor="ops-a", repository=repo, tenant_id="standalone"
    )
    assert payload["metadata"]["priority"] == 88
    assert payload["metadata"]["operator_actions"][-1]["action"] == "set_priority"

    resumed = request_job_resume(
        job.job_id,
        actor="ops-a",
        checkpoint={"completed_count": 3},
        reason="operator kill mid-job",
        repository=repo,
        tenant_id="standalone",
    )
    assert resumed["resume"]["requested"] is True
    assert resumed["metadata"]["checkpoint"]["completed_count"] == 3

    corrected = apply_job_correction(
        job.job_id,
        action="requeue",
        actor="ops-a",
        reason="fixed model path",
        repository=repo,
        tenant_id="standalone",
    )
    assert corrected["metadata"]["last_correction"]["action"] == "correct:requeue"

    hang = assess_job_hang(
        job.job_id, window_seconds=0.001, repository=repo, tenant_id="standalone"
    )
    assert hang["job_id"] == job.job_id
    assert "hanging" in hang

    consumption = get_job_consumption(
        job.job_id, repository=repo, tenant_id="standalone"
    )
    assert consumption["consumption"]["tenant_id"] == "standalone"


def test_api_job_ops_priority_and_resume() -> None:
    client = TestClient(app)
    # create via text job
    created = client.post(
        "/api/v1/translation/jobs/text",
        json={
            "text": "priority path",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert created.status_code == 202
    job_id = created.json()["job"]["job_id"]

    pr = client.post(
        f"/api/v1/translation/jobs/{job_id}/priority",
        json={"priority": 91},
    )
    assert pr.status_code == 200
    assert pr.json()["job"]["metadata"]["priority"] == 91

    rs = client.post(
        f"/api/v1/translation/jobs/{job_id}/resume",
        json={"checkpoint": {"completed_count": 1}, "reason": "retry after kill"},
    )
    assert rs.status_code == 200
    assert rs.json()["resume"]["requested"] is True

    co = client.get(f"/api/v1/translation/jobs/{job_id}/consumption")
    assert co.status_code == 200
    assert "consumption" in co.json()

    hg = client.get(f"/api/v1/translation/jobs/{job_id}/hang")
    assert hg.status_code == 200
    assert "hanging" in hg.json()

    cr = client.post(
        f"/api/v1/translation/jobs/{job_id}/correct",
        json={"action": "retry", "reason": "transient provider blip"},
    )
    assert cr.status_code == 200


def test_resource_pressure_event_shape() -> None:
    event = resource_pressure_event(
        kind="memory",
        severity="warning",
        message="approaching limit",
        details={"used_mb": 700},
    )
    assert event["type"] == "resource_pressure"
    assert event["kind"] == "memory"


def test_priority_from_metadata_default() -> None:
    assert priority_from_metadata({}) == 50
    assert priority_from_metadata({"priority": 12}) == 12


def test_force_fail_does_not_stamp_correction_on_sticky_succeeded() -> None:
    """force_fail after succeed must not write last_correction force_fail (audit integrity)."""

    from edc_translation.jobs import InMemoryTranslationJobRepository

    repo = InMemoryTranslationJobRepository()
    job = repo.create(
        document_id="doc-sticky",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone"},
    )
    repo.mark_running(job.job_id)
    repo.mark_succeeded(
        job.job_id,
        translation_bundle={
            "schema_version": "translation-bundle-v1",
            "document_id": "doc-sticky",
        },
    )
    payload = apply_job_correction(
        job.job_id,
        action="force_fail",
        actor="ops-a",
        reason="too late",
        repository=repo,
        tenant_id="standalone",
    )
    assert payload["status"] == "succeeded"
    reloaded = repo.get(job.job_id)
    assert reloaded.status == "succeeded"
    assert "last_correction" not in (reloaded.metadata or {})
    assert not (reloaded.metadata or {}).get("operator_actions")


def test_force_fail_records_correction_when_fail_wins() -> None:
    from edc_translation.jobs import InMemoryTranslationJobRepository

    repo = InMemoryTranslationJobRepository()
    job = repo.create(
        document_id="doc-fail",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone"},
    )
    repo.mark_running(job.job_id)
    payload = apply_job_correction(
        job.job_id,
        action="force_fail",
        actor="ops-a",
        reason="abort",
        repository=repo,
        tenant_id="standalone",
    )
    assert payload["status"] == "failed"
    reloaded = repo.get(job.job_id)
    assert reloaded.status == "failed"
    assert reloaded.metadata["last_correction"]["action"] == "correct:force_fail"
    assert reloaded.error == {
        "code": "operator_force_fail",
        "message": "abort",
        "retryable": False,
    }


def test_resume_rejects_unknown_checkpoint_fields() -> None:
    """Client-supplied resume checkpoint must honor the same allowlist as extract."""

    repo = InMemoryTranslationJobRepository()
    job = repo.create(
        document_id="doc-cp",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone"},
    )
    with pytest.raises(ValueError, match="unsupported fields"):
        request_job_resume(
            job.job_id,
            actor="ops-a",
            checkpoint={"completed_count": 1, "evil_key": True},
            repository=repo,
            tenant_id="standalone",
        )
    assert "checkpoint" not in (repo.get(job.job_id).metadata or {})


def test_correction_details_and_history_are_bounded() -> None:
    from edc_translation.job_ops import (
        MAX_CORRECTION_DETAILS_BYTES,
        MAX_OPERATOR_ACTIONS,
        build_correction_metadata,
    )

    with pytest.raises(ValueError, match="details exceed"):
        build_correction_metadata(
            prior_metadata={"tenant_id": "standalone"},
            action="retry",
            actor="ops-a",
            reason="pad",
            details={"blob": "x" * (MAX_CORRECTION_DETAILS_BYTES + 64)},
        )

    meta: dict = {"tenant_id": "standalone"}
    for index in range(MAX_OPERATOR_ACTIONS + 12):
        meta = build_correction_metadata(
            prior_metadata=meta,
            action="retry",
            actor="ops-a",
            reason=f"r{index}",
            details={"i": index},
        )
    assert len(meta["operator_actions"]) == MAX_OPERATOR_ACTIONS
    assert meta["operator_actions"][0]["reason"] == "r12"
    assert meta["operator_actions"][-1]["reason"] == f"r{MAX_OPERATOR_ACTIONS + 11}"


def test_checkpoint_values_and_resume_reason_are_bounded() -> None:
    """Residual of c11 allowlist: note/reason/scope must not re-inflate metadata."""

    from edc_translation.job_ops import (
        MAX_CHECKPOINT_NOTE_CHARS,
        MAX_CORRECTION_REASON_CHARS,
        MAX_PRIORITY_SCOPE_CHARS,
        build_priority_metadata,
        build_resume_metadata,
        normalize_checkpoint,
    )

    with pytest.raises(ValueError, match="checkpoint.note"):
        normalize_checkpoint({"note": "N" * (MAX_CHECKPOINT_NOTE_CHARS + 1)})
    with pytest.raises(ValueError, match="segment_index"):
        normalize_checkpoint({"segment_index": "1"})
    with pytest.raises(ValueError, match="completed_count"):
        normalize_checkpoint({"completed_count": -1})
    with pytest.raises(ValueError, match="span_cursor"):
        normalize_checkpoint({"span_cursor": {"nested": True}})
    ok = normalize_checkpoint(
        {"completed_count": 3, "segment_index": 0, "note": "retry here"}
    )
    assert ok == {
        "completed_count": 3,
        "segment_index": 0,
        "note": "retry here",
    }

    with pytest.raises(ValueError, match="resume reason"):
        build_resume_metadata(
            prior_metadata={"tenant_id": "standalone"},
            checkpoint={"completed_count": 1},
            actor="ops-a",
            reason="R" * (MAX_CORRECTION_REASON_CHARS + 8),
        )
    with pytest.raises(ValueError, match="priority scope"):
        build_priority_metadata(
            prior_metadata={"tenant_id": "standalone"},
            priority=40,
            actor="ops-a",
            scope="S" * (MAX_PRIORITY_SCOPE_CHARS + 1),
        )

    repo = InMemoryTranslationJobRepository()
    job = repo.create(
        document_id="doc-cp-bounds",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone"},
    )
    with pytest.raises(ValueError, match="checkpoint.note"):
        request_job_resume(
            job.job_id,
            actor="ops-a",
            checkpoint={"note": "Z" * (MAX_CHECKPOINT_NOTE_CHARS + 64)},
            repository=repo,
            tenant_id="standalone",
        )
    assert "checkpoint" not in (repo.get(job.job_id).metadata or {})


def test_list_jobs_strips_operator_action_history() -> None:
    """GET/list must not rehydrate unbounded operator_actions (list DoS residual)."""

    from edc_translation.service import list_translation_jobs

    repo = InMemoryTranslationJobRepository()
    job = repo.create(
        document_id="doc-list-lean",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone"},
    )
    apply_job_correction(
        job.job_id,
        action="retry",
        actor="ops-a",
        reason="inflate",
        details={"blob": "y" * 1024},
        repository=repo,
        tenant_id="standalone",
    )
    # Seed a bounded checkpoint note; list must drop free-text note.
    request_job_resume(
        job.job_id,
        actor="ops-a",
        checkpoint={"completed_count": 2, "note": "operator note"},
        reason="resume mid",
        repository=repo,
        tenant_id="standalone",
    )
    listed = list_translation_jobs(tenant_id="standalone", repository=repo)
    assert len(listed) == 1
    meta = listed[0]["metadata"]
    assert "operator_actions" not in meta
    assert "details" not in (meta.get("last_correction") or {})
    assert meta.get("checkpoint") == {"completed_count": 2}
    assert "note" not in (meta.get("checkpoint") or {})
    # Single-job path retains full history for operators.
    single = repo.get(job.job_id).status_payload()
    assert len(single["metadata"]["operator_actions"]) >= 1
    assert single["metadata"]["last_correction"]["details"]["blob"] == "y" * 1024
    assert single["metadata"]["checkpoint"]["note"] == "operator note"


def test_api_resume_rejects_unbounded_checkpoint_and_reason() -> None:
    client = TestClient(app)
    created = client.post(
        "/api/v1/translation/jobs/text",
        json={
            "text": "bounds path",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert created.status_code == 202
    job_id = created.json()["job"]["job_id"]

    huge_note = client.post(
        f"/api/v1/translation/jobs/{job_id}/resume",
        json={"checkpoint": {"note": "N" * 2000}, "reason": "ok"},
    )
    assert huge_note.status_code == 400

    huge_reason = client.post(
        f"/api/v1/translation/jobs/{job_id}/resume",
        json={"checkpoint": {"completed_count": 1}, "reason": "R" * 2000},
    )
    # Pydantic max_length or service ValueError — either is stable client error.
    assert huge_reason.status_code in {400, 422}

    huge_scope = client.post(
        f"/api/v1/translation/jobs/{job_id}/priority",
        json={"priority": 55, "scope": "S" * 200},
    )
    assert huge_scope.status_code in {400, 422}

    ok = client.post(
        f"/api/v1/translation/jobs/{job_id}/resume",
        json={"checkpoint": {"completed_count": 1, "note": "small"}, "reason": "retry"},
    )
    assert ok.status_code == 200
    assert ok.json()["resume"]["checkpoint"]["note"] == "small"


def test_force_fail_audit_survives_concurrent_priority_rmw() -> None:
    """Under-lock metadata mutator must not let stale priority wipe force_fail audit."""

    import threading

    repo = InMemoryTranslationJobRepository()
    job = repo.create(
        document_id="doc-rmw",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone"},
    )
    repo.mark_running(job.job_id)

    # Classic TOCTOU pre-image: build priority against pre-fail metadata, then
    # force_fail stamps last_correction; blind update_metadata used to wipe it.
    from edc_translation.job_ops import build_priority_metadata

    stale = build_priority_metadata(
        prior_metadata=job.metadata, priority=77, actor="stale-preimage"
    )
    apply_job_correction(
        job.job_id,
        action="force_fail",
        actor="ops-a",
        reason="abort",
        repository=repo,
        tenant_id="standalone",
    )
    # Product path uses mutator; raw update_metadata(dict) remains last-writer
    # for direct callers, but service concurrent ops must merge.
    set_job_priority(
        job.job_id,
        88,
        actor="ops-b",
        repository=repo,
        tenant_id="standalone",
    )
    reloaded = repo.get(job.job_id)
    assert reloaded.status == "failed"
    assert reloaded.error == {
        "code": "operator_force_fail",
        "message": "abort",
        "retryable": False,
    }
    assert reloaded.metadata["last_correction"]["action"] == "correct:force_fail"
    assert reloaded.metadata["priority"] == 88
    actions = [entry.get("action") for entry in reloaded.metadata["operator_actions"]]
    assert "correct:force_fail" in actions
    assert "set_priority" in actions

    # Concurrent force_fail + priority must keep failed + force_fail stamp.
    job2 = repo.create(
        document_id="doc-rmw2",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone"},
    )
    repo.mark_running(job2.job_id)
    errors: list[BaseException] = []

    def _fail() -> None:
        try:
            apply_job_correction(
                job2.job_id,
                action="force_fail",
                actor="ops-fail",
                reason="race-abort",
                repository=repo,
                tenant_id="standalone",
            )
        except BaseException as exc:  # pragma: no cover - collect for assert
            errors.append(exc)

    def _prio() -> None:
        try:
            for index in range(40):
                set_job_priority(
                    job2.job_id,
                    10 + (index % 90),
                    actor=f"ops-p{index}",
                    repository=repo,
                    tenant_id="standalone",
                )
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=_fail), threading.Thread(target=_prio)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    final = repo.get(job2.job_id)
    assert final.status == "failed"
    assert final.error is not None and final.error.get("code") == "operator_force_fail"
    assert final.metadata.get("last_correction", {}).get("action") == "correct:force_fail"
    # stale pre-image dict write is still possible for direct repo callers; product
    # service path above is the closed control.
    assert stale["priority"] == 77


def test_force_fail_audit_stamp_failure_is_not_swallowed() -> None:
    """force_fail must not return success with missing last_correction when stamp fails.

    Residual after c12 mutator RMW fix: bare ``except Exception: pass`` around the
    post-mark_failed metadata stamp produced HTTP-success payloads with
    status=failed + error.operator_force_fail but no last_correction / history
    entry when update_metadata raised (e.g. durable store I/O).
    """

    class _FailingMetaRepo(InMemoryTranslationJobRepository):
        def __init__(self) -> None:
            super().__init__()
            self.fail_metadata = False

        def update_metadata(self, job_id, metadata=None, *, mutator=None):  # type: ignore[no-untyped-def]
            if self.fail_metadata:
                raise OSError("ENOSPC")
            return super().update_metadata(job_id, metadata, mutator=mutator)

    repo = _FailingMetaRepo()
    job = repo.create(
        document_id="doc-stamp-fail",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "standalone"},
    )
    repo.mark_running(job.job_id)
    repo.fail_metadata = True
    with pytest.raises(OSError, match="ENOSPC"):
        apply_job_correction(
            job.job_id,
            action="force_fail",
            actor="ops",
            reason="abort-no-stamp",
            repository=repo,
            tenant_id="standalone",
        )
    mid = repo.get(job.job_id)
    assert mid.status == "failed"
    assert mid.error == {
        "code": "operator_force_fail",
        "message": "abort-no-stamp",
        "retryable": False,
    }
    assert (mid.metadata or {}).get("last_correction") is None

    # Sticky re-call after store recovers must complete the audit stamp.
    repo.fail_metadata = False
    apply_job_correction(
        job.job_id,
        action="force_fail",
        actor="ops",
        reason="abort-retry-stamp",
        repository=repo,
        tenant_id="standalone",
    )
    final = repo.get(job.job_id)
    assert final.status == "failed"
    assert final.metadata["last_correction"]["action"] == "correct:force_fail"
    assert final.metadata["last_correction"]["reason"] == "abort-retry-stamp"
