"""HTTP transports for the EDC_TRANSLATION MCP tool surface.

``/mcp`` implements the deliberately small, stateless JSON response subset of
MCP Streamable HTTP.  The legacy ``/mcp/tools`` and ``/mcp/call`` routes remain
available for existing integrations.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import (
    Future as ConcurrentFuture,
    ThreadPoolExecutor,
    wait as wait_for_futures,
)
from contextlib import asynccontextmanager
from functools import partial
import ipaddress
import json
import logging
from math import isfinite
import os
from threading import BoundedSemaphore, Event, RLock, Thread
import sys
import time
from typing import Any, NoReturn
from urllib.parse import urlsplit

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
import jsonschema  # type: ignore[import-untyped]
from pydantic import BaseModel, Field, ValidationError as PydanticValidationError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from edc_translation.api import (
    evaluate_readyz_dependencies,
    public_readiness_checks,
)
from edc_translation.request_limits import (
    SessionLoginLimiter,
    parse_content_length_header,
    positive_float_from_env,
    positive_int_from_env,
)
from edc_translation.auth import (
    AuditOutcome,
    AuthError,
    MCP_TOOL_SCOPES,
    Principal,
    audit_event,
    deployment_auth_policy_error,
    require_mcp_tool_scope,
)
from edc_translation.auth_middleware import (
    PrincipalAuthMiddleware,
    current_principal,
    require_route_scope,
)
from edc_translation.deployment_policy import LOCAL_DEPLOYMENT_ENVIRONMENTS
from edc_translation.mcp import call_tool, list_tools
from edc_translation.observability import (
    CORRELATION_HEADER,
    HTTP_DURATION,
    HTTP_REQUESTS,
    METRICS,
    bind_context,
    configure_json_logging,
    metrics_server_from_env,
    route_template,
)
from edc_translation.service import DEFAULT_AUDIT_STORE
from edc_translation.version import VERSION


configure_json_logging()

MCP_PROTOCOL_VERSION = "2025-11-25"
MCP_FALLBACK_PROTOCOL_VERSION = "2025-03-26"
MCP_SUPPORTED_PROTOCOL_VERSIONS = frozenset(
    {MCP_PROTOCOL_VERSION, MCP_FALLBACK_PROTOCOL_VERSION}
)
MCP_SERVER_NAME = "edc_translation_mcp"
# Size/depth DoS caps (optional env; defaults match API body posture).
MCP_MAX_REQUEST_BYTES = positive_int_from_env("EDC_MCP_MAX_REQUEST_BYTES", 1_048_576)
MCP_MAX_RESPONSE_BYTES = positive_int_from_env("EDC_MCP_MAX_RESPONSE_BYTES", 1_048_576)
MCP_MAX_TOOL_RESULT_BYTES = positive_int_from_env(
    "EDC_MCP_MAX_TOOL_RESULT_BYTES", 524_288
)
MCP_MAX_JSON_DEPTH = positive_int_from_env("EDC_MCP_MAX_JSON_DEPTH", 64)
# Tool attempt flood guard (pre-execution) — aligned with API submit rate defaults.
MCP_TOOL_RATE_WINDOW_SECONDS = positive_int_from_env(
    "EDC_MCP_TOOL_RATE_WINDOW_SECONDS", 60
)
MCP_TOOL_ATTEMPT_RATE_PER_SOURCE = positive_int_from_env(
    "EDC_MCP_TOOL_ATTEMPT_RATE_PER_SOURCE", 60
)
MCP_TOOL_ATTEMPT_RATE_GLOBAL = positive_int_from_env(
    "EDC_MCP_TOOL_ATTEMPT_RATE_GLOBAL", 240
)
MCP_TOOL_ATTEMPT_RATE_CONCURRENT = positive_int_from_env(
    "EDC_MCP_TOOL_ATTEMPT_RATE_CONCURRENT", 32
)
# Tool execution budget (running tools) — lower than attempt rate by design.
MCP_TOOL_EXEC_RATE_PER_SOURCE = positive_int_from_env(
    "EDC_MCP_TOOL_EXEC_RATE_PER_SOURCE", 30
)
MCP_TOOL_EXEC_RATE_GLOBAL = positive_int_from_env("EDC_MCP_TOOL_EXEC_RATE_GLOBAL", 120)
MCP_TOOL_TIMEOUT_SECONDS = positive_float_from_env(
    "EDC_MCP_TOOL_TIMEOUT_SECONDS", 30.0, minimum=0.1
)
MCP_TOOL_WORKERS = positive_int_from_env("EDC_MCP_TOOL_WORKERS", 8)
MCP_AUDIT_TIMEOUT_SECONDS = positive_float_from_env(
    "EDC_MCP_AUDIT_TIMEOUT_SECONDS", 2.0, minimum=0.05
)
MCP_AUDIT_WORKERS = positive_int_from_env("EDC_MCP_AUDIT_WORKERS", 4)
MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR = "EDC_MCP_EXECUTOR_SHUTDOWN_TIMEOUT_SECONDS"
MCP_EXECUTOR_SHUTDOWN_TIMEOUT_SECONDS = 5.0
MCP_EXECUTOR_SHUTDOWN_TIMEOUT_MIN_SECONDS = 0.05
MCP_EXECUTOR_SHUTDOWN_TIMEOUT_MAX_SECONDS = 300.0
MCP_EXECUTOR_SURVIVOR_EXIT_CODE = 70
MCP_FAIL_STOP_CLEANUP_TIMEOUT_SECONDS = 1.0
MCP_FAIL_STOP_LOG_FLUSH_TIMEOUT_SECONDS = 0.1
# Default incomplete-body budget for MCP HTTP (override via env helper below).
MCP_BODY_READ_TIMEOUT_SECONDS_DEFAULT = 30.0

JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603
JSONRPC_AUTHORIZATION_ERROR = -32001

_MCP_ATTEMPT_LIMITER = SessionLoginLimiter(
    per_source=MCP_TOOL_ATTEMPT_RATE_PER_SOURCE,
    global_attempts=MCP_TOOL_ATTEMPT_RATE_GLOBAL,
    concurrent=MCP_TOOL_ATTEMPT_RATE_CONCURRENT,
    window_seconds=float(MCP_TOOL_RATE_WINDOW_SECONDS),
)
_MCP_EXECUTION_LIMITER = SessionLoginLimiter(
    per_source=MCP_TOOL_EXEC_RATE_PER_SOURCE,
    global_attempts=MCP_TOOL_EXEC_RATE_GLOBAL,
    concurrent=MCP_TOOL_WORKERS,
    window_seconds=float(MCP_TOOL_RATE_WINDOW_SECONDS),
)
_MCP_EXECUTOR_LOCK = RLock()
_MCP_TOOL_EXECUTOR: ThreadPoolExecutor | None = None
_MCP_AUDIT_EXECUTOR: ThreadPoolExecutor | None = None
_MCP_TOOL_FUTURES: set[ConcurrentFuture[Any]] = set()
_MCP_AUDIT_FUTURES: set[ConcurrentFuture[Any]] = set()
_MCP_EXECUTOR_DRAINING = False
_MCP_AUDIT_SLOTS = BoundedSemaphore(MCP_AUDIT_WORKERS)
LOGGER = logging.getLogger("edc_translation.mcp_http")


class McpExecutorShutdownError(RuntimeError):
    """Raised when MCP executor shutdown cannot finish within its hard bound."""


class McpExecutorSurvivorError(McpExecutorShutdownError):
    """Raised when running executor work survives the graceful shutdown bound."""


def _terminate_process(exit_code: int) -> NoReturn:
    """Terminate without waiting for non-daemon executor threads."""

    os._exit(exit_code)


def _flush_critical_logging() -> None:
    """Flush configured logging before the fail-stop process boundary."""

    logging.shutdown()
    for stream in (sys.stderr, sys.stdout):
        try:
            stream.flush()
        except (AttributeError, OSError, ValueError):
            pass


def _run_bounded_fail_stop_attempts(
    attempts: tuple[tuple[str, Callable[[], None]], ...],
    *,
    timeout_seconds: float,
) -> list[tuple[str, Exception]]:
    """Attempt cleanup concurrently without delaying the fail-stop boundary."""

    outcomes: list[Exception | None] = [None] * len(attempts)
    completed = [Event() for _attempt in attempts]

    def run(index: int, label: str, cleanup: Callable[[], None]) -> None:
        outcome: Exception | None = None
        try:
            cleanup()
        except BaseException as cleanup_error:
            if isinstance(cleanup_error, Exception):
                outcome = cleanup_error
            else:
                outcome = RuntimeError(
                    f"{type(cleanup_error).__name__} interrupted {label}"
                )
            outcome.add_note(f"MCP fail-stop cleanup step {label!r} failed.")
        finally:
            outcomes[index] = outcome
            completed[index].set()

    for index, (label, cleanup) in enumerate(attempts):
        try:
            Thread(
                target=run,
                args=(index, label, cleanup),
                daemon=True,
                name=f"edc-mcp-fail-stop-{label}",
            ).start()
        except Exception as start_error:
            start_error.add_note(
                f"MCP fail-stop cleanup step {label!r} could not start."
            )
            outcomes[index] = start_error
            completed[index].set()

    deadline = time.monotonic() + timeout_seconds
    for event in completed:
        event.wait(timeout=max(0.0, deadline - time.monotonic()))

    failures: list[tuple[str, Exception]] = []
    for index, (label, _cleanup) in enumerate(attempts):
        if not completed[index].is_set():
            timeout_error = TimeoutError(
                f"MCP fail-stop cleanup step {label!r} exceeded the shared "
                f"{timeout_seconds:.3f} second bound"
            )
            failures.append((label, timeout_error))
            continue
        outcome = outcomes[index]
        if isinstance(outcome, Exception):
            failures.append((label, outcome))
    return failures


def _executor_shutdown_timeout_seconds(timeout_seconds: float | None = None) -> float:
    raw: str | float = (
        os.getenv(
            MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR,
            str(MCP_EXECUTOR_SHUTDOWN_TIMEOUT_SECONDS),
        )
        if timeout_seconds is None
        else timeout_seconds
    )
    try:
        parsed = float(raw)
    except (TypeError, ValueError) as exc:
        raise McpExecutorShutdownError(
            f"{MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR} must be a finite number"
        ) from exc
    if not isfinite(parsed) or not (
        MCP_EXECUTOR_SHUTDOWN_TIMEOUT_MIN_SECONDS
        <= parsed
        <= MCP_EXECUTOR_SHUTDOWN_TIMEOUT_MAX_SECONDS
    ):
        raise McpExecutorShutdownError(
            f"{MCP_EXECUTOR_SHUTDOWN_TIMEOUT_ENV_VAR} must be between "
            f"{MCP_EXECUTOR_SHUTDOWN_TIMEOUT_MIN_SECONDS} and "
            f"{MCP_EXECUTOR_SHUTDOWN_TIMEOUT_MAX_SECONDS} seconds"
        )
    return parsed


def _ensure_mcp_executors_unlocked() -> tuple[ThreadPoolExecutor, ThreadPoolExecutor]:
    global _MCP_AUDIT_EXECUTOR, _MCP_TOOL_EXECUTOR
    if _MCP_EXECUTOR_DRAINING:
        raise McpExecutorShutdownError("MCP executors are draining")
    if _MCP_TOOL_EXECUTOR is None:
        _MCP_TOOL_EXECUTOR = ThreadPoolExecutor(
            max_workers=MCP_TOOL_WORKERS,
            thread_name_prefix="edc-mcp-tool",
        )
    if _MCP_AUDIT_EXECUTOR is None:
        _MCP_AUDIT_EXECUTOR = ThreadPoolExecutor(
            max_workers=MCP_AUDIT_WORKERS,
            thread_name_prefix="edc-mcp-audit",
        )
    return _MCP_TOOL_EXECUTOR, _MCP_AUDIT_EXECUTOR


def _ensure_mcp_executors() -> tuple[ThreadPoolExecutor, ThreadPoolExecutor]:
    """Return live lifecycle-owned executors, recreating after a prior stop."""

    with _MCP_EXECUTOR_LOCK:
        return _ensure_mcp_executors_unlocked()


def _forget_mcp_future(kind: str, future: ConcurrentFuture[Any]) -> None:
    with _MCP_EXECUTOR_LOCK:
        target = _MCP_TOOL_FUTURES if kind == "tool" else _MCP_AUDIT_FUTURES
        target.discard(future)


def _submit_mcp_future(
    kind: str,
    function: Callable[..., Any],
    /,
    *args: Any,
    **kwargs: Any,
) -> ConcurrentFuture[Any]:
    """Atomically submit and track one lifecycle-owned executor operation."""

    if kind not in {"tool", "audit"}:
        raise ValueError("MCP executor kind must be 'tool' or 'audit'")
    with _MCP_EXECUTOR_LOCK:
        tool_executor, audit_executor = _ensure_mcp_executors_unlocked()
        executor = tool_executor if kind == "tool" else audit_executor
        future = executor.submit(function, *args, **kwargs)
        target = _MCP_TOOL_FUTURES if kind == "tool" else _MCP_AUDIT_FUTURES
        target.add(future)
        future.add_done_callback(partial(_forget_mcp_future, kind))
        return future


def _drain_mcp_executors(*, timeout_seconds: float | None = None) -> None:
    """Cancel queued work and wait only to the configured hard shutdown bound.

    A timed-out running future keeps both executor handles and the draining
    state intact so the lifecycle can identify the unsafe survivor condition
    and cross the process fail-stop boundary.
    """

    # Validate before changing global lifecycle state. A bad operator value
    # must fail startup/shutdown visibly without wedging future submissions.
    timeout = _executor_shutdown_timeout_seconds(timeout_seconds)
    global _MCP_AUDIT_EXECUTOR, _MCP_EXECUTOR_DRAINING, _MCP_TOOL_EXECUTOR
    started_at = time.monotonic()
    with _MCP_EXECUTOR_LOCK:
        _MCP_EXECUTOR_DRAINING = True
        tool_executor = _MCP_TOOL_EXECUTOR
        audit_executor = _MCP_AUDIT_EXECUTOR
        tracked = set(_MCP_TOOL_FUTURES)
        tracked.update(_MCP_AUDIT_FUTURES)

    if tool_executor is not None:
        tool_executor.shutdown(wait=False, cancel_futures=True)
    if audit_executor is not None:
        audit_executor.shutdown(wait=False, cancel_futures=True)

    remaining = max(0.0, timeout - (time.monotonic() - started_at))
    if tracked:
        wait_for_futures(tracked, timeout=remaining)

    with _MCP_EXECUTOR_LOCK:
        survivors = {
            future
            for future in (*_MCP_TOOL_FUTURES, *_MCP_AUDIT_FUTURES)
            if not future.done()
        }
        if not survivors:
            _MCP_TOOL_FUTURES.clear()
            _MCP_AUDIT_FUTURES.clear()
            _MCP_TOOL_EXECUTOR = None
            _MCP_AUDIT_EXECUTOR = None
            _MCP_EXECUTOR_DRAINING = False
    if survivors:
        raise McpExecutorSurvivorError(
            "MCP executor shutdown exceeded "
            f"{timeout:.3f} seconds with {len(survivors)} running operation(s)"
        )


def _run_mcp_lifespan_cleanup(
    *,
    metrics_close: Callable[[], None] | None,
    executor_drain: Callable[[], None],
    postgres_close: Callable[[], None],
    logging_flush: Callable[[], None],
    process_exit: Callable[[int], NoReturn],
) -> None:
    """Attempt all teardown and fail-stop if non-daemon executor work survives."""

    active_error = sys.exception()
    failures: list[tuple[str, Exception]] = []
    survivor_failure: McpExecutorSurvivorError | None = None

    def attempt(label: str, cleanup: Callable[[], None]) -> None:
        nonlocal survivor_failure
        try:
            cleanup()
        except Exception as cleanup_error:
            cleanup_error.add_note(f"MCP lifespan cleanup step {label!r} failed.")
            failures.append((label, cleanup_error))
            if isinstance(cleanup_error, McpExecutorSurvivorError):
                survivor_failure = cleanup_error

    attempt("executor.drain", executor_drain)

    if survivor_failure is not None:
        fail_stop_attempts: list[tuple[str, Callable[[], None]]] = []
        if metrics_close is not None:
            fail_stop_attempts.append(("metrics.close", metrics_close))
        fail_stop_attempts.append(("postgres.close", postgres_close))
        failures.extend(
            _run_bounded_fail_stop_attempts(
                tuple(fail_stop_attempts),
                timeout_seconds=MCP_FAIL_STOP_CLEANUP_TIMEOUT_SECONDS,
            )
        )
        failure_summary = "; ".join(
            f"{label}={type(failure).__name__}"
            for label, failure in failures
        )

        def emit_critical_shutdown_log() -> None:
            LOGGER.critical(
                "MCP executor work survived shutdown; terminating process with exit "
                "code %d after cleanup attempts: %s",
                MCP_EXECUTOR_SURVIVOR_EXIT_CODE,
                failure_summary,
            )
            logging_flush()

        try:
            _run_bounded_fail_stop_attempts(
                (("logging.flush", emit_critical_shutdown_log),),
                timeout_seconds=MCP_FAIL_STOP_LOG_FLUSH_TIMEOUT_SECONDS,
            )
        finally:
            process_exit(MCP_EXECUTOR_SURVIVOR_EXIT_CODE)
        raise RuntimeError("MCP fail-stop process terminator unexpectedly returned")

    if metrics_close is not None:
        attempt("metrics.close", metrics_close)
    attempt("postgres.close", postgres_close)

    if not failures:
        return
    if active_error is not None:
        for label, failure in failures:
            active_error.add_note(
                "MCP lifespan cleanup also failed during "
                f"{label!r}: {type(failure).__name__}: {failure}"
            )
        return
    if len(failures) == 1:
        raise failures[0][1]
    raise ExceptionGroup(
        "multiple MCP lifespan cleanup steps failed",
        [failure for _label, failure in failures],
    )


_MCP_PATHS = frozenset({"/mcp", "/mcp/tools", "/mcp/call"})
_LEGACY_MCP_PATHS = frozenset({"/mcp/tools", "/mcp/call"})
_SINGLETON_MCP_HEADERS = frozenset(
    {
        b"origin",
        b"authorization",
        b"mcp-protocol-version",
        b"content-length",
        b"transfer-encoding",
    }
)


class ToolCallRequest(BaseModel):
    name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


def _jsonrpc_error(
    code: int,
    message: str,
    *,
    request_id: str | int | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "jsonrpc": "2.0",
        "error": {"code": code, "message": message},
    }
    if request_id is not None:
        payload["id"] = request_id
    return payload


def _bounded_json_response(
    payload: dict[str, Any],
    *,
    status_code: int = 200,
) -> Response:
    try:
        raw = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    except (RecursionError, TypeError, ValueError):
        payload = _jsonrpc_error(
            JSONRPC_INTERNAL_ERROR,
            "MCP response could not be serialized safely.",
        )
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        status_code = 500
    if len(raw) > MCP_MAX_RESPONSE_BYTES:
        request_id = payload.get("id")
        fallback = _jsonrpc_error(
            JSONRPC_INTERNAL_ERROR,
            "MCP response exceeded the configured size limit.",
            request_id=request_id if isinstance(request_id, (str, int)) else None,
        )
        raw = json.dumps(fallback, separators=(",", ":")).encode("utf-8")
        status_code = 500
    return Response(content=raw, status_code=status_code, media_type="application/json")


def _normalized_origin(value: str) -> str | None:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        return None
    scheme = parsed.scheme.lower()
    host = parsed.hostname.lower()
    rendered_host = f"[{host}]" if ":" in host else host
    default_port = 80 if scheme == "http" else 443
    suffix = "" if port in {None, default_port} else f":{port}"
    return f"{scheme}://{rendered_host}{suffix}"


def _origin_is_allowed(origin: str) -> bool:
    normalized = _normalized_origin(origin)
    if normalized is None:
        return False
    configured = os.getenv("EDC_MCP_ALLOWED_ORIGINS", "").strip()
    if configured:
        allowed = {
            item
            for raw in configured.split(",")
            if (item := _normalized_origin(raw.strip())) is not None
        }
        return normalized in allowed
    parsed = urlsplit(normalized)
    return parsed.hostname in {"localhost", "127.0.0.1", "::1"}


def _ambiguous_header_error(request: Request) -> str | None:
    counts: dict[bytes, int] = {}
    values: dict[bytes, list[bytes]] = {}
    for raw_name, raw_value in request.scope.get("headers", []):
        name = raw_name.lower()
        if name not in _SINGLETON_MCP_HEADERS:
            continue
        counts[name] = counts.get(name, 0) + 1
        values.setdefault(name, []).append(raw_value)
    duplicate = next((name for name, count in counts.items() if count > 1), None)
    if duplicate is not None:
        return f"Duplicate {duplicate.decode('ascii')} header is not allowed."
    if b"content-length" in counts and b"transfer-encoding" in counts:
        return "Content-Length and Transfer-Encoding cannot be combined."
    for name in (b"origin", b"authorization", b"mcp-protocol-version"):
        if name in values and b"," in values[name][0]:
            return f"Ambiguous {name.decode('ascii')} header is not allowed."
    if b"content-length" in values:
        value = values[b"content-length"][0]
        # Digit-cap + fail-closed int parse (c16-a01 / c16-a03): overlong
        # digit-only Content-Length must not raise uncaught ValueError via int().
        if parse_content_length_header(value) is None:
            return "Content-Length must be one non-negative decimal integer."
    return None


def _client_is_loopback(request: Request) -> bool:
    if request.client is None:
        return False
    host = request.client.host.strip().lower()
    if host == "testclient":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _legacy_mode_is_local(request: Request) -> bool:
    environment = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower()
    return (
        environment in LOCAL_DEPLOYMENT_ENVIRONMENTS
        and _client_is_loopback(request)
    )


class McpTransportSecurityMiddleware(BaseHTTPMiddleware):
    """Apply MCP-specific Origin and bearer-channel checks before auth."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path not in _MCP_PATHS:
            return await call_next(request)

        mode = os.getenv("EDC_AUTH_MODE", "disabled").strip().lower()
        deployment_environment = (
            os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
        )
        policy_error = deployment_auth_policy_error(mode, deployment_environment)
        if policy_error is not None:
            return _bounded_json_response(
                _jsonrpc_error(JSONRPC_AUTHORIZATION_ERROR, policy_error),
                status_code=503,
            )

        header_error = _ambiguous_header_error(request)
        if header_error is not None:
            return _bounded_json_response(
                _jsonrpc_error(JSONRPC_INVALID_REQUEST, header_error),
                status_code=400,
            )

        if request.url.path in _LEGACY_MCP_PATHS and not _legacy_mode_is_local(request):
            return _bounded_json_response(
                _jsonrpc_error(
                    JSONRPC_METHOD_NOT_FOUND,
                    "Legacy MCP compatibility routes are unavailable outside loopback local mode.",
                ),
                status_code=410,
            )

        origin = request.headers.get("Origin")
        if origin is not None and not _origin_is_allowed(origin):
            return _bounded_json_response(
                _jsonrpc_error(
                    JSONRPC_INVALID_REQUEST,
                    "Origin is not allowed for this MCP endpoint.",
                ),
                status_code=403,
            )

        if mode != "disabled":
            authorization = request.headers.get("Authorization", "")
            if not authorization.startswith("Bearer ") or not authorization[7:].strip():
                response = _bounded_json_response(
                    _jsonrpc_error(
                        JSONRPC_AUTHORIZATION_ERROR,
                        "Bearer authentication is required.",
                    ),
                    status_code=401,
                )
                response.headers["WWW-Authenticate"] = "Bearer"
                return response
        return await call_next(request)


