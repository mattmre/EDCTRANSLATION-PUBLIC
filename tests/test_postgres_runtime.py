"""Focused tests for Phase 3A process Postgres runtime safety."""

from __future__ import annotations

import importlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock

import pytest

from edc_translation.postgres_runtime import (
    PROCESS_POSTGRES_RUNTIME,
    FixedConnectionSource,
    ProcessPostgresRuntimeManager,
    PostgresRuntime,
    PostgresRuntimeSettings,
    close_process_postgres_runtime,
    coerce_connection_source,
    connection_scope,
    postgres_backends_configured,
    start_process_postgres_runtime_if_configured,
)


@pytest.fixture(autouse=True)
def _reset_process_runtime():
    PROCESS_POSTGRES_RUNTIME.reset()
    yield
    PROCESS_POSTGRES_RUNTIME.reset()


class _FakeCursor:
    def __init__(self, connection: "_FakeConn") -> None:
        self.connection = connection

    def __enter__(self) -> "_FakeCursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> None:
        self.connection.executed.append((sql, params or {}))
        if self.connection.fail_once and "SELECT 1" in sql:
            self.connection.fail_once = False
            raise RuntimeError("broken idle connection")

    def fetchone(self) -> Any:
        if self.connection.rows:
            return self.connection.rows.pop(0)
        return None

    def fetchall(self) -> list[Any]:
        rows = list(self.connection.rows)
        self.connection.rows.clear()
        return rows


class _FakeConn:
    def __init__(self) -> None:
        self.executed: list[tuple[str, dict[str, Any]]] = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self.autocommit = False
        self.rows: list[Any] = []
        self.fail_once = False
        self.lease_id = 0

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed = True


class _LeaseSource:
    """ConnectionSource that hands out distinct fake connections per lease."""

    def __init__(self) -> None:
        self.leases: list[_FakeConn] = []
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()
        self.max_size = 2
        self._condition = threading.Condition(self._lock)
        self.acquire_timeout = 0.2

    @contextmanager
    def connection(self):
        deadline = time.monotonic() + self.acquire_timeout
        with self._condition:
            while self.active >= self.max_size:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("pool exhausted")
                self._condition.wait(timeout=remaining)
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        conn = _FakeConn()
        conn.lease_id = len(self.leases) + 1
        self.leases.append(conn)
        try:
            yield conn
        finally:
            with self._condition:
                self.active -= 1
                self._condition.notify_all()


def test_import_with_postgres_backends_does_no_connect_or_migrate(monkeypatch):
    """P3-DB-001: import-time construction is inert even with postgres env."""

    connect_calls: list[Any] = []
    migrate_calls: list[Any] = []

    def boom_connect(*_a, **_k):
        connect_calls.append(1)
        raise AssertionError("connect must not run at import")

    def boom_ensure(*_a, **_k):
        migrate_calls.append(1)
        raise AssertionError("migrate must not run at import")

    monkeypatch.setenv("EDC_TRANSLATION_JOB_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_QUEUE_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_REGISTRY_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_GOVERNANCE_BACKEND", "postgres")
    monkeypatch.setenv(
        "EDC_TRANSLATION_POSTGRES_DSN",
        "postgresql://user:secret@db.invalid:5432/edc",
    )

    import edc_translation.postgres_backend as pb

    monkeypatch.setattr(pb, "connect", boom_connect)
    monkeypatch.setattr(pb, "ensure_schema", boom_ensure)

    # Reload service after env so DEFAULT_* rebuild with postgres factories.
    import edc_translation.service as service

    importlib.reload(service)

    assert connect_calls == []
    assert migrate_calls == []
    # Factories must still return adapters without I/O.
    repo = pb.make_postgres_job_repository()
    assert repo is not None
    assert connect_calls == []
    assert migrate_calls == []

    # Restore local defaults for other tests that import service.
    # Service callables resolve DEFAULT_* repositories at call time so modules
    # that bound names at import (api) stay consistent after this reload.
    monkeypatch.delenv("EDC_TRANSLATION_JOB_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_MODEL_REGISTRY_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_GOVERNANCE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_DSN", raising=False)
    importlib.reload(service)


