from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
import time
from typing import Any

import pytest
from fastapi import HTTPException


ROOT = Path(__file__).resolve().parents[1]
POSTGRES_BACKEND_ENV_VARS = (
    "EDC_TRANSLATION_JOB_BACKEND",
    "EDC_TRANSLATION_QUEUE_BACKEND",
    "EDC_TRANSLATION_AUTH_STORE_BACKEND",
    "EDC_TRANSLATION_MODEL_REGISTRY_BACKEND",
    "EDC_TRANSLATION_GOVERNANCE_BACKEND",
)


def _clear_postgres_backend_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in POSTGRES_BACKEND_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_fresh_entrypoint_imports_never_connect_with_postgres_selected(
    tmp_path: Path,
) -> None:
    """Import-time adapter construction stays inert in a genuinely fresh process."""

    stub = tmp_path / "driver-stub"
    package = stub / "psycopg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(
        "def connect(*args, **kwargs):\n"
        "    raise SystemExit('CONNECT_CALLED_DURING_IMPORT')\n",
        encoding="utf-8",
    )
    (package / "rows.py").write_text("dict_row = object()\n", encoding="utf-8")
    code = "\n".join(
        (
            "import edc_translation.cli",
            "import edc_translation.worker",
            "import edc_translation.api",
            "import edc_translation.mcp",
            "import edc_translation.mcp_http",
            "import edc_translation.data_plane_daemon",
            "print('IMPORT_OK_NO_CONNECT')",
        )
    )
    env = os.environ.copy()
    env.update(
        {
            "EDC_TRANSLATION_JOB_BACKEND": "postgres",
            "EDC_TRANSLATION_QUEUE_BACKEND": "postgres",
            "EDC_TRANSLATION_AUTH_STORE_BACKEND": "postgres",
            "EDC_TRANSLATION_MODEL_REGISTRY_BACKEND": "postgres",
            "EDC_TRANSLATION_GOVERNANCE_BACKEND": "postgres",
            "EDC_TRANSLATION_POSTGRES_DSN": "postgresql://user:secret@invalid/db",
            "EDC_DEPLOYMENT_ENV": "test",
            "PYTHONPATH": os.pathsep.join(
                (str(stub), str(ROOT), env.get("PYTHONPATH", ""))
            ),
        }
    )

    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "IMPORT_OK_NO_CONNECT"
    assert "CONNECT_CALLED_DURING_IMPORT" not in result.stderr


def test_closed_process_runtime_readiness_never_bypasses_to_direct_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import dependency_readiness
    from edc_translation.postgres_runtime import PROCESS_POSTGRES_RUNTIME

    class ClosedRuntime:
        def readiness(self) -> dict[str, Any]:
            return {"required": True, "ok": False, "detail": "runtime_closed"}

    monkeypatch.setattr(PROCESS_POSTGRES_RUNTIME, "get", lambda: ClosedRuntime())
    monkeypatch.setattr(
        "edc_translation.postgres_backend.connect",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("direct fallback must not run")
        ),
    )

    assert dependency_readiness.probe_postgres("postgresql://ignored") == {
        "required": True,
        "ok": False,
        "detail": "runtime_closed",
    }


@pytest.mark.parametrize("backend", ["postgres", "kafka"])
def test_worker_cli_backend_explicitly_starts_dsn_runtime_without_backend_env(
    monkeypatch: pytest.MonkeyPatch,
    backend: str,
) -> None:
    from edc_translation import postgres_runtime, worker

    _clear_postgres_backend_env(monkeypatch)
    monkeypatch.setenv(postgres_runtime.POSTGRES_DSN_ENV_VAR, "postgresql://db/app")
    events: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        postgres_runtime.PROCESS_POSTGRES_RUNTIME,
        "start",
        lambda *, dsn: events.append(("start", dsn)),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: events.append(("close", None)),
    )
    monkeypatch.setattr(worker, "make_model_registry_store", lambda: object())
    monkeypatch.setattr(worker, "prewarm_models", lambda *_args, **_kwargs: 0)
    monkeypatch.setattr(
        worker.TranslationWorker,
        "run_forever",
        lambda *_args, **_kwargs: [],
    )
    if backend == "postgres":
        monkeypatch.setattr(
            "edc_translation.postgres_backend.make_postgres_work_queue",
            lambda **_kwargs: object(),
        )
    else:
        monkeypatch.setattr(
            worker,
            "_kafka_runtime_settings_from_env",
            lambda: ("broker:9092", "workers", ("translation.jobs",)),
        )
        monkeypatch.setattr(
            "edc_translation.kafka_backend.make_kafka_work_queue",
            lambda **_kwargs: object(),
        )

    assert worker.main(["--queue-backend", backend, "--max-items", "1"]) == 0
    assert events == [("start", "postgresql://db/app"), ("close", None)]


