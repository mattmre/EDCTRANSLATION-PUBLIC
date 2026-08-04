"""Bounded process-local Postgres runtime (pool + one-shot migrations).

Construction and factories perform no I/O. ``start()`` opens the pool, leases
one connection, and applies ordered migrations exactly once per process
startup. Adapter operations lease their own connections from the shared pool.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from math import isfinite
from time import monotonic
from typing import Any, Protocol, runtime_checkable

POSTGRES_DSN_ENV_VAR = "EDC_TRANSLATION_POSTGRES_DSN"
POSTGRES_POOL_MIN_SIZE_ENV_VAR = "EDC_TRANSLATION_POSTGRES_POOL_MIN_SIZE"
POSTGRES_POOL_MAX_SIZE_ENV_VAR = "EDC_TRANSLATION_POSTGRES_POOL_MAX_SIZE"
POSTGRES_POOL_TIMEOUT_ENV_VAR = "EDC_TRANSLATION_POSTGRES_POOL_TIMEOUT_SECONDS"
POSTGRES_POOL_MAX_WAITING_ENV_VAR = "EDC_TRANSLATION_POSTGRES_POOL_MAX_WAITING"
POSTGRES_POOL_MAX_LIFETIME_ENV_VAR = (
    "EDC_TRANSLATION_POSTGRES_POOL_MAX_LIFETIME_SECONDS"
)
POSTGRES_POOL_MAX_IDLE_ENV_VAR = "EDC_TRANSLATION_POSTGRES_POOL_MAX_IDLE_SECONDS"
POSTGRES_POOL_RECONNECT_TIMEOUT_ENV_VAR = (
    "EDC_TRANSLATION_POSTGRES_POOL_RECONNECT_TIMEOUT_SECONDS"
)
POSTGRES_POOL_SHUTDOWN_TIMEOUT_ENV_VAR = (
    "EDC_TRANSLATION_POSTGRES_POOL_SHUTDOWN_TIMEOUT_SECONDS"
)
POSTGRES_POOL_READINESS_TIMEOUT_ENV_VAR = (
    "EDC_TRANSLATION_POSTGRES_READINESS_TIMEOUT_SECONDS"
)

# Keep readiness error text free of DSN credentials and host details.
_REDACT_MARKERS = (
    "password",
    "passwd",
    "postgresql://",
    "postgres://",
    "user=",
    "dbname=",
    "host=",
)


def _bounded_int(
    value: int | str | None,
    *,
    env_var: str,
    default: int,
    minimum: int,
    maximum: int,
    environ: Mapping[str, str] | None = None,
) -> int:
    active = os.environ if environ is None else environ
    raw: int | str = value if value is not None else active.get(env_var, default)
    try:
        parsed = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{env_var} must be an integer") from exc
    if not minimum <= parsed <= maximum:
        raise ValueError(f"{env_var} must be between {minimum} and {maximum}")
    return parsed


def _bounded_float(
    value: float | int | str | None,
    *,
    env_var: str,
    default: float,
    minimum: float,
    maximum: float,
    environ: Mapping[str, str] | None = None,
) -> float:
    active = os.environ if environ is None else environ
    raw: float | int | str = (
        value if value is not None else active.get(env_var, default)
    )
    try:
        parsed = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{env_var} must be a number") from exc
    if not minimum <= parsed <= maximum:
        raise ValueError(f"{env_var} must be between {minimum} and {maximum}")
    return parsed


@dataclass(frozen=True, slots=True)
class PostgresRuntimeSettings:
    """Validated bounds for the process-local psycopg pool."""

    dsn: str
    min_size: int = 1
    max_size: int = 10
    timeout_seconds: float = 5.0
    max_waiting: int = 20
    max_lifetime_seconds: float = 3600.0
    max_idle_seconds: float = 600.0
    reconnect_timeout_seconds: float = 300.0
    shutdown_timeout_seconds: float = 5.0
    readiness_timeout_seconds: float = 1.0
    connect_timeout_seconds: int = 10
    statement_timeout_ms: int = 30_000
    lock_timeout_ms: int = 10_000
    idle_transaction_timeout_ms: int = 60_000
    application_name: str = "edc_translation"

    def __post_init__(self) -> None:
        if not isinstance(self.dsn, str) or not self.dsn.strip():
            raise ValueError("postgres DSN must be non-empty")
        int_bounds = {
            "min_size": (0, 64),
            "max_size": (1, 128),
            "max_waiting": (1, 10_000),
            "connect_timeout_seconds": (1, 120),
            "statement_timeout_ms": (100, 600_000),
            "lock_timeout_ms": (100, 120_000),
            "idle_transaction_timeout_ms": (1_000, 600_000),
        }
        for name, (int_minimum, int_maximum) in int_bounds.items():
            int_value = getattr(self, name)
            if (
                isinstance(int_value, bool)
                or not isinstance(int_value, int)
                or not int_minimum <= int_value <= int_maximum
            ):
                raise ValueError(
                    f"{name} must be an integer between {int_minimum} and {int_maximum}"
                )
        if self.min_size > self.max_size:
            raise ValueError("min_size must be <= max_size")
        float_bounds = {
            "timeout_seconds": (0.1, 120.0),
            "max_lifetime_seconds": (1.0, 86_400.0),
            "max_idle_seconds": (1.0, 86_400.0),
            "reconnect_timeout_seconds": (0.0, 3_600.0),
            "shutdown_timeout_seconds": (0.1, 120.0),
            # Must remain below the API's four-second aggregate readiness budget.
            "readiness_timeout_seconds": (0.05, 3.0),
        }
        for name, (float_minimum, float_maximum) in float_bounds.items():
            number_value = getattr(self, name)
            if isinstance(number_value, bool) or not isinstance(
                number_value, (int, float)
            ):
                raise ValueError(f"{name} must be a finite number")
            numeric = float(number_value)
            if not isfinite(numeric) or not float_minimum <= numeric <= float_maximum:
                raise ValueError(
                    f"{name} must be between {float_minimum} and {float_maximum}"
                )
        if self.readiness_timeout_seconds > self.timeout_seconds:
            raise ValueError("readiness_timeout_seconds must be <= timeout_seconds")
        if (
            not isinstance(self.application_name, str)
            or not self.application_name.strip()
            or len(self.application_name) > 63
        ):
            raise ValueError("application_name must contain 1 to 63 characters")

    @classmethod
    def from_env(
        cls,
        dsn: str | None = None,
        *,
        env: Mapping[str, str] | None = None,
    ) -> PostgresRuntimeSettings:
        active = os.environ if env is None else env
        resolved = (
            dsn if dsn is not None else active.get(POSTGRES_DSN_ENV_VAR, "")
        ).strip()
        if not resolved:
            raise RuntimeError(
                f"{POSTGRES_DSN_ENV_VAR} must be set to use the Postgres backend"
            )
        # Import connect-timeout helpers lazily so this module stays import-light.
        from edc_translation.postgres_backend import (
            POSTGRES_CONNECT_TIMEOUT_ENV_VAR,
            POSTGRES_IDLE_TRANSACTION_TIMEOUT_ENV_VAR,
            POSTGRES_LOCK_TIMEOUT_ENV_VAR,
            POSTGRES_STATEMENT_TIMEOUT_ENV_VAR,
        )

        return cls(
            dsn=resolved,
            min_size=_bounded_int(
                None,
                env_var=POSTGRES_POOL_MIN_SIZE_ENV_VAR,
                default=1,
                minimum=0,
                maximum=64,
                environ=active,
            ),
            max_size=_bounded_int(
                None,
                env_var=POSTGRES_POOL_MAX_SIZE_ENV_VAR,
                default=10,
                minimum=1,
                maximum=128,
                environ=active,
            ),
            timeout_seconds=_bounded_float(
                None,
                env_var=POSTGRES_POOL_TIMEOUT_ENV_VAR,
                default=5.0,
                minimum=0.1,
                maximum=120.0,
                environ=active,
            ),
            max_waiting=_bounded_int(
                None,
                env_var=POSTGRES_POOL_MAX_WAITING_ENV_VAR,
                default=20,
                minimum=1,
                maximum=10_000,
                environ=active,
            ),
            max_lifetime_seconds=_bounded_float(
                None,
                env_var=POSTGRES_POOL_MAX_LIFETIME_ENV_VAR,
                default=3600.0,
                minimum=1.0,
                maximum=86_400.0,
                environ=active,
            ),
            max_idle_seconds=_bounded_float(
                None,
                env_var=POSTGRES_POOL_MAX_IDLE_ENV_VAR,
                default=600.0,
                minimum=1.0,
                maximum=86_400.0,
                environ=active,
            ),
            reconnect_timeout_seconds=_bounded_float(
                None,
                env_var=POSTGRES_POOL_RECONNECT_TIMEOUT_ENV_VAR,
                default=300.0,
                minimum=0.0,
                maximum=3600.0,
                environ=active,
            ),
            shutdown_timeout_seconds=_bounded_float(
                None,
                env_var=POSTGRES_POOL_SHUTDOWN_TIMEOUT_ENV_VAR,
                default=5.0,
                minimum=0.1,
                maximum=120.0,
                environ=active,
            ),
            readiness_timeout_seconds=_bounded_float(
                None,
                env_var=POSTGRES_POOL_READINESS_TIMEOUT_ENV_VAR,
                default=1.0,
                minimum=0.05,
                maximum=3.0,
                environ=active,
            ),
            connect_timeout_seconds=_bounded_int(
                None,
                env_var=POSTGRES_CONNECT_TIMEOUT_ENV_VAR,
                default=10,
                minimum=1,
                maximum=120,
                environ=active,
            ),
            statement_timeout_ms=_bounded_int(
                None,
                env_var=POSTGRES_STATEMENT_TIMEOUT_ENV_VAR,
                default=30_000,
                minimum=100,
                maximum=600_000,
                environ=active,
            ),
            lock_timeout_ms=_bounded_int(
                None,
                env_var=POSTGRES_LOCK_TIMEOUT_ENV_VAR,
                default=10_000,
                minimum=100,
                maximum=120_000,
                environ=active,
            ),
            idle_transaction_timeout_ms=_bounded_int(
                None,
                env_var=POSTGRES_IDLE_TRANSACTION_TIMEOUT_ENV_VAR,
                default=60_000,
                minimum=1_000,
                maximum=600_000,
                environ=active,
            ),
        )


@runtime_checkable
class ConnectionSource(Protocol):
    """Lease a single connection for the duration of one adapter operation."""

    @contextmanager
    def connection(self) -> Iterator[Any]: ...


class FixedConnectionSource:
    """Driver-neutral fixed connection for unit tests and fakes."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    @property
    def fixed_connection(self) -> Any:
        return self._connection

    @contextmanager
    def connection(self) -> Iterator[Any]:
        yield self._connection


