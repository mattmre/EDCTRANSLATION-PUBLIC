from __future__ import annotations

from fastapi.testclient import TestClient

from edc_translation.api import (
    app,
    evaluate_readyz_dependencies,
    production_readiness_endpoint_contract,
)


def test_phase19_contract_declares_routes_dependencies_and_claim_boundary() -> None:
    contract = production_readiness_endpoint_contract()

    assert contract["contract_version"] == "phase19-readiness-v1"
    assert contract["production_evidence"] is False
    assert "not production" in contract["claim_boundary"]
    assert "BHS 100" in contract["claim_boundary"]

    routes = {route["path"]: route for route in contract["routes"]}
    assert routes["/health"]["public"] is True
    assert routes["/healthz"]["public"] is True
    assert routes["/readyz"]["fail_closed_for_dependencies"] is True
    assert (
        routes["/api/v1/translation/readiness/auto-route"][
            "fail_closed_for_dependencies"
        ]
        is True
    )

    categories = {item["id"]: item for item in contract["dependency_categories"]}
    assert set(categories) == {
        "database",
        "kafka",
        "auth",
        "model_cache",
        "gpu_runtime",
        "live_provider",
    }
    for category in categories.values():
        assert category["fail_closed_expected"] is True
        assert category["configured_by"]
        assert category["current_local_coverage"]
        assert category["remaining_blocker"]

    coverage = contract["current_local_coverage"]
    assert coverage["endpoint_metadata_declared"] is True
    assert coverage["auto_route_readiness_can_return_503"] is True
    assert coverage["configured_dependency_fail_closed_in_readyz"] is True
    assert contract["remaining_blockers"]


def test_phase19_contract_routes_match_fastapi_metadata() -> None:
    declared = {
        (route["path"], route["method"])
        for route in production_readiness_endpoint_contract()["routes"]
    }
    registered = {
        (route.path, method)
        for route in app.routes
        for method in getattr(route, "methods", set())
    }

    assert ("/health", "GET") in registered
    assert ("/healthz", "GET") in registered
    assert ("/readyz", "GET") in registered
    assert ("/api/v1/translation/readiness/auto-route", "GET") in registered
    assert declared.issubset(registered)


def test_readyz_sanitizes_phase19_details_without_weakening_internal_evidence(
    monkeypatch,
) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TRANSLATION_QUEUE_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_POSTGRES_DSN", "postgresql://invalid")
    client = TestClient(app)

    response = client.get("/readyz")

    assert response.status_code == 503
    payload = response.json()["detail"]
    assert payload["status"] == "healthy"
    assert payload["service"] == "edc_translation"
    assert payload["readiness"] == "unavailable"
    assert payload["checks"]["auth"] == "unavailable"
    assert payload["checks"]["postgres"] == "unavailable"
    assert "dependencies" not in payload
    assert "route_policy" not in payload
    assert "production_readiness_contract" not in payload
    assert "standalone_jwt" not in response.text
    assert "postgresql://invalid" not in response.text

    ready, dependencies = evaluate_readyz_dependencies()
    assert ready is False
    assert dependencies["auth_mode"] == "standalone_jwt"
    assert dependencies["probes"]["postgres"]["ok"] is False

    contract = production_readiness_endpoint_contract()
    assert contract["production_evidence"] is False
    assert (
        contract["current_local_coverage"]["configured_dependency_fail_closed_in_readyz"]
        is True
    )
    assert any(
        "Model cache" in blocker or "GPU" in blocker
        for blocker in contract["remaining_blockers"]
    )