@asynccontextmanager
async def _app_lifespan(application: FastAPI):
    from edc_translation.postgres_runtime import (
        close_process_postgres_runtime,
        start_process_postgres_runtime_if_configured,
    )

    # Fail invalid shutdown configuration before starting any owned resource.
    shutdown_timeout = _executor_shutdown_timeout_seconds()
    server = metrics_server_from_env()
    postgres_runtime = None
    try:
        postgres_runtime = start_process_postgres_runtime_if_configured()
        _ensure_mcp_executors()
        if server is not None:
            server.start()
        application.state.metrics_server = server
        application.state.postgres_runtime = postgres_runtime
        yield
    finally:
        _run_mcp_lifespan_cleanup(
            metrics_close=server.close if server is not None else None,
            executor_drain=partial(
                _drain_mcp_executors,
                timeout_seconds=shutdown_timeout,
            ),
            postgres_close=close_process_postgres_runtime,
            logging_flush=_flush_critical_logging,
            process_exit=_terminate_process,
        )


app = FastAPI(title="EDC_TRANSLATION MCP HTTP", version=VERSION, lifespan=_app_lifespan)
app.add_middleware(PrincipalAuthMiddleware)
# Starlette evaluates the most recently added middleware first.  Origin and
# bearer-channel checks therefore run before credential resolution.
app.add_middleware(McpTransportSecurityMiddleware)