def test_settings_validate_bounds():
    with pytest.raises(ValueError):
        PostgresRuntimeSettings(dsn="postgresql://db/app", min_size=5, max_size=2)
    with pytest.raises(ValueError):
        PostgresRuntimeSettings(dsn="")
    with pytest.raises(ValueError, match="max_waiting"):
        PostgresRuntimeSettings(dsn="postgresql://db/app", max_waiting=0)
    with pytest.raises(ValueError, match="readiness_timeout_seconds"):
        PostgresRuntimeSettings(
            dsn="postgresql://db/app",
            timeout_seconds=0.5,
            readiness_timeout_seconds=1.0,
        )


def test_settings_from_env_honors_supplied_mapping(monkeypatch):
    monkeypatch.setenv("EDC_TRANSLATION_POSTGRES_POOL_MAX_SIZE", "99")
    monkeypatch.setenv("EDC_TRANSLATION_POSTGRES_CONNECT_TIMEOUT_SECONDS", "99")
    settings = PostgresRuntimeSettings.from_env(
        env={
            "EDC_TRANSLATION_POSTGRES_DSN": "postgresql://mapped/app",
            "EDC_TRANSLATION_POSTGRES_POOL_MIN_SIZE": "2",
            "EDC_TRANSLATION_POSTGRES_POOL_MAX_SIZE": "4",
            "EDC_TRANSLATION_POSTGRES_POOL_TIMEOUT_SECONDS": "2.5",
            "EDC_TRANSLATION_POSTGRES_POOL_MAX_WAITING": "7",
            "EDC_TRANSLATION_POSTGRES_READINESS_TIMEOUT_SECONDS": "0.25",
            "EDC_TRANSLATION_POSTGRES_CONNECT_TIMEOUT_SECONDS": "3",
            "EDC_TRANSLATION_POSTGRES_STATEMENT_TIMEOUT_MS": "1500",
            "EDC_TRANSLATION_POSTGRES_LOCK_TIMEOUT_MS": "1200",
            "EDC_TRANSLATION_POSTGRES_IDLE_TRANSACTION_TIMEOUT_MS": "2000",
        }
    )

    assert settings.dsn == "postgresql://mapped/app"
    assert settings.min_size == 2
    assert settings.max_size == 4
    assert settings.timeout_seconds == 2.5
    assert settings.max_waiting == 7
    assert settings.readiness_timeout_seconds == 0.25
    assert settings.connect_timeout_seconds == 3
    assert settings.statement_timeout_ms == 1500
    assert settings.lock_timeout_ms == 1200
    assert settings.idle_transaction_timeout_ms == 2000


def test_settings_from_env_rejects_unbounded_waiters():
    with pytest.raises(ValueError, match="between 1 and 10000"):
        PostgresRuntimeSettings.from_env(
            env={
                "EDC_TRANSLATION_POSTGRES_DSN": "postgresql://mapped/app",
                "EDC_TRANSLATION_POSTGRES_POOL_MAX_WAITING": "0",
            }
        )