def test_primary_cli_operational_command_owns_runtime_and_closes_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import cli, postgres_runtime

    events: list[str] = []
    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        lambda: events.append("start"),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: events.append("close"),
    )

    def fail(_args: Any) -> int:
        events.append("execute")
        raise RuntimeError("operation failed")

    monkeypatch.setattr(cli, "_execute_command", fail)

    with pytest.raises(RuntimeError, match="operation failed"):
        cli.main(["job-status", "job-1"])
    assert events == ["start", "execute", "close"]


@pytest.mark.parametrize(
    "argv",
    [
        ["list-engines"],
        ["discover-env"],
        ["runtime-readiness"],
        ["bhs-check"],
    ],
)
def test_primary_cli_metadata_commands_stay_offline(
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
) -> None:
    from edc_translation import cli, postgres_runtime

    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        lambda: (_ for _ in ()).throw(
            AssertionError("offline command started runtime")
        ),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: (_ for _ in ()).throw(AssertionError("offline command closed runtime")),
    )
    monkeypatch.setattr(cli, "_execute_command", lambda _args: 37)

    assert cli.main(argv) == 37


def test_mcp_list_tools_stays_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    from edc_translation import mcp, postgres_runtime

    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        lambda: (_ for _ in ()).throw(AssertionError("list-tools connected")),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: (_ for _ in ()).throw(AssertionError("list-tools closed runtime")),
    )

    assert mcp.main(["--list-tools"]) == 0


def test_mcp_tool_call_starts_and_closes_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp, postgres_runtime

    events: list[str] = []
    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        lambda: events.append("start"),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: events.append("close"),
    )
    monkeypatch.setattr(
        mcp,
        "call_tool",
        lambda *_args, **_kwargs: events.append("call") or {"ok": True},
    )

    assert mcp.main(["--call-tool", "translation_list_engines"]) == 0
    assert events == ["start", "call", "close"]


@pytest.mark.parametrize(
    ("surface", "backend_env"),
    [
        ("api", "EDC_TRANSLATION_GOVERNANCE_BACKEND"),
        ("api", "EDC_TRANSLATION_MODEL_REGISTRY_BACKEND"),
        ("mcp", "EDC_TRANSLATION_GOVERNANCE_BACKEND"),
        ("mcp", "EDC_TRANSLATION_MODEL_REGISTRY_BACKEND"),
    ],
)
def test_api_and_mcp_readiness_include_all_postgres_backends(
    monkeypatch: pytest.MonkeyPatch,
    surface: str,
    backend_env: str,
) -> None:
    from edc_translation import api, mcp_http

    _clear_postgres_backend_env(monkeypatch)
    monkeypatch.setenv(backend_env, "postgres")
    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_DSN", raising=False)
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setattr(
        api,
        "probe_identity_configuration",
        lambda *_args, **_kwargs: {
            "required": False,
            "ok": True,
            "detail": "disabled_local",
        },
    )
    monkeypatch.setattr(
        api, "browser_security_configuration_status", lambda: (True, "configured")
    )
    monkeypatch.setattr(api, "model_runtime_probes", lambda: {})

    if surface == "api":
        ready, dependencies = api._evaluate_readyz_dependencies()
        assert ready is False
        assert dependencies["probes"]["postgres"]["detail"].endswith(
            "required_when_backend_postgres"
        )
    else:
        with pytest.raises(HTTPException) as raised:
            mcp_http.ready()
        assert raised.value.status_code == 503
        assert raised.value.detail["checks"]["postgres"] == "unavailable"


def test_api_lifespan_starts_before_serving_and_closes_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import api, postgres_runtime

    events: list[str] = []

    class MetricsServer:
        def start(self) -> None:
            events.append("metrics-start")

        def close(self) -> None:
            events.append("metrics-close")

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

    asyncio.run(run_lifespan())

    assert events == [
        "postgres-start",
        "metrics-start",
        "serve",
        "metrics-close",
        "postgres-close",
    ]


