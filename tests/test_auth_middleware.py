from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from edc_translation.api import app
from edc_translation.auth import (
    AuthError,
    JsonTokenAuditStore,
    Principal,
    create_session_jwt,
    hash_api_token,
    issue_api_token,
    scopes_for_roles,
)
from edc_translation import auth_middleware
from edc_translation.auth_middleware import current_principal


def test_auth_middleware_disabled_mode_preserves_local_api(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    client = TestClient(app)

    response = client.get("/api/v1/translation/engines")

    assert response.status_code == 200


def test_auth_middleware_protected_mode_requires_bearer(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_JWT_SECRET", raising=False)
    client = TestClient(app)

    response = client.get("/api/v1/translation/engines")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_retired_jwt_ldap_mode_is_rejected_without_implying_directory_bind(
    monkeypatch,
):
    monkeypatch.setenv("EDC_AUTH_MODE", "jwt_ldap")
    client = TestClient(app)

    response = client.get("/api/v1/translation/engines")

    assert response.status_code == 500
    assert "never performed an LDAP bind" in response.json()["detail"]


def test_disabled_auth_rejected_in_production_deployment(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "production")
    client = TestClient(app)

    response = client.get("/api/v1/translation/engines")

    assert response.status_code == 503
    assert "disabled auth is local-only" in response.json()["detail"]


@pytest.mark.parametrize("mode", ["disabled", "static", "standalone_jwt"])
@pytest.mark.parametrize(
    "environment",
    ["staging", "approved_staging", "production", "offline-render-nonproof"],
)
def test_local_only_auth_is_runtime_inert_outside_local_environments(
    monkeypatch, mode: str, environment: str
):
    monkeypatch.setenv("EDC_AUTH_MODE", mode)
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", environment)
    monkeypatch.setenv("EDC_JWT_SECRET", "local-only-jwt-secret")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", "configured-local-token-hash")
    monkeypatch.setenv(
        "EDC_BROWSER_TRUSTED_ORIGINS", "https://edc-translation.example.com"
    )
    client = TestClient(app)

    protected = client.get("/api/v1/translation/engines")
    session = client.post(
        "/api/v1/translation/session",
        json={"token": "local-only-token"},
        headers={"Origin": "https://edc-translation.example.com"},
    )
    login = client.get("/admin/login")
    ready = client.get("/readyz")

    for response in (protected, session, login):
        assert response.status_code == 503
        assert "local-only" in response.json()["detail"]
    assert "edc_session" not in session.cookies
    assert ready.status_code == 503
    assert ready.json()["detail"]["checks"]["auth"] == "unavailable"
    assert client.get("/healthz").status_code == 200


def test_offline_render_preflight_cannot_reach_an_operational_route(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "offline-render-nonproof")

    response = TestClient(app).options("/api/v1/translation/session")

    assert response.status_code == 503
    assert "local-only" in response.json()["detail"]


def test_auth_middleware_accepts_static_hashed_api_token(monkeypatch):
    token = "edc_test_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:read")
    client = TestClient(app)

    response = client.get(
        "/api/v1/translation/engines",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EDC-Tenant-ID": "tenant-a",
        },
    )

    assert response.status_code == 200


def test_static_auth_mode_accepts_only_configured_hashed_token(monkeypatch):
    token = "edc_static_runtime_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "static")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:read")
    client = TestClient(app)

    accepted = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )
    rejected = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": "Bearer wrong-token"},
    )
    missing = client.get("/api/v1/translation/engines")

    assert accepted.status_code == 200
    assert rejected.status_code == 401
    assert missing.status_code == 401