def test_concurrent_start_opens_and_migrates_once(monkeypatch):
    opens: list[int] = []
    migrates: list[int] = []
    lock = threading.Lock()

    class _Pool:
        closed = False

        def __init__(self, *a, **k):
            pass

        def open(self, wait=True, timeout=None):
            with lock:
                opens.append(1)
            time.sleep(0.05)

        def connection(self, timeout=None):
            @contextmanager
            def _cm():
                conn = _FakeConn()
                yield conn

            return _cm()

        def close(self, timeout=None):
            self.closed = True

        def get_stats(self):
            return {"pool_size": 1, "pool_available": 1, "requests_waiting": 0}

    def fake_build(self):
        return _Pool()

    def fake_ensure(conn):
        with lock:
            migrates.append(1)

    monkeypatch.setattr(PostgresRuntime, "_build_pool", fake_build)
    monkeypatch.setattr("edc_translation.postgres_backend.ensure_schema", fake_ensure)

    settings = PostgresRuntimeSettings(
        dsn="postgresql://db/app",
        min_size=1,
        max_size=2,
        timeout_seconds=2.0,
    )
    runtime = PostgresRuntime(settings)

    def starter():
        runtime.start()

    threads = [threading.Thread(target=starter) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert runtime.started
    assert len(opens) == 1
    assert len(migrates) == 1
    runtime.close()
    assert runtime.closed or not runtime.started
    runtime.close()  # idempotent


def test_start_failure_closes_resources(monkeypatch):
    closed = {"n": 0}

    class _Pool:
        closed = False

        def open(self, wait=True, timeout=None):
            raise RuntimeError("cannot connect password=super-secret")

        def close(self, timeout=None):
            closed["n"] += 1
            self.closed = True

    monkeypatch.setattr(PostgresRuntime, "_build_pool", lambda self: _Pool())
    runtime = PostgresRuntime(PostgresRuntimeSettings(dsn="postgresql://db/app"))
    with pytest.raises(RuntimeError, match="cannot connect"):
        runtime.start()
    assert closed["n"] == 1
    assert not runtime.started


def test_start_retries_retained_failed_cleanup_before_building_replacement(
    monkeypatch,
):
    events: list[str] = []

    class _FailedPool:
        closed = False

        def __init__(self) -> None:
            self.close_calls = 0

        def open(self, wait=True, timeout=None):
            events.append("failed_open")
            raise RuntimeError("startup failed")

        def close(self, timeout=None):
            self.close_calls += 1
            events.append(f"failed_close_{self.close_calls}")
            if self.close_calls == 1:
                raise RuntimeError("startup cleanup failed")
            self.closed = True

    class _ReadyPool:
        closed = False

        def open(self, wait=True, timeout=None):
            events.append("ready_open")

        def connection(self, timeout=None):
            @contextmanager
            def _cm():
                yield _FakeConn()

            return _cm()

        def close(self, timeout=None):
            self.closed = True

    failed_pool = _FailedPool()
    ready_pool = _ReadyPool()
    pools = iter((failed_pool, ready_pool))

    def build_pool(_runtime):
        pool = next(pools)
        events.append("build_failed" if pool is failed_pool else "build_ready")
        return pool

    monkeypatch.setattr(PostgresRuntime, "_build_pool", build_pool)
    monkeypatch.setattr(
        "edc_translation.postgres_backend.ensure_schema", lambda conn: None
    )
    runtime = PostgresRuntime(PostgresRuntimeSettings(dsn="postgresql://db/app"))

    with pytest.raises(RuntimeError, match="startup cleanup failed"):
        runtime.start()

    assert runtime._pool is failed_pool
    assert not runtime.started
    runtime.start()

    assert failed_pool.close_calls == 2
    assert runtime.require_pool() is ready_pool
    assert events.index("failed_close_2") < events.index("build_ready")
    runtime.close()


def test_per_operation_lease_and_rollback_isolation():
    source = _LeaseSource()

    def op_a():
        with connection_scope(source) as conn:
            conn.cursor().execute("UPDATE a")
            conn.rollback()
            return conn.lease_id

    def op_b():
        with connection_scope(source) as conn:
            conn.cursor().execute("UPDATE b")
            conn.commit()
            return conn.lease_id

    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(op_a)
        fb = pool.submit(op_b)
        id_a = fa.result()
        id_b = fb.result()

    assert id_a != id_b
    assert source.leases[id_a - 1].rollbacks == 1
    assert source.leases[id_b - 1].commits == 1
    assert source.leases[id_a - 1].commits == 0
    assert source.active == 0


def test_bounded_exhaustion_and_release():
    source = _LeaseSource()
    source.max_size = 1
    source.acquire_timeout = 0.15
    entered = threading.Event()
    release = threading.Event()

    def holder():
        with connection_scope(source) as conn:
            entered.set()
            release.wait(timeout=2)
            conn.commit()

    t = threading.Thread(target=holder)
    t.start()
    assert entered.wait(timeout=1)
    with pytest.raises(TimeoutError):
        with connection_scope(source):
            pass
    release.set()
    t.join(timeout=2)
    # After release, acquire succeeds again (no replay).
    with connection_scope(source) as conn:
        conn.cursor().execute("SELECT recovery")
        conn.commit()
    assert source.active == 0


def test_fixed_connection_construction_still_works():
    from edc_translation.postgres_backend import _execute_none

    conn = _FakeConn()
    # Fixed DbConnection still works through helpers (identity scope).
    _execute_none(conn, "SELECT 1", {})
    assert conn.commits == 1
    assert conn.executed[0][0] == "SELECT 1"
    # ConnectionSource leases are distinct from fixed connections.
    source = FixedConnectionSource(conn)
    with connection_scope(source) as leased:
        assert leased is conn


def test_psycopg_shaped_connection_property_is_fixed_connection():
    class PsycopgShapedConnection(_FakeConn):
        @property
        def connection(self) -> object:
            # psycopg.Connection exposes this non-callable compatibility
            # property, which must not satisfy ConnectionSource at runtime.
            return object()

    conn = PsycopgShapedConnection()
    source = coerce_connection_source(conn)

    assert isinstance(source, FixedConnectionSource)
    with connection_scope(conn) as leased:
        assert leased is conn


def test_readiness_redacts_errors_and_reports_closed():
    runtime = PostgresRuntime(PostgresRuntimeSettings(dsn="postgresql://u:p@h/db"))
    probe = runtime.readiness()
    assert probe["ok"] is False
    assert probe["detail"] == "runtime_closed"
    assert "postgresql://" not in str(probe)
    assert "u:p@" not in str(probe)


def test_process_manager_reopenable(monkeypatch):
    opens = {"n": 0}

    class _Pool:
        closed = False

        def open(self, wait=True, timeout=None):
            opens["n"] += 1

        def connection(self, timeout=None):
            @contextmanager
            def _cm():
                yield _FakeConn()

            return _cm()

        def close(self, timeout=None):
            self.closed = True

        def get_stats(self):
            return {"pool_size": 1, "pool_available": 1, "requests_waiting": 0}

    monkeypatch.setattr(PostgresRuntime, "_build_pool", lambda self: _Pool())
    monkeypatch.setattr(
        "edc_translation.postgres_backend.ensure_schema", lambda conn: None
    )

    rt = PROCESS_POSTGRES_RUNTIME.start(dsn="postgresql://db/app")
    assert rt.started
    assert opens["n"] == 1
    close_process_postgres_runtime()
    assert not rt.started
    rt2 = PROCESS_POSTGRES_RUNTIME.start(dsn="postgresql://db/app")
    assert rt2.started
    assert opens["n"] == 2


def test_process_manager_rejects_active_reconfiguration(monkeypatch):
    class _Pool:
        closed = False

        def open(self, wait=True, timeout=None):
            return None

        def connection(self, timeout=None):
            @contextmanager
            def _cm():
                yield _FakeConn()

            return _cm()

        def close(self, timeout=None):
            self.closed = True

    monkeypatch.setattr(PostgresRuntime, "_build_pool", lambda self: _Pool())
    monkeypatch.setattr(
        "edc_translation.postgres_backend.ensure_schema", lambda conn: None
    )
    manager = ProcessPostgresRuntimeManager()
    original = manager.start(
        PostgresRuntimeSettings(dsn="postgresql://db/app", max_size=2)
    )

    with pytest.raises(RuntimeError, match="cannot reconfigure an active"):
        manager.configure(
            PostgresRuntimeSettings(dsn="postgresql://db/app", max_size=3)
        )

    assert manager.get() is original
    assert original.started
    manager.close()


def test_process_manager_serializes_start_with_reconfiguration(monkeypatch):
    start_entered = threading.Event()
    allow_start = threading.Event()
    configure_finished = threading.Event()
    result: dict[str, Any] = {}

    def blocking_start(runtime):
        start_entered.set()
        assert allow_start.wait(timeout=2.0)
        runtime._started = True

    monkeypatch.setattr(PostgresRuntime, "start", blocking_start)
    manager = ProcessPostgresRuntimeManager()
    first = PostgresRuntimeSettings(dsn="postgresql://db/first")
    second = PostgresRuntimeSettings(dsn="postgresql://db/second")

    start_thread = threading.Thread(
        target=lambda: result.setdefault("started", manager.start(first))
    )

    def reconfigure() -> None:
        try:
            manager.configure(second)
        except Exception as exc:
            result["configure_error"] = exc
        finally:
            configure_finished.set()

    start_thread.start()
    assert start_entered.wait(timeout=1.0)
    configure_thread = threading.Thread(target=reconfigure)
    configure_thread.start()
    assert not configure_finished.wait(timeout=0.1)
    allow_start.set()
    start_thread.join(timeout=2.0)
    configure_thread.join(timeout=2.0)

    assert result["started"] is manager.get()
    assert isinstance(result["configure_error"], RuntimeError)
    assert manager.get().settings == first


def test_process_manager_serializes_start_with_close(monkeypatch):
    start_entered = threading.Event()
    allow_start = threading.Event()
    close_finished = threading.Event()
    result: dict[str, Any] = {}

    def blocking_start(runtime):
        start_entered.set()
        assert allow_start.wait(timeout=2.0)
        runtime._started = True

    monkeypatch.setattr(PostgresRuntime, "start", blocking_start)
    manager = ProcessPostgresRuntimeManager()
    settings = PostgresRuntimeSettings(dsn="postgresql://db/app")
    start_thread = threading.Thread(
        target=lambda: result.setdefault("started", manager.start(settings))
    )

    def close() -> None:
        manager.close()
        close_finished.set()

    start_thread.start()
    assert start_entered.wait(timeout=1.0)
    close_thread = threading.Thread(target=close)
    close_thread.start()
    assert not close_finished.wait(timeout=0.1)
    allow_start.set()
    start_thread.join(timeout=2.0)
    close_thread.join(timeout=2.0)

    assert close_finished.is_set()
    assert result["started"] is manager.get()
    assert not result["started"].started


def test_process_manager_prestart_replacement_keeps_sources_current(monkeypatch):
    leased: list[str] = []

    class _Pool:
        closed = False

        def __init__(self, dsn: str) -> None:
            self.dsn = dsn

        def open(self, wait=True, timeout=None):
            return None

        def connection(self, timeout=None):
            @contextmanager
            def _cm():
                conn = _FakeConn()
                conn.dsn = self.dsn  # type: ignore[attr-defined]
                yield conn

            return _cm()

        def close(self, timeout=None):
            self.closed = True

    monkeypatch.setattr(
        PostgresRuntime,
        "_build_pool",
        lambda self: _Pool(self.settings.dsn),
    )
    monkeypatch.setattr(
        "edc_translation.postgres_backend.ensure_schema", lambda conn: None
    )
    manager = ProcessPostgresRuntimeManager()
    manager.configure(PostgresRuntimeSettings(dsn="postgresql://db/first"))
    source = manager.connection_source()
    replacement = manager.configure(
        PostgresRuntimeSettings(dsn="postgresql://db/second")
    )
    replacement.start()

    with connection_scope(source) as conn:
        leased.append(conn.dsn)

    assert leased == ["postgresql://db/second"]
    manager.close()


def test_close_failure_is_observable_and_retains_retry_handle():
    class _Pool:
        closed = False

        def __init__(self) -> None:
            self.close_calls = 0

        def close(self, timeout=None):
            self.close_calls += 1
            if self.close_calls == 1:
                raise RuntimeError("pool close failed")
            self.closed = True

    pool = _Pool()
    runtime = PostgresRuntime(PostgresRuntimeSettings(dsn="postgresql://db/app"))
    runtime._pool = pool
    runtime._started = True
    runtime._accepting_connections = True

    with pytest.raises(RuntimeError, match="pool close failed"):
        runtime.close()

    assert runtime.started
    assert runtime._pool is pool
    with pytest.raises(RuntimeError, match="not started"):
        runtime.require_pool()
    with pytest.raises(RuntimeError, match="shutdown is incomplete"):
        runtime.start()
    runtime.close()
    assert pool.close_calls == 2
    assert not runtime.started
    assert runtime.closed


def test_readiness_uses_separate_checkout_timeout():
    timeouts: list[float | None] = []

    class _Pool:
        closed = False

        def get_stats(self):
            return {"pool_size": 1, "pool_available": 1, "requests_waiting": 0}

        def connection(self, timeout=None):
            timeouts.append(timeout)

            @contextmanager
            def _cm():
                conn = _FakeConn()
                conn.rows = [{"one": 1}]
                yield conn

            return _cm()

    runtime = PostgresRuntime(
        PostgresRuntimeSettings(
            dsn="postgresql://db/app",
            timeout_seconds=5.0,
            readiness_timeout_seconds=0.25,
        )
    )
    runtime._pool = _Pool()
    runtime._started = True
    runtime._accepting_connections = True

    assert runtime.readiness()["ok"] is True
    assert timeouts == [0.25]


def test_readiness_bounds_query_timeout_and_releases_slow_lease():
    configured_timeout_ms: list[int] = []

    class _SlowCursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, sql, params=None):
            if "set_config" in sql:
                configured_timeout_ms.append(int(params["timeout_ms"]))
                assert sql.endswith(", true)")
                return
            if sql == "SELECT 1":
                time.sleep(configured_timeout_ms[-1] / 1_000)
                raise TimeoutError("statement timeout")

    class _SlowConnection:
        autocommit = False

        def cursor(self):
            return _SlowCursor()

    class _Pool:
        closed = False

        def __init__(self) -> None:
            self.active = 0

        def get_stats(self):
            return {"pool_size": 1, "pool_available": 1, "requests_waiting": 0}

        def connection(self, timeout=None):
            @contextmanager
            def _cm():
                self.active += 1
                try:
                    yield _SlowConnection()
                finally:
                    self.active -= 1

            return _cm()

    runtime = PostgresRuntime(
        PostgresRuntimeSettings(
            dsn="postgresql://db/app",
            timeout_seconds=1.0,
            readiness_timeout_seconds=0.05,
        )
    )
    pool = _Pool()
    runtime._pool = pool
    runtime._started = True
    runtime._accepting_connections = True

    started_at = time.monotonic()
    probe = runtime.readiness()
    elapsed = time.monotonic() - started_at

    assert probe == {
        "required": True,
        "ok": False,
        "detail": "probe_failed:TimeoutError",
    }
    assert configured_timeout_ms == [50]
    assert (
        configured_timeout_ms[0] <= runtime.settings.readiness_timeout_seconds * 1_000
    )
    assert elapsed < 0.25
    assert pool.active == 0


