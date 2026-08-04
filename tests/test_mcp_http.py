from __future__ import annotations

from fastapi.testclient import TestClient

from edc_translation.auth import hash_api_token
from edc_translation.mcp_http import app


def test_mcp_http_health_and_tool_call_in_disabled_mode(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    client = TestClient(app)

    assert client.get("/healthz").json() == {"status": "ok"}
    readiness = client.get("/readyz")
    assert readiness.status_code == 200
    assert readiness.json()["status"] == "ready"
    assert readiness.json()["checks"]["model_cache"] == "not_required"
    tools = client.get("/mcp/tools")
    assert tools.status_code == 200
    assert tools.json()["tools"]

    response = client.post(
        "/mcp/call",
        json={
            "name": "translation_submit_text",
            "arguments": {
                "text": "Hello",
                "source_language": "en",
                "target_language": "fr",
                "provider_id": "deterministic_ci",
            },
        },
    )

    assert response.status_code == 200
    assert response.json()["job"]["status"] == "succeeded"


def test_mcp_http_protected_mode_requires_token(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    client = TestClient(app)

    response = client.get("/mcp/tools")

    assert response.status_code == 401


def test_mcp_http_static_mode_accepts_only_configured_token(monkeypatch):
    token = "edc_mcp_static_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "static")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:read")
    client = TestClient(app)

    accepted = client.get(
        "/mcp/tools", headers={"Authorization": f"Bearer {token}"}
    )
    rejected = client.get(
        "/mcp/tools", headers={"Authorization": "Bearer wrong-token"}
    )
    missing = client.get("/mcp/tools")

    assert accepted.status_code == 200
    assert rejected.status_code == 401
    assert missing.status_code == 401


def test_mcp_http_jwt_readiness_does_not_require_unused_ldap_bind_secrets(
    monkeypatch,
):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "jwt-validation-secret")
    for name in (
        "EDC_LDAP_URL",
        "EDC_LDAP_USER_SEARCH_BASE",
        "EDC_LDAP_GROUP_SEARCH_BASE",
        "EDC_LDAP_BIND_DN",
        "EDC_LDAP_BIND_PASSWORD",
    ):
        monkeypatch.delenv(name, raising=False)

    response = TestClient(app).get("/readyz")

    assert response.status_code == 200
    assert response.json()["checks"]["auth"] == "ready"


def test_mcp_offline_render_identity_is_runtime_inert(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "offline-render-nonproof")
    monkeypatch.setenv("EDC_JWT_SECRET", "offline-shape-only-secret")

    client = TestClient(app)
    protected = client.post(
        "/mcp",
        headers={
            "Authorization": "Bearer offline-shape-only-token",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
        json={},
    )
    ready = client.get("/readyz")

    assert protected.status_code == 503
    assert "local-only" in protected.json()["error"]["message"]
    assert ready.status_code == 503
    assert ready.json()["detail"]["checks"]["auth"] == "unavailable"
    assert client.get("/healthz").status_code == 200


def test_mcp_http_uses_mcp_scope_mapping(monkeypatch):
    token = "edc_mcp_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "translation:submit")
    client = TestClient(app)

    response = client.post(
        "/mcp/call",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "translation_submit_text",
            "arguments": {
                "text": "Hello",
                "source_language": "en",
                "target_language": "fr",
                "provider_id": "deterministic_ci",
                "tenant_id": "tenant-a",
            },
        },
    )

    assert response.status_code == 200
    assert response.json()["job"]["metadata"]["tenant_id"] == "tenant-a"


def test_mcp_http_tool_listing_requires_models_scope(monkeypatch):
    token = "edc_mcp_limited_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "translation:submit")
    client = TestClient(app)

    response = client.get(
        "/mcp/tools",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "models:read" in response.json()["detail"]


def test_mcp_http_readiness_fails_closed_and_redacts_model_details(
    monkeypatch, tmp_path
):
    sensitive_path = tmp_path / "secret-model-id"
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(sensitive_path))
    client = TestClient(app)

    response = client.get("/readyz")

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["status"] == "unavailable"
    assert detail["checks"]["model_cache"] == "unavailable"
    assert "secret-model-id" not in response.text
    assert "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR" not in response.text
