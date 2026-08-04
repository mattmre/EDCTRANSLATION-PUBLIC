from __future__ import annotations

import inspect

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from edc_translation.api import (
    app,
    evaluate_readyz_dependencies,
    production_readiness_endpoint_contract,
)
from edc_translation.auth_middleware import current_principal


def test_readyz_exposes_only_coarse_non_secret_dependency_evidence(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "json")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret-is-not-rendered")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", "pbkdf2_sha256$redacted")
    monkeypatch.setenv("EDC_TOKEN_AUDIT_STORE_PATH", "security-store.json")
    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_DSN", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", raising=False)
    client = TestClient(app)

    response = client.get("/readyz")

    assert response.status_code == 200
    payload = response.json()
    assert payload["readiness"] == "ready"
    assert payload["checks"]["auth"] == "ready"
    assert "dependencies" not in payload
    assert "route_policy" not in payload
    assert "production_readiness_contract" not in payload
    assert "standalone_jwt" not in response.text
    assert "security-store.json" not in response.text
    assert "test-secret-is-not-rendered" not in response.text
    assert "pbkdf2_sha256$redacted" not in response.text
    assert "directory.example.test" not in response.text
    assert "bind-secret-is-not-rendered" not in response.text

    ready, deps = evaluate_readyz_dependencies()
    assert ready is True
    assert deps["auth_mode"] == "standalone_jwt"
    assert deps["auth_store_backend"] == "json"
    assert deps["jwt_secret_configured"] is True
    assert deps["static_api_token_configured"] is True
    assert deps["token_audit_store_configured"] is True
    assert "probes" in deps


def test_readyz_fail_closed_when_postgres_auth_store_configured_without_dsn(monkeypatch):
    """BE007-A: configured postgres auth store without DSN is not ready."""
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "postgres")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret")
    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_DSN", raising=False)
    client = TestClient(app)

    response = client.get("/readyz")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["readiness"] == "unavailable"


def test_readiness_contract_public_paths_match_sorted_health_set(monkeypatch):
    """PHASE-06 owns the internal public-path contract evidence.

    Pin the exact public surface so protected endpoints and disabled API docs
    cannot be accidentally advertised as public. This is local-only structural
    evidence and probes no external infrastructure.
    """

    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_DSN", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", raising=False)
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    contract = production_readiness_endpoint_contract()
    public_paths = [
        route["path"] for route in contract["routes"] if route["public"] is True
    ]

    expected_public_paths = ["/health", "/healthz", "/readyz"]
    assert public_paths == expected_public_paths
    # Ordering is part of the contract: the endpoint advertises a sorted set.
    assert public_paths == sorted(public_paths)
    # The advertised public surface must not leak the protected prefix.
    assert all(not path.startswith("/api/v1/translation") for path in public_paths)


def test_readiness_contract_claim_boundary_disclaims_production(monkeypatch):
    """PHASE-06 packet must carry the honesty claim_boundary disclaimer.

    The internal production-readiness contract is intentionally absent from the
    public /readyz response. Assert its local evidence boundary directly so it
    cannot be silently promoted to production/live/BHS-100 proof.
    """

    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_DSN", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", raising=False)
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    contract = production_readiness_endpoint_contract()

    assert contract["production_evidence"] is False
    claim_boundary = contract["claim_boundary"]
    assert isinstance(claim_boundary, str) and claim_boundary.strip()
    assert "not production" in claim_boundary
    assert "BHS 100" in claim_boundary


def test_phase06_protected_api_routes_have_principal_dependency_and_scope_check():
    # FE001 session bootstrap intentionally has no principal dependency.
    session_bootstrap = {"/api/v1/translation/session"}
    protected_routes = [
        route
        for route in app.routes
        if isinstance(route, APIRoute)
        and route.path.startswith("/api/v1/translation")
        and not (
            route.path in session_bootstrap
            and set(route.methods or set()) <= {"POST", "DELETE"}
        )
    ]

    assert protected_routes, "expected protected translation API routes"
    missing_principal_dependency: list[str] = []
    missing_scope_check: list[str] = []

    for route in protected_routes:
        dependency_calls = {dependency.call for dependency in route.dependant.dependencies}
        if current_principal not in dependency_calls:
            missing_principal_dependency.append(route.path)
        source = inspect.getsource(route.endpoint)
        if "require_route_scope(" not in source:
            missing_scope_check.append(route.path)

    assert missing_principal_dependency == []
    assert missing_scope_check == []