class CallableConnectionSource:
    """Legacy factory that opens a fresh connection per operation and closes it."""

    def __init__(self, factory: Any) -> None:
        self._factory = factory

    @contextmanager
    def connection(self) -> Iterator[Any]:
        conn = self._factory()
        try:
            yield conn
        finally:
            close = getattr(conn, "close", None)
            if callable(close):
                close()


def coerce_connection_source(connection: Any) -> ConnectionSource:
    """Accept a fixed DbConnection or an existing ConnectionSource."""

    # psycopg.Connection exposes a non-callable ``connection`` compatibility
    # property as well as cursor(). Check the database-connection shape first
    # so runtime-checkable Protocol inspection cannot misclassify it as a
    # ConnectionSource.
    if hasattr(connection, "cursor"):
        return FixedConnectionSource(connection)
    if isinstance(connection, ConnectionSource):
        return connection
    # Structural: objects that already expose connection() and are not DB conns.
    connection_cm = getattr(connection, "connection", None)
    if callable(connection_cm):
        return connection  # type: ignore[return-value]
    raise TypeError(
        "connection must be a DbConnection or ConnectionSource, "
        f"got {type(connection)!r}"
    )


@contextmanager
def connection_scope(connection_or_source: Any) -> Iterator[Any]:
    """Lease one connection when given a source; pass fixed connections through."""

    source = coerce_connection_source(connection_or_source)
    with source.connection() as conn:
        yield conn