@app.middleware("http")
async def observe_http_requests(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    correlation = bind_context(correlation=request.headers.get(CORRELATION_HEADER))
    started = asyncio.get_running_loop().time()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers[CORRELATION_HEADER] = correlation
        return response
    finally:
        method = (
            request.method
            if request.method in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
            else "OTHER"
        )
        route = route_template(request.scope)
        status_class = f"{status // 100}xx" if 200 <= status <= 599 else "5xx"
        elapsed = asyncio.get_running_loop().time() - started
        METRICS.add(
            HTTP_REQUESTS,
            service="mcp",
            method=method,
            route=route,
            status_class=status_class,
        )
        METRICS.add(HTTP_DURATION, elapsed, service="mcp", method=method, route=route)


@app.get("/healthz")
@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def ready() -> dict[str, Any]:
    # MCP validates bearer JWTs but never performs LDAP binds. Keep its
    # readiness scoped to the identity material this process actually consumes.
    is_ready, dependencies = evaluate_readyz_dependencies(require_ldap_identity=False)
    payload: dict[str, Any] = {
        "status": "ready" if is_ready else "unavailable",
        "checks": public_readiness_checks(dependencies),
    }
    if not is_ready:
        raise HTTPException(status_code=503, detail=payload)
    return payload


@app.get("/mcp/tools")
def http_list_tools(
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    return list_tools()


@app.post("/mcp/call", response_model=None)
async def http_call_tool(
    request: Request,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any] | Response:
    content_type = (
        request.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    )
    if content_type != "application/json":
        return _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                "Content-Type must be application/json.",
            ),
            status_code=415,
        )
    raw, body_error = await _bounded_request_body(request)
    if body_error is not None:
        return body_error
    message, parse_error = _decode_json_body(raw or b"")
    if parse_error is not None:
        return parse_error
    try:
        payload = ToolCallRequest.model_validate(message)
    except PydanticValidationError:
        return _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                "Legacy MCP call body is invalid.",
            ),
            status_code=400,
        )
    result, error, status_override = await _handle_tools_call(
        {"name": payload.name, "arguments": payload.arguments},
        principal=principal,
        legacy_compatibility=True,
    )
    if error is not None:
        _code, message = error
        raise HTTPException(status_code=status_override or 400, detail=message)
    if result is None:
        raise HTTPException(status_code=500, detail="MCP tool result is unavailable")
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    text = "MCP tool result is unavailable."
    content = result.get("content")
    if (
        isinstance(content, list)
        and content
        and isinstance(content[0], dict)
        and isinstance(content[0].get("text"), str)
    ):
        text = content[0]["text"]
    return {
        "is_error": True,
        "error": {"code": "mcp_tool_result_unavailable", "message": text},
    }


