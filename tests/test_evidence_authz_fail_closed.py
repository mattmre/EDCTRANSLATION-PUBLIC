"""Evidence/custody authorization fail-closed paths.

These tests hard-require HTTP 403 when the principal lacks evidence:read.
They must not pass on 404/422 — scope is checked before job/body validation.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from edc_translation.api import app
from edc_translation.auth import Principal
from edc_translation.auth_middleware import current_principal


def _principal_without_evidence_read(*, subject: str = "user-a") -> Principal:
    return Principal(
        subject=subject,
        tenant_id="tenant-a",
        scopes=frozenset({"translation:read", "translation:submit"}),
        auth_type="static",
    )


def test_evidence_endpoint_requires_evidence_read_scope() -> None:
    principal = _principal_without_evidence_read(subject="user-a")
    app.dependency_overrides[current_principal] = lambda: principal
    client = TestClient(app)
    try:
        # Missing job must still 403 on scope — not 404 — when evidence:read is absent.
        response = client.get("/api/v1/translation/jobs/trjob_missing/evidence")
        assert response.status_code == 403, response.text
        detail = response.json().get("detail", "")
        assert "evidence:read" in str(detail)
    finally:
        app.dependency_overrides.pop(current_principal, None)


def test_custody_validate_requires_evidence_read_scope() -> None:
    principal = _principal_without_evidence_read(subject="user-b")
    app.dependency_overrides[current_principal] = lambda: principal
    client = TestClient(app)
    try:
        # Body is intentionally incomplete: scope gate must fire before 422.
        response = client.post(
            "/api/v1/translation/custody/validate",
            json={"schema_version": "translation-bundle-v1"},
        )
        assert response.status_code == 403, response.text
        detail = response.json().get("detail", "")
        assert "evidence:read" in str(detail)
    finally:
        app.dependency_overrides.pop(current_principal, None)


def test_evidence_endpoint_allows_evidence_read_scope() -> None:
    principal = Principal(
        subject="user-c",
        tenant_id="tenant-a",
        scopes=frozenset({"evidence:read"}),
        auth_type="static",
    )
    app.dependency_overrides[current_principal] = lambda: principal
    client = TestClient(app)
    try:
        # With scope present, missing job is 404 (not 403).
        response = client.get("/api/v1/translation/jobs/trjob_missing/evidence")
        assert response.status_code == 404, response.text
    finally:
        app.dependency_overrides.pop(current_principal, None)
