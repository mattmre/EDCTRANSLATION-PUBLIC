from __future__ import annotations

import asyncio
from pathlib import Path
import shutil
import subprocess
from threading import Event, Lock
from time import monotonic
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from edc_translation.auth import MCP_TOOL_SCOPES, Principal, hash_api_token
from edc_translation.mcp_http import MCP_PROTOCOL_VERSION, app, build_parser
from edc_translation.version import VERSION
from edc_translation.stores import InMemoryAuditStore


ACCEPT = "application/json, text/event-stream"
MCP_HEADERS = {
    "Accept": ACCEPT,
    "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
}


@pytest.fixture(autouse=True)
def _reset_mcp_tool_limiter() -> None:
    from edc_translation import mcp_http

    mcp_http._MCP_ATTEMPT_LIMITER.reset()
    mcp_http._MCP_EXECUTION_LIMITER.reset()


def _request(
    request_id: int | str,
    method: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
    }
    if params is not None:
        payload["params"] = params
    return payload


def _configure_protected_token(monkeypatch, token: str, *scopes: str) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SUBJECT", "mcp-client")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", ",".join(scopes))
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_JWT_SECRET", raising=False)


def test_official_client_shaped_stateless_lifecycle(monkeypatch) -> None:
    token = "streamable-lifecycle-token"
    _configure_protected_token(
        monkeypatch,
        token,
        "models:read",
        "translation:read",
    )
    headers = {**MCP_HEADERS, "Authorization": f"Bearer {token}"}
    client = TestClient(app)

    initialized = client.post(
        "/mcp",
        headers={"Accept": ACCEPT, "Authorization": f"Bearer {token}"},
        json=_request(
            1,
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "official-client-shape", "version": "1.0.0"},
            },
        ),
    )
    assert initialized.status_code == 200
    assert initialized.headers["content-type"].startswith("application/json")
    assert "mcp-session-id" not in initialized.headers
    result = initialized.json()["result"]
    assert result["protocolVersion"] == MCP_PROTOCOL_VERSION
    assert result["capabilities"] == {"tools": {"listChanged": False}}
    assert result["serverInfo"] == {
        "name": "edc_translation_mcp",
        "version": VERSION,
    }

    notification = client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert notification.status_code == 202
    assert notification.content == b""

    ping = client.post("/mcp", headers=headers, json=_request(2, "ping"))
    assert ping.json() == {"jsonrpc": "2.0", "id": 2, "result": {}}

    listed = client.post("/mcp", headers=headers, json=_request(3, "tools/list", {}))
    assert listed.status_code == 200
    tools = listed.json()["result"]["tools"]
    assert {tool["name"] for tool in tools} == set(MCP_TOOL_SCOPES)
    assert all(tool["inputSchema"]["type"] == "object" for tool in tools)
    assert all(tool["inputSchema"]["additionalProperties"] is False for tool in tools)
    assert all(
        set(tool["annotations"])
        == {
            "title",
            "readOnlyHint",
            "destructiveHint",
            "idempotentHint",
            "openWorldHint",
        }
        for tool in tools
    )
    assert all(tool["execution"] == {"taskSupport": "forbidden"} for tool in tools)

    called = client.post(
        "/mcp",
        headers=headers,
        json=_request(
            4,
            "tools/call",
            {
                "name": "translation_score_pair",
                "arguments": {
                    "source_text": "hello",
                    "translated_text": "bonjour",
                },
            },
        ),
    )
    call_result = called.json()["result"]
    assert called.status_code == 200
    assert call_result["isError"] is False
    assert call_result["structuredContent"]["quality"]["score"] >= 0
    assert call_result["content"][0]["type"] == "text"
    assert token not in called.text