def test_mcp_lifespan_drains_executors_before_closing_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp_http, postgres_runtime

    events: list[str] = []

    class Executor:
        def __init__(self, name: str) -> None:
            self.name = name

        def shutdown(self, *, wait: bool, cancel_futures: bool) -> None:
            assert wait is False
            assert cancel_futures is True
            events.append(f"drain-{self.name}")

    monkeypatch.setattr(mcp_http, "_MCP_TOOL_EXECUTOR", Executor("tool"))
    monkeypatch.setattr(mcp_http, "_MCP_AUDIT_EXECUTOR", Executor("audit"))
    monkeypatch.setattr(mcp_http, "_MCP_TOOL_FUTURES", set())
    monkeypatch.setattr(mcp_http, "_MCP_AUDIT_FUTURES", set())
    monkeypatch.setattr(mcp_http, "_MCP_EXECUTOR_DRAINING", False)
    monkeypatch.setattr(mcp_http, "metrics_server_from_env", lambda: None)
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
        async with mcp_http._app_lifespan(mcp_http.app):
            events.append("serve")

    asyncio.run(run_lifespan())

    assert events == [
        "postgres-start",
        "serve",
        "drain-tool",
        "drain-audit",
        "postgres-close",
    ]


def _configure_mcp_cleanup_scenario(
    monkeypatch: pytest.MonkeyPatch,
    events: list[str],
    *,
    metrics_error: Exception | None = None,
    drain_error: Exception | None = None,
) -> None:
    from edc_translation import mcp_http, postgres_runtime

    class MetricsServer:
        def start(self) -> None:
            events.append("metrics-start")

        def close(self) -> None:
            events.append("metrics-close")
            if metrics_error is not None:
                raise metrics_error

    def drain(*, timeout_seconds: float | None = None) -> None:
        assert timeout_seconds == mcp_http.MCP_EXECUTOR_SHUTDOWN_TIMEOUT_SECONDS
        events.append("executor-drain")
        if drain_error is not None:
            raise drain_error

    monkeypatch.delenv(mcp_http.MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR, raising=False)
    monkeypatch.setattr(mcp_http, "metrics_server_from_env", MetricsServer)
    monkeypatch.setattr(
        mcp_http,
        "_ensure_mcp_executors",
        lambda: events.append("executor-start") or (object(), object()),
    )
    monkeypatch.setattr(mcp_http, "_drain_mcp_executors", drain)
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


def test_mcp_metrics_failure_still_drains_and_closes_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp_http

    events: list[str] = []
    _configure_mcp_cleanup_scenario(
        monkeypatch,
        events,
        metrics_error=RuntimeError("metrics cleanup failed"),
    )

    async def run_lifespan() -> None:
        async with mcp_http._app_lifespan(mcp_http.app):
            events.append("serve")

    with pytest.raises(RuntimeError, match="metrics cleanup failed"):
        asyncio.run(run_lifespan())
    assert events[-3:] == ["executor-drain", "metrics-close", "postgres-close"]


def test_mcp_ordinary_cleanup_failures_are_grouped_and_close_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp_http

    events: list[str] = []
    _configure_mcp_cleanup_scenario(
        monkeypatch,
        events,
        metrics_error=RuntimeError("metrics cleanup failed"),
        drain_error=RuntimeError("executor drain failed"),
    )

    async def run_lifespan() -> None:
        async with mcp_http._app_lifespan(mcp_http.app):
            events.append("serve")

    with pytest.raises(ExceptionGroup, match="multiple MCP") as raised:
        asyncio.run(run_lifespan())
    assert events[-3:] == ["executor-drain", "metrics-close", "postgres-close"]
    assert [type(error) for error in raised.value.exceptions] == [
        RuntimeError,
        RuntimeError,
    ]
    assert [str(error) for error in raised.value.exceptions] == [
        "executor drain failed",
        "metrics cleanup failed",
    ]


def test_mcp_cleanup_failures_do_not_mask_active_application_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp_http

    events: list[str] = []
    _configure_mcp_cleanup_scenario(
        monkeypatch,
        events,
        metrics_error=RuntimeError("metrics cleanup failed"),
        drain_error=RuntimeError("executor drain failed"),
    )

    async def run_lifespan() -> None:
        async with mcp_http._app_lifespan(mcp_http.app):
            events.append("serve")
            raise ValueError("application body failed")

    with pytest.raises(ValueError, match="application body failed") as raised:
        asyncio.run(run_lifespan())
    assert events[-3:] == ["executor-drain", "metrics-close", "postgres-close"]
    notes = getattr(raised.value, "__notes__", [])
    assert any("metrics.close" in note for note in notes)
    assert any("executor.drain" in note for note in notes)