def _accepts_streamable_http(request: Request) -> bool:
    accepted: set[str] = set()
    for item in request.headers.get("Accept", "").split(","):
        parts = [part.strip() for part in item.split(";")]
        media_type = parts[0].lower()
        quality = 1.0
        for parameter in parts[1:]:
            if parameter.lower().startswith("q="):
                try:
                    quality = float(parameter[2:])
                except ValueError:
                    quality = 0.0
        if quality > 0:
            accepted.add(media_type)
    return {"application/json", "text/event-stream"}.issubset(accepted)


def _request_id(message: dict[str, Any]) -> str | int | None:
    request_id = message.get("id")
    if isinstance(request_id, bool) or not isinstance(request_id, (str, int)):
        return None
    return request_id


def _json_nesting_within_limit(value: Any) -> bool:
    stack: list[tuple[Any, int]] = [(value, 1)]
    while stack:
        current, depth = stack.pop()
        if depth > MCP_MAX_JSON_DEPTH:
            return False
        if isinstance(current, dict):
            stack.extend((item, depth + 1) for item in current.values())
        elif isinstance(current, list):
            stack.extend((item, depth + 1) for item in current)
    return True


def _reject_nonstandard_json_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant: {value}")


def _mcp_body_read_timeout_seconds() -> float:
    """Bound incomplete MCP body reads (DOS-MCP-INCOMPLETE-BODY-NO-DEADLINE).

    Prefer ``EDC_MCP_BODY_READ_TIMEOUT_SECONDS``; fall back to
    ``EDC_TRANSLATION_BODY_READ_TIMEOUT_SECONDS`` so operators can share one
    knob with the API RequestLimitMiddleware body budget.
    """

    raw = os.getenv("EDC_MCP_BODY_READ_TIMEOUT_SECONDS")
    if raw is None or not str(raw).strip():
        raw = os.getenv(
            "EDC_TRANSLATION_BODY_READ_TIMEOUT_SECONDS",
            str(MCP_BODY_READ_TIMEOUT_SECONDS_DEFAULT),
        )
    try:
        value = float(raw or str(MCP_BODY_READ_TIMEOUT_SECONDS_DEFAULT))
    except (TypeError, ValueError):
        value = MCP_BODY_READ_TIMEOUT_SECONDS_DEFAULT
    if not isfinite(value) or value <= 0:
        return MCP_BODY_READ_TIMEOUT_SECONDS_DEFAULT
    return value