def test_static_auth_mode_fails_closed_when_hash_is_missing(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "static")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)

    response = TestClient(app).get(
        "/api/v1/translation/engines",
        headers={"Authorization": "Bearer presented-secret"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Authentication backend unavailable"
    assert "presented-secret" not in response.text


def test_auth_middleware_accepts_persisted_hashed_api_token(monkeypatch, tmp_path):
    issued = issue_api_token(
        tenant_id="tenant-a",
        scopes={"models:read"},
        created_by="svc-mcp",
        now=100,
    )
    store_path = tmp_path / "security-store.json"
    JsonTokenAuditStore(store_path).save_token(issued.record)
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TOKEN_AUDIT_STORE_PATH", str(store_path))
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_JWT_SECRET", raising=False)
    client = TestClient(app)

    response = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {issued.plaintext_token}"},
    )

    events = JsonTokenAuditStore(store_path).list_audit_events(
        event_type="api_token.used"
    )
    assert response.status_code == 200
    assert events[0].subject == "svc-mcp"


def test_postgres_auth_backend_failure_does_not_fallback_to_static_token(monkeypatch):
    import edc_translation.postgres_backend as postgres_backend

    token = "edc_test_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "postgres")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:read")

    def fail_connect(*args, **kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(postgres_backend, "make_postgres_token_store", fail_connect)
    client = TestClient(app)

    response = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Authentication backend unavailable"


def test_postgres_auth_request_uses_atomic_authenticate_never_list(monkeypatch):
    import edc_translation.postgres_backend as postgres_backend

    token = "edc_v1_" + "a" * 43
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "postgres")

    class IndexedStore:
        def authenticate(self, presented):
            assert presented == token
            return Principal(
                subject="service-a",
                tenant_id="tenant-a",
                scopes=frozenset({"models:read"}),
                auth_type="api_token",
                token_id="tok-a",
            )

        def list(self):
            raise AssertionError("request auth must never scan the token table")

    monkeypatch.setattr(
        postgres_backend, "make_postgres_token_store", lambda: IndexedStore()
    )

    response = TestClient(app).get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200


def test_postgres_auth_transaction_failure_reaches_503(monkeypatch):
    import edc_translation.postgres_backend as postgres_backend

    token = "edc_v1_" + "a" * 43
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "postgres")

    class FailingStore:
        def authenticate(self, presented):
            assert presented == token
            raise RuntimeError("audit insert unavailable")

    monkeypatch.setattr(
        postgres_backend, "make_postgres_token_store", lambda: FailingStore()
    )

    response = TestClient(app).get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Authentication backend unavailable"


def test_postgres_invalid_token_is_401_not_backend_failure(monkeypatch):
    import edc_translation.postgres_backend as postgres_backend

    token = "edc_v1_" + "a" * 43
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "postgres")

    class RejectingStore:
        def authenticate(self, presented):
            assert presented == token
            raise AuthError("API token was not found")

    monkeypatch.setattr(
        postgres_backend, "make_postgres_token_store", lambda: RejectingStore()
    )

    response = TestClient(app).get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_auth_route_scope_rejects_missing_scope(monkeypatch):
    token = "edc_test_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "translation:read")
    client = TestClient(app)

    response = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "models:read" in response.json()["detail"]


def test_auth_submit_text_binds_authenticated_tenant(monkeypatch):
    token = "edc_submit_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "translation:submit")
    client = TestClient(app)

    response = client.post(
        "/api/v1/translation/jobs/text",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "text": "Hello",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-a",
        },
    )

    assert response.status_code == 202
    assert response.json()["job"]["metadata"]["tenant_id"] == "tenant-a"


def test_auth_submit_text_rejects_cross_tenant_body(monkeypatch):
    token = "edc_submit_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "translation:submit")
    client = TestClient(app)

    response = client.post(
        "/api/v1/translation/jobs/text",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "text": "Hello",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-b",
        },
    )

    assert response.status_code == 403


def test_auth_tenant_policy_rejects_cross_tenant_path(monkeypatch):
    token = "edc_policy_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "tenant:policy:read")
    client = TestClient(app)

    response = client.get(
        "/api/v1/translation/tenant-policy/tenant-b",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "tenant-a" in response.json()["detail"]
    assert "tenant-b" in response.json()["detail"]


def test_auth_model_validation_rejects_missing_scope(monkeypatch):
    token = "edc_model_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:read")
    client = TestClient(app)

    response = client.post(
        "/api/v1/translation/models/validate",
        headers={"Authorization": f"Bearer {token}"},
        json={"model_dir": "does-not-need-to-exist"},
    )

    assert response.status_code == 403
    assert "models:write" in response.json()["detail"]