def test_mcp_invalid_shutdown_timeout_fails_before_resources_without_wedging(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp_http, postgres_runtime

    monkeypatch.setattr(mcp_http, "_MCP_TOOL_EXECUTOR", None)
    monkeypatch.setattr(mcp_http, "_MCP_AUDIT_EXECUTOR", None)
    monkeypatch.setattr(mcp_http, "_MCP_TOOL_FUTURES", set())
    monkeypatch.setattr(mcp_http, "_MCP_AUDIT_FUTURES", set())
    monkeypatch.setattr(mcp_http, "_MCP_EXECUTOR_DRAINING", False)
    original = mcp_http._ensure_mcp_executors()
    events: list[str] = []
    monkeypatch.setenv(mcp_http.MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR, "nan")
    monkeypatch.setattr(
        mcp_http,
        "metrics_server_from_env",
        lambda: events.append("metrics-created"),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "start_process_postgres_runtime_if_configured",
        lambda: events.append("postgres-start"),
    )

    async def run_lifespan() -> None:
        async with mcp_http._app_lifespan(mcp_http.app):
            events.append("serve")

    with pytest.raises(
        mcp_http.McpExecutorShutdownError,
        match="must be between",
    ):
        asyncio.run(run_lifespan())
    assert events == []
    assert mcp_http._MCP_EXECUTOR_DRAINING is False
    assert mcp_http._ensure_mcp_executors() == original

    monkeypatch.setenv(mcp_http.MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR, "0.1")
    mcp_http._drain_mcp_executors()


def test_mcp_tracks_tool_and_audit_futures_until_each_operation_finishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp_http

    release = Event()
    tool_started = Event()
    audit_started = Event()
    tool_callback_finished = Event()
    audit_callback_finished = Event()
    monkeypatch.setattr(
        mcp_http,
        "_MCP_TOOL_EXECUTOR",
        ThreadPoolExecutor(max_workers=1, thread_name_prefix="test-tracked-tool"),
    )
    monkeypatch.setattr(
        mcp_http,
        "_MCP_AUDIT_EXECUTOR",
        ThreadPoolExecutor(max_workers=1, thread_name_prefix="test-tracked-audit"),
    )
    monkeypatch.setattr(mcp_http, "_MCP_TOOL_FUTURES", set())
    monkeypatch.setattr(mcp_http, "_MCP_AUDIT_FUTURES", set())
    monkeypatch.setattr(mcp_http, "_MCP_EXECUTOR_DRAINING", False)

    def run(started: Event) -> str:
        started.set()
        release.wait(timeout=2.0)
        return "done"

    tool = mcp_http._submit_mcp_future("tool", run, tool_started)
    audit = mcp_http._submit_mcp_future("audit", run, audit_started)
    tool.add_done_callback(lambda _future: tool_callback_finished.set())
    audit.add_done_callback(lambda _future: audit_callback_finished.set())
    assert tool_started.wait(timeout=1.0)
    assert audit_started.wait(timeout=1.0)
    assert tool in mcp_http._MCP_TOOL_FUTURES
    assert audit in mcp_http._MCP_AUDIT_FUTURES

    release.set()
    assert tool.result(timeout=1.0) == "done"
    assert audit.result(timeout=1.0) == "done"
    assert tool_callback_finished.wait(timeout=1.0)
    assert audit_callback_finished.wait(timeout=1.0)
    assert mcp_http._MCP_TOOL_FUTURES == set()
    assert mcp_http._MCP_AUDIT_FUTURES == set()
    mcp_http._drain_mcp_executors(timeout_seconds=0.5)


def test_mcp_shutdown_survivor_attempts_cleanup_then_fail_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import mcp_http, postgres_runtime

    class FailStopCalled(BaseException):
        def __init__(self, exit_code: int) -> None:
            self.exit_code = exit_code

    events: list[str] = []
    started = Event()
    release = Event()
    queued_ran = Event()
    old_tool_executor = ThreadPoolExecutor(
        max_workers=1, thread_name_prefix="test-mcp-tool"
    )
    old_audit_executor = ThreadPoolExecutor(
        max_workers=1, thread_name_prefix="test-mcp-audit"
    )
    monkeypatch.setattr(mcp_http, "_MCP_TOOL_EXECUTOR", old_tool_executor)
    monkeypatch.setattr(mcp_http, "_MCP_AUDIT_EXECUTOR", old_audit_executor)
    monkeypatch.setattr(mcp_http, "_MCP_TOOL_FUTURES", set())
    monkeypatch.setattr(mcp_http, "_MCP_AUDIT_FUTURES", set())
    monkeypatch.setattr(mcp_http, "_MCP_EXECUTOR_DRAINING", False)
    monkeypatch.setenv(mcp_http.MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR, "0.05")

    class MetricsServer:
        def start(self) -> None:
            events.append("metrics-start")

        def close(self) -> None:
            events.append("metrics-close")

    def terminate(exit_code: int) -> None:
        events.append(f"process-exit:{exit_code}")
        raise FailStopCalled(exit_code)

    monkeypatch.setattr(mcp_http, "metrics_server_from_env", MetricsServer)
    monkeypatch.setattr(
        mcp_http,
        "_flush_critical_logging",
        lambda: events.append("logging-flush"),
    )
    monkeypatch.setattr(mcp_http, "_terminate_process", terminate)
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

    def blocked_tool() -> str:
        started.set()
        release.wait(timeout=2.0)
        return "finished"

    running = mcp_http._submit_mcp_future("tool", blocked_tool)
    assert started.wait(timeout=1.0)
    queued = mcp_http._submit_mcp_future("tool", queued_ran.set)

    async def first_lifespan() -> None:
        async with mcp_http._app_lifespan(mcp_http.app):
            events.append("serve-first")

    shutdown_started = time.monotonic()
    with pytest.raises(FailStopCalled) as raised:
        asyncio.run(first_lifespan())
    assert time.monotonic() - shutdown_started < 1.0
    assert raised.value.exit_code == mcp_http.MCP_EXECUTOR_SURVIVOR_EXIT_CODE
    assert queued.cancelled() is True
    assert queued_ran.is_set() is False
    assert running.done() is False
    assert events[:3] == ["postgres-start", "metrics-start", "serve-first"]
    assert "metrics-close" in events
    assert "postgres-close" in events
    assert "logging-flush" in events
    assert events[-1] == f"process-exit:{mcp_http.MCP_EXECUTOR_SURVIVOR_EXIT_CODE}"
    assert events.index("metrics-close") < events.index(events[-1])
    assert events.index("postgres-close") < events.index(events[-1])
    assert events.index("logging-flush") < events.index(events[-1])
    assert mcp_http._MCP_EXECUTOR_DRAINING is True
    assert mcp_http._MCP_TOOL_EXECUTOR is old_tool_executor
    with pytest.raises(mcp_http.McpExecutorShutdownError, match="are draining"):
        mcp_http._ensure_mcp_executors()

    release.set()
    assert running.result(timeout=1.0) == "finished"
    mcp_http._drain_mcp_executors(timeout_seconds=0.5)
    assert mcp_http._MCP_EXECUTOR_DRAINING is False
    assert mcp_http._MCP_TOOL_EXECUTOR is None
    assert mcp_http._MCP_AUDIT_EXECUTOR is None

    new_tool_executor, new_audit_executor = mcp_http._ensure_mcp_executors()
    assert new_tool_executor is not old_tool_executor
    assert new_audit_executor is not old_audit_executor
    mcp_http._drain_mcp_executors(timeout_seconds=0.5)


def test_mcp_survivor_blocked_cleanup_and_logging_cannot_delay_fail_stop() -> None:
    from edc_translation import mcp_http

    class FailStopCalled(BaseException):
        pass

    release = Event()
    started = {name: Event() for name in ("metrics", "postgres", "logging")}
    finished = {name: Event() for name in started}

    def drain() -> None:
        raise mcp_http.McpExecutorSurvivorError("executor survivor")

    def block(name: str) -> None:
        started[name].set()
        try:
            release.wait(timeout=3.0)
        finally:
            finished[name].set()

    def terminate(_exit_code: int) -> None:
        raise FailStopCalled

    started_at = time.monotonic()
    try:
        with pytest.raises(FailStopCalled):
            mcp_http._run_mcp_lifespan_cleanup(
                metrics_close=lambda: block("metrics"),
                executor_drain=drain,
                postgres_close=lambda: block("postgres"),
                logging_flush=lambda: block("logging"),
                process_exit=terminate,
            )
        assert time.monotonic() - started_at < 1.5
        assert all(event.is_set() for event in started.values())
    finally:
        release.set()
    assert all(event.wait(timeout=0.5) for event in finished.values())


def test_mcp_shutdown_survivor_exits_isolated_process_with_fixed_code() -> None:
    from edc_translation import mcp_http

    code = "\n".join(
        (
            "from functools import partial",
            "from threading import Event",
            "from edc_translation import mcp_http",
            "never = Event()",
            "started = Event()",
            "def block_forever():",
            "    started.set()",
            "    never.wait()",
            "mcp_http._submit_mcp_future('tool', block_forever)",
            "assert started.wait(timeout=2.0)",
            "print('READY', flush=True)",
            "input()",
            "mcp_http._run_mcp_lifespan_cleanup(",
            "    metrics_close=None,",
            "    executor_drain=partial(",
            "        mcp_http._drain_mcp_executors, timeout_seconds=0.05",
            "    ),",
            "    postgres_close=lambda: None,",
            "    logging_flush=mcp_http._flush_critical_logging,",
            "    process_exit=mcp_http._terminate_process,",
            ")",
            "raise SystemExit(99)",
        )
    )
    env = os.environ.copy()
    env.pop(mcp_http.MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR, None)
    child = subprocess.Popen(
        [sys.executable, "-u", "-c", code],
        cwd=ROOT,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    ready_line: list[str] = []
    ready_read = Event()

    def read_ready() -> None:
        assert child.stdout is not None
        ready_line.append(child.stdout.readline().strip())
        ready_read.set()

    Thread(target=read_ready, daemon=True, name="test-mcp-child-ready").start()
    try:
        assert ready_read.wait(timeout=15.0), "isolated MCP process did not become ready"
        assert ready_line == ["READY"]
        assert child.stdin is not None
        started_at = time.monotonic()
        child.stdin.write("\n")
        child.stdin.flush()
        child.stdin.close()
        child.stdin = None
        stdout, stderr = child.communicate(timeout=3.0)
        elapsed = time.monotonic() - started_at
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2.0)

    assert child.returncode == mcp_http.MCP_EXECUTOR_SURVIVOR_EXIT_CODE
    assert elapsed < 3.0
    assert child.poll() is not None
    assert stdout == ""
    assert "terminating process with exit code" in stderr


def _configure_worker_cleanup_scenario(
    monkeypatch: pytest.MonkeyPatch,
    events: list[str],
    *,
    body_error: Exception | None = None,
    health_error: Exception | None = None,
    postgres_error: Exception | None = None,
) -> None:
    from edc_translation import postgres_runtime, worker

    monkeypatch.setenv("EDC_TRANSLATION_POSTGRES_DSN", "postgresql://db/app")
    monkeypatch.setattr(
        postgres_runtime.PROCESS_POSTGRES_RUNTIME,
        "start",
        lambda *, dsn: events.append(f"postgres-start:{dsn}"),
    )
    monkeypatch.setattr(
        "edc_translation.postgres_backend.make_postgres_work_queue",
        lambda **_kwargs: object(),
    )
    monkeypatch.setattr(worker, "make_model_registry_store", lambda: object())
    monkeypatch.setattr(worker, "prewarm_models", lambda *_args, **_kwargs: 0)

    class Health:
        def stop(self) -> None:
            events.append("health-stop")
            if health_error is not None:
                raise health_error

    monkeypatch.setattr(worker, "_start_health_server", lambda *_args: Health())

    def run_forever(*_args: Any, **_kwargs: Any) -> list[Any]:
        events.append("worker-run")
        if body_error is not None:
            raise body_error
        return []

    monkeypatch.setattr(worker.TranslationWorker, "run_forever", run_forever)

    def close_postgres() -> None:
        events.append("postgres-close")
        if postgres_error is not None:
            raise postgres_error

    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        close_postgres,
    )


