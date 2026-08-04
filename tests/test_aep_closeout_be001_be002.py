"""AEP closeout: Critical BE001 certified stamp + BE002 tenant isolation."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from edc_translation.api import app
from edc_translation.auth import Principal, create_session_jwt, scopes_for_roles
from edc_translation.jobs import InMemoryTranslationJobRepository
from edc_translation.service import (
    get_translation_job_bundle,
    get_translation_job_status,
    list_review_decisions,
    list_translation_jobs,
    record_review_decision,
    submit_text_job,
)


def test_client_certified_true_does_not_stamp_bundle():
    repo = InMemoryTranslationJobRepository()
    job = submit_text_job(
        "Hello custody.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        certified=True,
        submitted_by="alice",
        repository=repo,
    )
    bundle = get_translation_job_bundle(job["job_id"], repository=repo)
    assert bundle["certified"] is False
    stored = repo.get(job["job_id"])
    assert stored.metadata.get("submitted_by") == "alice"


def test_certify_without_submitted_by_fails_closed():
    """With principal_subject, missing submitted_by cannot prove independence."""
    repo = InMemoryTranslationJobRepository()
    job = submit_text_job(
        "No submitter metadata.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        repository=repo,
    )
    # Ensure submitter identity is absent (fail-closed independence proof).
    repo.get(job["job_id"]).metadata.pop("submitted_by", None)

    with pytest.raises(ValueError, match="submitted_by"):
        record_review_decision(
            job["job_id"],
            decision="certified",
            reviewer="independent-reviewer",
            principal_subject="independent-reviewer",
            repository=repo,
        )
    assert get_translation_job_bundle(job["job_id"], repository=repo)["certified"] is False


def test_list_and_get_jobs_are_tenant_scoped():
    repo = InMemoryTranslationJobRepository()
    job_a = submit_text_job(
        "Tenant A text",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        repository=repo,
    )
    job_b = submit_text_job(
        "Tenant B text",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-b",
        repository=repo,
    )

    listed_a = list_translation_jobs(tenant_id="tenant-a", repository=repo)
    listed_b = list_translation_jobs(tenant_id="tenant-b", repository=repo)
    assert {j["job_id"] for j in listed_a} == {job_a["job_id"]}
    assert {j["job_id"] for j in listed_b} == {job_b["job_id"]}

    ok = get_translation_job_status(
        job_a["job_id"], tenant_id="tenant-a", repository=repo
    )
    assert ok["job_id"] == job_a["job_id"]

    with pytest.raises(KeyError):
        get_translation_job_status(
            job_a["job_id"], tenant_id="tenant-b", repository=repo
        )


def test_list_reviews_filtered_by_job_tenant():
    repo = InMemoryTranslationJobRepository()
    job_a = submit_text_job(
        "A",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        repository=repo,
    )
    job_b = submit_text_job(
        "B",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-b",
        repository=repo,
    )
    record_review_decision(
        job_a["job_id"],
        decision="needs_review",
        reviewer="r1",
        repository=repo,
    )
    record_review_decision(
        job_b["job_id"],
        decision="needs_review",
        reviewer="r2",
        repository=repo,
    )
    only_a = list_review_decisions(tenant_id="tenant-a", repository=repo)
    only_b = list_review_decisions(tenant_id="tenant-b", repository=repo)
    assert {r["job_id"] for r in only_a} == {job_a["job_id"]}
    assert {r["job_id"] for r in only_b} == {job_b["job_id"]}


def test_api_empty_job_id_path_does_not_masquerade_as_status():
    """List remains at GET /jobs; empty segment should not be treated as a job status."""
    client = TestClient(app)
    r = client.get("/api/v1/translation/jobs/")
    assert r.status_code == 200
    assert "jobs" in r.json()


def test_api_whitespace_job_id_returns_400():
    """Whitespace-only job_id must 400 on status/bundle/evidence (not 404 oracle)."""
    client = TestClient(app)
    for path in (
        "/api/v1/translation/jobs/%20",
        "/api/v1/translation/jobs/%20/bundle",
        "/api/v1/translation/jobs/%20/evidence",
    ):
        r = client.get(path)
        assert r.status_code == 400, path
        assert "job_id is required" in r.json()["detail"]


def _jwt_headers(tenant_id: str, secret: str, subject: str) -> dict[str, str]:
    roles = frozenset({"translator", "reviewer"})
    principal = Principal(
        subject=subject,
        tenant_id=tenant_id,
        roles=roles,
        scopes=scopes_for_roles(roles),
        auth_type="jwt",
    )
    token = create_session_jwt(principal, secret=secret, now=int(time.time()))
    return {
        "Authorization": f"Bearer {token}",
        "X-EDC-Tenant-ID": tenant_id,
    }


def test_http_dual_principal_job_isolation(monkeypatch):
    """BE002 AC3: two authenticated tenants cannot read each other's jobs."""
    secret = "aep-closeout-test-secret"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", secret)
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)

    client = TestClient(app)
    ha = _jwt_headers("tenant-a", secret, "user-a")
    hb = _jwt_headers("tenant-b", secret, "user-b")

    create_a = client.post(
        "/api/v1/translation/jobs/text",
        headers=ha,
        json={
            "text": "Hello from A",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-a",
        },
    )
    assert create_a.status_code == 202, create_a.text
    job_a = create_a.json()["job"]["job_id"]

    create_b = client.post(
        "/api/v1/translation/jobs/text",
        headers=hb,
        json={
            "text": "Hello from B",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-b",
        },
    )
    assert create_b.status_code == 202, create_b.text
    job_b = create_b.json()["job"]["job_id"]

    list_a = client.get("/api/v1/translation/jobs", headers=ha)
    assert list_a.status_code == 200
    ids_a = {j["job_id"] for j in list_a.json()["jobs"]}
    assert job_a in ids_a
    assert job_b not in ids_a

    # Cross-tenant get → 404 (not 403) to avoid oracle
    assert client.get(f"/api/v1/translation/jobs/{job_a}", headers=hb).status_code == 404
    assert (
        client.get(f"/api/v1/translation/jobs/{job_a}/bundle", headers=hb).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/translation/jobs/{job_a}/evidence", headers=hb).status_code
        == 404
    )

    # Own tenant still works
    assert client.get(f"/api/v1/translation/jobs/{job_a}", headers=ha).status_code == 200
    assert (
        client.get(f"/api/v1/translation/jobs/{job_a}/bundle", headers=ha).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/translation/jobs/{job_a}/evidence", headers=ha).status_code
        == 200
    )

    # Reviews list scoped
    rev_a = client.post(
        f"/api/v1/translation/jobs/{job_a}/reviews",
        headers=ha,
        json={"decision": "needs_review", "reviewer": "qa-a"},
    )
    assert rev_a.status_code == 200, rev_a.text
    rev_list_b = client.get("/api/v1/translation/reviews", headers=hb)
    assert rev_list_b.status_code == 200
    assert all(r["job_id"] != job_a for r in rev_list_b.json()["reviews"])
    rev_list_a = client.get("/api/v1/translation/reviews", headers=ha)
    assert any(r["job_id"] == job_a for r in rev_list_a.json()["reviews"])

    # Cross-tenant review write blocked
    cross = client.post(
        f"/api/v1/translation/jobs/{job_a}/reviews",
        headers=hb,
        json={"decision": "needs_review", "reviewer": "attacker"},
    )
    assert cross.status_code == 404