def test_tool_call_uses_scope_tenant_and_durable_audit(monkeypatch) -> None:
    from edc_translation import mcp_http

    token = "streamable-submit-token"
    _configure_protected_token(monkeypatch, token, "translation:submit")
    audit_store = InMemoryAuditStore()
    monkeypatch.setattr(mcp_http, "DEFAULT_AUDIT_STORE", audit_store)
    client = TestClient(app)

    response = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Authorization": f"Bearer {token}"},
        json=_request(
            "submit-1",
            "tools/call",
            {
                "name": "translation_submit_text",
                "arguments": {
                    "text": "Hello",
                    "source_language": "en",
                    "target_language": "fr",
                    "provider_id": "deterministic_ci",
                },
            },
        ),
    )

    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"] is False
    assert result["structuredContent"]["job"]["metadata"]["tenant_id"] == "tenant-a"
    events = audit_store.list_events(event_type="mcp.tool.call")
    assert len(events) == 1
    assert events[0].tenant_id == "tenant-a"
    assert events[0].subject == "mcp-client"
    assert events[0].resource == "translation_submit_text"
    assert events[0].details == {
        "stage": "authorized",
        "required_scope": "translation:submit",
        "transport": "streamable_http_json",
    }
    assert token not in str(events[0].to_dict())


def test_tool_scope_denial_is_http_403_and_audited(monkeypatch) -> None:
    from edc_translation import mcp_http

    token = "streamable-limited-token"
    _configure_protected_token(monkeypatch, token, "models:read")
    audit_store = InMemoryAuditStore()
    monkeypatch.setattr(mcp_http, "DEFAULT_AUDIT_STORE", audit_store)
    client = TestClient(app)

    response = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Authorization": f"Bearer {token}"},
        json=_request(
            7,
            "tools/call",
            {
                "name": "translation_score_pair",
                "arguments": {"source_text": "a", "translated_text": "b"},
            },
        ),
    )

    assert response.status_code == 403
    assert response.json()["error"]["message"] == "Tool authorization was denied."
    events = audit_store.list_events(event_type="mcp.tool.call")
    assert len(events) == 1
    assert events[0].outcome.value == "denied"


def test_protected_mcp_requires_bearer_not_browser_cookie(monkeypatch) -> None:
    _configure_protected_token(monkeypatch, "bearer-only-token", "models:read")
    client = TestClient(app)
    client.cookies.set("edc_session", "must-not-be-used")

    response = client.post(
        "/mcp",
        headers={"Accept": ACCEPT},
        json=_request(1, "ping"),
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_origin_allowlist_blocks_dns_rebinding(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_MCP_ALLOWED_ORIGINS", "https://trusted.example")
    client = TestClient(app)

    denied = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Origin": "https://attacker.example"},
        json=_request(1, "ping"),
    )
    allowed = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Origin": "https://trusted.example"},
        json=_request(2, "ping"),
    )

    assert denied.status_code == 403
    assert (
        denied.json()["error"]["message"]
        == "Origin is not allowed for this MCP endpoint."
    )
    assert allowed.status_code == 200


def test_legacy_routes_are_local_only_and_origin_protected(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "production")
    rejected = TestClient(app).get("/mcp/tools")
    assert rejected.status_code == 503
    assert "local-only" in rejected.json()["error"]["message"]

    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    remote = TestClient(app, client=("10.10.10.10", 50000)).get("/mcp/tools")
    assert remote.status_code == 410

    rebound = TestClient(app).post(
        "/mcp/call",
        headers={"Origin": "https://attacker.example"},
        json={
            "name": "translation_score_pair",
            "arguments": {"source_text": "a", "translated_text": "b"},
        },
    )
    assert rebound.status_code == 403


def test_legacy_call_applies_raw_size_and_nesting_bounds(monkeypatch) -> None:
    from edc_translation import mcp_http

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.setattr(
        mcp_http,
        "call_tool",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("bounded legacy payload must not execute a tool")
        ),
    )
    client = TestClient(app, raise_server_exceptions=False)

    oversized = client.post(
        "/mcp/call",
        headers={"Content-Type": "application/json"},
        content=b"x" * (mcp_http.MCP_MAX_REQUEST_BYTES + 1),
    )
    nested = (
        '{"name":"translation_score_pair","arguments":{"source_text":"a",'
        '"translated_text":' + "[" * 70 + '"b"' + "]" * 70 + "}}"
    )
    too_deep = client.post(
        "/mcp/call",
        headers={"Content-Type": "application/json"},
        content=nested.encode("utf-8"),
    )

    assert oversized.status_code == 413
    assert oversized.headers["content-type"].startswith("application/json")
    assert too_deep.status_code == 400
    assert too_deep.json()["error"]["code"] == -32600