def test_auth_middleware_rejects_cross_tenant_static_token(monkeypatch):
    token = "edc_test_token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    client = TestClient(app)

    response = client.get(
        "/api/v1/translation/engines",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EDC-Tenant-ID": "tenant-b",
        },
    )

    assert response.status_code == 403


def test_auth_middleware_accepts_hmac_jwt(monkeypatch):
    secret = "test-secret"
    now = int(time.time())
    principal = Principal(
        subject="alice",
        tenant_id="tenant-a",
        roles=frozenset({"translator"}),
        scopes=scopes_for_roles(frozenset({"translator"})),
    )
    token = create_session_jwt(principal, secret=secret, now=now)
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", secret)
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    client = TestClient(app)

    response = client.get(
        "/api/v1/translation/engines",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EDC-Tenant-ID": "tenant-a",
        },
    )

    assert response.status_code == 200


def test_current_principal_fails_closed_without_middleware_state(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    request = Request({"type": "http", "headers": []})

    try:
        current_principal(request)
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 401
    else:
        raise AssertionError("current_principal should fail closed in protected mode")


def test_oidc_mode_fail_closed_without_jwks_config(monkeypatch):
    """OIDC is implemented: missing JWKS/issuer config must not fall open."""
    monkeypatch.setenv("EDC_AUTH_MODE", "oidc")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.delenv("EDC_OIDC_JWKS_JSON", raising=False)
    monkeypatch.delenv("EDC_OIDC_JWKS_URL", raising=False)
    monkeypatch.delenv("EDC_OIDC_ISSUER", raising=False)
    monkeypatch.delenv("EDC_OIDC_AUDIENCE", raising=False)
    client = TestClient(app)

    response = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": "Bearer not-configured"},
    )

    # Missing OIDC config → 503 AuthError, or 401 if resolved before config.
    assert response.status_code in {401, 503}
    assert response.status_code != 200


def test_failed_auth_attempt_limiter_rejects_before_crypto(monkeypatch):
    """After per-source failure budget, further junk Bearer returns 429 without verify."""

    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)

    limiter = auth_middleware._AUTH_ATTEMPT_LIMITER
    limiter.reset()
    source = "testclient:translation-api"
    for _ in range(limiter.per_source):
        assert limiter.record_attempt(source) is True

    verifier_called = False

    def fail_if_called(*args, **kwargs):
        nonlocal verifier_called
        verifier_called = True
        raise AssertionError("credential verifier must not run after auth attempt limit")

    monkeypatch.setattr(
        auth_middleware, "principal_from_presented_token", fail_if_called
    )
    response = TestClient(app).get(
        "/api/v1/translation/engines",
        headers={"Authorization": "Bearer junk-token-should-not-verify"},
    )

    assert response.status_code == 429
    assert response.json()["detail"] == "Too many authentication attempts"
    assert response.headers["retry-after"] == str(
        auth_middleware.AUTH_ATTEMPT_RETRY_AFTER_SECONDS
    )
    assert verifier_called is False


def test_failed_auth_attempt_limiter_records_401_then_blocks(monkeypatch):
    """Repeated invalid credentials fill the budget; next attempt is 429."""

    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)

    auth_middleware._AUTH_ATTEMPT_LIMITER.reset()
    client = TestClient(app)
    budget = auth_middleware._AUTH_ATTEMPT_LIMITER.per_source

    for _ in range(budget):
        response = client.get(
            "/api/v1/translation/engines",
            headers={"Authorization": "Bearer not-a-valid-token"},
        )
        assert response.status_code == 401

    blocked = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == str(
        auth_middleware.AUTH_ATTEMPT_RETRY_AFTER_SECONDS
    )


def test_successful_auth_does_not_consume_failed_auth_budget(monkeypatch):
    """Valid credentials must not burn the failed-auth attempt budget."""

    secret = "test-secret"
    now = int(time.time())
    principal = Principal(
        subject="alice",
        tenant_id="tenant-a",
        roles=frozenset({"translator"}),
        scopes=scopes_for_roles(frozenset({"translator"})),
    )
    token = create_session_jwt(principal, secret=secret, now=now)
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", secret)
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)

    limiter = auth_middleware._AUTH_ATTEMPT_LIMITER
    limiter.reset()
    client = TestClient(app)

    for _ in range(limiter.per_source + 5):
        response = client.get(
            "/api/v1/translation/engines",
            headers={
                "Authorization": f"Bearer {token}",
                "X-EDC-Tenant-ID": "tenant-a",
            },
        )
        assert response.status_code == 200

    assert limiter.is_limited("testclient:translation-api") is False


