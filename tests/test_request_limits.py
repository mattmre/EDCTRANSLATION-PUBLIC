"""Tests for pure-ASGI request body size, JSON depth, and concurrency gates."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from edc_translation.request_limits import (
    ConcurrentRequestLimiter,
    RequestLimitMiddleware,
    json_payload_within_bounds,
)


async def _echo(request: Request) -> JSONResponse:
    body = await request.body()
    return JSONResponse({"bytes": len(body)})


def _app(
    max_body_bytes: int = 64,
    *,
    max_json_depth: int = 8,
    concurrency: ConcurrentRequestLimiter | None = None,
) -> RequestLimitMiddleware:
    app = Starlette(routes=[Route("/echo", _echo, methods=["POST", "GET"])])
    return RequestLimitMiddleware(
        app,
        max_body_bytes=max_body_bytes,
        max_json_depth=max_json_depth,
        max_json_string_bytes=32,
        max_json_array_items=4,
        concurrency_limiter=concurrency or ConcurrentRequestLimiter(limit=32),
    )


def test_rejects_oversized_content_length() -> None:
    client = TestClient(_app(16))
    response = client.post(
        "/echo",
        content=b"x" * 8,
        headers={"content-length": "32"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_body_too_large"


def test_rejects_overlong_digit_content_length_without_int_valueerror() -> None:
    """Digit-only Content-Length past Python's int-string limit must be 400.

    c16-a01: raw.isdigit() is True for 4301+ nines, but int(raw) raises
    ValueError: Exceeds the limit (4300 digits) for integer string conversion
    — uncaught ASGI EXC/500 before the body gate. Cap digits and fail closed.
    """

    from edc_translation.request_limits import (
        MAX_CONTENT_LENGTH_ASCII_DIGITS,
        parse_content_length_header,
    )

    assert parse_content_length_header("9" * MAX_CONTENT_LENGTH_ASCII_DIGITS) is not None
    assert parse_content_length_header("9" * (MAX_CONTENT_LENGTH_ASCII_DIGITS + 1)) is None
    assert parse_content_length_header("9" * 4301) is None
    assert parse_content_length_header(b"9" * 4301) is None
    assert parse_content_length_header("12") == 12
    assert parse_content_length_header("abc") is None

    client = TestClient(_app(1024))
    for digits in (MAX_CONTENT_LENGTH_ASCII_DIGITS + 1, 4301, 10_000):
        response = client.post(
            "/echo",
            content=b"{}",
            headers={
                "content-type": "application/json",
                "content-length": "9" * digits,
            },
        )
        assert response.status_code == 400, digits
        assert response.json()["error"]["code"] == "invalid_content_length"


def test_rejects_streamed_body_over_limit() -> None:
    client = TestClient(_app(16))
    response = client.post("/echo", content=b"x" * 32)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_body_too_large"


def test_rejects_conflicting_framing() -> None:
    client = TestClient(_app(1024))
    response = client.post(
        "/echo",
        content=b"{}",
        headers={
            "content-length": "2",
            "transfer-encoding": "chunked",
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "conflicting_body_framing"


def test_allows_body_within_limit() -> None:
    client = TestClient(_app(64))
    payload = b'{"ok":true}'
    response = client.post(
        "/echo",
        content=payload,
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 200
    assert response.json()["bytes"] == len(payload)


def test_rejects_json_depth_exceeded() -> None:
    nested = {"a": 1}
    for _ in range(10):
        nested = {"n": nested}
    client = TestClient(_app(4096, max_json_depth=3))
    response = client.post(
        "/echo",
        content=json.dumps(nested).encode("utf-8"),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "json_depth_exceeded"


def test_rejects_nonstandard_json_constants_infinity_nan() -> None:
    """Infinity/NaN must be 400 at the body gate, not an uncaught 500 later.

    Python json.loads accepts non-RFC constants by default. When those values
    reach Pydantic and FastAPI serializes RequestValidationError (input: inf),
    json.dumps raises ValueError and the ASGI stack fails open as EXC/500.
    """

    client = TestClient(_app(4096))
    for payload in (
        b'{"priority": Infinity}',
        b'{"priority": -Infinity}',
        b'{"priority": NaN}',
        b'{"nested": {"x": Infinity}}',
    ):
        response = client.post(
            "/echo",
            content=payload,
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 400, payload
        assert response.json()["error"]["code"] == "invalid_json"


def test_rejects_scientific_overflow_nonfinite_floats() -> None:
    """1e309→inf must be 400 at bounds walk, not FastAPI validation 500.

    parse_constant only sees Infinity/NaN tokens. Scientific overflow still
    becomes float('inf') and previously caused RequestValidationError
    serialization to raise ValueError (ASGI 500) on typed numeric fields.
    """

    client = TestClient(_app(4096))
    for payload in (
        b'{"priority": 1e309}',
        b'{"priority": -1e309}',
        b'{"nested": {"x": 1e400}}',
    ):
        response = client.post(
            "/echo",
            content=payload,
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 400, payload
        assert response.json()["error"]["code"] == "invalid_json"


def test_rejects_nonfinite_and_depth_on_json_suffix_content_types() -> None:
    """RFC 6839 *+json Content-Types must not bypass JSON bounds (c15-a01).

    FastAPI accepts application/vnd.api+json, application/ld+json, etc. as
    JSON body models. The pre-fix gate only listed application/json and
    text/json, so 1e309 / Infinity / deep nests on *+json re-opened the
    validation-serialize 500 and depth residual.
    """

    client = TestClient(_app(4096, max_json_depth=3))
    suffix_types = (
        "application/vnd.api+json",
        "application/ld+json",
        "application/merge-patch+json",
        "application/json-patch+json",
        "application/problem+json",
        "application/hal+json",
        "application/geo+json",
    )
    for ct in suffix_types:
        for payload in (
            b'{"priority": 1e309}',
            b'{"priority": Infinity}',
            b'{"priority": NaN}',
        ):
            response = client.post(
                "/echo",
                content=payload,
                headers={"content-type": ct},
            )
            assert response.status_code == 400, (ct, payload)
            assert response.json()["error"]["code"] == "invalid_json"
        nested: dict[str, Any] = {"a": 1}
        for _ in range(8):
            nested = {"n": nested}
        deep = client.post(
            "/echo",
            content=json.dumps(nested).encode("utf-8"),
            headers={"content-type": ct},
        )
        assert deep.status_code == 422, ct
        assert deep.json()["error"]["code"] == "json_depth_exceeded"
    # Non-JSON types still skip the JSON gate (body replayed as-is).
    plain = client.post(
        "/echo",
        content=b'{"priority": 1e309}',
        headers={"content-type": "text/plain"},
    )
    assert plain.status_code == 200
    assert plain.json()["bytes"] == len(b'{"priority": 1e309}')


def test_rejects_json_array_too_large() -> None:
    client = TestClient(_app(4096))
    response = client.post(
        "/echo",
        content=json.dumps(list(range(20))).encode("utf-8"),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "json_array_too_large"


def test_concurrency_limiter_returns_429() -> None:
    limiter = ConcurrentRequestLimiter(limit=1, retry_after_seconds=7)
    assert limiter.try_acquire() is True
    assert limiter.try_acquire() is False
    client = TestClient(_app(64, concurrency=limiter))
    response = client.get("/echo")
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "too_many_requests"
    assert response.headers.get("retry-after") == "7"
    limiter.release()


def test_json_payload_within_bounds_helper() -> None:
    ok, code = json_payload_within_bounds(
        {"a": {"b": {"c": 1}}},
        max_depth=2,
        max_string_bytes=10,
        max_array_items=10,
    )
    assert ok is False
    assert code == "json_depth_exceeded"


def test_replay_receive_delegates_second_call_to_original_receive() -> None:
    """After body replay, further receive() must await the real ASGI receive (W3)."""

    body = b'{"ok":true}'
    original_calls = 0
    downstream_messages: list[dict[str, Any]] = []

    async def original_receive() -> dict[str, Any]:
        nonlocal original_calls
        original_calls += 1
        return {"type": "http.disconnect", "source": "original"}

    async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
        first = await receive()
        second = await receive()
        downstream_messages.extend([first, second])
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [[b"content-type", b"application/json"]],
            }
        )
        await send({"type": "http.response.body", "body": b'{"ok":true}'})

    middleware = RequestLimitMiddleware(
        app,
        max_body_bytes=64,
        max_json_depth=8,
        max_json_string_bytes=32,
        max_json_array_items=4,
        concurrency_limiter=ConcurrentRequestLimiter(limit=32),
    )

    request_sent = {"done": False}

    async def client_receive() -> dict[str, Any]:
        if not request_sent["done"]:
            request_sent["done"] = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await original_receive()

    sent: list[dict[str, Any]] = []

    async def capture_send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/echo",
        "headers": [
            [b"content-type", b"application/json"],
            [b"content-length", str(len(body)).encode("ascii")],
        ],
    }

    async def run() -> None:
        await middleware(scope, client_receive, capture_send)

    asyncio.run(run())

    assert len(downstream_messages) == 2
    assert downstream_messages[0]["type"] == "http.request"
    assert downstream_messages[0]["body"] == body
    assert downstream_messages[1]["type"] == "http.disconnect"
    assert downstream_messages[1].get("source") == "original"
    assert original_calls == 1
    assert any(m.get("type") == "http.response.start" for m in sent)