def test_default_origin_policy_only_allows_loopback(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.delenv("EDC_MCP_ALLOWED_ORIGINS", raising=False)
    client = TestClient(app)

    assert (
        client.post(
            "/mcp",
            headers={**MCP_HEADERS, "Origin": "http://127.0.0.1:5173"},
            json=_request(1, "ping"),
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/mcp",
            headers={**MCP_HEADERS, "Origin": "http://not-loopback.test"},
            json=_request(2, "ping"),
        ).status_code
        == 403
    )


def test_get_reports_sse_not_offered(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    response = TestClient(app).get("/mcp", headers={"Accept": "text/event-stream"})

    assert response.status_code == 405
    assert response.headers["allow"] == "POST"
    assert "mcp-session-id" not in response.headers


def test_accept_content_type_and_protocol_version_failures(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    client = TestClient(app)
    payload = _request(1, "ping")

    missing_accept = client.post("/mcp", json=payload)
    json_only = client.post(
        "/mcp", headers={"Accept": "application/json"}, json=payload
    )
    wrong_content = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Content-Type": "text/plain"},
        content=b"{}",
    )
    invalid_version = client.post(
        "/mcp",
        headers={"Accept": ACCEPT, "MCP-Protocol-Version": "2099-01-01"},
        json=payload,
    )
    fallback_version = client.post(
        "/mcp",
        headers={"Accept": ACCEPT},
        json=_request(2, "ping"),
    )

    assert missing_accept.status_code == 406
    assert json_only.status_code == 406
    assert wrong_content.status_code == 415
    assert invalid_version.status_code == 400
    assert fallback_version.status_code == 200


def test_malformed_batch_notification_and_response_handling(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    client = TestClient(app)

    malformed = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Content-Type": "application/json"},
        content=b'{"jsonrpc":',
    )
    invalid_utf8 = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Content-Type": "application/json"},
        content=b"\xff",
    )
    batch = client.post("/mcp", headers=MCP_HEADERS, json=[_request(1, "ping")])
    bad_notification = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": []},
    )
    unknown_notification = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json={"jsonrpc": "2.0", "method": "notifications/vendor_event"},
    )
    response_message = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json={"jsonrpc": "2.0", "id": 99, "result": {}},
    )
    malformed_response = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json={"jsonrpc": "2.0", "id": 100, "error": {"code": "bad"}},
    )
    initialize_notification = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json={
            "jsonrpc": "2.0",
            "method": "initialize",
            "params": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "bad-client", "version": "1"},
            },
        },
    )

    assert malformed.status_code == 400
    assert malformed.json()["error"]["code"] == -32700
    assert "id" not in malformed.json()
    assert invalid_utf8.json()["error"]["code"] == -32700
    assert batch.status_code == 400
    assert batch.json()["error"]["code"] == -32600
    assert "id" not in batch.json()
    assert bad_notification.status_code == 400
    assert unknown_notification.status_code == 202
    assert unknown_notification.content == b""
    assert response_message.status_code == 202
    assert response_message.content == b""
    assert malformed_response.status_code == 400
    assert initialize_notification.status_code == 400


@pytest.mark.parametrize(
    ("header_name", "first", "second"),
    [
        ("Origin", "http://localhost", "http://localhost:8080"),
        ("Authorization", "Bearer first", "Bearer second"),
        ("MCP-Protocol-Version", MCP_PROTOCOL_VERSION, "2025-03-26"),
        ("Content-Length", "43", "43"),
        ("Transfer-Encoding", "chunked", "chunked"),
    ],
)
def test_duplicate_security_and_framing_headers_are_rejected(
    monkeypatch,
    header_name: str,
    first: str,
    second: str,
) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    raw = b'{"jsonrpc":"2.0","id":1,"method":"ping"}'
    response = TestClient(app).post(
        "/mcp",
        headers=[
            ("Accept", ACCEPT),
            ("Content-Type", "application/json"),
            (header_name, first),
            (header_name, second),
        ],
        content=raw,
    )

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/json")
    assert "Duplicate" in response.json()["error"]["message"]