def test_backend_auth_outage_does_not_consume_failed_auth_budget(monkeypatch):
    """503 backend/config failures must not lock clients out of retry budget."""

    monkeypatch.setenv("EDC_AUTH_MODE", "static")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)

    limiter = auth_middleware._AUTH_ATTEMPT_LIMITER
    limiter.reset()
    client = TestClient(app)

    for _ in range(limiter.per_source + 3):
        response = client.get(
            "/api/v1/translation/engines",
            headers={"Authorization": "Bearer presented-secret"},
        )
        assert response.status_code == 503
        assert response.json()["detail"] == "Authentication backend unavailable"

    assert limiter.is_limited("testclient:translation-api") is False
    # After restoring config, client can still authenticate (budget not burned).
    token = "edc_restored"
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:read")
    ok = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ok.status_code == 200


def test_oidc_unknown_kid_consumes_failed_auth_budget(monkeypatch):
    """Unknown kid is a client credential failure, not a JWKS backend outage.

    Regression for c07-a01: substring match on 'jwks' classified
    'OIDC JWT kid not found in JWKS' as 503 and never burned the budget.
    """
    import base64
    import json

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.asymmetric import rsa

    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    pub = private_key.public_key().public_numbers()

    def b64url_uint(n: int) -> str:
        length = (n.bit_length() + 7) // 8
        return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()

    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "kid": "real-kid",
                "use": "sig",
                "alg": "RS256",
                "n": b64url_uint(pub.n),
                "e": b64url_uint(pub.e),
            }
        ]
    }
    monkeypatch.setenv("EDC_AUTH_MODE", "oidc")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.setenv("EDC_OIDC_ISSUER", "https://issuer.example")
    monkeypatch.setenv("EDC_OIDC_AUDIENCE", "edc-translation")
    monkeypatch.setenv("EDC_OIDC_JWKS_JSON", json.dumps(jwks))

    limiter = auth_middleware._AUTH_ATTEMPT_LIMITER
    limiter.reset()
    client = TestClient(app)
    budget = limiter.per_source

    def junk_token(kid: str) -> str:
        header = (
            base64.urlsafe_b64encode(
                json.dumps({"alg": "RS256", "kid": kid}).encode()
            )
            .rstrip(b"=")
            .decode()
        )
        payload = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {
                        "sub": "x",
                        "iss": "https://issuer.example",
                        "aud": "edc-translation",
                        "exp": 9999999999,
                        "iat": 1,
                    }
                ).encode()
            )
            .rstrip(b"=")
            .decode()
        )
        sig = (
            base64.urlsafe_b64encode(b"not-a-real-signature")
            .rstrip(b"=")
            .decode()
        )
        return f"{header}.{payload}.{sig}"

    for i in range(budget):
        response = client.get(
            "/api/v1/translation/engines",
            headers={"Authorization": f"Bearer {junk_token(f'evil-{i}')}"},
        )
        assert response.status_code == 401, response.text
        assert response.json()["detail"] == "Authentication required"

    blocked = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {junk_token('evil-blocked')}"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Too many authentication attempts"
    assert blocked.headers["retry-after"] == str(
        auth_middleware.AUTH_ATTEMPT_RETRY_AFTER_SECONDS
    )