async def _bounded_request_body(
    request: Request,
) -> tuple[bytes | None, Response | None]:
    content_length = request.headers.get("Content-Length", "")
    if content_length:
        declared = parse_content_length_header(content_length)
        if declared is None:
            return None, _bounded_json_response(
                _jsonrpc_error(
                    JSONRPC_INVALID_REQUEST,
                    "Content-Length must be one non-negative decimal integer.",
                ),
                status_code=400,
            )
        if declared > MCP_MAX_REQUEST_BYTES:
            return None, _bounded_json_response(
                _jsonrpc_error(JSONRPC_INVALID_REQUEST, "MCP request is too large."),
                status_code=413,
            )
    body = bytearray()
    timeout = _mcp_body_read_timeout_seconds()
    deadline = time.monotonic() + timeout
    stream = request.stream()

    def _timeout_response() -> Response:
        return _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                "Timed out while reading the MCP request body.",
            ),
            status_code=408,
        )

    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None, _timeout_response()
        try:
            chunk = await asyncio.wait_for(stream.__anext__(), timeout=remaining)
        except StopAsyncIteration:
            break
        except TimeoutError:
            return None, _timeout_response()
        if chunk:
            if len(body) + len(chunk) > MCP_MAX_REQUEST_BYTES:
                return None, _bounded_json_response(
                    _jsonrpc_error(
                        JSONRPC_INVALID_REQUEST, "MCP request is too large."
                    ),
                    status_code=413,
                )
            body.extend(chunk)
    return bytes(body), None


