from __future__ import annotations

import asyncio

import pytest


def test_api_metrics_failure_still_closes_postgres_once_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import api, postgres_runtime

    events: list[str] = []

    class MetricsServer:
        def start(self) -> None:
            events.append("metrics-start")

        def close(self) -> None:
            events.append("metrics-close")
            raise RuntimeError("metrics cleanup failed")

    monkeypatch.setattr(api, "metrics_server_from_env", MetricsServer)
    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        lambda: events.append("postgres-start") or object(),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: events.append("postgres-close"),
    )

    async def run_lifespan() -> None:
        async with api._app_lifespan(api.app):
            events.append("serve")

    with pytest.raises(RuntimeError, match="metrics cleanup failed"):
        asyncio.run(run_lifespan())

    assert events == [
        "postgres-start",
        "metrics-start",
        "serve",
        "metrics-close",
        "postgres-close",
    ]
    assert events.count("postgres-close") == 1


def test_api_cleanup_failures_do_not_mask_active_application_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import api, postgres_runtime

    events: list[str] = []

    class MetricsServer:
        def start(self) -> None:
            events.append("metrics-start")

        def close(self) -> None:
            events.append("metrics-close")
            raise RuntimeError("metrics cleanup failed")

    def close_postgres() -> None:
        events.append("postgres-close")
        raise OSError("postgres cleanup failed")

    monkeypatch.setattr(api, "metrics_server_from_env", MetricsServer)
    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        lambda: events.append("postgres-start") or object(),
    )
    monkeypatch.setattr(
        postgres_runtime, "close_process_postgres_runtime", close_postgres
    )

    async def run_lifespan() -> None:
        async with api._app_lifespan(api.app):
            events.append("serve")
            raise ValueError("application failed")

    with pytest.raises(ValueError, match="application failed") as raised:
        asyncio.run(run_lifespan())

    assert events[-2:] == ["metrics-close", "postgres-close"]
    assert events.count("postgres-close") == 1
    notes = getattr(raised.value, "__notes__", [])
    assert any("metrics.close" in note for note in notes)
    assert any("postgres.close" in note for note in notes)


def _configure_data_plane(
    monkeypatch: pytest.MonkeyPatch,
    events: list[str],
    *,
    fail_step: str | None = None,
    body_error: Exception | None = None,
) -> None:
    from edc_translation import data_plane_daemon, postgres_runtime

    monkeypatch.setenv("EDC_TRANSLATION_POSTGRES_DSN", "postgresql://db/app")
    monkeypatch.setenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", "broker:9092")
    monkeypatch.setattr(
        postgres_runtime.PROCESS_POSTGRES_RUNTIME,
        "start",
        lambda *, dsn: events.append(f"postgres-start:{dsn}"),
    )

    def record(label: str) -> None:
        events.append(label)
        if fail_step == label:
            raise RuntimeError(f"{label} failed")

    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: record("postgres-close"),
    )
    monkeypatch.setattr(
        data_plane_daemon,
        "make_postgres_outbox",
        lambda _dsn: events.append("outbox-store") or object(),
    )

    class Transport:
        def close(self) -> None:
            record("transport-close")

    monkeypatch.setattr(
        data_plane_daemon,
        "AiokafkaSyncTransport",
        lambda **_kwargs: events.append("transport-create") or Transport(),
    )
    monkeypatch.setattr(data_plane_daemon, "KafkaWorkQueue", lambda **_kwargs: object())
    monkeypatch.setattr(data_plane_daemon, "OutboxPublisher", lambda *_args: object())

    class Daemon:
        def run_once(self) -> None:
            events.append("run-once")
            if body_error is not None:
                raise body_error

    monkeypatch.setattr(
        data_plane_daemon,
        "OutboxPublisherDaemon",
        lambda *_args, **_kwargs: events.append("daemon-create") or Daemon(),
    )

    class HealthServer:
        def shutdown(self) -> None:
            record("health-shutdown")

        def server_close(self) -> None:
            record("health-close")

    monkeypatch.setattr(
        data_plane_daemon,
        "_start_health_server",
        lambda *_args, **_kwargs: events.append("health-start") or HealthServer(),
    )


@pytest.mark.parametrize(
    "fail_step",
    ["health-shutdown", "health-close", "transport-close"],
)
def test_data_plane_ancillary_failure_never_skips_postgres_close(
    monkeypatch: pytest.MonkeyPatch,
    fail_step: str,
) -> None:
    from edc_translation import data_plane_daemon

    events: list[str] = []
    _configure_data_plane(monkeypatch, events, fail_step=fail_step)

    with pytest.raises(RuntimeError, match=rf"{fail_step} failed"):
        data_plane_daemon.main(["outbox-publisher", "--once", "--health-port", "18092"])

    assert events[-4:] == [
        "health-shutdown",
        "health-close",
        "transport-close",
        "postgres-close",
    ]
    assert events.count("postgres-close") == 1


def test_data_plane_cleanup_failures_do_not_mask_active_daemon_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import data_plane_daemon, postgres_runtime

    events: list[str] = []
    _configure_data_plane(
        monkeypatch,
        events,
        body_error=ValueError("daemon body failed"),
    )

    def failing_postgres_close() -> None:
        events.append("postgres-close")
        raise OSError("postgres cleanup failed")

    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        failing_postgres_close,
    )

    class FailingHealthServer:
        def shutdown(self) -> None:
            events.append("health-shutdown")
            raise RuntimeError("health shutdown failed")

        def server_close(self) -> None:
            events.append("health-close")
            raise RuntimeError("health close failed")

    monkeypatch.setattr(
        data_plane_daemon,
        "_start_health_server",
        lambda *_args, **_kwargs: events.append("health-start")
        or FailingHealthServer(),
    )
    with pytest.raises(ValueError, match="daemon body failed") as raised:
        data_plane_daemon.main(["outbox-publisher", "--once", "--health-port", "18093"])

    assert events[-4:] == [
        "health-shutdown",
        "health-close",
        "transport-close",
        "postgres-close",
    ]
    assert events.count("postgres-close") == 1
    notes = getattr(raised.value, "__notes__", [])
    assert any("health.shutdown" in note for note in notes)
    assert any("health.server_close" in note for note in notes)
    assert any("postgres.close" in note for note in notes)


def test_data_plane_multiple_cleanup_failures_are_aggregated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import data_plane_daemon, postgres_runtime

    events: list[str] = []
    _configure_data_plane(monkeypatch, events)

    class FailingHealthServer:
        def shutdown(self) -> None:
            events.append("health-shutdown")
            raise RuntimeError("health shutdown failed")

        def server_close(self) -> None:
            events.append("health-close")
            raise OSError("health close failed")

    monkeypatch.setattr(
        data_plane_daemon,
        "_start_health_server",
        lambda *_args, **_kwargs: events.append("health-start")
        or FailingHealthServer(),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: events.append("postgres-close"),
    )

    with pytest.raises(ExceptionGroup, match="multiple data-plane") as raised:
        data_plane_daemon.main(["outbox-publisher", "--once", "--health-port", "18094"])

    assert events[-4:] == [
        "health-shutdown",
        "health-close",
        "transport-close",
        "postgres-close",
    ]
    assert events.count("postgres-close") == 1
    assert [type(error) for error in raised.value.exceptions] == [RuntimeError, OSError]
    assert [str(error) for error in raised.value.exceptions] == [
        "health shutdown failed",
        "health close failed",
    ]