def test_close_rejects_new_operations_and_waits_for_commit_before_reopen(
    monkeypatch,
):
    events: list[str] = []
    operation_entered = threading.Event()
    release_operation = threading.Event()
    close_finished = threading.Event()

    class _Pool:
        closed = False

        def __init__(self, name: str) -> None:
            self.name = name

        def open(self, wait=True, timeout=None):
            events.append(f"{self.name}_open")

        def connection(self, timeout=None):
            @contextmanager
            def _cm():
                try:
                    yield _FakeConn()
                except Exception:
                    events.append(f"{self.name}_rollback")
                    raise
                else:
                    events.append(f"{self.name}_commit")

            return _cm()

        def close(self, timeout=None):
            events.append(f"{self.name}_close")
            self.closed = True

    old_pool = _Pool("old")
    new_pool = _Pool("new")
    runtime = PostgresRuntime(
        PostgresRuntimeSettings(
            dsn="postgresql://db/app",
            shutdown_timeout_seconds=1.0,
        )
    )
    runtime._pool = old_pool
    runtime._started = True
    runtime._accepting_connections = True

    def operation() -> None:
        with runtime.connection():
            operation_entered.set()
            assert release_operation.wait(timeout=2.0)
            events.append("old_operation_returned")

    operation_thread = threading.Thread(target=operation)
    operation_thread.start()
    assert operation_entered.wait(timeout=1.0)

    def close() -> None:
        runtime.close()
        events.append("close_returned")
        close_finished.set()

    close_thread = threading.Thread(target=close)
    close_thread.start()
    deadline = time.monotonic() + 1.0
    while runtime._accepting_connections and time.monotonic() < deadline:
        time.sleep(0.005)

    assert not runtime._accepting_connections
    assert not close_finished.is_set()
    with pytest.raises(RuntimeError, match="not accepting"):
        with runtime.connection():
            pass

    release_operation.set()
    operation_thread.join(timeout=2.0)
    close_thread.join(timeout=2.0)

    assert close_finished.is_set()
    assert events.index("old_commit") < events.index("old_close")
    assert events.index("old_close") < events.index("close_returned")
    assert runtime.closed

    monkeypatch.setattr(PostgresRuntime, "_build_pool", lambda self: new_pool)
    monkeypatch.setattr(
        "edc_translation.postgres_backend.ensure_schema", lambda conn: None
    )
    runtime.start()

    assert events.index("close_returned") < events.index("new_open")
    assert runtime.require_pool() is new_pool
    runtime.close()