def _decode_json_body(raw: bytes) -> tuple[Any | None, Response | None]:
    if not _raw_json_nesting_within_limit(raw):
        return None, _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                f"JSON nesting exceeds the limit of {MCP_MAX_JSON_DEPTH}.",
            ),
            status_code=400,
        )
    try:
        message = json.loads(
            raw.decode("utf-8"),
            parse_constant=_reject_nonstandard_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError):
        return None, _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_PARSE_ERROR, "Request body is not valid UTF-8 JSON."
            ),
            status_code=400,
        )
    if not _json_nesting_within_limit(message):
        return None, _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                f"JSON nesting exceeds the limit of {MCP_MAX_JSON_DEPTH}.",
            ),
            status_code=400,
        )
    # parse_constant blocks Infinity tokens only; 1e309→inf still parses and can
    # poison later validation/error serialization (parity with API c14-a12).
    if _json_contains_nonfinite_number(message):
        return None, _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_PARSE_ERROR, "Request body is not valid UTF-8 JSON."
            ),
            status_code=400,
        )
    return message, None


def _json_contains_nonfinite_number(payload: Any) -> bool:
    """True when any float in the decoded JSON tree is NaN/±Inf."""

    stack: list[Any] = [payload]
    while stack:
        current = stack.pop()
        if isinstance(current, float) and not isfinite(current):
            return True
        if isinstance(current, dict):
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)
    return False


def _raw_json_nesting_within_limit(raw: bytes) -> bool:
    """Bound structural depth before the version-dependent JSON decoder runs."""

    depth = 0
    in_string = False
    escaped = False
    for byte in raw:
        if in_string:
            if escaped:
                escaped = False
            elif byte == ord("\\"):
                escaped = True
            elif byte == ord('"'):
                in_string = False
            continue
        if byte == ord('"'):
            in_string = True
        elif byte in (ord("{"), ord("[")):
            depth += 1
            if depth > MCP_MAX_JSON_DEPTH:
                return False
        elif byte in (ord("}"), ord("]")):
            depth -= 1
    return True


def _validate_protocol_version(request: Request) -> Response | None:
    version = request.headers.get(
        "MCP-Protocol-Version", MCP_FALLBACK_PROTOCOL_VERSION
    ).strip()
    if version not in MCP_SUPPORTED_PROTOCOL_VERSIONS:
        return _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                "Unsupported MCP-Protocol-Version header.",
            ),
            status_code=400,
        )
    return None


def _protocol_tools() -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    for item in list_tools()["tools"]:
        tools.append(
            {
                "name": item["name"],
                "title": item["annotations"]["title"],
                "description": item["description"],
                "inputSchema": item["input_schema"],
                "annotations": item["annotations"],
                "execution": {"taskSupport": "forbidden"},
            }
        )
    return tools


async def _write_audit_event(event: Any) -> bool:
    if not _MCP_AUDIT_SLOTS.acquire(blocking=False):
        return False
    try:
        concurrent_future = _submit_mcp_future(
            "audit",
            DEFAULT_AUDIT_STORE.record,
            event,
        )
    except Exception:
        _MCP_AUDIT_SLOTS.release()
        return False

    concurrent_future.add_done_callback(lambda _future: _MCP_AUDIT_SLOTS.release())
    wrapped = asyncio.wrap_future(concurrent_future)
    wrapped.add_done_callback(
        lambda finished: None if finished.cancelled() else finished.exception()
    )
    try:
        await asyncio.wait_for(
            asyncio.shield(wrapped),
            timeout=MCP_AUDIT_TIMEOUT_SECONDS,
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        return False
    return True


async def _record_tool_authorization(
    principal: Principal,
    tool_name: str,
) -> bool:
    return await _write_audit_event(
        audit_event(
            event_type="mcp.tool.call",
            outcome=AuditOutcome.SUCCESS,
            principal=principal,
            resource=tool_name,
            details={
                "stage": "authorized",
                "required_scope": MCP_TOOL_SCOPES[tool_name],
                "transport": "streamable_http_json",
            },
        )
    )


async def _record_denied_tool_call(principal: Principal, tool_name: str) -> None:
    await _write_audit_event(
        audit_event(
            event_type="mcp.tool.call",
            outcome=AuditOutcome.DENIED,
            principal=principal,
            resource=tool_name,
            details={"transport": "streamable_http_json"},
        )
    )


def _tool_result(payload: dict[str, Any]) -> dict[str, Any]:
    if not _json_nesting_within_limit(payload):
        return {
            "content": [
                {
                    "type": "text",
                    "text": "Tool result exceeded the MCP JSON nesting limit.",
                }
            ],
            "isError": True,
        }
    try:
        serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    except (RecursionError, TypeError, ValueError):
        return {
            "content": [
                {
                    "type": "text",
                    "text": "Tool result could not be serialized safely.",
                }
            ],
            "isError": True,
        }
    if len(serialized.encode("utf-8")) > MCP_MAX_TOOL_RESULT_BYTES:
        return {
            "content": [
                {
                    "type": "text",
                    "text": (
                        "Tool result exceeded the MCP response limit. Narrow the "
                        "request or use a more selective operation."
                    ),
                }
            ],
            "isError": True,
        }

    is_error = bool(payload.get("is_error", False))
    if is_error:
        error = payload.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            text = error["message"]
        else:
            text = serialized
    else:
        text = serialized
    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": payload,
        "isError": is_error,
    }


