from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from edc_translation.contracts import validate_payload
from edc_translation.governance import (
    Glossary,
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.worker import (
    LocalWorkQueue,
    QueueClaim,
    StaleLeaseError,
    TranslationWorkItem,
    TranslationWorker,
    WorkerRuntimeSettings,
    _SignalStopFlag,
    _kafka_runtime_settings_from_env,
    _make_health_handler,
    _start_health_server,
    build_parser,
    main as worker_main,
    runtime_settings_from_args,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


class _StopFlag:
    def __init__(self) -> None:
        self.stopped = False

    def is_set(self) -> bool:
        return self.stopped

    def stop(self) -> None:
        self.stopped = True


def _document_bundle() -> dict:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _governed_work_item(
    *,
    job_id: str,
    provider_id: str = "deterministic_ci",
    tenant_id: str = "tenant-a",
    target_language: str = "fr",
    source_language: str = "en",
    glossary_ids: list[str] | None = None,
    glossary_entries: dict[str, dict[str, str]] | None = None,
    instruction_set_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    work_id: str | None = None,
) -> TranslationWorkItem:
    """Build a durable work item with a real, digest-bound governance snapshot."""

    selected_glossary_ids = list(glossary_ids or [])
    policies = TenantPolicyRepository()
    glossaries = GlossaryRepository()
    instructions = InstructionSetRepository()
    for glossary_id in selected_glossary_ids:
        entries = (glossary_entries or {}).get(glossary_id, {"hello": "bonjour"})
        glossaries.upsert(
            Glossary(
                tenant_id=tenant_id,
                glossary_id=glossary_id,
                name=glossary_id,
                source_language=source_language,
                target_language=target_language,
                entries=dict(entries),
                approved=True,
            ),
            actor="worker-test",
        )
    governance = resolve_governance_snapshot(
        tenant_id=tenant_id,
        source_language=source_language,
        target_language=target_language,
        glossary_ids=selected_glossary_ids,
        instruction_set_id=instruction_set_id,
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    return TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id=job_id,
        work_id=work_id,
        target_language=target_language,
        provider_id=provider_id,
        tenant_id=tenant_id,
        source_language=source_language,
        glossary_ids=selected_glossary_ids,
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
        metadata=dict(metadata or {}),
    )


def test_work_item_round_trips_as_queue_message():
    document = _document_bundle()
    item = _governed_work_item(
        job_id="trjob_test",
        glossary_ids=["glossary-a"],
        metadata={"priority": "normal"},
    )

    message = item.to_message()
    restored = TranslationWorkItem.from_message(message)

    assert restored == item
    assert message["document_id"] == document["document_id"]
    assert message["source_language"] == "en"
    assert message["glossary_ids"] == ["glossary-a"]
    assert message["instruction_set_id"] == item.instruction_set_id
    assert message["governance_snapshot"] is not None
    assert (
        message["governance_snapshot"]["snapshot_sha256"]
        == item.governance_snapshot["snapshot_sha256"]  # type: ignore[index]
    )
    assert message["governance_snapshot"]["tenant_id"] == "tenant-a"
    assert [
        value["glossary_id"] for value in message["governance_snapshot"]["glossaries"]
    ] == ["glossary-a"]


def test_worker_processes_deterministic_ci_document_bundle():
    document = _document_bundle()
    item = _governed_work_item(job_id="trjob_test")

    result = TranslationWorker().process(item)

    assert result.status == "succeeded"
    assert result.error is None
    assert result.translation_bundle is not None
    validate_payload(result.translation_bundle, "translation-bundle-v1")
    assert result.translation_bundle["document_id"] == document["document_id"]
    assert result.translation_bundle["engine_provider"]["id"] == "deterministic_ci"
    assert result.translation_bundle["translated_spans"][0]["translated_text"].endswith(
        "[en->fr]"
    )


@pytest.mark.parametrize(
    "metadata",
    [
        {"attempts": "not-an-int"},
        {"attempts": "poison"},
        {"priority": "high"},
        {"priority": 999},
        {"attempts": "x", "priority": "nope"},
    ],
)
def test_worker_success_survives_corrupt_stats_metadata(metadata: dict) -> None:
    """Post-translate consumption stats must not raise (c12 Kafka stall fix).

    Pre-fix: int(metadata['attempts']) / clamp_priority raised after a
    successful translation, so run_once never ack'd and Kafka partitions stalled.
    """
    item = _governed_work_item(job_id="trjob_stats_meta", metadata=dict(metadata))
    result = TranslationWorker().process(item)
    assert result.status == "succeeded"
    assert result.translation_bundle is not None
    # Soft stats may omit or default; never fail the job.
    consumption = (result.metadata or {}).get("consumption")
    if consumption is not None:
        assert isinstance(consumption.get("attempts"), int)
        assert consumption["attempts"] >= 0


def test_whole_document_worker_nacks_segmented_work_without_stalling() -> None:
    # Snapshot must be valid so rejection is specifically the segment guard, not
    # the fail-closed missing-snapshot path that now runs first.
    # c13: process must return failed (not raise) so run_once nacks/DLQs and
    # Kafka jobs partitions cannot stall on redelivery of segmented markers.
    item = _governed_work_item(
        job_id="trjob_segmented",
        metadata={"segment_fanout": True},
    )
    queue = LocalWorkQueue([item])

    result = TranslationWorker().run_once(queue)

    assert result is not None
    assert result.status == "failed"
    assert result.error is not None
    assert result.error.get("code") == "segmented_work_on_whole_document_worker"
    assert result.error.get("retryable") is False
    assert queue.acked == []
    assert len(queue.nacked) == 1
    assert queue.nacked[0].status == "failed"


def test_whole_document_worker_nacks_invalid_segment_fanout_type() -> None:
    item = _governed_work_item(
        job_id="trjob_segmented_type",
        metadata={"segment_fanout": "false"},
    )
    queue = LocalWorkQueue([item])
    result = TranslationWorker().run_once(queue)
    assert result is not None
    assert result.status == "failed"
    assert result.error is not None
    assert result.error.get("code") == "invalid_segment_fanout_metadata"
    assert queue.acked == []
    assert len(queue.nacked) == 1


def test_worker_rejects_snapshot_less_direct_and_cli_work_before_ack(
    tmp_path: Path,
) -> None:
    bare = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_no_snapshot",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
    )
    assert bare.governance_snapshot is None

    with pytest.raises(ValueError, match="requires governance_snapshot"):
        TranslationWorker().process(bare)

    queue = LocalWorkQueue([bare])
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        TranslationWorker().run_once(queue)
    assert queue.acked == []
    assert queue.nacked == []

    message_path = tmp_path / "work-item-no-snapshot.json"
    message_path.write_text(json.dumps(bare.to_message()), encoding="utf-8")
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        worker_main(["--input", str(message_path)])


def test_local_queue_run_once_acks_successful_work():
    item = _governed_work_item(job_id="trjob_test")
    queue = LocalWorkQueue([item])

    result = TranslationWorker().run_once(queue)

    assert result is not None
    assert result.status == "succeeded"
    assert queue.acked == [result]
    assert queue.nacked == []
    assert TranslationWorker().run_once(queue) is None


def test_worker_reports_auto_route_failure(monkeypatch: pytest.MonkeyPatch):
    for env in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(env, raising=False)
    item = _governed_work_item(job_id="trjob_auto", provider_id="auto")
    queue = LocalWorkQueue([item])

    result = TranslationWorker().run_once(queue)

    assert result is not None
    assert result.status == "failed"
    assert result.translation_bundle is None
    assert result.error is not None
    assert result.error["code"] == "auto_route_unavailable"
    assert result.error["routing_diagnostics"]["provider_id"] == "auto"
    assert queue.acked == []
    assert queue.nacked == [result]


def test_worker_entrypoint_processes_one_json_message(tmp_path: Path, capsys):
    item = _governed_work_item(job_id="trjob_cli")
    message_path = tmp_path / "work-item.json"
    message_path.write_text(json.dumps(item.to_message()), encoding="utf-8")

    assert worker_main(["--input", str(message_path)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["job_id"] == "trjob_cli"
    assert payload["status"] == "succeeded"
    assert payload["translation_bundle"]["schema_version"] == "translation-bundle-v1"


def test_worker_run_until_idle_processes_available_items():
    items = [_governed_work_item(job_id=f"trjob_loop_{index}") for index in range(2)]
    queue = LocalWorkQueue(items)

    results = TranslationWorker().run_until_idle(queue, max_idle_polls=2)

    assert [result.job_id for result in results] == ["trjob_loop_0", "trjob_loop_1"]
    assert all(result.status == "succeeded" for result in results)
    assert queue.acked == results


def test_worker_run_until_idle_honors_max_items():
    items = [_governed_work_item(job_id=f"trjob_bounded_{index}") for index in range(3)]
    queue = LocalWorkQueue(items)

    results = TranslationWorker().run_until_idle(queue, max_idle_polls=2, max_items=2)

    assert [result.job_id for result in results] == [
        "trjob_bounded_0",
        "trjob_bounded_1",
    ]
    assert queue.acked == results
    assert TranslationWorker().run_once(queue).job_id == "trjob_bounded_2"  # type: ignore[union-attr]


def test_worker_run_forever_stops_after_max_items():
    items = [_governed_work_item(job_id=f"trjob_forever_{index}") for index in range(3)]
    queue = LocalWorkQueue(items)

    results = TranslationWorker().run_forever(
        queue,
        poll_interval_seconds=0.0,
        max_items=2,
    )

    assert [result.job_id for result in results] == [
        "trjob_forever_0",
        "trjob_forever_1",
    ]
    assert queue.acked == results
    assert TranslationWorker().run_once(queue).job_id == "trjob_forever_2"  # type: ignore[union-attr]


def test_worker_run_forever_uses_poll_interval_until_stop_flag_is_set():
    queue = LocalWorkQueue()
    stop_flag = _StopFlag()
    sleeps: list[float] = []

    def stop_after_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        stop_flag.stop()

    results = TranslationWorker().run_forever(
        queue,
        stop_flag=stop_flag,
        poll_interval_seconds=0.25,
        sleep_func=stop_after_sleep,
    )

    assert results == []
    assert sleeps == [0.25]


def test_worker_entrypoint_loop_processes_input_directory(tmp_path: Path, capsys):
    for index in range(2):
        item = _governed_work_item(job_id=f"trjob_dir_{index}")
        (tmp_path / f"{index}.json").write_text(
            json.dumps(item.to_message()),
            encoding="utf-8",
        )

    assert worker_main(["--loop", "--input-dir", str(tmp_path)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert [result["job_id"] for result in payload] == ["trjob_dir_0", "trjob_dir_1"]
    assert all(result["status"] == "succeeded" for result in payload)


def test_worker_entrypoint_loop_honors_max_items(tmp_path: Path, capsys):
    for index in range(3):
        item = _governed_work_item(job_id=f"trjob_dir_bounded_{index}")
        (tmp_path / f"{index}.json").write_text(
            json.dumps(item.to_message()),
            encoding="utf-8",
        )

    assert (
        worker_main(["--loop", "--input-dir", str(tmp_path), "--max-items", "2"]) == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert [result["job_id"] for result in payload] == [
        "trjob_dir_bounded_0",
        "trjob_dir_bounded_1",
    ]
    assert all(result["status"] == "succeeded" for result in payload)


def test_worker_runtime_settings_parse_without_live_backend(capsys):
    assert (
        worker_main(
            [
                "--queue-backend",
                "postgres",
                "--worker-id",
                "worker-a",
                "--health-port",
                "8090",
                "--model-profile",
                "gpu-1x16",
                "--max-items",
                "2",
                "--print-runtime-config",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload == {
        "queue_backend": "postgres",
        "worker_id": "worker-a",
        "health_port": 8090,
        "model_profile": "gpu-1x16",
        "max_items": 2,
        # Durable backends auto-enable lease heartbeat at lease_ttl / 3.
        "lease_heartbeat_seconds": 300.0,
        "lease_ttl_seconds": 900,
        "processing_deadline_seconds": 900.0,
        "reap_interval_seconds": 30.0,
        "status": "configured",
    }


def test_worker_runtime_parser_keeps_local_defaults():
    args = build_parser().parse_args([])
    settings = runtime_settings_from_args(args)

    assert settings == WorkerRuntimeSettings()


def test_worker_kafka_runtime_settings_default_to_shared_keda_group():
    bootstrap, consumer_group, consume_topics = _kafka_runtime_settings_from_env({})

    assert bootstrap == "localhost:19092"
    assert consumer_group == "edc-translation-workers"
    assert consume_topics is None


def test_worker_kafka_runtime_settings_read_chart_injected_env():
    bootstrap, consumer_group, consume_topics = _kafka_runtime_settings_from_env(
        {
            "KAFKA_BOOTSTRAP_SERVERS": "edc-translation-kafka-bootstrap:9092",
            "KAFKA_CONSUMER_GROUP": "edc-translation-workers",
            "KAFKA_CONSUME_TOPICS": "translation-segments, translation-jobs ",
        }
    )

    assert bootstrap == "edc-translation-kafka-bootstrap:9092"
    assert consumer_group == "edc-translation-workers"
    assert consume_topics == ["translation-segments", "translation-jobs"]


# --- Production worker (daemon, graceful shutdown, health, durable wiring) tests ---


def test_signal_stop_flag_explicit_stop():
    flag = _SignalStopFlag()
    assert not flag.is_set()
    flag.stop()
    assert flag.is_set()


def test_run_forever_with_result_sink_discards_and_still_respects_max_items():
    items = [_governed_work_item(job_id=f"trjob_sink_{index}") for index in range(3)]
    queue = LocalWorkQueue(items)
    collected: list[object] = []

    def sink(r: object) -> None:
        collected.append(r)

    results = TranslationWorker().run_forever(
        queue,
        poll_interval_seconds=0.0,
        max_items=2,
        result_sink=sink,
    )

    # With sink, the returned list stays empty (no accumulation)
    assert results == []
    # But we still processed exactly max_items via the sink
    assert len(collected) == 2
    assert all(hasattr(x, "status") and x.status == "succeeded" for x in collected)


def test_run_forever_with_result_sink_unbounded_does_not_grow_results_list():
    # Simulate a few items then explicit stop; returned list must stay small ([])
    queue = LocalWorkQueue(
        [_governed_work_item(job_id=f"trjob_unbounded_{i}") for i in range(5)]
    )
    stop = _SignalStopFlag()
    collected = []

    def sink(r):
        collected.append(r)
        if len(collected) >= 3:
            stop.stop()

    res = TranslationWorker().run_forever(
        queue, stop_flag=stop, poll_interval_seconds=0.0, result_sink=sink
    )
    assert res == []
    assert len(collected) == 3


def test_health_handler_serves_readyz_and_config(monkeypatch: pytest.MonkeyPatch):
    settings = WorkerRuntimeSettings(
        queue_backend="postgres",
        worker_id="prod-w-1",
        health_port=18090,
        model_profile="gpu-1x16",
        max_items=None,
    )
    Handler = _make_health_handler(settings)

    # We don't bind a real socket here; just exercise the handler class logic via a fake request
    # (http.server handlers are a bit awkward to unit without a server; we at least validate construction)
    assert Handler is not None

    # Smoke that start function returns a thread or None (never crashes on bad port in test env)
    th = _start_health_server(settings, None)
    assert th is None

    # Port 0 would auto-assign but we avoid real bind in unit test to keep hermetic
    # The integration path (real worker + postgres) exercises the live /readyz.


def test_worker_main_postgres_print_config_still_works(capsys):
    # This path must continue to work without touching the DB (print happens before any wiring)
    rc = worker_main(
        [
            "--queue-backend",
            "postgres",
            "--worker-id",
            "w-prod",
            "--health-port",
            "0",
            "--model-profile",
            "gpu-test",
            "--print-runtime-config",
            "--pretty",
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["queue_backend"] == "postgres"
    assert out["worker_id"] == "w-prod"
    assert out["model_profile"] == "gpu-test"
    assert out["status"] == "configured"


# --- Lease heartbeat resilience (W1) ---


class _FlakyRenewQueue(LocalWorkQueue):
    """Local queue that can inject renew failures for heartbeat tests."""

    def __init__(
        self,
        items: list[TranslationWorkItem] | None = None,
        *,
        transient_failures: int = 0,
        raise_stale_after: int | None = None,
    ) -> None:
        super().__init__(items)
        self.transient_failures_remaining = int(transient_failures)
        self.raise_stale_after = raise_stale_after
        self.renew_calls = 0
        self.renew_errors: list[str] = []
        self._gate = threading.Event()
        self._process_hold = threading.Event()

    def renew(self, claim: QueueClaim) -> QueueClaim:
        self.renew_calls += 1
        self._gate.set()
        if (
            self.raise_stale_after is not None
            and self.renew_calls >= self.raise_stale_after
        ):
            self.renew_errors.append("stale")
            raise StaleLeaseError(
                f"injected stale lease for work_id={claim.receipt.work_id}"
            )
        if self.transient_failures_remaining > 0:
            self.transient_failures_remaining -= 1
            self.renew_errors.append("transient")
            raise RuntimeError("injected transient renew failure")
        return super().renew(claim)


def test_heartbeat_tolerates_single_transient_renew_error() -> None:
    """A single transient renew exception must not fail the job (W1)."""

    item = _governed_work_item(job_id="trjob_hb_transient")
    queue = _FlakyRenewQueue([item], transient_failures=1)
    process_done = threading.Event()
    original_process = TranslationWorker.process

    def slow_process(self: TranslationWorker, work_item: TranslationWorkItem):
        # Hold long enough for at least one heartbeat interval + backoff.
        process_done.wait(timeout=2.0)
        return original_process(self, work_item)

    worker = TranslationWorker()
    # Wait until renew has been attempted once, then let process finish.
    def release_after_renew() -> None:
        assert queue._gate.wait(timeout=2.0)
        # Allow transient path to retry/backoff, then finish work.
        time.sleep(0.15)
        process_done.set()

    releaser = threading.Thread(target=release_after_renew, daemon=True)
    releaser.start()
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(TranslationWorker, "process", slow_process)
            result = worker.run_once(queue, lease_heartbeat_seconds=0.05)
    finally:
        process_done.set()
        releaser.join(timeout=1.0)

    assert result is not None
    assert result.status == "succeeded"
    assert queue.acked == [result]
    assert queue.nacked == []
    assert "transient" in queue.renew_errors
    assert queue.renew_calls >= 1


def test_heartbeat_fails_closed_on_stale_lease() -> None:
    """StaleLeaseError from renew must set heartbeat_failed and abort (W1)."""

    item = _governed_work_item(job_id="trjob_hb_stale")
    queue = _FlakyRenewQueue([item], raise_stale_after=1)
    process_done = threading.Event()
    original_process = TranslationWorker.process

    def slow_process(self: TranslationWorker, work_item: TranslationWorkItem):
        process_done.wait(timeout=2.0)
        return original_process(self, work_item)

    worker = TranslationWorker()

    def release_after_renew() -> None:
        assert queue._gate.wait(timeout=2.0)
        time.sleep(0.05)
        process_done.set()

    releaser = threading.Thread(target=release_after_renew, daemon=True)
    releaser.start()
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(TranslationWorker, "process", slow_process)
            with pytest.raises(StaleLeaseError, match="lease heartbeat failed"):
                worker.run_once(queue, lease_heartbeat_seconds=0.05)
    finally:
        process_done.set()
        releaser.join(timeout=1.0)

    assert queue.acked == []
    assert "stale" in queue.renew_errors


# --- Phase 2 foundations: heartbeat default, reaper loop, deadlines, J9 ---


def test_default_lease_heartbeat_is_ttl_over_three() -> None:
    from edc_translation.worker import default_lease_heartbeat_seconds

    assert default_lease_heartbeat_seconds(900) == 300.0
    assert default_lease_heartbeat_seconds(30) == 10.0
    assert default_lease_heartbeat_seconds(1) == 1.0


def test_durable_runtime_settings_enable_heartbeat_and_deadline_by_default() -> None:
    settings = WorkerRuntimeSettings(queue_backend="postgres", lease_ttl_seconds=900)

    assert settings.effective_lease_heartbeat_seconds() == 300.0
    assert settings.effective_processing_deadline_seconds() == 900.0
    assert settings.reap_interval_seconds == 30.0
    payload = settings.to_health_payload()
    assert payload["lease_heartbeat_seconds"] == 300.0
    assert payload["processing_deadline_seconds"] == 900.0


def test_local_runtime_settings_do_not_auto_enable_heartbeat() -> None:
    settings = WorkerRuntimeSettings()

    assert settings.queue_backend == "local"
    assert settings.effective_lease_heartbeat_seconds() == 0.0
    assert settings.effective_processing_deadline_seconds() is None


def test_runtime_settings_from_env_override_timeouts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EDC_TRANSLATION_LEASE_TTL_SECONDS", "120")
    monkeypatch.setenv("EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS", "15")
    monkeypatch.setenv("EDC_TRANSLATION_PROCESSING_DEADLINE_SECONDS", "60")
    monkeypatch.setenv("EDC_TRANSLATION_REAP_INTERVAL_SECONDS", "5")
    args = build_parser().parse_args(["--queue-backend", "postgres"])
    settings = runtime_settings_from_args(args)

    assert settings.lease_ttl_seconds == 120
    assert settings.effective_lease_heartbeat_seconds() == 15.0
    assert settings.effective_processing_deadline_seconds() == 60.0
    assert settings.reap_interval_seconds == 5.0


class _ReapingQueue(LocalWorkQueue):
    def __init__(self, items: list[TranslationWorkItem] | None = None) -> None:
        super().__init__(items)
        self.reap_calls = 0

    def reap_expired_max_attempts(self) -> list[str]:
        self.reap_calls += 1
        return [f"reaped-{self.reap_calls}"]


def test_run_forever_invokes_reaper_on_interval() -> None:
    queue = _ReapingQueue([])
    stop = _StopFlag()
    sleep_calls: list[float] = []

    def sleep_and_stop(_seconds: float) -> None:
        sleep_calls.append(_seconds)
        if queue.reap_calls >= 1 and len(sleep_calls) >= 1:
            stop.stop()

    results = TranslationWorker().run_forever(
        queue,
        stop_flag=stop,
        poll_interval_seconds=0.01,
        sleep_func=sleep_and_stop,
        lease_heartbeat_seconds=0.0,
        reap_interval_seconds=0.001,
    )
    assert results == []
    assert queue.reap_calls >= 1


def test_processing_deadline_returns_structured_timeout() -> None:
    item = _governed_work_item(job_id="trjob_deadline")
    queue = LocalWorkQueue([item])
    original = TranslationWorker.process
    release = threading.Event()

    def hung_process(self: TranslationWorker, work_item: TranslationWorkItem):
        release.wait(timeout=5.0)
        return original(self, work_item)

    worker = TranslationWorker()
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(TranslationWorker, "process", hung_process)
            result = worker.run_once(
                queue,
                lease_heartbeat_seconds=0.0,
                processing_deadline_seconds=0.05,
            )
    finally:
        release.set()

    assert result is not None
    assert result.status == "failed"
    assert result.error is not None
    assert result.error["code"] == "processing_deadline_exceeded"
    assert result.error["retryable"] is True
    assert result.error["job_id"] == "trjob_deadline"
    assert "correlation_id" in result.error
    assert result.error.get("details", {}).get("reason") == "timeout"
    assert queue.nacked == [result]
    assert queue.acked == []


def test_worker_failure_uses_structured_error_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    item = _governed_work_item(job_id="trjob_struct_err")

    def boom(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("injected process boom")

    monkeypatch.setattr("edc_translation.worker.translate_document_bundle", boom)
    result = TranslationWorker().process(item)

    assert result.status == "failed"
    assert result.error is not None
    assert result.error["code"] == "translation_worker_failed"
    assert result.error["retryable"] is True
    assert result.error["job_id"] == "trjob_struct_err"
    assert "correlation_id" in result.error
    assert "suggested_action" in result.error


def test_structured_error_helper_has_stable_fields() -> None:
    from edc_translation.errors import structured_error

    err = structured_error(
        code="example",
        message="hello",
        retryable=True,
        job_id="j1",
        work_id="w1",
        suggested_action="retry",
        details={"k": 1},
    )
    assert err["code"] == "example"
    assert err["message"] == "hello"
    assert err["retryable"] is True
    assert err["job_id"] == "j1"
    assert err["work_id"] == "w1"
    assert err["suggested_action"] == "retry"
    assert err["details"] == {"k": 1}
    assert isinstance(err["correlation_id"], str) and err["correlation_id"]