def test_worker_health_cleanup_failure_still_attempts_postgres_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import worker

    events: list[str] = []
    _configure_worker_cleanup_scenario(
        monkeypatch,
        events,
        health_error=RuntimeError("health cleanup failed"),
    )

    with pytest.raises(RuntimeError, match="health cleanup failed"):
        worker.main(["--queue-backend", "postgres", "--max-items", "1"])
    assert events[-2:] == ["health-stop", "postgres-close"]


def test_worker_cleanup_failures_are_aggregated_without_masking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import worker

    events: list[str] = []
    _configure_worker_cleanup_scenario(
        monkeypatch,
        events,
        health_error=RuntimeError("health cleanup failed"),
        postgres_error=OSError("postgres cleanup failed"),
    )

    with pytest.raises(ExceptionGroup, match="multiple worker") as raised:
        worker.main(["--queue-backend", "postgres", "--max-items", "1"])
    assert events[-2:] == ["health-stop", "postgres-close"]
    assert [type(error) for error in raised.value.exceptions] == [RuntimeError, OSError]


def test_worker_cleanup_failures_do_not_mask_active_worker_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import worker

    events: list[str] = []
    _configure_worker_cleanup_scenario(
        monkeypatch,
        events,
        body_error=ValueError("worker body failed"),
        health_error=RuntimeError("health cleanup failed"),
        postgres_error=OSError("postgres cleanup failed"),
    )

    with pytest.raises(ValueError, match="worker body failed") as raised:
        worker.main(["--queue-backend", "postgres", "--max-items", "1"])
    assert events[-2:] == ["health-stop", "postgres-close"]
    notes = getattr(raised.value, "__notes__", [])
    assert any("health.stop" in note for note in notes)
    assert any("postgres.close" in note for note in notes)


