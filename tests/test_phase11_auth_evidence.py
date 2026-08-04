from __future__ import annotations

import inspect

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from edc_translation.api import app
from edc_translation.auth import (
    AuditOutcome,
    InMemoryAuditSink,
    Principal,
    hash_api_token,
)
from edc_translation.auth_middleware import (
    bind_request_tenant,
    current_principal,
)
import edc_translation.auth_middleware as auth_middleware


def test_phase11_public_boundary_stays_public_when_auth_is_enabled(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_JWT_SECRET", raising=False)
    client = TestClient(app)

    for path in ("/health", "/healthz", "/admin/login"):
        assert client.get(path).status_code == 200, path
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path
    readiness = client.get("/readyz")
    assert readiness.status_code == 503
    assert readiness.json()["detail"]["readiness"] == "unavailable"

    protected = client.get("/api/v1/translation/engines")
    assert protected.status_code == 401
    assert protected.json()["detail"] == "Authentication required"


def test_phase11_all_translation_routes_require_principal_and_scope_check() -> None:
    protected_routes = [
        route
        for route in app.routes
        if isinstance(route, APIRoute)
        and route.path.startswith("/api/v1/translation")
        and not (
            route.path == "/api/v1/translation/session"
            and set(route.methods or set()) <= {"POST", "DELETE"}
        )
    ]

    assert protected_routes
    missing_principal_dependency: list[str] = []
    missing_scope_check: list[str] = []

    for route in protected_routes:
        dependency_calls = {dependency.call for dependency in route.dependant.dependencies}
        if current_principal not in dependency_calls:
            missing_principal_dependency.append(route.path)
        endpoint_source = inspect.getsource(route.endpoint)
        if "require_route_scope(" not in endpoint_source:
            missing_scope_check.append(route.path)

    assert missing_principal_dependency == []
    assert missing_scope_check == []


def test_phase11_protected_mode_denials_are_secret_safe(monkeypatch) -> None:
    token = "phase11-sensitive-token"
    token_hash = hash_api_token(token)
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", token_hash)
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "translation:read")
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_JWT_SECRET", raising=False)
    client = TestClient(app)

    missing_scope = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )
    cross_tenant = client.get(
        "/api/v1/translation/engines",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EDC-Tenant-ID": "tenant-b",
        },
    )
    rendered = missing_scope.text + cross_tenant.text

    assert missing_scope.status_code == 403
    assert cross_tenant.status_code == 403
    assert "models:read" in missing_scope.text
    assert "tenant-a" in cross_tenant.text
    assert "tenant-b" in cross_tenant.text
    assert token not in rendered
    assert token_hash not in rendered


def test_phase11_tenant_binding_records_success_and_denied_audit(monkeypatch) -> None:
    sink = InMemoryAuditSink()
    monkeypatch.setattr(auth_middleware, "DEFAULT_AUDIT_STORE", sink)
    principal = Principal(
        subject="phase11-user",
        tenant_id="tenant-a",
        scopes=frozenset({"translation:submit"}),
        auth_type="api_token",
    )

    assert bind_request_tenant(principal, "tenant-a") == "tenant-a"
    try:
        bind_request_tenant(principal, "tenant-b")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 403
    else:
        raise AssertionError("cross-tenant binding should fail")

    events = sink.list_events()
    assert [event.event_type for event in events] == [
        "tenant.resolved",
        "tenant.denied",
    ]
    assert events[0].outcome == AuditOutcome.SUCCESS
    assert events[1].outcome == AuditOutcome.DENIED
    assert events[1].details == {"principal_tenant": "tenant-a"}