class PostgresRuntime:
    """One bounded synchronous psycopg_pool runtime per process role.

    Construction performs no I/O. ``start()`` opens the pool and applies
    migrations once. Concurrent ``start()`` is idempotent. ``close()`` is
    graceful and repeatable; a later ``start()`` builds a fresh pool.
    """

    def __init__(self, settings: PostgresRuntimeSettings) -> None:
        self.settings = settings
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._pool: Any | None = None
        self._started = False
        self._accepting_connections = False
        self._operations_in_flight = 0
        self._shutdown_requested = False

    @property
    def started(self) -> bool:
        with self._lock:
            return self._started

    @property
    def closed(self) -> bool:
        # A driver may mark itself closed before its close() call raises. The
        # runtime still owns that handle until cleanup returns successfully.
        with self._lock:
            return self._pool is None

    def start(self) -> None:
        with self._condition:
            if (
                self._started
                and self._accepting_connections
                and self._pool is not None
                and not bool(getattr(self._pool, "closed", True))
            ):
                return
            if self._shutdown_requested:
                raise RuntimeError(
                    "postgres runtime shutdown is incomplete; retry close() before start()"
                )
            if self._pool is not None:
                # A failed startup may retain its pool when cleanup also
                # fails. Retry that cleanup before allocating a replacement so
                # the only recovery path cannot orphan the retained handle.
                self._accepting_connections = False
                if self._operations_in_flight:
                    self._shutdown_requested = True
                    raise RuntimeError(
                        "postgres runtime has operations in flight; close() must "
                        "drain them before start()"
                    )
                self._close_pool(self._pool)
                self._pool = None
                self._started = False
            pool = self._build_pool()
            try:
                pool.open(wait=True, timeout=self.settings.timeout_seconds)
                with pool.connection(timeout=self.settings.timeout_seconds) as conn:
                    # Migrations require autocommit disabled for atomic rollback.
                    if bool(getattr(conn, "autocommit", False)):
                        conn.autocommit = False
                    from edc_translation.postgres_backend import ensure_schema

                    ensure_schema(conn)
                self._pool = pool
                self._started = True
                self._accepting_connections = True
                self._shutdown_requested = False
            except Exception as startup_error:
                self._started = False
                self._accepting_connections = False
                try:
                    self._close_pool(pool)
                except Exception as cleanup_error:
                    # Retain the handle so close() can retry cleanup. Preserve
                    # the startup failure as the chained cause.
                    self._pool = pool
                    cleanup_error.add_note(
                        "Postgres runtime startup failed before pool cleanup also failed."
                    )
                    raise cleanup_error from startup_error
                self._pool = None
                raise

    def close(self) -> None:
        with self._condition:
            pool = self._pool
            self._accepting_connections = False
            self._shutdown_requested = True
            if pool is None:
                self._started = False
                self._shutdown_requested = False
                return
            deadline = monotonic() + self.settings.shutdown_timeout_seconds
            while self._operations_in_flight:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError(
                        "postgres runtime shutdown timed out with "
                        f"{self._operations_in_flight} operation(s) in flight"
                    )
                self._condition.wait(timeout=remaining)
            # Do not clear the only pool handle until cleanup succeeds. A
            # raised close error is observable and a later close() can retry.
            self._close_pool(pool)
            self._pool = None
            self._started = False
            self._shutdown_requested = False

    def _close_pool(self, pool: Any) -> None:
        try:
            close = getattr(pool, "close", None)
            if callable(close):
                close(timeout=self.settings.shutdown_timeout_seconds)
        except TypeError:
            # Test doubles and older compatible pool releases may not accept
            # timeout. Their cleanup errors must still propagate.
            pool.close()

    def _build_pool(self) -> Any:
        try:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
        except ImportError as exc:  # pragma: no cover - optional extra
            raise RuntimeError(
                "psycopg[pool,binary]>=3.2 required for Postgres runtime. "
                "pip install '.[postgres]'"
            ) from exc

        settings = self.settings
        options = " ".join(
            (
                f"-c statement_timeout={settings.statement_timeout_ms}",
                f"-c lock_timeout={settings.lock_timeout_ms}",
                f"-c idle_in_transaction_session_timeout="
                f"{settings.idle_transaction_timeout_ms}",
            )
        )
        kwargs = {
            "row_factory": dict_row,
            "connect_timeout": settings.connect_timeout_seconds,
            "application_name": settings.application_name,
            "options": options,
            "autocommit": False,
        }
        return ConnectionPool(
            conninfo=settings.dsn,
            kwargs=kwargs,
            min_size=settings.min_size,
            max_size=settings.max_size,
            open=False,
            timeout=settings.timeout_seconds,
            max_waiting=settings.max_waiting,
            max_lifetime=settings.max_lifetime_seconds,
            max_idle=settings.max_idle_seconds,
            reconnect_timeout=settings.reconnect_timeout_seconds,
            name="edc_translation_postgres",
        )

    def require_pool(self) -> Any:
        with self._condition:
            if (
                not self._started
                or not self._accepting_connections
                or self._pool is None
                or bool(getattr(self._pool, "closed", True))
            ):
                raise RuntimeError("postgres runtime is not started")
            return self._pool

    @contextmanager
    def _registered_pool_operation(self) -> Iterator[Any]:
        # Admission and registration are atomic with close(). The count covers
        # both pool checkout waiters and checked-out leases, and is released
        # only after the pool context has committed/rolled back and returned
        # the connection.
        with self._condition:
            if (
                not self._started
                or self._pool is None
                or bool(getattr(self._pool, "closed", True))
            ):
                raise RuntimeError("postgres runtime is not started")
            if not self._accepting_connections:
                raise RuntimeError("postgres runtime is not accepting connections")
            pool = self._pool
            self._operations_in_flight += 1
        try:
            yield pool
        finally:
            with self._condition:
                self._operations_in_flight -= 1
                self._condition.notify_all()

    @contextmanager
    def connection(self, *, timeout_seconds: float | None = None) -> Iterator[Any]:
        checkout_timeout = (
            self.settings.timeout_seconds
            if timeout_seconds is None
            else float(timeout_seconds)
        )
        if not 0.05 <= checkout_timeout <= self.settings.timeout_seconds:
            raise ValueError(
                "connection timeout_seconds must be between 0.05 and "
                f"{self.settings.timeout_seconds}"
            )
        with self._registered_pool_operation() as pool:
            with pool.connection(timeout=checkout_timeout) as conn:
                if bool(getattr(conn, "autocommit", False)):
                    conn.autocommit = False
                yield conn

    def readiness(self) -> dict[str, Any]:
        """Same-pool readiness probe; never returns DSN or driver text."""

        with self._condition:
            if not self._accepting_connections:
                return {
                    "required": True,
                    "ok": False,
                    "detail": (
                        "runtime_closing"
                        if self._pool is not None
                        else "runtime_closed"
                    ),
                }
            if not self._started or self._pool is None:
                return {
                    "required": True,
                    "ok": False,
                    "detail": "runtime_closed",
                }
        try:
            with self._registered_pool_operation() as pool:
                stats = pool.get_stats()
                # Exhaustion: every connection checked out and waiters queued.
                pool_size = int(stats.get("pool_size", 0) or 0)
                pool_available = int(stats.get("pool_available", 0) or 0)
                requests_waiting = int(stats.get("requests_waiting", 0) or 0)
                if (
                    pool_size > 0
                    and pool_available == 0
                    and requests_waiting > 0
                    and self.settings.max_waiting > 0
                    and requests_waiting >= self.settings.max_waiting
                ):
                    return {
                        "required": True,
                        "ok": False,
                        "detail": "pool_exhausted",
                    }
                with pool.connection(
                    timeout=self.settings.readiness_timeout_seconds
                ) as conn:
                    if bool(getattr(conn, "autocommit", False)):
                        conn.autocommit = False
                    with conn.cursor() as cursor:
                        readiness_timeout_ms = max(
                            1,
                            int(self.settings.readiness_timeout_seconds * 1_000),
                        )
                        cursor.execute(
                            "SELECT set_config("
                            "'statement_timeout', %(timeout_ms)s, true)",
                            {"timeout_ms": str(readiness_timeout_ms)},
                        )
                        cursor.execute("SELECT 1")
                        row = cursor.fetchone()
            value = (
                next(iter(row.values()), None)
                if isinstance(row, Mapping)
                else row[0]
                if row
                else None
            )
            ok = value == 1
            return {
                "required": True,
                "ok": ok,
                "detail": "query_ok" if ok else "query_failed",
            }
        except Exception as exc:
            return {
                "required": True,
                "ok": False,
                "detail": _redacted_probe_detail(exc),
            }

    def as_connection_source(self) -> ConnectionSource:
        return _RuntimeConnectionSource(self)