async def _handle_tools_call(
    params: Any,
    *,
    principal: Principal,
    legacy_compatibility: bool = False,
) -> tuple[dict[str, Any] | None, tuple[int, str] | None, int | None]:
    if not isinstance(params, dict):
        return (
            None,
            (JSONRPC_INVALID_PARAMS, "tools/call params must be an object."),
            None,
        )
    if "task" in params:
        return (
            None,
            (JSONRPC_METHOD_NOT_FOUND, "Task-augmented tool calls are not supported."),
            None,
        )
    if not set(params).issubset({"name", "arguments", "_meta"}):
        return (
            None,
            (JSONRPC_INVALID_PARAMS, "tools/call params contain unsupported fields."),
            None,
        )
    name = params.get("name")
    arguments = params.get("arguments", {})
    if not isinstance(name, str) or not name or not isinstance(arguments, dict):
        return (
            None,
            (
                JSONRPC_INVALID_PARAMS,
                "tools/call requires a name and object arguments.",
            ),
            None,
        )
    limiter_source = f"{principal.tenant_id}:{principal.token_id or principal.subject}"
    if not _MCP_ATTEMPT_LIMITER.try_acquire(limiter_source):
        return (
            _tool_result(
                {
                    "is_error": True,
                    "error": {
                        "code": "mcp_tool_attempt_rate_limited",
                        "message": (
                            "Tool attempt limit exceeded. Retry after "
                            f"{MCP_TOOL_RATE_WINDOW_SECONDS} seconds."
                        ),
                    },
                }
            ),
            None,
            None,
        )

    try:
        if name not in MCP_TOOL_SCOPES:
            await _record_denied_tool_call(principal, name)
            return None, (JSONRPC_INVALID_PARAMS, "Unknown MCP tool name."), None
        try:
            require_mcp_tool_scope(principal, name)
        except AuthError:
            await _record_denied_tool_call(principal, name)
            return (
                None,
                (JSONRPC_AUTHORIZATION_ERROR, "Tool authorization was denied."),
                403,
            )
        return await _handle_authorized_tool_call(
            name,
            arguments,
            principal=principal,
            limiter_source=limiter_source,
            legacy_compatibility=legacy_compatibility,
        )
    finally:
        _MCP_ATTEMPT_LIMITER.release()


async def _handle_authorized_tool_call(
    name: str,
    arguments: dict[str, Any],
    *,
    principal: Principal,
    limiter_source: str,
    legacy_compatibility: bool,
) -> tuple[dict[str, Any] | None, tuple[int, str] | None, int | None]:
    # Audit must be writable before validation/execution so every authorized
    # tool attempt is durable without recording argument or token values.
    if not await _record_tool_authorization(principal, name):
        return (
            _tool_result(
                {
                    "is_error": True,
                    "error": {
                        "code": "mcp_audit_unavailable",
                        "message": "Tool call was not executed because audit storage is unavailable.",
                    },
                }
            ),
            None,
            None,
        )

    tool = next(item for item in list_tools()["tools"] if item["name"] == name)
    validated_arguments = arguments
    if legacy_compatibility and "tenant_id" in arguments:
        validated_arguments = dict(arguments)
        del validated_arguments["tenant_id"]
    try:
        jsonschema.Draft202012Validator(tool["input_schema"]).validate(
            validated_arguments
        )
    except jsonschema.ValidationError:
        return (
            _tool_result(
                {
                    "is_error": True,
                    "error": {
                        "code": "mcp_invalid_tool_arguments",
                        "message": (
                            "Tool arguments do not match inputSchema. Correct the "
                            "arguments using tools/list and retry."
                        ),
                    },
                }
            ),
            None,
            None,
        )

    if not _MCP_EXECUTION_LIMITER.try_acquire(limiter_source):
        return (
            _tool_result(
                {
                    "is_error": True,
                    "error": {
                        "code": "mcp_tool_rate_limited",
                        "message": (
                            "Tool rate or concurrency limit exceeded. Retry after "
                            f"{MCP_TOOL_RATE_WINDOW_SECONDS} seconds."
                        ),
                    },
                }
            ),
            None,
            None,
        )

    result = await _run_tool_in_worker(
        name,
        arguments,
        principal=principal,
        release_capacity=_MCP_EXECUTION_LIMITER.release,
    )
    return _tool_result(result), None, None


async def _run_tool_in_worker(
    name: str,
    arguments: dict[str, Any],
    *,
    principal: Principal,
    release_capacity: Callable[[], None],
) -> dict[str, Any]:
    try:
        concurrent_future: ConcurrentFuture[Any] = _submit_mcp_future(
            "tool",
            partial(call_tool, name, arguments, principal=principal),
        )
    except Exception:
        release_capacity()
        return {
            "is_error": True,
            "error": {
                "code": "mcp_tool_internal_error",
                "message": "Tool execution could not be scheduled safely.",
            },
        }

    concurrent_future.add_done_callback(lambda _future: release_capacity())
    wrapped = asyncio.wrap_future(concurrent_future)
    wrapped.add_done_callback(
        lambda finished: None if finished.cancelled() else finished.exception()
    )
    try:
        result = await asyncio.wait_for(
            asyncio.shield(wrapped),
            timeout=MCP_TOOL_TIMEOUT_SECONDS,
        )
        if not isinstance(result, dict):
            raise TypeError("tool result must be an object")
        return result
    except TimeoutError:
        return {
            "is_error": True,
            "error": {
                "code": "mcp_tool_timeout",
                "message": (
                    "Tool execution timed out. Narrow the request or retry after "
                    "checking dependent service readiness."
                ),
            },
        }
    except asyncio.CancelledError:
        raise
    except (KeyError, TypeError, ValueError, OverflowError):
        # OverflowError: int(+/-inf) if a non-JSON-schema path ever delivers
        # non-finite floats (stdio maps this to is_error; keep HTTP parity).
        return {
            "is_error": True,
            "error": {
                "code": "mcp_tool_execution_failed",
                "message": "Tool execution failed. Verify the arguments and retry.",
            },
        }
    except Exception:
        return {
            "is_error": True,
            "error": {
                "code": "mcp_tool_internal_error",
                "message": "Tool execution failed because an internal dependency was unavailable.",
            },
        }