def test_oidc_auth_error_client_failure_classifier():
    """Prefix classifier separates client JWT errors from JWKS/config outages."""

    assert auth_middleware._oidc_auth_error_is_client_failure(
        "OIDC JWT kid not found in JWKS"
    )
    assert auth_middleware._oidc_auth_error_is_client_failure(
        "OIDC JWT signature verification failed"
    )
    assert auth_middleware._oidc_auth_error_is_client_failure(
        "JWT must have three segments"
    )
    assert not auth_middleware._oidc_auth_error_is_client_failure(
        "OIDC JWKS URL is unreachable"
    )
    assert not auth_middleware._oidc_auth_error_is_client_failure(
        "JWKS has no keys"
    )
    assert not auth_middleware._oidc_auth_error_is_client_failure(
        "EDC_OIDC_ISSUER and EDC_OIDC_AUDIENCE are required for oidc mode"
    )
    assert not auth_middleware._oidc_auth_error_is_client_failure(
        "OIDC JWKS document exceeds size limit"
    )
    assert not auth_middleware._oidc_auth_error_is_client_failure(
        "RSA JWK is incomplete"
    )
    assert not auth_middleware._oidc_auth_error_is_client_failure(
        "Only RSA JWKs are supported"
    )
    # Kid-selected policy remap (c10-a01) must classify as client for budget.
    assert auth_middleware._oidc_auth_error_is_client_failure(
        "OIDC JWT selected key is unusable"
    )
    # Non-ASCII compact segment gate (c13-a01) must burn failed-auth budget.
    assert auth_middleware._oidc_auth_error_is_client_failure(
        "OIDC JWT signature encoding is invalid"
    )