def test_close_timeout_retains_nonaccepting_pool_until_retry(monkeypatch):
    operation_entered = threading.Event()
    release_operation = threading.Event()

    class _Pool:
        closed = False

        def __init__(self) -> None:
            self.close_calls = 0

        def connection(self, timeout=None):
            @contextmanager
            def _cm():
                yield _FakeConn()

            return _cm()

        def close(self, timeout=None):
            self.close_calls += 1
            self.closed = True

    pool = _Pool()
    runtime = PostgresRuntime(
        PostgresRuntimeSettings(
            dsn="postgresql://db/app",
            shutdown_timeout_seconds=0.1,
        )
    )
    runtime._pool = pool
    runtime._started = True
    runtime._accepting_connections = True

    def operation() -> None:
        with runtime.connection():
            operation_entered.set()
            assert release_operation.wait(timeout=2.0)

    operation_thread = threading.Thread(target=operation)
    operation_thread.start()
    assert operation_entered.wait(timeout=1.0)

    with pytest.raises(TimeoutError, match="1 operation.*in flight"):
        runtime.close()

    assert runtime._pool is pool
    assert pool.close_calls == 0
    assert runtime.started
    assert not runtime._accepting_connections
    with pytest.raises(RuntimeError, match="not accepting"):
        with runtime.connection():
            pass

    replacement_builds: list[int] = []
    monkeypatch.setattr(
        PostgresRuntime,
        "_build_pool",
        lambda self: replacement_builds.append(1),
    )
    with pytest.raises(RuntimeError, match="shutdown is incomplete"):
        runtime.start()
    assert replacement_builds == []

    release_operation.set()
    operation_thread.join(timeout=2.0)
    runtime.close()

    assert pool.close_calls == 1
    assert runtime.closed
    assert not runtime.started