def test_conflicting_content_framing_headers_are_rejected(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    raw = b'{"jsonrpc":"2.0","id":1,"method":"ping"}'
    response = TestClient(app).post(
        "/mcp",
        headers=[
            ("Accept", ACCEPT),
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(raw))),
            ("Transfer-Encoding", "chunked"),
        ],
        content=raw,
    )

    assert response.status_code == 400
    assert "cannot be combined" in response.json()["error"]["message"]


def test_deep_or_recursive_json_is_bounded_as_jsonrpc_error(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    client = TestClient(app, raise_server_exceptions=False)
    prefix = '{"jsonrpc":"2.0","id":1,"method":"ping","params":'

    bounded = prefix + "[" * 70 + "0" + "]" * 70 + "}"
    response = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Content-Type": "application/json"},
        content=bounded.encode("utf-8"),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == -32600
    assert "id" not in response.json()

    recursive = prefix + "[" * 1500 + "0" + "]" * 1500 + "}"
    parse_error = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Content-Type": "application/json"},
        content=recursive.encode("utf-8"),
    )
    assert parse_error.status_code == 400
    assert parse_error.headers["content-type"].startswith("application/json")
    assert parse_error.json()["error"]["code"] == -32600


def test_protocol_and_tool_errors_have_correct_jsonrpc_shapes(monkeypatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    client = TestClient(app)

    method = client.post("/mcp", headers=MCP_HEADERS, json=_request(1, "unknown"))
    params = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            2,
            "tools/call",
            {"name": "translation_score_pair", "arguments": {"source_text": "x"}},
        ),
    )
    unknown_tool = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(3, "tools/call", {"name": "not_a_tool", "arguments": {}}),
    )
    tool_error = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            4,
            "tools/call",
            {
                "name": "translation_get_job_status",
                "arguments": {"job_id": "does-not-exist"},
            },
        ),
    )
    task_call = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            5,
            "tools/call",
            {
                "name": "translation_score_pair",
                "arguments": {"source_text": "a", "translated_text": "b"},
                "task": {"ttl": 1000},
            },
        ),
    )

    assert method.status_code == 200
    assert method.json()["error"]["code"] == -32601
    invalid_arguments = params.json()["result"]
    assert invalid_arguments["isError"] is True
    assert "inputSchema" in invalid_arguments["content"][0]["text"]
    assert unknown_tool.json()["error"]["code"] == -32602
    assert task_call.json()["error"]["code"] == -32601
    result = tool_error.json()["result"]
    assert tool_error.status_code == 200
    assert result["isError"] is True
    assert "not found" in result["content"][0]["text"].lower()


def test_request_and_tool_results_are_bounded(monkeypatch) -> None:
    from edc_translation import mcp_http

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    client = TestClient(app)
    monkeypatch.setattr(mcp_http, "MCP_MAX_REQUEST_BYTES", 32)
    oversized = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(1, "ping", {"padding": "x" * 128}),
    )
    assert oversized.status_code == 413

    monkeypatch.setattr(mcp_http, "MCP_MAX_REQUEST_BYTES", 1_048_576)
    monkeypatch.setattr(mcp_http, "MCP_MAX_TOOL_RESULT_BYTES", 32)
    monkeypatch.setattr(
        mcp_http, "call_tool", lambda *args, **kwargs: {"value": "x" * 128}
    )
    bounded = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            2,
            "tools/call",
            {
                "name": "translation_score_pair",
                "arguments": {"source_text": "a", "translated_text": "b"},
            },
        ),
    )

    assert bounded.status_code == 200
    assert bounded.json()["result"]["isError"] is True
    assert "exceeded" in bounded.json()["result"]["content"][0]["text"]