def test_oidc_unusable_selected_kid_consumes_failed_auth_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Multi-alg JWKS: kid matching EC/enc/wrong-alg must burn failed-auth budget.

    c10-a01: prior classification treated kty/use/alg rejects as backend 503 and
    skipped record_attempt, so a public EC kid never tripped 429.
    """
    import base64
    import json

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.asymmetric import rsa

    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    pub = private_key.public_key().public_numbers()

    def b64url_uint(n: int) -> str:
        length = (n.bit_length() + 7) // 8
        return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()

    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "kid": "rsa-1",
                "use": "sig",
                "alg": "RS256",
                "n": b64url_uint(pub.n),
                "e": b64url_uint(pub.e),
            },
            {
                "kty": "EC",
                "kid": "ec-1",
                "use": "sig",
                "alg": "ES256",
                "crv": "P-256",
                "x": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
                "y": "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB",
            },
            {
                "kty": "RSA",
                "kid": "enc-1",
                "use": "enc",
                "alg": "RS256",
                "n": b64url_uint(pub.n),
                "e": b64url_uint(pub.e),
            },
            {
                "kty": "RSA",
                "kid": "rs384-1",
                "use": "sig",
                "alg": "RS384",
                "n": b64url_uint(pub.n),
                "e": b64url_uint(pub.e),
            },
            {
                "kty": "RSA",
                "kid": "ops-1",
                "use": "sig",
                "alg": "RS256",
                "key_ops": ["encrypt"],
                "n": b64url_uint(pub.n),
                "e": b64url_uint(pub.e),
            },
        ]
    }
    # Legacy/short RSA key also published under its own kid (c12-a12).
    short_key = rsa.generate_private_key(
        public_exponent=65537, key_size=1024, backend=default_backend()
    )
    short_pub = short_key.public_key().public_numbers()
    jwks["keys"].append(
        {
            "kty": "RSA",
            "kid": "short-1",
            "use": "sig",
            "alg": "RS256",
            "n": b64url_uint(short_pub.n),
            "e": b64url_uint(short_pub.e),
        }
    )
    monkeypatch.setenv("EDC_AUTH_MODE", "oidc")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.setenv("EDC_OIDC_ISSUER", "https://issuer.example")
    monkeypatch.setenv("EDC_OIDC_AUDIENCE", "edc-translation")
    monkeypatch.setenv("EDC_OIDC_JWKS_JSON", json.dumps(jwks))

    limiter = auth_middleware._AUTH_ATTEMPT_LIMITER
    limiter.reset()
    client = TestClient(app)
    budget = limiter.per_source

    def junk_token(kid: str) -> str:
        header = (
            base64.urlsafe_b64encode(
                json.dumps({"alg": "RS256", "kid": kid}).encode()
            )
            .rstrip(b"=")
            .decode()
        )
        payload = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {
                        "sub": "x",
                        "iss": "https://issuer.example",
                        "aud": "edc-translation",
                        "exp": 9999999999,
                        "iat": 1,
                    }
                ).encode()
            )
            .rstrip(b"=")
            .decode()
        )
        sig = (
            base64.urlsafe_b64encode(b"not-a-real-signature")
            .rstrip(b"=")
            .decode()
        )
        return f"{header}.{payload}.{sig}"

    for kid in ("ec-1", "enc-1", "rs384-1", "ops-1", "short-1"):
        limiter.reset()
        for _ in range(budget):
            response = client.get(
                "/api/v1/translation/engines",
                headers={"Authorization": f"Bearer {junk_token(kid)}"},
            )
            assert response.status_code == 401, (kid, response.text)
            assert response.json()["detail"] == "Authentication required"
        blocked = client.get(
            "/api/v1/translation/engines",
            headers={"Authorization": f"Bearer {junk_token(kid)}"},
        )
        assert blocked.status_code == 429, (kid, blocked.text)
        assert blocked.json()["detail"] == "Too many authentication attempts"


def test_oidc_non_ascii_jwt_consumes_failed_auth_budget(monkeypatch):
    """Non-ASCII OIDC compact segments are client failures (c13-a01).

    Pre-fix: payload segment with latin-1 0xF1 raised UnicodeEncodeError
    (uncaught 500) and never burned the failed-auth budget. Post-fix: 401
    then 429 after per_source attempts.
    """
    import asyncio
    import base64
    import json

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.asymmetric import rsa
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    pub = private_key.public_key().public_numbers()

    def b64url_uint(n: int) -> str:
        length = (n.bit_length() + 7) // 8
        return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()

    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "kid": "k1",
                "use": "sig",
                "alg": "RS256",
                "n": b64url_uint(pub.n),
                "e": b64url_uint(pub.e),
            }
        ]
    }
    monkeypatch.setenv("EDC_AUTH_MODE", "oidc")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.setenv("EDC_OIDC_ISSUER", "https://issuer.example")
    monkeypatch.setenv("EDC_OIDC_AUDIENCE", "edc-translation")
    monkeypatch.setenv("EDC_OIDC_JWKS_JSON", json.dumps(jwks))

    header = (
        base64.urlsafe_b64encode(
            json.dumps({"alg": "RS256", "kid": "k1"}).encode()
        )
        .rstrip(b"=")
        .decode()
    )
    payload = (
        base64.urlsafe_b64encode(
            json.dumps(
                {
                    "sub": "x",
                    "iss": "https://issuer.example",
                    "aud": "edc-translation",
                    "exp": 9999999999,
                    "iat": 1,
                }
            ).encode()
        )
        .rstrip(b"=")
        .decode()
    )
    sig = base64.urlsafe_b64encode(b"not-a-real-signature").rstrip(b"=").decode()
    # latin-1 high byte in payload segment (HTTP Authorization is ISO-8859-1).
    bad_token = f"{header}.{payload}\xf1.{sig}"

    async def ok(request):
        return JSONResponse({"ok": True})

    asgi_app = Starlette(
        routes=[Route("/api/v1/translation/engines", ok, methods=["GET"])]
    )
    asgi_app.add_middleware(auth_middleware.PrincipalAuthMiddleware)

    limiter = auth_middleware._AUTH_ATTEMPT_LIMITER
    limiter.reset()
    budget = limiter.per_source

    async def call() -> int:
        status_holder: dict[str, int] = {}

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            if message["type"] == "http.response.start":
                status_holder["status"] = int(message["status"])

        auth_value = f"Bearer {bad_token}".encode("latin-1")
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/v1/translation/engines",
            "raw_path": b"/api/v1/translation/engines",
            "query_string": b"",
            "headers": [
                (b"host", b"test"),
                (b"authorization", auth_value),
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("test", 80),
        }
        await asgi_app(scope, receive, send)
        return status_holder["status"]

    async def flood() -> list[int]:
        statuses: list[int] = []
        for _ in range(budget):
            statuses.append(await call())
        statuses.append(await call())
        return statuses

    statuses = asyncio.run(flood())
    assert statuses[:budget] == [401] * budget
    assert statuses[-1] == 429
    assert limiter.is_limited("127.0.0.1:translation-api") is True