def test_postgres_backends_configured_matrix(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_JOB_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_MODEL_REGISTRY_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_GOVERNANCE_BACKEND", raising=False)
    assert postgres_backends_configured({}) is False
    assert postgres_backends_configured({"EDC_TRANSLATION_JOB_BACKEND": "postgres"})
    assert postgres_backends_configured({"EDC_TRANSLATION_QUEUE_BACKEND": "kafka"})


def test_start_if_configured_honors_complete_supplied_env_mapping(monkeypatch):
    captured: dict[str, Any] = {}

    def fake_start(settings=None, *, dsn=None):
        captured["settings"] = settings
        captured["dsn"] = dsn
        return MagicMock(started=True, closed=False)

    monkeypatch.setattr(PROCESS_POSTGRES_RUNTIME, "start", fake_start)
    env = {
        "EDC_TRANSLATION_JOB_BACKEND": "postgres",
        "EDC_TRANSLATION_POSTGRES_DSN": "postgresql://mapped/app",
        "EDC_TRANSLATION_POSTGRES_POOL_MIN_SIZE": "2",
        "EDC_TRANSLATION_POSTGRES_POOL_MAX_SIZE": "4",
        "EDC_TRANSLATION_POSTGRES_POOL_TIMEOUT_SECONDS": "2.5",
        "EDC_TRANSLATION_POSTGRES_POOL_MAX_WAITING": "7",
        "EDC_TRANSLATION_POSTGRES_POOL_MAX_LIFETIME_SECONDS": "1200",
        "EDC_TRANSLATION_POSTGRES_POOL_MAX_IDLE_SECONDS": "300",
        "EDC_TRANSLATION_POSTGRES_POOL_RECONNECT_TIMEOUT_SECONDS": "45",
        "EDC_TRANSLATION_POSTGRES_POOL_SHUTDOWN_TIMEOUT_SECONDS": "3",
        "EDC_TRANSLATION_POSTGRES_READINESS_TIMEOUT_SECONDS": "0.25",
        "EDC_TRANSLATION_POSTGRES_CONNECT_TIMEOUT_SECONDS": "3",
        "EDC_TRANSLATION_POSTGRES_STATEMENT_TIMEOUT_MS": "1500",
        "EDC_TRANSLATION_POSTGRES_LOCK_TIMEOUT_MS": "1200",
        "EDC_TRANSLATION_POSTGRES_IDLE_TRANSACTION_TIMEOUT_MS": "2000",
    }

    runtime = start_process_postgres_runtime_if_configured(env)
    settings = captured["settings"]

    assert runtime is not None
    assert captured["dsn"] is None
    assert settings == PostgresRuntimeSettings(
        dsn="postgresql://mapped/app",
        min_size=2,
        max_size=4,
        timeout_seconds=2.5,
        max_waiting=7,
        max_lifetime_seconds=1200.0,
        max_idle_seconds=300.0,
        reconnect_timeout_seconds=45.0,
        shutdown_timeout_seconds=3.0,
        readiness_timeout_seconds=0.25,
        connect_timeout_seconds=3,
        statement_timeout_ms=1500,
        lock_timeout_ms=1200,
        idle_transaction_timeout_ms=2000,
    )


def test_api_lifespan_starts_and_closes_runtime(monkeypatch):
    from fastapi.testclient import TestClient

    started = {"n": 0}
    closed = {"n": 0}

    def fake_start():
        started["n"] += 1
        return MagicMock(started=True, closed=False)

    def fake_close():
        closed["n"] += 1

    monkeypatch.setenv("EDC_TRANSLATION_JOB_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_POSTGRES_DSN", "postgresql://db/app")
    monkeypatch.setattr(
        "edc_translation.postgres_runtime.start_process_postgres_runtime_if_configured",
        fake_start,
    )
    monkeypatch.setattr(
        "edc_translation.postgres_runtime.close_process_postgres_runtime",
        fake_close,
    )
    # Avoid real metrics / heavy side effects
    monkeypatch.setattr("edc_translation.api.metrics_server_from_env", lambda: None)

    from edc_translation import api as api_mod

    with TestClient(api_mod.app) as client:
        assert started["n"] == 1
        response = client.get("/health")
        assert response.status_code == 200
    assert closed["n"] == 1


def test_api_lifespan_startup_failure_prevents_serving(monkeypatch):
    from fastapi.testclient import TestClient

    closed = {"n": 0}

    def boom():
        raise RuntimeError("migration failed password=secret")

    monkeypatch.setenv("EDC_TRANSLATION_JOB_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_POSTGRES_DSN", "postgresql://db/app")
    monkeypatch.setattr(
        "edc_translation.postgres_runtime.start_process_postgres_runtime_if_configured",
        boom,
    )
    monkeypatch.setattr(
        "edc_translation.postgres_runtime.close_process_postgres_runtime",
        lambda: closed.__setitem__("n", closed["n"] + 1),
    )
    monkeypatch.setattr("edc_translation.api.metrics_server_from_env", lambda: None)

    from edc_translation import api as api_mod

    with pytest.raises(RuntimeError, match="migration failed"):
        with TestClient(api_mod.app):
            pass
    assert closed["n"] == 1


def test_probe_postgres_prefers_owned_runtime(monkeypatch):
    from edc_translation import dependency_readiness as readiness

    class _RT:
        started = True
        closed = False

        def readiness(self):
            return {"required": True, "ok": True, "detail": "query_ok"}

        def close(self):
            self.closed = True
            self.started = False

    PROCESS_POSTGRES_RUNTIME._runtime = _RT()  # type: ignore[assignment]
    PROCESS_POSTGRES_RUNTIME._settings = PostgresRuntimeSettings(
        dsn="postgresql://db/app"
    )

    def boom_connect(*_a, **_k):
        raise AssertionError("must not bypass pool")

    monkeypatch.setattr("edc_translation.postgres_backend.connect", boom_connect)
    probe = readiness.probe_postgres("postgresql://user:secret@db/app")
    assert probe == {"required": True, "ok": True, "detail": "query_ok"}


def test_worker_health_server_stoppable():
    from edc_translation.worker import WorkerRuntimeSettings, _start_health_server

    settings = WorkerRuntimeSettings(
        queue_backend="local",
        worker_id="w1",
        health_port=0,
    )
    # port 0 auto-assigns; start then stop cleanly
    # Bind ephemeral: use a free port
    import socket

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    settings = WorkerRuntimeSettings(
        queue_backend="local",
        worker_id="w1",
        health_port=port,
    )
    health = _start_health_server(settings, port)
    assert health is not None
    health.stop(timeout=2.0)
    assert not health.thread.is_alive()


def test_adapter_public_ops_use_source_leases():
    from edc_translation.postgres_backend import (
        PostgresWorkQueue,
        PostgresQueueSettings,
    )

    source = _LeaseSource()
    queue = PostgresWorkQueue(
        source,
        settings=PostgresQueueSettings(worker_id="w1"),
    )
    # poll leases once, commits (or rolls back), and returns the lease.
    item = queue.poll()
    assert item is None
    assert len(source.leases) == 1
    assert source.leases[0].commits == 1
    assert source.active == 0
