"""AEP operator-decision implementation: BE004–BE007, glossary DELETE, env allowlist."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from edc_translation import api as api_module
from edc_translation.api import app, evaluate_readyz_dependencies
from edc_translation.auth import (
    AuthError,
    Principal,
    create_session_jwt,
    scopes_for_roles,
)
from edc_translation import auth_middleware
from edc_translation.service import (
    discover_env_contracts,
    env_discovery_root_allowed,
    translate_document_bundle,
)


def _jwt(
    subject: str, tenant_id: str, roles: set[str], *, secret: str = "test-secret"
) -> str:
    return create_session_jwt(
        Principal(
            subject=subject,
            tenant_id=tenant_id,
            roles=frozenset(roles),
            scopes=scopes_for_roles(roles),
            auth_type="standalone_jwt",
        ),
        secret=secret,
        now=int(time.time()),
        ttl_seconds=3600,
    )


def _raw_document_bundle(text: str = "Hello") -> dict:
    from edc_translation.service import raw_text_to_document_bundle

    return raw_text_to_document_bundle(text, source_language="en", source_name="t.txt")


@pytest.fixture(autouse=True)
def _reset_session_login_limiter(monkeypatch):
    api_module._SESSION_LOGIN_LIMITER.reset()
    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", "http://testserver")
    yield
    api_module._SESSION_LOGIN_LIMITER.reset()


# --- BE005: instruction_set_id membership ---


def test_be005_rejects_unapproved_instruction_set_id():
    with pytest.raises(ValueError, match="not approved"):
        translate_document_bundle(
            _raw_document_bundle(),
            target_language="fr",
            provider_id="deterministic_ci",
            instruction_set_id="not-on-policy-list",
        )


def test_be005_http_400_for_unapproved_instruction_set():
    client = TestClient(app)
    response = client.post(
        "/api/v1/translation/jobs/text",
        json={
            "text": "Hello",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "instruction_set_id": "not-on-policy-list",
        },
    )
    # Job path may succeed submit then fail execute, or reject early.
    # Sync translate path is cleaner for 400.
    response = client.post(
        "/api/v1/translation/bundles",
        json={
            "document_bundle": _raw_document_bundle(),
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "instruction_set_id": "not-on-policy-list",
        },
    )
    assert response.status_code == 400
    assert "not approved" in str(response.json()["detail"])


# --- BE006-C: allow_nc_licensed requires tenant:policy:write ---


def test_be006_allow_nc_forbidden_without_policy_write(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    token = _jwt("translator-1", "standalone", {"translator"})
    client = TestClient(app)
    response = client.post(
        "/api/v1/translation/jobs/text",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "text": "Hello",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "allow_nc_licensed": True,
        },
    )
    assert response.status_code == 403
    assert "tenant:policy:write" in str(response.json()["detail"])


def test_be006_allow_nc_ok_with_policy_write(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    token = _jwt("admin-1", "standalone", {"tenant_admin"})
    client = TestClient(app)
    response = client.post(
        "/api/v1/translation/jobs/text",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "text": "Hello NC override.",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "allow_nc_licensed": True,
        },
    )
    assert response.status_code == 202
    assert response.json()["job"]["job_id"].startswith("trjob_")


def test_be006_override_fails_closed_when_audit_write_fails(monkeypatch):
    class BrokenAuditStore:
        def record(self, _event):
            raise OSError("audit unavailable")

    monkeypatch.setattr(auth_middleware, "DEFAULT_AUDIT_STORE", BrokenAuditStore())
    principal = Principal(
        subject="admin-1",
        tenant_id="tenant-a",
        roles=frozenset({"tenant_admin"}),
        scopes=scopes_for_roles({"tenant_admin"}),
    )
    with pytest.raises(Exception) as exc_info:
        auth_middleware.resolve_allow_nc_licensed(principal, True)
    assert getattr(exc_info.value, "status_code", None) == 503


# --- glossary DELETE scope ---


def test_glossary_submit_is_always_draft_and_approval_requires_policy_write(
    monkeypatch,
):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    translator = _jwt("translator-approval", "tenant-approval", {"translator"})
    admin = _jwt("admin-approval", "tenant-approval", {"tenant_admin"})
    other_admin = _jwt("other-admin", "tenant-other", {"tenant_admin"})
    client = TestClient(app)
    glossary_id = "aep-approval-boundary"

    created = client.post(
        "/api/v1/translation/glossaries",
        headers={"Authorization": f"Bearer {translator}"},
        json={
            "glossary_id": glossary_id,
            "name": "Draft only",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"private": "prive"},
            "approved": True,
        },
    )
    assert created.status_code == 200
    assert created.json()["glossary"]["approved"] is False
    assert created.json()["glossary"]["record_version"] == 1

    denied = client.post(
        f"/api/v1/translation/glossaries/{glossary_id}/approve",
        headers={"Authorization": f"Bearer {translator}"},
    )
    assert denied.status_code == 403
    cross_tenant = client.post(
        f"/api/v1/translation/glossaries/{glossary_id}/approve",
        headers={"Authorization": f"Bearer {other_admin}"},
    )
    assert cross_tenant.status_code == 404

    approved = client.post(
        f"/api/v1/translation/glossaries/{glossary_id}/approve",
        headers={"Authorization": f"Bearer {admin}"},
    )
    assert approved.status_code == 200
    assert approved.json()["glossary"]["approved"] is True
    assert approved.json()["glossary"]["record_version"] == 2
    assert approved.json()["glossary"]["created_by"] == "admin-approval"

    # Submit-only principals cannot overwrite an existing glossary_id (create-only).
    reused = client.post(
        "/api/v1/translation/glossaries",
        headers={"Authorization": f"Bearer {translator}"},
        json={
            "glossary_id": glossary_id,
            "name": "Edited draft",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"private": "changed"},
            "approved": True,
        },
    )
    assert reused.status_code == 409

    # Privileged policy writers may mutate content via the upsert path; approval
    # still cannot ride along on the payload (approve endpoint is separate).
    edited = client.post(
        "/api/v1/translation/glossaries",
        headers={"Authorization": f"Bearer {admin}"},
        json={
            "glossary_id": glossary_id,
            "name": "Edited draft",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"private": "changed"},
            "approved": True,
        },
    )
    assert edited.status_code == 200
    assert edited.json()["glossary"]["approved"] is False
    assert edited.json()["glossary"]["record_version"] == 3

    revoked = client.post(
        f"/api/v1/translation/glossaries/{glossary_id}/revoke",
        headers={"Authorization": f"Bearer {admin}"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["glossary"]["approved"] is False
    assert revoked.json()["glossary"]["record_version"] == 4


def test_glossary_delete_requires_policy_write(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    admin = _jwt("admin-1", "standalone", {"tenant_admin"})
    translator = _jwt("translator-1", "standalone", {"translator"})
    client = TestClient(app)

    create = client.post(
        "/api/v1/translation/glossaries",
        headers={"Authorization": f"Bearer {admin}"},
        json={
            "glossary_id": "aep-del-test",
            "name": "AEP delete test",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"a": "b"},
            "approved": True,
        },
    )
    # Admin POST is privileged upsert (still draft; approval is a separate call).
    assert create.status_code == 200

    denied = client.delete(
        "/api/v1/translation/glossaries/aep-del-test",
        headers={"Authorization": f"Bearer {translator}"},
    )
    assert denied.status_code == 403

    allowed = client.delete(
        "/api/v1/translation/glossaries/aep-del-test",
        headers={"Authorization": f"Bearer {admin}"},
    )
    assert allowed.status_code == 204


def test_glossary_crud_is_tenant_scoped(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    tenant_a = _jwt("admin-a", "tenant-a", {"tenant_admin"})
    tenant_b = _jwt("admin-b", "tenant-b", {"tenant_admin"})
    client = TestClient(app)
    glossary_id = "aep-tenant-b-only"

    created = client.post(
        "/api/v1/translation/glossaries",
        headers={"Authorization": f"Bearer {tenant_b}"},
        json={
            "glossary_id": glossary_id,
            "name": "Tenant B glossary",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"private": "prive"},
            "approved": True,
        },
    )
    assert created.status_code == 200
    assert created.json()["glossary"]["tenant_id"] == "tenant-b"

    assert (
        client.get(
            f"/api/v1/translation/glossaries/{glossary_id}",
            headers={"Authorization": f"Bearer {tenant_a}"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/translation/glossaries/{glossary_id}",
            headers={"Authorization": f"Bearer {tenant_a}"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/api/v1/translation/glossaries",
            headers={"Authorization": f"Bearer {tenant_a}"},
        ).json()["glossaries"]
        == []
    )
    assert (
        client.get(
            f"/api/v1/translation/glossaries/{glossary_id}",
            headers={"Authorization": f"Bearer {tenant_b}"},
        ).status_code
        == 200
    )


@pytest.mark.parametrize("role", ["translator", "tenant_admin"])
@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({}, id="empty-object"),
        pytest.param({"glossary_id": "only-id"}, id="only-glossary-id"),
        pytest.param(
            {
                "glossary_id": "missing-target",
                "source_language": "en",
            },
            id="missing-target",
        ),
        pytest.param(
            {
                "glossary_id": "   ",
                "source_language": "en",
                "target_language": "fr",
            },
            id="blank-glossary-id",
        ),
        pytest.param(
            {
                "glossary_id": "blank-source",
                "source_language": "",
                "target_language": "fr",
            },
            id="blank-source-language",
        ),
        pytest.param(
            {
                "glossary_id": "blank-target",
                "source_language": "en",
                "target_language": "  ",
            },
            id="blank-target-language",
        ),
        pytest.param(
            {
                "glossary_id": "blank-name",
                "name": "  ",
                "source_language": "en",
                "target_language": "fr",
            },
            id="blank-name",
        ),
        pytest.param(
            {
                "glossary_id": "bad-entries",
                "source_language": "en",
                "target_language": "fr",
                "entries": ["not", "an", "object"],
            },
            id="non-object-entries",
        ),
    ],
)
def test_glossary_post_rejects_malformed_payload_with_422(
    monkeypatch, role: str, payload: dict
):
    """Malformed glossary POST bodies must 422 before any repository append."""

    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")

    calls: list[str] = []

    def _fail_create(*_args, **_kwargs):
        calls.append("create_glossary")
        raise AssertionError("create_glossary must not run on validation failure")

    def _fail_upsert(*_args, **_kwargs):
        calls.append("upsert_glossary")
        raise AssertionError("upsert_glossary must not run on validation failure")

    monkeypatch.setattr(api_module, "create_glossary", _fail_create)
    monkeypatch.setattr(api_module, "upsert_glossary", _fail_upsert)

    token = _jwt(f"{role}-validation", f"tenant-{role}-validation", {role})
    client = TestClient(app)
    response = client.post(
        "/api/v1/translation/glossaries",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert response.status_code == 422
    assert "detail" in response.json()
    assert calls == []


def test_glossary_post_name_defaults_to_glossary_id_without_self_approval(
    monkeypatch,
):
    """Omitted name persists as glossary_id; approved=True never self-approves."""

    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    admin = _jwt("admin-name-default", "tenant-name-default", {"tenant_admin"})
    client = TestClient(app)
    glossary_id = "name-default-from-id"

    created = client.post(
        "/api/v1/translation/glossaries",
        headers={"Authorization": f"Bearer {admin}"},
        json={
            "glossary_id": glossary_id,
            "source_language": "en",
            "target_language": "fr",
            "entries": {"hello": "bonjour"},
            "approved": True,
        },
    )
    assert created.status_code == 200
    body = created.json()["glossary"]
    assert body["glossary_id"] == glossary_id
    assert body["name"] == glossary_id
    assert body["approved"] is False
    assert body["entries"] == {"hello": "bonjour"}


def test_glossary_post_openapi_references_typed_request_and_required_fields():
    schema = app.openapi()
    post = schema["paths"]["/api/v1/translation/glossaries"]["post"]
    body_schema = post["requestBody"]["content"]["application/json"]["schema"]
    assert body_schema == {"$ref": "#/components/schemas/GlossaryWriteRequest"}

    write_schema = schema["components"]["schemas"]["GlossaryWriteRequest"]
    required = set(write_schema["required"])
    assert {"glossary_id", "source_language", "target_language"} <= required
    assert "name" not in required
    assert "entries" not in required
    assert write_schema["properties"]["entries"]["type"] == "object"
    assert write_schema["properties"]["entries"]["additionalProperties"]["type"] == (
        "string"
    )


# --- BE004: principal reviewer bind ---


def test_be004_reviewer_bound_to_principal_subject(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    submitter = _jwt("alice", "standalone", {"translator"})
    reviewer = _jwt("bob-reviewer", "standalone", {"reviewer"})
    client = TestClient(app)

    job_resp = client.post(
        "/api/v1/translation/jobs/text",
        headers={"Authorization": f"Bearer {submitter}"},
        json={
            "text": "Review bind test.",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert job_resp.status_code == 202
    job_id = job_resp.json()["job"]["job_id"]

    review_resp = client.post(
        f"/api/v1/translation/jobs/{job_id}/reviews",
        headers={"Authorization": f"Bearer {reviewer}"},
        json={
            "decision": "needs_review",
            "display_name": "Bob The Friendly",
            "reviewer": "spoofed-name",
            "notes": "looks fine",
        },
    )
    assert review_resp.status_code == 200
    review = review_resp.json()["review"]
    assert review["reviewer"] == "bob-reviewer"
    assert review.get("display_name") == "Bob The Friendly"


# --- BE007: readyz fail-closed when deps configured ---


def test_be007_readyz_local_default_200():
    client = TestClient(app)
    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["readiness"] == "ready"
    assert body["checks"]["postgres"] == "not_required"


def test_be007_readyz_503_when_postgres_dsn_set_but_unreachable(monkeypatch):
    monkeypatch.setenv(
        "EDC_TRANSLATION_POSTGRES_DSN",
        "postgresql://nope:nope@127.0.0.1:1/nope",
    )
    client = TestClient(app)
    response = client.get("/readyz")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["readiness"] == "unavailable"
    assert detail["checks"]["postgres"] == "unavailable"
    assert "postgresql://" not in response.text


def test_be007_readyz_503_when_auth_mode_enabled_without_secrets(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.delenv("EDC_JWT_SECRET", raising=False)
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    ready, deps = evaluate_readyz_dependencies()
    assert ready is False
    assert deps["probes"]["auth"]["ok"] is False


# --- MCP env-A: shared allowlist ---


def test_env_discovery_fail_closed_when_allowlist_unset(monkeypatch, tmp_path):
    monkeypatch.delenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", raising=False)
    assert env_discovery_root_allowed(tmp_path) is False
    assert discover_env_contracts(root=str(tmp_path)) == []


def test_env_discovery_allows_listed_root(monkeypatch, tmp_path):
    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(tmp_path))
    (tmp_path / ".env").write_text("FOO=1\n", encoding="utf-8")
    assert env_discovery_root_allowed(tmp_path) is True
    found = discover_env_contracts(root=str(tmp_path))
    assert isinstance(found, list)


# --- FE001 scaffold: session cookie ---


def test_fe001_session_cookie_set_and_used(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)
    token = _jwt("session-user", "standalone", {"tenant_admin"})
    client = TestClient(app)

    set_resp = client.post(
        "/api/v1/translation/session",
        json={"token": token},
        headers={"Origin": "http://testserver"},
    )
    assert set_resp.status_code == 200
    assert set_resp.json()["status"] == "session_set"
    assert "edc_session" in set_resp.cookies
    assert "SameSite=strict" in set_resp.headers["set-cookie"]
    assert "Max-Age=900" in set_resp.headers["set-cookie"]
    assert set_resp.cookies["edc_session"] != token
    assert set_resp.headers["cache-control"] == "no-store"

    # Cookie should authorize a protected read without Authorization header.
    jobs = client.get("/api/v1/translation/jobs")
    assert jobs.status_code == 200
    assert "jobs" in jobs.json()

    session = client.get("/api/v1/translation/session")
    assert session.status_code == 200
    assert session.json()["principal"]["subject"] == "session-user"
    assert session.headers["cache-control"] == "no-store"

    # A browser-session JWT cannot be exchanged again to extend its lifetime.
    renewed = client.post(
        "/api/v1/translation/session",
        json={"token": set_resp.cookies["edc_session"]},
        headers={"Origin": "http://testserver"},
    )
    assert renewed.status_code == 401
    assert renewed.headers["cache-control"] == "no-store"

    # The original access JWT is not accepted directly in the cookie channel.
    access_cookie_client = TestClient(app)
    access_cookie_client.cookies.set("edc_session", token)
    assert access_cookie_client.get("/api/v1/translation/jobs").status_code == 401


def test_fe001_admin_shell_is_reachable_before_auth(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    client = TestClient(app)

    shell = client.get("/admin/login")
    assert shell.status_code == 200
    assert shell.headers["cache-control"] == "no-store"
    assert 'id="login"' in shell.text
    assert client.get("/api/v1/translation/admin").status_code == 401
    assert client.get("/api/v1/translation/jobs").status_code == 401


def test_fe001_session_rejects_invalid_token_when_standalone_jwt(monkeypatch):
    """Invalid session bootstrap tokens must 401 when auth is enabled."""
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)
    client = TestClient(app)

    set_resp = client.post(
        "/api/v1/translation/session",
        json={"token": "not-a-valid-jwt-or-api-token"},
        headers={"Origin": "http://testserver"},
    )
    assert set_resp.status_code == 401
    assert "Invalid session token" in set_resp.json()["detail"]
    assert "edc_session" not in set_resp.cookies
    assert set_resp.headers["cache-control"] == "no-store"


def test_fe001_session_rate_limit_rejects_before_verification(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    limiter = api_module._SESSION_LOGIN_LIMITER
    for _ in range(limiter.per_source):
        assert limiter.try_acquire("testclient") is True
        limiter.release()

    verifier_called = False

    def fail_if_called(*args, **kwargs):
        nonlocal verifier_called
        verifier_called = True
        raise AssertionError("credential verifier must not run after rate limit")

    monkeypatch.setattr(api_module, "principal_from_presented_token", fail_if_called)
    monkeypatch.setattr(
        auth_middleware,
        "principal_from_presented_token",
        fail_if_called,
    )
    response = TestClient(app).post(
        "/api/v1/translation/session",
        json={"token": "invalid"},
        headers={
            "Authorization": "Bearer attacker-controlled",
            "Origin": "http://testserver",
        },
    )

    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    assert response.headers["cache-control"] == "no-store"
    assert verifier_called is False


def test_fe001_session_rejects_disabled_auth_in_production(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "production")
    monkeypatch.setenv(
        "EDC_BROWSER_TRUSTED_ORIGINS", "https://edc-translation.example.com"
    )

    response = TestClient(app).post(
        "/api/v1/translation/session",
        json={"token": "local-token"},
        headers={"Origin": "https://edc-translation.example.com"},
    )

    assert response.status_code == 503
    assert "edc_session" not in response.cookies
    assert response.headers["cache-control"] == "no-store"


def test_fe001_session_reports_auth_backend_outage_as_503(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")

    def unavailable(*args, **kwargs):
        raise AuthError("configured postgres auth store is unavailable")

    monkeypatch.setattr(api_module, "principal_from_presented_token", unavailable)
    response = TestClient(app).post(
        "/api/v1/translation/session",
        json={"token": "candidate-token"},
        headers={"Origin": "http://testserver"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Authentication backend is unavailable"
    assert "edc_session" not in response.cookies
    assert response.headers["cache-control"] == "no-store"


def test_admin_html_contains_api_fetch_and_trjob_guard():
    html = Path("edc_translation/static/admin.html").read_text(encoding="utf-8")
    assert "const apiFetch" in html
    assert "response.ok" in html
    assert "trjob_only" in html or "isTrjobId" in html
    assert 'data-action="attach"' in html
    assert "clearSession" in html
    assert "display_name" in html


def test_deployment_wires_configured_dependencies_into_api_readiness():
    helm = Path("helm/edc-translation/templates/deployment.yaml").read_text(
        encoding="utf-8"
    )
    compose = Path("docker-compose.prod.yml").read_text(encoding="utf-8")
    assert helm.count("name: EDC_TRANSLATION_QUEUE_BACKEND") >= 1
    assert helm.count("name: EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS") >= 1
    assert helm.count("name: EDC_TRANSLATION_POSTGRES_DSN") >= 1
    assert "EDC_TRANSLATION_POSTGRES_DSN=" in compose
    assert "EDC_AUTH_MODE=disabled" in compose
    assert "DATABASE_URL=" not in compose