class _RuntimeConnectionSource:
    def __init__(self, runtime: PostgresRuntime) -> None:
        self._runtime = runtime

    @contextmanager
    def connection(self) -> Iterator[Any]:
        with self._runtime.connection() as conn:
            yield conn


def _redacted_probe_detail(exc: BaseException) -> str:
    detail = f"probe_failed:{type(exc).__name__}"
    message = str(exc)
    lowered = message.lower()
    if any(marker in lowered for marker in _REDACT_MARKERS):
        return detail
    # Never append raw driver messages; type name is enough for operators.
    return detail


class ProcessPostgresRuntimeManager:
    """Stable, reopenable process-scoped runtime holder."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._runtime: PostgresRuntime | None = None
        self._settings: PostgresRuntimeSettings | None = None

    def configure(
        self,
        settings: PostgresRuntimeSettings | None = None,
        *,
        dsn: str | None = None,
    ) -> PostgresRuntime:
        """Return the process runtime without opening connections."""

        with self._lock:
            if settings is None:
                settings = PostgresRuntimeSettings.from_env(dsn)
            elif dsn is not None and settings.dsn != dsn:
                settings = replace(settings, dsn=dsn)
            if self._runtime is not None and self._settings == settings:
                return self._runtime
            if self._runtime is not None and (
                self._runtime.started or not self._runtime.closed
            ):
                raise RuntimeError(
                    "cannot reconfigure an active Postgres runtime; close it first"
                )
            # A never-started or fully closed runtime owns no live resources and
            # can be replaced safely. Manager-backed connection sources resolve
            # the current runtime when they lease, avoiding stale split-brain
            # references after a pre-start replacement.
            self._settings = settings
            self._runtime = PostgresRuntime(settings)
            return self._runtime

    def get(self) -> PostgresRuntime | None:
        with self._lock:
            return self._runtime

    def require(self) -> PostgresRuntime:
        with self._lock:
            if self._runtime is None:
                return self.configure()
            return self._runtime

    def start(
        self,
        settings: PostgresRuntimeSettings | None = None,
        *,
        dsn: str | None = None,
    ) -> PostgresRuntime:
        # Keep selection and startup under the manager lock. Otherwise a
        # concurrent pre-start configure()/close() can replace or retire this
        # runtime before it opens, leaving an active orphan outside the
        # manager while connection sources resolve a different instance.
        with self._lock:
            runtime = self.configure(settings, dsn=dsn)
            runtime.start()
            return runtime

    def close(self) -> None:
        with self._lock:
            runtime = self._runtime
            if runtime is not None:
                runtime.close()

    def reset(self) -> None:
        """Test helper: close and drop the process runtime."""

        with self._lock:
            runtime = self._runtime
            if runtime is not None:
                close = getattr(runtime, "close", None)
                if callable(close):
                    close()
            self._runtime = None
            self._settings = None

    def connection_source(
        self,
        dsn: str | None = None,
    ) -> ConnectionSource:
        if dsn is not None:
            self.configure(dsn=dsn)
        else:
            self.require()
        return _ProcessRuntimeConnectionSource(self)

    def readiness(self) -> dict[str, Any]:
        runtime = self.get()
        if runtime is None:
            return {
                "required": True,
                "ok": False,
                "detail": "runtime_not_configured",
            }
        return runtime.readiness()


PROCESS_POSTGRES_RUNTIME = ProcessPostgresRuntimeManager()


class _ProcessRuntimeConnectionSource:
    """Resolve the manager's current runtime for every operation lease."""

    def __init__(self, manager: ProcessPostgresRuntimeManager) -> None:
        self._manager = manager

    @contextmanager
    def connection(self) -> Iterator[Any]:
        with self._manager.require().connection() as conn:
            yield conn