def test_worker_health_thread_start_failure_releases_bound_listener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import worker

    events: list[str] = []

    class Server:
        def serve_forever(self) -> None:
            return None

        def server_close(self) -> None:
            events.append("server-close")

    class Thread:
        def __init__(self, **_kwargs: Any) -> None:
            return None

        def start(self) -> None:
            raise RuntimeError("thread unavailable")

    monkeypatch.setattr(worker, "HTTPServer", lambda *_args, **_kwargs: Server())
    monkeypatch.setattr(worker.threading, "Thread", Thread)

    with pytest.raises(RuntimeError, match="failed to start"):
        worker._start_health_server(worker.WorkerRuntimeSettings(), 18091)
    assert events == ["server-close"]


def test_worker_health_stop_is_bounded_and_reports_surviving_thread() -> None:
    from edc_translation.worker import WorkerHealthServer

    events: list[str] = []

    class Server:
        def shutdown(self) -> None:
            events.append("shutdown")

        def server_close(self) -> None:
            events.append("server-close")

    class SurvivingThread:
        name = "worker-health-test"

        def join(self, timeout: float | None = None) -> None:
            assert timeout is not None

        def is_alive(self) -> bool:
            return True

    health = WorkerHealthServer(Server(), SurvivingThread())  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="did not stop within"):
        health.stop(timeout=0.05)
    assert events == ["shutdown", "server-close"]