def test_tool_rate_limit_returns_actionable_call_tool_error(monkeypatch) -> None:
    from edc_translation import mcp_http

    class RejectingLimiter:
        def try_acquire(self, source: str) -> bool:
            assert source == "standalone:local-dev-disabled-auth"
            return False

        def release(self) -> None:
            raise AssertionError("an unacquired limiter slot must not be released")

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setattr(mcp_http, "_MCP_EXECUTION_LIMITER", RejectingLimiter())
    response = TestClient(app).post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            1,
            "tools/call",
            {
                "name": "translation_score_pair",
                "arguments": {"source_text": "a", "translated_text": "b"},
            },
        ),
    )

    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "mcp_tool_rate_limited"
    assert "Retry after 60 seconds" in result["content"][0]["text"]


def test_attempt_limit_precedes_schema_audit_and_covers_legacy_route(
    monkeypatch,
) -> None:
    from edc_translation import mcp_http

    class RejectingAttemptLimiter:
        def try_acquire(self, source: str) -> bool:
            assert ":" in source
            return False

        def release(self) -> None:
            raise AssertionError("an unacquired attempt slot must not be released")

    class AuditMustNotRun:
        def record(self, event: Any) -> None:
            raise AssertionError("attempt limiter must run before audit")

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.setattr(mcp_http, "_MCP_ATTEMPT_LIMITER", RejectingAttemptLimiter())
    monkeypatch.setattr(mcp_http, "DEFAULT_AUDIT_STORE", AuditMustNotRun())
    client = TestClient(app)

    protocol = client.post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            1,
            "tools/call",
            {"name": "translation_score_pair", "arguments": {"invalid": True}},
        ),
    )
    legacy = client.post(
        "/mcp/call",
        json={
            "name": "translation_score_pair",
            "arguments": {"source_text": "a", "translated_text": "b"},
        },
    )
    denied_principal = Principal(
        subject="denied-client",
        tenant_id="tenant-a",
        scopes=frozenset(),
        auth_type="api_token",
    )
    unknown = asyncio.run(
        mcp_http._handle_tools_call(
            {"name": "unknown_tool", "arguments": {}},
            principal=denied_principal,
        )
    )
    unauthorized = asyncio.run(
        mcp_http._handle_tools_call(
            {
                "name": "translation_score_pair",
                "arguments": {"source_text": "a", "translated_text": "b"},
            },
            principal=denied_principal,
        )
    )

    assert protocol.status_code == 200
    assert protocol.json()["result"]["structuredContent"]["error"]["code"] == (
        "mcp_tool_attempt_rate_limited"
    )
    assert legacy.status_code == 200
    assert legacy.json()["error"]["code"] == "mcp_tool_attempt_rate_limited"
    unknown_result = unknown[0]
    unauthorized_result = unauthorized[0]
    assert isinstance(unknown_result, dict)
    assert isinstance(unauthorized_result, dict)
    assert unknown_result["structuredContent"]["error"]["code"] == (
        "mcp_tool_attempt_rate_limited"
    )
    assert unauthorized_result["structuredContent"]["error"]["code"] == (
        "mcp_tool_attempt_rate_limited"
    )


