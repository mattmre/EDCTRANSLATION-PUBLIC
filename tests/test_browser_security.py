from __future__ import annotations

import json
import hashlib
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import edc_translation.api as api_module
from edc_translation.api import app
from edc_translation.auth import Principal, create_session_jwt, scopes_for_roles
from edc_translation.browser_security import (
    browser_security_configuration_status,
    csrf_token_for_session,
)
from scripts import run_browser_security_smoke as browser_runner


ORIGIN = "https://translate.example.test"
SECRET = "browser-security-test-secret"


def test_local_kind_uses_local_browser_security_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local-kind")
    monkeypatch.delenv("EDC_BROWSER_TRUSTED_ORIGINS", raising=False)

    assert browser_security_configuration_status() == (
        True,
        "loopback_request_origin_fallback",
    )


@pytest.fixture()
def protected_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, str]]:
    api_module._SESSION_LOGIN_LIMITER.reset()
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", SECRET)
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", ORIGIN)
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)
    principal = Principal(
        subject="browser-admin",
        tenant_id="standalone",
        roles=frozenset({"tenant_admin"}),
        scopes=scopes_for_roles({"tenant_admin"}),
    )
    token = create_session_jwt(principal, secret=SECRET, token_use="access")
    yield TestClient(app), token
    api_module._SESSION_LOGIN_LIMITER.reset()


def _login(client: TestClient, token: str):
    response = client.post(
        "/api/v1/translation/session",
        headers={"Origin": ORIGIN},
        json={"token": token},
    )
    assert response.status_code == 200
    return response


def _csrf(client: TestClient) -> str:
    response = client.get("/api/v1/translation/session")
    assert response.status_code == 200
    token = response.json().get("csrf_token")
    assert isinstance(token, str) and token
    return token


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": "null"},
        {"Origin": "not a url"},
        {"Origin": "https://evil.example"},
        {"Origin": f"{ORIGIN}/not-an-origin"},
    ],
)
def test_session_bootstrap_rejects_missing_malformed_and_cross_origin(
    protected_client: tuple[TestClient, str], headers: dict[str, str]
) -> None:
    client, token = protected_client
    response = client.post(
        "/api/v1/translation/session",
        headers=headers,
        json={"token": token},
    )
    assert response.status_code == 403
    assert response.json() == {"detail": "Trusted browser origin required"}
    assert "edc_session" not in response.cookies
    assert response.headers["x-content-type-options"] == "nosniff"


def test_static_auth_rejects_browser_session_without_setting_cookie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "static")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", ORIGIN)
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", "configured-static-token-hash")

    verifier_called = False

    def fail_if_called(*args: object, **kwargs: object) -> None:
        nonlocal verifier_called
        verifier_called = True
        raise AssertionError("static browser session must reject before verification")

    monkeypatch.setattr(api_module, "principal_from_presented_token", fail_if_called)
    client = TestClient(app)

    response = client.post(
        "/api/v1/translation/session",
        headers={"Origin": ORIGIN},
        json={"token": "static-access-token"},
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": (
            "Browser sessions are not supported when EDC_AUTH_MODE=static; "
            "use bearer authentication"
        )
    }
    assert verifier_called is False
    assert "set-cookie" not in response.headers
    assert "edc_session" not in response.cookies
    assert "edc_session" not in client.cookies
    assert client.get("/api/v1/translation/session").status_code == 401


def test_disabled_local_browser_session_behavior_is_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", ORIGIN)
    client = TestClient(app)

    response = client.post(
        "/api/v1/translation/session",
        headers={"Origin": ORIGIN},
        json={"token": "local-disabled-marker"},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "session_set", "cookie": "edc_session"}
    assert "edc_session" in response.cookies
    assert "edc_session" in client.cookies
    session = client.get("/api/v1/translation/session")
    assert session.status_code == 200
    assert session.json()["principal"]["auth_type"] == "disabled"


