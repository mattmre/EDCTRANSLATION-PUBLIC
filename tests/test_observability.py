from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from unittest.mock import Mock

import pytest

from edc_translation.observability import MetricsServer


def _run_bounded(action: Callable[[], None], *, timeout: float = 1.0) -> BaseException:
    failures: list[BaseException] = []

    def run() -> None:
        try:
            action()
        except BaseException as exc:
            failures.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout=timeout)
    assert not thread.is_alive(), "metrics lifecycle operation did not finish"
    assert len(failures) == 1
    return failures[0]


def _assert_listener_released(port: int) -> None:
    replacement = MetricsServer("127.0.0.1", port)
    replacement.close()


def test_close_before_start_is_bounded_idempotent_and_releases_listener() -> None:
    server = MetricsServer("127.0.0.1", 0)
    port = server.port

    failures: list[BaseException] = []

    def close_twice() -> None:
        try:
            server.close()
            server.close()
        except BaseException as exc:
            failures.append(exc)

    thread = threading.Thread(target=close_twice, daemon=True)
    thread.start()
    thread.join(timeout=1.0)

    assert not thread.is_alive(), "pre-start metrics close blocked"
    assert failures == []
    _assert_listener_released(port)
    with pytest.raises(RuntimeError, match="metrics server is closed"):
        server.start()


def test_started_server_close_is_bounded_idempotent_and_releases_listener() -> None:
    server = MetricsServer("127.0.0.1", 0)
    port = server.port
    server.start()

    server.close()
    server.close()

    _assert_listener_released(port)


def test_failed_close_is_retryable_and_prevents_restart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = MetricsServer("127.0.0.1", 0)
    port = server.port
    server.start()
    original_server_close = server._server.server_close
    attempts = 0

    def flaky_server_close() -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("listener close failed")
        original_server_close()

    monkeypatch.setattr(server._server, "server_close", flaky_server_close)

    with pytest.raises(OSError, match="listener close failed"):
        server.close()
    with pytest.raises(RuntimeError, match="metrics server close is incomplete"):
        server.start()

    server.close()
    server.close()

    assert attempts == 2
    _assert_listener_released(port)


def test_api_startup_failure_before_metrics_start_closes_listener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import api, postgres_runtime

    server = MetricsServer("127.0.0.1", 0)
    port = server.port
    start = Mock(wraps=server.start)
    monkeypatch.setattr(server, "start", start)
    monkeypatch.setattr(api, "metrics_server_from_env", lambda: server)
    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        Mock(side_effect=RuntimeError("postgres startup failed")),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        Mock(),
    )

    async def run_lifespan() -> None:
        async with api._app_lifespan(api.app):
            pytest.fail("API lifespan yielded after startup failure")

    failure = _run_bounded(lambda: asyncio.run(run_lifespan()))

    assert isinstance(failure, RuntimeError)
    assert str(failure) == "postgres startup failed"
    start.assert_not_called()
    _assert_listener_released(port)


def test_mcp_startup_failure_before_metrics_start_closes_listener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp_http, postgres_runtime

    server = MetricsServer("127.0.0.1", 0)
    port = server.port
    start = Mock(wraps=server.start)
    monkeypatch.setattr(server, "start", start)
    monkeypatch.setattr(mcp_http, "metrics_server_from_env", lambda: server)
    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        Mock(side_effect=RuntimeError("postgres startup failed")),
    )
    monkeypatch.setattr(mcp_http, "_drain_mcp_executors", Mock())
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        Mock(),
    )

    async def run_lifespan() -> None:
        async with mcp_http._app_lifespan(mcp_http.app):
            pytest.fail("MCP lifespan yielded after startup failure")

    failure = _run_bounded(lambda: asyncio.run(run_lifespan()))

    assert isinstance(failure, RuntimeError)
    assert str(failure) == "postgres startup failed"
    start.assert_not_called()
    _assert_listener_released(port)