def postgres_backends_configured(env: Mapping[str, str] | None = None) -> bool:
    """True when any job/queue/auth/model/governance backend requires Postgres."""

    active = os.environ if env is None else env

    def _get(name: str, default: str = "") -> str:
        return (active.get(name, default) or default).strip().lower()

    if _get("EDC_TRANSLATION_JOB_BACKEND") == "postgres":
        return True
    if _get("EDC_TRANSLATION_QUEUE_BACKEND") == "postgres":
        return True
    if _get("EDC_TRANSLATION_AUTH_STORE_BACKEND") == "postgres":
        return True
    if _get("EDC_TRANSLATION_MODEL_REGISTRY_BACKEND") == "postgres":
        return True
    if _get("EDC_TRANSLATION_GOVERNANCE_BACKEND") == "postgres":
        return True
    # Kafka queue still requires Postgres job/outbox durability.
    if _get("EDC_TRANSLATION_QUEUE_BACKEND") == "kafka":
        return True
    # Implicit model-registry default when job backend is postgres is already covered.
    return False


def start_process_postgres_runtime_if_configured(
    env: Mapping[str, str] | None = None,
) -> PostgresRuntime | None:
    """Start the shared runtime only when a Postgres-backed surface is selected."""

    active = os.environ if env is None else env
    if not postgres_backends_configured(active):
        return None
    dsn = (active.get(POSTGRES_DSN_ENV_VAR, "") or "").strip()
    if not dsn:
        raise RuntimeError(
            f"{POSTGRES_DSN_ENV_VAR} must be set when a Postgres backend is configured"
        )
    settings = PostgresRuntimeSettings.from_env(dsn, env=active)
    return PROCESS_POSTGRES_RUNTIME.start(settings)


def close_process_postgres_runtime() -> None:
    PROCESS_POSTGRES_RUNTIME.close()