def test_tool_worker_timeout_keeps_ping_responsive_and_holds_capacity(
    monkeypatch,
) -> None:
    from edc_translation import mcp_http

    started = Event()
    release_worker = Event()
    slot_released = Event()
    calls = 0

    class TrackingExecutionLimiter:
        acquired = 0
        released = 0
        lock = Lock()

        def try_acquire(self, source: str) -> bool:
            with self.lock:
                if self.acquired > self.released:
                    return False
                self.acquired += 1
                return True

        def release(self) -> None:
            with self.lock:
                self.released += 1
            slot_released.set()

    tracker = TrackingExecutionLimiter()

    def slow_call_tool(*args: Any, **kwargs: Any) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        started.set()
        release_worker.wait(timeout=2)
        return {"quality": {"score": 1.0}}

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setattr(mcp_http, "call_tool", slow_call_tool)
    monkeypatch.setattr(mcp_http, "_MCP_EXECUTION_LIMITER", tracker)
    monkeypatch.setattr(mcp_http, "MCP_TOOL_TIMEOUT_SECONDS", 0.2)

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            slow = asyncio.create_task(
                client.post(
                    "/mcp",
                    headers=MCP_HEADERS,
                    json=_request(
                        1,
                        "tools/call",
                        {
                            "name": "translation_score_pair",
                            "arguments": {
                                "source_text": "a",
                                "translated_text": "b",
                            },
                        },
                    ),
                )
            )
            assert await asyncio.to_thread(started.wait, 1)
            before_ping = monotonic()
            ping = await client.post(
                "/mcp",
                headers=MCP_HEADERS,
                json=_request(2, "ping"),
            )
            ping_elapsed = monotonic() - before_ping
            timed_out = await slow
            queued = await client.post(
                "/mcp",
                headers=MCP_HEADERS,
                json=_request(
                    3,
                    "tools/call",
                    {
                        "name": "translation_score_pair",
                        "arguments": {
                            "source_text": "a",
                            "translated_text": "b",
                        },
                    },
                ),
            )

        assert ping.status_code == 200
        assert ping_elapsed < 0.15
        assert (
            timed_out.json()["result"]["structuredContent"]["error"]["code"]
            == "mcp_tool_timeout"
        )
        assert (
            queued.json()["result"]["structuredContent"]["error"]["code"]
            == "mcp_tool_rate_limited"
        )

    try:
        asyncio.run(scenario())
        assert tracker.acquired == 1
        assert tracker.released == 0
        assert calls == 1
    finally:
        release_worker.set()
    assert slot_released.wait(timeout=1)
    assert tracker.released == 1


def test_cancelled_tool_request_holds_capacity_until_worker_finishes(
    monkeypatch,
) -> None:
    from edc_translation import mcp_http

    started = Event()
    release_worker = Event()
    slot_released = Event()

    class TrackingExecutionLimiter:
        acquired = 0
        released = 0

        def try_acquire(self, source: str) -> bool:
            self.acquired += 1
            return True

        def release(self) -> None:
            self.released += 1
            slot_released.set()

    tracker = TrackingExecutionLimiter()

    def slow_call_tool(*args: Any, **kwargs: Any) -> dict[str, Any]:
        started.set()
        release_worker.wait(timeout=2)
        return {}

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setattr(mcp_http, "call_tool", slow_call_tool)
    monkeypatch.setattr(mcp_http, "_MCP_EXECUTION_LIMITER", tracker)
    monkeypatch.setattr(mcp_http, "MCP_TOOL_TIMEOUT_SECONDS", 5.0)
    principal = Principal(
        subject="cancel-test",
        tenant_id="tenant-a",
        scopes=frozenset({"translation:read"}),
        auth_type="api_token",
    )

    async def scenario() -> None:
        task = asyncio.create_task(
            mcp_http._handle_tools_call(
                {
                    "name": "translation_score_pair",
                    "arguments": {"source_text": "a", "translated_text": "b"},
                },
                principal=principal,
            )
        )
        assert await asyncio.to_thread(started.wait, 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    try:
        asyncio.run(scenario())
        assert tracker.acquired == 1
        assert tracker.released == 0
    finally:
        release_worker.set()
    assert slot_released.wait(timeout=1)
    assert tracker.released == 1


def test_policy_override_audit_failure_is_distinct_and_fail_closed(
    monkeypatch,
) -> None:
    from edc_translation import mcp, mcp_http

    class BrokenOverrideAudit:
        def record(self, event: Any) -> None:
            raise RuntimeError("sensitive audit backend detail")

    generic_audit = InMemoryAuditStore()
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setattr(mcp_http, "DEFAULT_AUDIT_STORE", generic_audit)
    monkeypatch.setattr(mcp, "DEFAULT_AUDIT_STORE", BrokenOverrideAudit())
    response = TestClient(app).post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            1,
            "tools/call",
            {
                "name": "translation_list_engines",
                "arguments": {"allow_nc_licensed": True},
            },
        ),
    )

    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"] is True
    assert "override audit write failed" in result["content"][0]["text"]
    assert "sensitive audit backend detail" not in response.text
    assert len(generic_audit.list_events(event_type="mcp.tool.call")) == 1