def test_http_dual_principal_batch_isolation(monkeypatch, tmp_path):
    """BE002 AC3 for batch: two JWT tenants cannot list/get each other's tfjob_*."""
    secret = "aep-closeout-batch-secret"
    root = tmp_path / "batch-root"
    src_a = root / "a" / "in"
    out_a = root / "a" / "out"
    src_b = root / "b" / "in"
    out_b = root / "b" / "out"
    for d in (src_a, out_a, src_b, out_b):
        d.mkdir(parents=True)
    (src_a / "hello.txt").write_text("Hello A\n", encoding="utf-8")
    (src_b / "hello.txt").write_text("Hello B\n", encoding="utf-8")

    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", secret)
    monkeypatch.setenv("EDC_TRANSLATION_BATCH_ROOT", str(root))
    monkeypatch.delenv("EDC_STATIC_API_TOKEN_HASH", raising=False)
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)

    client = TestClient(app)
    ha = _jwt_headers("tenant-a", secret, "batch-user-a")
    hb = _jwt_headers("tenant-b", secret, "batch-user-b")

    create_a = client.post(
        "/api/v1/translation/files/batch",
        headers=ha,
        json={
            "source_path": str(src_a),
            "output_dir": str(out_a),
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-a",
            "file_extensions": [".txt"],
            "recursive": False,
            "run_async": True,
        },
    )
    assert create_a.status_code == 202, create_a.text
    batch_a = create_a.json()["job"]["job_id"]
    assert batch_a.startswith("tfjob_")

    create_b = client.post(
        "/api/v1/translation/files/batch",
        headers=hb,
        json={
            "source_path": str(src_b),
            "output_dir": str(out_b),
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-b",
            "file_extensions": [".txt"],
            "recursive": False,
            "run_async": True,
        },
    )
    assert create_b.status_code == 202, create_b.text
    batch_b = create_b.json()["job"]["job_id"]

    list_a = client.get("/api/v1/translation/files/batch", headers=ha)
    assert list_a.status_code == 200, list_a.text
    ids_a = {j["job_id"] for j in list_a.json()["jobs"]}
    assert batch_a in ids_a
    assert batch_b not in ids_a

    list_b = client.get("/api/v1/translation/files/batch", headers=hb)
    assert list_b.status_code == 200
    ids_b = {j["job_id"] for j in list_b.json()["jobs"]}
    assert batch_b in ids_b
    assert batch_a not in ids_b

    # Cross-tenant get → 404
    assert (
        client.get(f"/api/v1/translation/files/batch/{batch_a}", headers=hb).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/translation/files/batch/{batch_a}/logs", headers=hb
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/translation/files/batch/{batch_a}/outputs", headers=hb
        ).status_code
        == 404
    )

    # Own tenant get works
    assert (
        client.get(f"/api/v1/translation/files/batch/{batch_a}", headers=ha).status_code
        == 200
    )
