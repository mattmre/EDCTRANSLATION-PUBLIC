"""Early pure-ASGI request size, JSON depth, framing, and concurrency gates.

Rejects oversized, conflicting, or malformed body framing before application
handlers decode JSON. Returns deterministic sanitized 413/400/429 responses
without logging rejected bodies.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import threading
import time
from collections import OrderedDict, deque
from typing import Any, Callable, Iterable


DEFAULT_MAX_BODY_BYTES = 1_048_576  # 1 MiB
DEFAULT_MAX_JSON_DEPTH = 64
DEFAULT_MAX_JSON_STRING_BYTES = 262_144
DEFAULT_MAX_JSON_ARRAY_ITEMS = 10_000
DEFAULT_MAX_CONCURRENT_REQUESTS = 64
# Max ASCII digits accepted in Content-Length before int().
# Python 3.11+ raises ValueError once the decimal string exceeds
# sys.get_int_max_str_digits() (default 4300). A digit-only header of that
# length is never a legitimate body size for this product (max body is MiB-
# class); without a digit cap, RequestLimitMiddleware and MCP body gates
# raised uncaught ValueError → ASGI EXC/500 (c16-a01).
MAX_CONTENT_LENGTH_ASCII_DIGITS = 20
# Max seconds to finish reading a request body after concurrency is acquired
# (DOS-INCOMPLETE-BODY-HOLDS-CONCURRENCY-NO-DEADLINE).
DEFAULT_BODY_READ_TIMEOUT_SECONDS = float(
    os.getenv("EDC_TRANSLATION_BODY_READ_TIMEOUT_SECONDS", "30") or "30"
)


class SessionLoginLimiter:
    """Bound credential verification by source, process, and concurrency.

    Used for session bootstrap, MCP tool attempts, job submit, and failed-auth
    attempt budgets on protected PrincipalAuthMiddleware paths.
    """

    def __init__(
        self,
        *,
        per_source: int = 5,
        global_attempts: int = 20,
        concurrent: int = 2,
        window_seconds: float = 60.0,
        max_sources: int = 1024,
    ) -> None:
        self.per_source = per_source
        self.global_attempts = global_attempts
        self.concurrent = concurrent
        self.window_seconds = window_seconds
        self.max_sources = max_sources
        self._lock = threading.Lock()
        self._global: deque[float] = deque()
        self._sources: OrderedDict[str, deque[float]] = OrderedDict()
        self._slots = threading.BoundedSemaphore(concurrent)

    def _prune_global_locked(self, *, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._global and self._global[0] <= cutoff:
            self._global.popleft()

    def _prune_source_locked(self, source: str, *, now: float) -> deque[float] | None:
        """Return the source deque after pruning, or None if source is unknown."""

        cutoff = now - self.window_seconds
        attempts = self._sources.get(source)
        if attempts is None:
            return None
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        if not attempts:
            # Drop empty windows so max_sources tracks active abusers only.
            del self._sources[source]
            return None
        return attempts

    def is_limited(self, source: str) -> bool:
        """Return True when the source is already at/over the attempt budget.

        Does not create a source entry (safe on the unauthenticated hot path).
        """

        now = time.monotonic()
        with self._lock:
            self._prune_global_locked(now=now)
            if len(self._global) >= self.global_attempts:
                return True
            attempts = self._prune_source_locked(source, now=now)
            if attempts is None:
                return False
            return len(attempts) >= self.per_source

    def record_attempt(self, source: str) -> bool:
        """Record a completed attempt without taking a concurrent slot.

        Returns False when the source was already over budget (no record added).
        Used for failed-auth accounting after verification.
        """

        now = time.monotonic()
        with self._lock:
            self._prune_global_locked(now=now)
            attempts = self._prune_source_locked(source, now=now)
            if attempts is None:
                attempts = self._sources.setdefault(source, deque())
            if (
                len(attempts) >= self.per_source
                or len(self._global) >= self.global_attempts
            ):
                return False
            attempts.append(now)
            self._global.append(now)
            self._sources.move_to_end(source)
            while len(self._sources) > self.max_sources:
                self._sources.popitem(last=False)
            return True

    def try_acquire(self, source: str) -> bool:
        now = time.monotonic()
        with self._lock:
            self._prune_global_locked(now=now)
            attempts = self._prune_source_locked(source, now=now)
            if attempts is None:
                attempts = self._sources.setdefault(source, deque())
            if (
                len(attempts) >= self.per_source
                or len(self._global) >= self.global_attempts
            ):
                return False
            if not self._slots.acquire(blocking=False):
                return False
            attempts.append(now)
            self._global.append(now)
            self._sources.move_to_end(source)
            while len(self._sources) > self.max_sources:
                self._sources.popitem(last=False)
            return True

    def release(self) -> None:
        self._slots.release()

    def reset(self) -> None:
        """Clear attempt state for deterministic tests when no slot is held."""

        with self._lock:
            self._global.clear()
            self._sources.clear()
            self._slots = threading.BoundedSemaphore(self.concurrent)


def max_body_bytes_from_env(environ: dict[str, str] | None = None) -> int:
    return _positive_int_env(
        "EDC_TRANSLATION_MAX_BODY_BYTES",
        DEFAULT_MAX_BODY_BYTES,
        environ=environ,
    )


def max_json_depth_from_env(environ: dict[str, str] | None = None) -> int:
    return _positive_int_env(
        "EDC_TRANSLATION_MAX_JSON_DEPTH",
        DEFAULT_MAX_JSON_DEPTH,
        environ=environ,
    )


def max_json_string_bytes_from_env(environ: dict[str, str] | None = None) -> int:
    return _positive_int_env(
        "EDC_TRANSLATION_MAX_JSON_STRING_BYTES",
        DEFAULT_MAX_JSON_STRING_BYTES,
        environ=environ,
    )


def max_json_array_items_from_env(environ: dict[str, str] | None = None) -> int:
    return _positive_int_env(
        "EDC_TRANSLATION_MAX_JSON_ARRAY_ITEMS",
        DEFAULT_MAX_JSON_ARRAY_ITEMS,
        environ=environ,
    )


def max_concurrent_requests_from_env(environ: dict[str, str] | None = None) -> int:
    return _positive_int_env(
        "EDC_TRANSLATION_MAX_CONCURRENT_REQUESTS",
        DEFAULT_MAX_CONCURRENT_REQUESTS,
        environ=environ,
    )


def _positive_int_env(
    name: str,
    default: int,
    *,
    environ: dict[str, str] | None = None,
) -> int:
    env = os.environ if environ is None else environ
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    value = int(raw)
    if value < 1:
        raise ValueError(f"{name} must be at least 1")
    return value


def positive_int_from_env(
    name: str,
    default: int,
    *,
    environ: dict[str, str] | None = None,
) -> int:
    """Public helper for operator-tunable positive integer env knobs."""

    return _positive_int_env(name, default, environ=environ)


def positive_float_from_env(
    name: str,
    default: float,
    *,
    environ: dict[str, str] | None = None,
    minimum: float = 0.0,
) -> float:
    """Public helper for operator-tunable positive float env knobs."""

    env = os.environ if environ is None else environ
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    value = float(raw)
    if value < minimum or value != value:  # NaN guard
        raise ValueError(f"{name} must be a finite number >= {minimum}")
    return value


def _header_values(headers: Iterable[tuple[bytes, bytes]], name: bytes) -> list[bytes]:
    needle = name.lower()
    return [value for key, value in headers if key.lower() == needle]


def parse_content_length_header(raw: bytes | str) -> int | None:
    """Parse Content-Length fail-closed; None means reject as invalid.

    Rejects non-digits, empty values, and overlong digit strings that would
    make ``int()`` raise ``ValueError`` under Python's int-string conversion
    limit (default 4300 digits) — an uncaught ASGI exception / 500 residual.
    Twenty ASCII digits covers any body size this product will ever accept.
    """

    if isinstance(raw, bytes):
        text = raw.strip()
        if not text or not text.isdigit():
            return None
        if len(text) > MAX_CONTENT_LENGTH_ASCII_DIGITS:
            return None
        try:
            return int(text)
        except ValueError:
            return None
    text_s = raw.strip()
    if not text_s or not text_s.isdigit():
        return None
    if len(text_s) > MAX_CONTENT_LENGTH_ASCII_DIGITS:
        return None
    try:
        return int(text_s)
    except ValueError:
        return None


def _is_json_media_type(content_type: bytes) -> bool:
    """True when Content-Type is a JSON media type FastAPI/Starlette will decode.

    Covers ``application/json``, ``text/json``, and RFC 6839 structured-syntax
    suffixes such as ``application/vnd.api+json`` / ``application/ld+json``.
    c15-a01: prior gate only listed application/json + text/json, so ``*+json``
    bodies skipped nonfinite/depth bounds and re-opened the FastAPI
    ``input:inf`` validation-serialize 500 residual of c14-a12.
    """

    ct = content_type.strip().lower()
    if not ct:
        return False
    if ct in {b"application/json", b"text/json"}:
        return True
    # RFC 6839 structured syntax suffix (+json) — FastAPI accepts these as
    # JSON body models (verified application/vnd.api+json, ld+json, etc.).
    if ct.endswith(b"+json"):
        return True
    return False


def _should_enforce_json_bounds(content_type: bytes, body: bytes | bytearray) -> bool:
    """Whether the buffered body should run JSON bounds / nonfinite gates."""

    if _is_json_media_type(content_type):
        return True
    # Empty/missing Content-Type: still gate JSON-shaped bodies (historical).
    if not content_type.strip() and body[:1] in (b"{", b"["):
        return True
    return False


def _reject_nonstandard_json_constant(value: str) -> None:
    """Fail closed on non-RFC JSON constants (Infinity / NaN / -Infinity).

    Python ``json.loads`` accepts these by default. When a body reaches Pydantic
    with non-finite numbers, RequestValidationError embeds ``input: inf`` and
    FastAPI's JSONResponse serializer raises uncaught
    ``ValueError: Out of range float values are not JSON compliant`` (500 / ASGI
    exception) instead of a clean client 4xx. Parity with
    ``mcp_http._reject_nonstandard_json_constant``.
    """

    raise ValueError(f"non-standard JSON constant: {value}")


def _json_error(
    status: int, code: str, message: str, *, retry_after: int | None = None
) -> tuple[list[tuple[bytes, bytes]], bytes]:
    del status  # status is applied by the ASGI response start message
    payload = json.dumps(
        {"error": {"code": code, "message": message}},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    headers: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(payload)).encode("ascii")),
        (b"cache-control", b"no-store"),
    ]
    if retry_after is not None and retry_after > 0:
        headers.append((b"retry-after", str(int(retry_after)).encode("ascii")))
    return headers, payload


def json_payload_within_bounds(
    payload: Any,
    *,
    max_depth: int,
    max_string_bytes: int,
    max_array_items: int,
    depth: int = 1,
) -> tuple[bool, str | None]:
    """Return (ok, error_code) for nested JSON payload bounds.

    Also rejects non-finite floats. ``parse_constant`` only blocks the tokens
    Infinity/NaN/-Infinity; scientific overflow such as ``1e309`` still becomes
    ``float('inf')`` under ``json.loads``. If that value reaches Pydantic and
    FastAPI serializes RequestValidationError with ``input: inf``, ``json.dumps``
    raises and the ASGI stack returns an uncaught 500 (c14-a12).
    """

    if depth > max_depth:
        return False, "json_depth_exceeded"
    # bool is an int subclass; check float before other containers.
    if isinstance(payload, float) and not math.isfinite(payload):
        return False, "json_nonfinite_number"
    if isinstance(payload, str):
        if len(payload.encode("utf-8")) > max_string_bytes:
            return False, "json_string_too_large"
        return True, None
    if isinstance(payload, list):
        if len(payload) > max_array_items:
            return False, "json_array_too_large"
        for item in payload:
            ok, code = json_payload_within_bounds(
                item,
                max_depth=max_depth,
                max_string_bytes=max_string_bytes,
                max_array_items=max_array_items,
                depth=depth + 1,
            )
            if not ok:
                return ok, code
        return True, None
    if isinstance(payload, dict):
        if len(payload) > max_array_items:
            return False, "json_object_too_large"
        for key, value in payload.items():
            if isinstance(key, str) and len(key.encode("utf-8")) > max_string_bytes:
                return False, "json_string_too_large"
            ok, code = json_payload_within_bounds(
                value,
                max_depth=max_depth,
                max_string_bytes=max_string_bytes,
                max_array_items=max_array_items,
                depth=depth + 1,
            )
            if not ok:
                return ok, code
        return True, None
    return True, None


class ConcurrentRequestLimiter:
    """Process-local concurrency bound for HTTP work (429 when exhausted)."""

    def __init__(self, *, limit: int | None = None, retry_after_seconds: int = 1) -> None:
        self.limit = limit if limit is not None else max_concurrent_requests_from_env()
        if self.limit < 1:
            raise ValueError("concurrent request limit must be at least 1")
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        self._slots = threading.BoundedSemaphore(self.limit)
        self._active = 0
        self._lock = threading.Lock()
        self._recent_denials: deque[float] = deque(maxlen=256)

    def try_acquire(self) -> bool:
        acquired = self._slots.acquire(blocking=False)
        if not acquired:
            with self._lock:
                self._recent_denials.append(time.monotonic())
            return False
        with self._lock:
            self._active += 1
        return True

    def release(self) -> None:
        with self._lock:
            if self._active > 0:
                self._active -= 1
        self._slots.release()

    @property
    def active(self) -> int:
        with self._lock:
            return self._active


class RequestLimitMiddleware:
    """Pure ASGI middleware enforcing body size, JSON bounds, framing, concurrency."""

    def __init__(
        self,
        app: Callable[..., Any],
        *,
        max_body_bytes: int | None = None,
        max_json_depth: int | None = None,
        max_json_string_bytes: int | None = None,
        max_json_array_items: int | None = None,
        concurrency_limiter: ConcurrentRequestLimiter | None = None,
        methods: frozenset[str] | None = None,
    ) -> None:
        self.app = app
        self.max_body_bytes = (
            max_body_bytes if max_body_bytes is not None else max_body_bytes_from_env()
        )
        self.max_json_depth = (
            max_json_depth if max_json_depth is not None else max_json_depth_from_env()
        )
        self.max_json_string_bytes = (
            max_json_string_bytes
            if max_json_string_bytes is not None
            else max_json_string_bytes_from_env()
        )
        self.max_json_array_items = (
            max_json_array_items
            if max_json_array_items is not None
            else max_json_array_items_from_env()
        )
        if self.max_body_bytes < 1:
            raise ValueError("max_body_bytes must be at least 1")
        if self.max_json_depth < 1:
            raise ValueError("max_json_depth must be at least 1")
        self.concurrency = concurrency_limiter or ConcurrentRequestLimiter()
        # Concurrency applies to all methods except OPTIONS CORS preflight.
        # Restricting to GET/POST/... left HEAD/TRACE/etc. unbounded past
        # the outer concurrency gate (DOS-REQUESTLIMIT-METHOD-ALLOWLIST-BYPASS).
        self.methods = methods  # optional allowlist; None = all non-OPTIONS
        self.body_methods = frozenset({"POST", "PUT", "PATCH"})

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method") or "GET").upper()
        if method == "OPTIONS":
            await self.app(scope, receive, send)
            return
        if self.methods is not None and method not in self.methods:
            await self.app(scope, receive, send)
            return

        if not self.concurrency.try_acquire():
            await self._reject(
                send,
                429,
                "too_many_requests",
                "Concurrent request limit exceeded.",
                retry_after=self.concurrency.retry_after_seconds,
            )
            return

        try:
            if method in self.body_methods:
                await self._handle_body_methods(scope, receive, send)
            else:
                await self.app(scope, receive, send)
        finally:
            self.concurrency.release()

    async def _handle_body_methods(
        self, scope: dict[str, Any], receive: Any, send: Any
    ) -> None:
        headers = list(scope.get("headers") or [])
        content_lengths = _header_values(headers, b"content-length")
        transfer_encodings = _header_values(headers, b"transfer-encoding")

        if content_lengths and transfer_encodings:
            await self._reject(
                send,
                400,
                "conflicting_body_framing",
                "Request must not combine Content-Length and Transfer-Encoding.",
            )
            return

        if len(content_lengths) > 1:
            await self._reject(
                send,
                400,
                "duplicate_content_length",
                "Request must not include duplicate Content-Length headers.",
            )
            return

        declared: int | None = None
        if content_lengths:
            declared = parse_content_length_header(content_lengths[0])
            if declared is None:
                await self._reject(
                    send,
                    400,
                    "invalid_content_length",
                    "Content-Length must be a non-negative integer.",
                )
                return
            if declared > self.max_body_bytes:
                await self._reject(
                    send,
                    413,
                    "request_body_too_large",
                    f"Request body exceeds the limit of {self.max_body_bytes} bytes.",
                )
                return

        body = bytearray()
        more_body = True
        timeout = float(DEFAULT_BODY_READ_TIMEOUT_SECONDS)
        if timeout <= 0:
            timeout = 30.0
        deadline = time.monotonic() + timeout
        while more_body:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                await self._reject(
                    send,
                    408,
                    "request_body_timeout",
                    "Timed out while reading the request body.",
                )
                return
            try:
                message = await asyncio.wait_for(receive(), timeout=remaining)
            except TimeoutError:
                await self._reject(
                    send,
                    408,
                    "request_body_timeout",
                    "Timed out while reading the request body.",
                )
                return
            if message.get("type") != "http.request":
                if message.get("type") == "http.disconnect":
                    return
                continue
            chunk = message.get("body", b"") or b""
            if chunk:
                if len(body) + len(chunk) > self.max_body_bytes:
                    await self._reject(
                        send,
                        413,
                        "request_body_too_large",
                        f"Request body exceeds the limit of {self.max_body_bytes} bytes.",
                    )
                    return
                body.extend(chunk)
            more_body = bool(message.get("more_body", False))

        if declared is not None and declared != len(body):
            await self._reject(
                send,
                400,
                "content_length_mismatch",
                "Content-Length does not match the received body size.",
            )
            return

        content_type = b""
        types = _header_values(headers, b"content-type")
        if types:
            content_type = types[0].split(b";", 1)[0].strip().lower()
        if body and _should_enforce_json_bounds(content_type, body):
            try:
                # Reject Infinity/NaN tokens and (via bounds walk) non-finite
                # floats from scientific overflow (1e309→inf) so FastAPI
                # validation error responses never json.dumps input:inf (500).
                # Applies to application/json, text/json, and *+json (c15-a12).
                parsed = json.loads(
                    bytes(body),
                    parse_constant=_reject_nonstandard_json_constant,
                )
            except (json.JSONDecodeError, ValueError):
                await self._reject(
                    send,
                    400,
                    "invalid_json",
                    "Request body is not valid JSON.",
                )
                return
            ok, code = json_payload_within_bounds(
                parsed,
                max_depth=self.max_json_depth,
                max_string_bytes=self.max_json_string_bytes,
                max_array_items=self.max_json_array_items,
            )
            if not ok:
                if code == "json_nonfinite_number":
                    # Same client-facing class as Infinity/NaN tokens: not
                    # valid portable JSON for this API surface.
                    await self._reject(
                        send,
                        400,
                        "invalid_json",
                        "Request body is not valid JSON.",
                    )
                    return
                messages = {
                    "json_depth_exceeded": (
                        f"JSON nesting exceeds the limit of {self.max_json_depth}."
                    ),
                    "json_string_too_large": (
                        "JSON string exceeds the configured size limit."
                    ),
                    "json_array_too_large": (
                        "JSON array exceeds the configured item limit."
                    ),
                    "json_object_too_large": (
                        "JSON object exceeds the configured key limit."
                    ),
                }
                await self._reject(
                    send,
                    422,
                    code or "json_bounds_exceeded",
                    messages.get(code or "", "JSON payload exceeds configured bounds."),
                )
                return

        sent = {"done": False}

        async def replay_receive() -> dict[str, Any]:
            if not sent["done"]:
                sent["done"] = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            # After the buffered body is replayed once, delegate to the original
            # ASGI receive so disconnect / further messages are not faked.
            return await receive()

        await self.app(scope, replay_receive, send)

    async def _reject(
        self,
        send: Any,
        status: int,
        code: str,
        message: str,
        *,
        retry_after: int | None = None,
    ) -> None:
        headers, payload = _json_error(
            status, code, message, retry_after=retry_after
        )
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": headers,
            }
        )
        await send(
            {
                "type": "http.response.body",
                "body": payload,
                "more_body": False,
            }
        )