def test_cookie_mutation_requires_origin_and_session_bound_csrf(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    _login(client, token)
    csrf = _csrf(client)
    path = "/api/v1/translation/glossaries"
    body = {
        "glossary_id": "browser-csrf-test",
        "name": "Browser CSRF test",
        "source_language": "en",
        "target_language": "fr",
        "entries": {"hello": "bonjour"},
        "approved": True,
    }

    missing_origin = client.post(
        path,
        headers={"X-EDC-CSRF-Token": csrf},
        json=body,
    )
    missing_token = client.post(path, headers={"Origin": ORIGIN}, json=body)
    malformed_token = client.post(
        path,
        headers={"Origin": ORIGIN, "X-EDC-CSRF-Token": "not-the-token"},
        json=body,
    )
    accepted = client.post(
        path,
        headers={"Origin": ORIGIN, "X-EDC-CSRF-Token": csrf},
        json=body,
    )

    assert missing_origin.status_code == 403
    assert missing_token.status_code == 403
    assert malformed_token.status_code == 403
    assert accepted.status_code == 200


def test_csrf_non_ascii_header_is_rejected_without_typeerror(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-ASCII CSRF values must not TypeError out of compare_digest (c12-a08)."""

    from edc_translation.browser_security import (
        CSRF_HEADER_NAME,
        _csrf_token_is_valid,
    )

    monkeypatch.setenv("EDC_JWT_SECRET", SECRET)
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    session = "session-cookie-value"
    request = SimpleNamespace(
        headers=SimpleNamespace(
            getlist=lambda key: (
                ["not-valid-\u00f1-csrf"] if key == CSRF_HEADER_NAME else []
            )
        )
    )
    # Must return False (→ 403 path), never raise TypeError.
    assert _csrf_token_is_valid(request, session) is False


def test_csrf_token_is_bound_to_exact_cookie(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    first = _login(client, token)
    first_cookie = first.cookies["edc_session"]
    first_csrf = _csrf(client)

    second_client = TestClient(app)
    second = _login(second_client, token)
    second_cookie = second.cookies["edc_session"]

    assert first_cookie != second_cookie
    assert first_csrf == csrf_token_for_session(first_cookie)
    assert first_csrf != csrf_token_for_session(second_cookie)


def test_bearer_mutation_remains_compatible_even_with_cookie_and_cross_origin(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    _login(client, token)
    response = client.post(
        "/api/v1/translation/jobs/text",
        headers={
            "Authorization": f"Bearer {token}",
            "Origin": "https://untrusted.example",
        },
        json={
            "text": "Bearer compatibility.",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert response.status_code == 202


@pytest.mark.parametrize("origin", [None, "https://untrusted.example"])
def test_invalid_canonical_bearer_never_falls_back_to_valid_cookie(
    protected_client: tuple[TestClient, str],
    origin: str | None,
) -> None:
    client, token = protected_client
    _login(client, token)
    headers = {"Authorization": "Bearer definitely-invalid"}
    if origin is not None:
        headers["Origin"] = origin
    response = client.post(
        "/api/v1/translation/jobs/text",
        headers=headers,
        json={
            "text": "Invalid bearer must not use cookie.",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required"}


def test_lowercase_bearer_selects_bearer_channel_case_insensitively(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    _login(client, token)
    response = client.post(
        "/api/v1/translation/jobs/text",
        headers={
            "Authorization": f"bearer {token}",
            "Origin": "https://untrusted.example",
        },
        json={
            "text": "Lowercase bearer compatibility.",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert response.status_code == 202


@pytest.mark.parametrize("authorization", ["", "Bearer ", "Basic abc"])
def test_present_malformed_authorization_never_falls_back_to_cookie(
    protected_client: tuple[TestClient, str],
    authorization: str,
) -> None:
    client, token = protected_client
    _login(client, token)
    response = client.get(
        "/api/v1/translation/jobs",
        headers={"Authorization": authorization},
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Malformed Authorization header"}


def test_duplicate_authorization_is_rejected_without_cookie_fallback(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    _login(client, token)
    response = client.post(
        "/api/v1/translation/jobs/text",
        headers=[
            ("Authorization", f"Bearer {token}"),
            ("Authorization", f"Bearer {token}"),
            ("Origin", ORIGIN),
        ],
        json={
            "text": "Duplicate authorization.",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Malformed Authorization header"}


def test_duplicate_origin_and_csrf_headers_are_rejected(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    _login(client, token)
    csrf = _csrf(client)
    body = {
        "text": "Duplicate browser headers.",
        "source_language": "en",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
    }
    duplicate_origin = client.post(
        "/api/v1/translation/jobs/text",
        headers=[
            ("Origin", ORIGIN),
            ("Origin", ORIGIN),
            ("X-EDC-CSRF-Token", csrf),
        ],
        json=body,
    )
    duplicate_csrf = client.post(
        "/api/v1/translation/jobs/text",
        headers=[
            ("Origin", ORIGIN),
            ("X-EDC-CSRF-Token", csrf),
            ("X-EDC-CSRF-Token", csrf),
        ],
        json=body,
    )
    assert duplicate_origin.status_code == 403
    assert duplicate_origin.json() == {
        "detail": "Exactly one Origin header is permitted"
    }
    assert duplicate_csrf.status_code == 403
    assert duplicate_csrf.json() == {
        "detail": "Exactly one browser CSRF header is permitted"
    }


def test_forwarded_headers_cannot_expand_trusted_origins(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    response = client.post(
        "/api/v1/translation/session",
        headers={
            "Origin": "https://spoofed.example",
            "Forwarded": "host=spoofed.example;proto=https",
            "X-Forwarded-Host": "spoofed.example",
            "X-Forwarded-Proto": "https",
        },
        json={"token": token},
    )
    assert response.status_code == 403


def test_local_fallback_allows_loopback_but_rejects_host_rebinding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", SECRET)
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.delenv("EDC_BROWSER_TRUSTED_ORIGINS", raising=False)
    principal = Principal(
        subject="loopback-admin",
        tenant_id="standalone",
        roles=frozenset({"tenant_admin"}),
        scopes=scopes_for_roles({"tenant_admin"}),
    )
    token = create_session_jwt(principal, secret=SECRET, token_use="access")

    loopback = TestClient(app, base_url="http://127.0.0.1:8765").post(
        "/api/v1/translation/session",
        headers={"Origin": "http://127.0.0.1:8765"},
        json={"token": token},
    )
    rebound = TestClient(app, base_url="http://attacker.example").post(
        "/api/v1/translation/session",
        headers={"Origin": "http://attacker.example"},
        json={"token": token},
    )
    assert loopback.status_code == 200
    assert rebound.status_code == 500
    assert rebound.json() == {"detail": "Browser security configuration is invalid"}


def test_production_requires_explicit_valid_trusted_origins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "production")
    monkeypatch.delenv("EDC_BROWSER_TRUSTED_ORIGINS", raising=False)
    # Exercise through the real middleware so no synthetic Request can mask
    # host/proxy behavior.
    response = TestClient(app).post(
        "/api/v1/translation/session",
        headers={"Origin": ORIGIN},
        json={"token": "irrelevant"},
    )
    assert response.status_code == 500
    assert response.json() == {"detail": "Browser security configuration is invalid"}

    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", "https://good.example/path")
    malformed = TestClient(app).post(
        "/api/v1/translation/session",
        headers={"Origin": ORIGIN},
        json={"token": "irrelevant"},
    )
    assert malformed.status_code == 500
    assert malformed.json() == {"detail": "Browser security configuration is invalid"}

    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", "http://good.example")
    insecure = TestClient(app).post(
        "/api/v1/translation/session",
        headers={"Origin": "http://good.example"},
        json={"token": "irrelevant"},
    )
    assert insecure.status_code == 500
    assert insecure.json() == {"detail": "Browser security configuration is invalid"}


def test_readyz_fails_before_browser_traffic_when_origin_config_is_invalid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "production")
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", SECRET)
    monkeypatch.delenv("EDC_BROWSER_TRUSTED_ORIGINS", raising=False)
    missing = TestClient(app).get("/readyz")
    assert missing.status_code == 503
    assert missing.json()["detail"]["checks"]["browser_security"] == "unavailable"

    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", "not-an-origin")
    malformed = TestClient(app).get("/readyz")
    assert malformed.status_code == 503
    assert malformed.json()["detail"]["checks"]["browser_security"] == "unavailable"

    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", "https://bad_host.example")
    invalid_hostname = TestClient(app).get("/readyz")
    assert invalid_hostname.status_code == 503
    assert (
        invalid_hostname.json()["detail"]["checks"]["browser_security"]
        == "unavailable"
    )

    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", ORIGIN)
    ready = TestClient(app).get("/readyz")
    assert ready.status_code == 503
    assert ready.json()["detail"]["checks"]["browser_security"] == "ready"
    assert ready.json()["detail"]["checks"]["auth"] == "unavailable"


def test_docs_are_disabled_and_security_headers_survive_internal_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "production")
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", SECRET)
    monkeypatch.setenv("EDC_BROWSER_TRUSTED_ORIGINS", ORIGIN)
    client = TestClient(app, base_url="http://internal-api")

    route_paths = {getattr(route, "path", None) for route in app.routes}
    assert route_paths.isdisjoint({"/docs", "/redoc", "/openapi.json"})

    for path in ("/docs", "/redoc", "/openapi.json"):
        response = client.get(path)
        assert response.status_code == 404
        assert response.headers["content-security-policy"].startswith(
            "default-src 'none'"
        )
        assert response.headers["strict-transport-security"] == "max-age=31536000"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.headers["strict-transport-security"] == "max-age=31536000"


def test_local_docs_are_disabled_with_fail_closed_csp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    response = TestClient(app).get("/docs")
    assert response.status_code == 404
    assert response.headers["content-security-policy"] == (
        "default-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    )


def test_logout_requires_csrf_then_clears_session(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    _login(client, token)
    csrf = _csrf(client)

    denied = client.delete(
        "/api/v1/translation/session",
        headers={"Origin": ORIGIN},
    )
    cleared = client.delete(
        "/api/v1/translation/session",
        headers={"Origin": ORIGIN, "X-EDC-CSRF-Token": csrf},
    )

    assert denied.status_code == 403
    assert cleared.status_code == 200
    assert cleared.json() == {"status": "session_cleared"}
    assert client.get("/api/v1/translation/session").status_code == 401


def test_admin_pages_use_nonce_csp_and_standard_headers(
    protected_client: tuple[TestClient, str],
) -> None:
    client, token = protected_client
    login = client.get("/admin/login")
    _login(client, token)
    admin = client.get("/api/v1/translation/admin")

    for response in (login, admin):
        csp = response.headers["content-security-policy"]
        nonce_match = re.search(r"script-src 'nonce-([^']+)'", csp)
        assert nonce_match is not None
        nonce = nonce_match.group(1)
        assert f'<script nonce="{nonce}">' in response.text
        assert f'<style nonce="{nonce}">' in response.text
        assert "'unsafe-inline'" not in csp
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["cache-control"] == "no-store"


def test_helm_and_local_browser_evidence_preserve_claim_boundary() -> None:
    deployment = Path("helm/edc-translation/templates/deployment.yaml").read_text(
        encoding="utf-8"
    )
    production = Path("helm/edc-translation/values-production.yaml").read_text(
        encoding="utf-8"
    )
    assert "EDC_BROWSER_TRUSTED_ORIGINS" in deployment
    assert "EDC_DEPLOYMENT_ENV" in deployment
    assert "browserTrustedOrigins: https://edc-translation.example.com" in production
    evidence_path = Path("docs/evidence/v1-browser-security-local.json")
    if not evidence_path.exists():
        pytest.skip("revision-bound browser evidence has not been captured yet")
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))

    assert "local Chromium only" in evidence["scope"]
    assert re.fullmatch(r"[0-9a-f]{40}", evidence["capture_revision"])
    assert re.fullmatch(r"[0-9a-f]{40}", evidence["merge_base_revision"])
    ancestor = subprocess.run(
        [
            "git",
            "merge-base",
            "--is-ancestor",
            evidence["merge_base_revision"],
            "HEAD",
        ]
    )
    assert ancestor.returncode == 0
    assert evidence["source_hash_canonicalization"] == (
        "CRLF normalized to LF before SHA-256"
    )
    assert evidence["runtime"]["python"]
    assert evidence["runtime"]["playwright"]
    assert evidence["browser"]["version"]
    assert all(value is True for value in evidence["checks"].values())
    for path, expected_hash in evidence["source_files_sha256"].items():
        actual_hash = hashlib.sha256(
            Path(path).read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        assert actual_hash == expected_hash, path
        committed_source = subprocess.run(
            ["git", "show", f"HEAD:{path}"],
            check=True,
            capture_output=True,
        ).stdout
        canonical_source = committed_source.replace(b"\r\n", b"\n")
        assert hashlib.sha256(canonical_source).hexdigest() == expected_hash, path
    serialized = json.dumps(evidence).lower()
    assert "local-browser-smoke-secret" not in serialized
    assert "eyj" not in serialized
    assert "edc_session" not in serialized


def test_repo_runner_keeps_optional_browser_tooling_and_secrets_out_of_cli() -> None:
    runner = Path("scripts/run_browser_security_smoke.py").read_text(encoding="utf-8")
    smoke = Path("scripts/browser_security_smoke.py").read_text(encoding="utf-8")
    guide = Path("docs/browser-security-evidence.md").read_text(encoding="utf-8")
    project = Path("pyproject.toml").read_text(encoding="utf-8")

    assert "blocked_optional_browser_tooling" in runner
    assert "operator_approval_required" in runner
    assert "EDC_JWT_SECRET" in runner
    assert "--jwt-secret" not in runner
    assert "--jwt-secret" not in smoke
    assert "C:\\Users\\" not in guide
    # Playwright is allowed only as an optional [project.optional-dependencies].dev
    # package for local admin interaction tests; it must not be a core dependency.
    assert "playwright" not in Path("pyproject.toml").read_text(encoding="utf-8").split(
        "[project.optional-dependencies]", 1
    )[0].lower()
    assert "playwright>=" in project.lower()


def test_missing_chromium_unblock_ignores_existing_evidence(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    evidence = tmp_path / "stale-evidence.json"
    evidence.write_text('{"passed": true}\n', encoding="utf-8")
    monkeypatch.setattr(
        browser_runner,
        "_arguments",
        lambda: SimpleNamespace(port=8765, session_ttl=5, evidence=evidence),
    )
    monkeypatch.setattr(
        browser_runner.importlib.util,
        "find_spec",
        lambda _name: object(),
    )
    monkeypatch.setattr(browser_runner, "_chromium_preflight", lambda: False)

    assert browser_runner.main() == 2
    packet = json.loads(capsys.readouterr().out)
    assert packet["status"] == "blocked_optional_browser_tooling"
    assert packet["operator_approval_required"] is True
    assert "Chromium" in packet["reason"]
    assert evidence.read_text(encoding="utf-8") == '{"passed": true}\n'