async def _dispatch_request(
    message: dict[str, Any],
    *,
    principal: Principal,
) -> tuple[dict[str, Any], int]:
    request_id = _request_id(message)
    if request_id is None:
        return _jsonrpc_error(
            JSONRPC_INVALID_REQUEST,
            "JSON-RPC requests require a string or integer id.",
        ), 400

    method = message.get("method")
    params = message.get("params", {})
    if not isinstance(method, str) or not isinstance(params, dict):
        return _jsonrpc_error(
            JSONRPC_INVALID_REQUEST,
            "JSON-RPC request shape is invalid.",
            request_id=request_id,
        ), 400

    if method == "initialize":
        protocol_version = params.get("protocolVersion")
        capabilities = params.get("capabilities")
        client_info = params.get("clientInfo")
        if (
            not isinstance(protocol_version, str)
            or not isinstance(capabilities, dict)
            or not isinstance(client_info, dict)
            or not isinstance(client_info.get("name"), str)
            or not isinstance(client_info.get("version"), str)
        ):
            return _jsonrpc_error(
                JSONRPC_INVALID_PARAMS,
                "initialize params are incomplete or invalid.",
                request_id=request_id,
            ), 200
        negotiated = (
            protocol_version
            if protocol_version in MCP_SUPPORTED_PROTOCOL_VERSIONS
            else MCP_PROTOCOL_VERSION
        )
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": MCP_SERVER_NAME, "version": VERSION},
                "instructions": (
                    "Use tools/list before tools/call. This endpoint is stateless "
                    "and returns JSON responses; it does not offer SSE streams."
                ),
            },
        }, 200

    if method == "ping":
        if not set(params).issubset({"_meta"}):
            return _jsonrpc_error(
                JSONRPC_INVALID_PARAMS,
                "ping params contain unsupported fields.",
                request_id=request_id,
            ), 200
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}, 200

    if method == "tools/list":
        try:
            require_route_scope(principal, "models:read")
        except HTTPException:
            return _jsonrpc_error(
                JSONRPC_AUTHORIZATION_ERROR,
                "Tool inventory authorization was denied.",
                request_id=request_id,
            ), 403
        if not set(params).issubset({"cursor", "_meta"}):
            return _jsonrpc_error(
                JSONRPC_INVALID_PARAMS,
                "tools/list params contain unsupported fields.",
                request_id=request_id,
            ), 200
        if params.get("cursor") is not None:
            return _jsonrpc_error(
                JSONRPC_INVALID_PARAMS,
                "This fixed inventory does not accept a pagination cursor.",
                request_id=request_id,
            ), 200
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {"tools": _protocol_tools()},
        }, 200

    if method == "tools/call":
        result, error, status_override = await _handle_tools_call(
            params, principal=principal
        )
        if error is not None:
            code, message_text = error
            return _jsonrpc_error(
                code, message_text, request_id=request_id
            ), status_override or 200
        return {"jsonrpc": "2.0", "id": request_id, "result": result}, 200

    return _jsonrpc_error(
        JSONRPC_METHOD_NOT_FOUND,
        "Method not found.",
        request_id=request_id,
    ), 200


@app.post("/mcp")
async def streamable_http_post(
    request: Request,
    principal: Principal = Depends(current_principal),
) -> Response:
    """Accept one stateless MCP JSON-RPC message and return JSON or HTTP 202."""

    if not _accepts_streamable_http(request):
        return _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                "Accept must include application/json and text/event-stream.",
            ),
            status_code=406,
        )
    content_type = (
        request.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    )
    if content_type != "application/json":
        return _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                "Content-Type must be application/json.",
            ),
            status_code=415,
        )
    raw, body_error = await _bounded_request_body(request)
    if body_error is not None:
        return body_error
    message, parse_error = _decode_json_body(raw or b"")
    if parse_error is not None:
        return parse_error
    if not isinstance(message, dict):
        return _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST,
                "JSON-RPC batches and non-object messages are not supported.",
            ),
            status_code=400,
        )
    if message.get("jsonrpc") != "2.0":
        return _bounded_json_response(
            _jsonrpc_error(JSONRPC_INVALID_REQUEST, "jsonrpc must equal 2.0."),
            status_code=400,
        )

    method = message.get("method")
    if method != "initialize":
        invalid_version = _validate_protocol_version(request)
        if invalid_version is not None:
            return invalid_version

    if "method" not in message:
        error = message.get("error")
        valid_error = (
            isinstance(error, dict)
            and isinstance(error.get("code"), int)
            and not isinstance(error.get("code"), bool)
            and isinstance(error.get("message"), str)
        )
        valid_result = "result" in message and "error" not in message
        if _request_id(message) is not None and (
            valid_result or ("result" not in message and valid_error)
        ):
            return Response(status_code=202)
        return _bounded_json_response(
            _jsonrpc_error(
                JSONRPC_INVALID_REQUEST, "JSON-RPC response shape is invalid."
            ),
            status_code=400,
        )

    if "id" not in message:
        if not isinstance(method, str) or not isinstance(
            message.get("params", {}), dict
        ):
            return _bounded_json_response(
                _jsonrpc_error(
                    JSONRPC_INVALID_REQUEST, "JSON-RPC notification shape is invalid."
                ),
                status_code=400,
            )
        if method == "initialize":
            return _bounded_json_response(
                _jsonrpc_error(
                    JSONRPC_INVALID_REQUEST,
                    "initialize must be a JSON-RPC request, not a notification.",
                ),
                status_code=400,
            )
        return Response(status_code=202)

    payload, status_code = await _dispatch_request(message, principal=principal)
    return _bounded_json_response(payload, status_code=status_code)


@app.get("/mcp")
def streamable_http_get(
    principal: Principal = Depends(current_principal),
) -> Response:
    """Signal that this stateless subset does not offer an SSE message stream."""

    del principal
    return Response(status_code=405, headers={"Allow": "POST"})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="edc-translation-mcp-http")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--reload", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    uvicorn.run(
        "edc_translation.mcp_http:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