def test_slow_production_audit_does_not_block_concurrent_ping(monkeypatch) -> None:
    from edc_translation import mcp_http

    audit_started = Event()
    release_audit = Event()

    class SlowAuditStore:
        def record(self, event: Any) -> Any:
            audit_started.set()
            release_audit.wait(timeout=2)
            return event

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setattr(mcp_http, "DEFAULT_AUDIT_STORE", SlowAuditStore())
    monkeypatch.setattr(mcp_http, "MCP_AUDIT_TIMEOUT_SECONDS", 1.0)

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            tool = asyncio.create_task(
                client.post(
                    "/mcp",
                    headers=MCP_HEADERS,
                    json=_request(
                        1,
                        "tools/call",
                        {
                            "name": "translation_score_pair",
                            "arguments": {
                                "source_text": "a",
                                "translated_text": "b",
                            },
                        },
                    ),
                )
            )
            assert await asyncio.to_thread(audit_started.wait, 1)
            before_ping = monotonic()
            ping = await client.post(
                "/mcp",
                headers=MCP_HEADERS,
                json=_request(2, "ping"),
            )
            ping_elapsed = monotonic() - before_ping
            release_audit.set()
            result = await tool

        assert ping.status_code == 200
        assert ping_elapsed < 0.15
        assert result.status_code == 200
        assert result.json()["result"]["isError"] is False

    try:
        asyncio.run(scenario())
    finally:
        release_audit.set()


def test_audit_timeout_fails_closed_and_holds_capacity(monkeypatch) -> None:
    from edc_translation import mcp_http

    audit_started = Event()
    release_audit = Event()
    capacity_released = Event()
    executed = False

    class SlowAuditStore:
        def record(self, event: Any) -> Any:
            audit_started.set()
            release_audit.wait(timeout=2)
            return event

    class TrackingAuditSlots:
        acquired = 0
        released = 0

        def acquire(self, blocking: bool = True) -> bool:
            assert blocking is False
            self.acquired += 1
            return True

        def release(self) -> None:
            self.released += 1
            capacity_released.set()

    slots = TrackingAuditSlots()

    def must_not_execute(*args: Any, **kwargs: Any) -> dict[str, Any]:
        nonlocal executed
        executed = True
        return {}

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setattr(mcp_http, "DEFAULT_AUDIT_STORE", SlowAuditStore())
    monkeypatch.setattr(mcp_http, "_MCP_AUDIT_SLOTS", slots)
    monkeypatch.setattr(mcp_http, "MCP_AUDIT_TIMEOUT_SECONDS", 0.1)
    monkeypatch.setattr(mcp_http, "call_tool", must_not_execute)
    response = TestClient(app).post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            1,
            "tools/call",
            {
                "name": "translation_score_pair",
                "arguments": {"source_text": "a", "translated_text": "b"},
            },
        ),
    )

    assert audit_started.is_set()
    assert response.status_code == 200
    assert response.json()["result"]["structuredContent"]["error"]["code"] == (
        "mcp_audit_unavailable"
    )
    assert executed is False
    assert slots.acquired == 1
    assert slots.released == 0
    release_audit.set()
    assert capacity_released.wait(timeout=1)
    assert slots.released == 1


def test_audit_failure_prevents_tool_execution(monkeypatch) -> None:
    from edc_translation import mcp_http

    class BrokenAuditStore:
        def record(self, event: Any) -> None:
            raise RuntimeError("audit backend detail must not leak")

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setattr(mcp_http, "DEFAULT_AUDIT_STORE", BrokenAuditStore())
    executed = False

    def should_not_run(*args: Any, **kwargs: Any) -> dict[str, Any]:
        nonlocal executed
        executed = True
        return {}

    monkeypatch.setattr(mcp_http, "call_tool", should_not_run)
    response = TestClient(app).post(
        "/mcp",
        headers=MCP_HEADERS,
        json=_request(
            1,
            "tools/call",
            {
                "name": "translation_score_pair",
                "arguments": {"source_text": "a", "translated_text": "b"},
            },
        ),
    )

    assert response.status_code == 200
    assert response.json()["result"]["isError"] is True
    assert (
        response.json()["result"]["structuredContent"]["error"]["code"]
        == "mcp_audit_unavailable"
    )
    assert "backend detail" not in response.text
    assert executed is False