def test_data_plane_lifecycle_closes_transport_before_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edc_translation import data_plane_daemon, postgres_runtime

    events: list[str] = []
    monkeypatch.setenv("EDC_TRANSLATION_POSTGRES_DSN", "postgresql://db/app")
    monkeypatch.setenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", "broker:9092")
    monkeypatch.setattr(
        postgres_runtime.PROCESS_POSTGRES_RUNTIME,
        "start",
        lambda *, dsn: events.append(f"postgres-start:{dsn}"),
    )
    monkeypatch.setattr(
        postgres_runtime,
        "close_process_postgres_runtime",
        lambda: events.append("postgres-close"),
    )
    monkeypatch.setattr(
        data_plane_daemon,
        "make_postgres_outbox",
        lambda _dsn: events.append("outbox-store") or object(),
    )

    class Transport:
        def close(self) -> None:
            events.append("transport-close")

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

    monkeypatch.setattr(
        data_plane_daemon,
        "OutboxPublisherDaemon",
        lambda *_args, **_kwargs: events.append("daemon-create") or Daemon(),
    )

    class HealthServer:
        def shutdown(self) -> None:
            events.append("health-shutdown")

        def server_close(self) -> None:
            events.append("health-close")

    monkeypatch.setattr(
        data_plane_daemon,
        "_start_health_server",
        lambda *_args, **_kwargs: events.append("health-start") or HealthServer(),
    )

    assert (
        data_plane_daemon.main(["outbox-publisher", "--once", "--health-port", "18092"])
        == 0
    )
    assert events == [
        "postgres-start:postgresql://db/app",
        "outbox-store",
        "transport-create",
        "daemon-create",
        "health-start",
        "run-once",
        "health-shutdown",
        "health-close",
        "transport-close",
        "postgres-close",
    ]