def test_cli_defaults_to_loopback_and_helm_explicitly_opts_into_container_bind() -> (
    None
):
    assert build_parser().parse_args([]).host == "127.0.0.1"
    values = Path("helm/edc-translation/values.yaml").read_text(encoding="utf-8")
    mcp_values = values.split("\nmcp:\n", 1)[1].split("\nmodelCache:\n", 1)[0]
    assert "- --host\n    - 0.0.0.0" in mcp_values


def test_offline_production_topology_render_is_explicitly_nonproof() -> None:
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")
    chart = Path("helm/edc-translation")
    rendered = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "-f",
            str(chart / "values-production.yaml"),
            "--set",
            "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
            "--set",
            "auth.offlineRenderNonProof=true",
            "--set",
            "platform.environment=offline-render-nonproof",
            "--set",
            "auth.mode=standalone_jwt",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    mcp_deployment = next(
        document
        for document in rendered.split("---")
        if "kind: Deployment" in document
        and "name: edc-translation-edc-translation-mcp" in document
    )

    assert "name: EDC_DEPLOYMENT_ENV" in mcp_deployment
    assert 'value: "offline-render-nonproof"' in mcp_deployment


def test_mcp_bounded_request_body_times_out_on_incomplete_stream(monkeypatch) -> None:
    """Incomplete MCP body must not hang forever (DOS-MCP-INCOMPLETE-BODY-NO-DEADLINE)."""

    from edc_translation import mcp_http

    monkeypatch.setenv("EDC_MCP_BODY_READ_TIMEOUT_SECONDS", "0.05")

    class _SlowStream:
        def __aiter__(self):
            return self

        async def __anext__(self):
            await asyncio.sleep(10.0)
            return b"x"

    class _Req:
        headers = {"Content-Length": "2"}

        def stream(self):
            return _SlowStream()

    async def _run() -> None:
        raw, err = await mcp_http._bounded_request_body(_Req())  # type: ignore[arg-type]
        assert raw is None
        assert err is not None
        assert err.status_code == 408
        body = err.body
        assert b"Timed out while reading the MCP request body" in body

    asyncio.run(_run())


def test_mcp_bounded_request_body_still_accepts_complete_small_body(monkeypatch) -> None:
    from edc_translation import mcp_http

    monkeypatch.setenv("EDC_MCP_BODY_READ_TIMEOUT_SECONDS", "2")

    class _FastStream:
        def __init__(self) -> None:
            self._chunks = [b'{"jsonrpc":"2.0"}']

        def __aiter__(self):
            return self

        async def __anext__(self):
            if not self._chunks:
                raise StopAsyncIteration
            return self._chunks.pop(0)

    class _Req:
        headers = {"Content-Length": "16"}

        def stream(self):
            return _FastStream()

    async def _run() -> None:
        raw, err = await mcp_http._bounded_request_body(_Req())  # type: ignore[arg-type]
        assert err is None
        assert raw == b'{"jsonrpc":"2.0"}'

    asyncio.run(_run())


def test_mcp_bounded_request_body_rejects_overlong_digit_content_length() -> None:
    """c16-a03: overlong digit-only Content-Length must not int()-crash MCP body gate."""

    from edc_translation import mcp_http
    from edc_translation.request_limits import MAX_CONTENT_LENGTH_ASCII_DIGITS

    class _Req:
        headers = {"Content-Length": "9" * (MAX_CONTENT_LENGTH_ASCII_DIGITS + 1)}

        def stream(self):  # pragma: no cover - must not be consumed
            raise AssertionError("body stream must not run for invalid Content-Length")

    async def _run() -> None:
        raw, err = await mcp_http._bounded_request_body(_Req())  # type: ignore[arg-type]
        assert raw is None
        assert err is not None
        assert err.status_code == 400
        assert b"Content-Length" in err.body

    asyncio.run(_run())
