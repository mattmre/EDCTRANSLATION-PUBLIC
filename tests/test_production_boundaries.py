from __future__ import annotations

import importlib.metadata
import json
import time
from pathlib import Path
from typing import Any, NoReturn

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import edc_translation.api as api_module
from edc_translation.api import TextFileBatchLogSaveRequest, TextFileBatchRequest, app
from edc_translation.auth import disabled_auth_principal
from edc_translation.auth_middleware import PUBLIC_PATHS, SESSION_BOOTSTRAP_PATHS
from edc_translation.deployment_policy import (
    governance_runtime_contract,
    resolve_governance_backend,
    text_file_batch_runtime_contract,
)


ROOT = Path(__file__).resolve().parents[1]
HTTP_METHODS = frozenset(
    {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
)


@pytest.mark.parametrize("environment", ["local", "local-kind", "dev", "test"])
def test_local_governance_backend_allowed_for_non_durable_deployments(
    environment: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", environment)
    monkeypatch.setenv("EDC_TRANSLATION_GOVERNANCE_BACKEND", "local")
    monkeypatch.delenv("EDC_TRANSLATION_JOB_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)

    assert resolve_governance_backend() == "local"
    contract = governance_runtime_contract()
    assert contract["backend"] == "local"
    assert contract["durable"] is False
    assert contract["local_backend_allowed"] is True


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_explicit_local_governance_rejected_outside_local_dev_test(
    environment: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", environment)
    monkeypatch.setenv("EDC_TRANSLATION_GOVERNANCE_BACKEND", "local")
    monkeypatch.delenv("EDC_TRANSLATION_JOB_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)

    with pytest.raises(ValueError, match="only allowed in local/dev/test"):
        resolve_governance_backend()


@pytest.mark.parametrize(
    ("job_backend", "queue_backend"),
    [
        ("postgres", "local"),
        ("local", "postgres"),
        ("postgres", "kafka"),
        ("postgres", "postgres"),
    ],
)
def test_local_governance_rejected_with_durable_job_or_queue(
    job_backend: str,
    queue_backend: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.setenv("EDC_TRANSLATION_GOVERNANCE_BACKEND", "local")
    monkeypatch.setenv("EDC_TRANSLATION_JOB_BACKEND", job_backend)
    monkeypatch.setenv("EDC_TRANSLATION_QUEUE_BACKEND", queue_backend)

    with pytest.raises(ValueError, match="incompatible with durable"):
        resolve_governance_backend()


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_production_durable_requires_postgres_governance(
    environment: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", environment)
    monkeypatch.setenv("EDC_TRANSLATION_JOB_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_QUEUE_BACKEND", "kafka")
    monkeypatch.delenv("EDC_TRANSLATION_GOVERNANCE_BACKEND", raising=False)

    assert resolve_governance_backend() == "postgres"
    contract = governance_runtime_contract()
    assert contract["backend"] == "postgres"
    assert contract["durable"] is True
    assert contract["availability"] == "available_postgres_durable"


def test_readiness_reports_governance_runtime_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.delenv("EDC_TRANSLATION_GOVERNANCE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_JOB_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)

    contract = api_module.production_readiness_endpoint_contract()
    governance = contract["current_local_coverage"]["governance"]
    assert governance["backend"] == "local"
    assert governance["durable"] is False

    client = TestClient(app)
    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["capabilities"]["governance"]["backend"] == "local"
    summary = client.get("/api/v1/translation/openapi-summary")
    assert summary.status_code == 200
    assert summary.json()["capabilities"]["governance"]["durable"] is False


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_text_file_batch_submit_fails_before_local_mutation(
    environment: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", environment)

    def unexpected_call(*args: Any, **kwargs: Any) -> NoReturn:
        raise AssertionError("local batch path/thread/file implementation was reached")

    monkeypatch.setattr(api_module, "_confine_batch_path", unexpected_call)
    monkeypatch.setattr(api_module, "submit_text_file_batch_job", unexpected_call)
    output = tmp_path / "must-not-exist"

    with pytest.raises(HTTPException) as raised:
        api_module.submit_file_batch(
            TextFileBatchRequest(
                source_path=str(tmp_path / "missing-input"),
                output_dir=str(output),
                source_language="en",
                target_language="fr",
            ),
            principal=disabled_auth_principal(),
        )

    assert raised.value.status_code == 503
    detail = raised.value.detail
    assert isinstance(detail, dict)
    assert detail["code"] == "text_file_batch_unavailable"
    assert detail["deployment_environment"] == environment
    assert detail["backend"] == "process_local_filesystem_thread"
    assert detail["durable"] is False
    assert detail["retryable"] is False
    assert not output.exists()


@pytest.mark.parametrize(
    "invoke",
    [
        lambda principal: api_module.text_file_batch_jobs(principal=principal),
        lambda principal: api_module.text_file_batch_status(
            "tfjob_example", principal=principal
        ),
        lambda principal: api_module.text_file_batch_logs(
            "tfjob_example", principal=principal
        ),
        lambda principal: api_module.text_file_batch_log_text(
            "tfjob_example", principal=principal
        ),
        lambda principal: api_module.save_text_file_batch_log_endpoint(
            "tfjob_example",
            TextFileBatchLogSaveRequest(log_path="must-not-write.log"),
            principal=principal,
        ),
        lambda principal: api_module.text_file_batch_outputs(
            "tfjob_example", principal=principal
        ),
    ],
)
def test_text_file_batch_read_and_log_routes_fail_closed(
    invoke: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "production")

    with pytest.raises(HTTPException) as raised:
        invoke(disabled_auth_principal())

    assert raised.value.status_code == 503
    assert raised.value.detail["code"] == "text_file_batch_unavailable"


def test_text_file_batch_local_single_node_regression(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    source = tmp_path / "input"
    output = tmp_path / "output"
    source.mkdir()
    (source / "hello.txt").write_text("Hello.", encoding="utf-8")

    client = TestClient(app)
    response = client.post(
        "/api/v1/translation/files/batch",
        json={
            "source_path": str(source),
            "output_dir": str(output),
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert response.status_code == 202
    job_id = response.json()["job"]["job_id"]

    for _ in range(50):
        status = client.get(f"/api/v1/translation/files/batch/{job_id}")
        assert status.status_code == 200
        if status.json()["job"]["terminal"]:
            break
        time.sleep(0.02)
    else:
        raise AssertionError("local TextFileBatch did not finish")

    assert status.json()["job"]["status"] == "succeeded"
    assert (output / "hello.txt").read_text(encoding="utf-8") == "Hello. [en->fr]"
    contract = text_file_batch_runtime_contract()
    assert contract["availability"] == "available_single_node_local"
    assert contract["durable"] is False


def test_readiness_and_summary_report_batch_capability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "staging")
    contract = api_module.production_readiness_endpoint_contract()
    batch = contract["current_local_coverage"]["text_file_batch"]
    assert batch["available"] is False
    assert batch["availability"] == "unavailable_outside_local_dev_test"

    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    client = TestClient(app)
    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert (
        ready.json()["capabilities"]["text_file_batch"]["availability"]
        == "available_single_node_local"
    )
    summary = client.get("/api/v1/translation/openapi-summary")
    assert summary.status_code == 200
    assert summary.json()["capabilities"]["text_file_batch"]["durable"] is False


def test_glossary_approve_revoke_optional_expected_version_cas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    client = TestClient(app)
    glossary_id = "cas-glossary"

    created = client.post(
        "/api/v1/translation/glossaries",
        json={
            "glossary_id": glossary_id,
            "name": "CAS glossary",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"hello": "bonjour"},
            "approved": False,
        },
    )
    assert created.status_code == 200
    version = created.json()["glossary"]["record_version"]

    # Omitted body preserves existing clients.
    approved = client.post(f"/api/v1/translation/glossaries/{glossary_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["glossary"]["approved"] is True
    assert approved.json()["glossary"]["record_version"] == version + 1
    current_version = approved.json()["glossary"]["record_version"]

    stale = client.post(
        f"/api/v1/translation/glossaries/{glossary_id}/revoke",
        json={"expected_version": version},
    )
    assert stale.status_code == 409
    assert "expected version" in stale.json()["detail"]

    revoked = client.post(
        f"/api/v1/translation/glossaries/{glossary_id}/revoke",
        json={"expected_version": current_version},
    )
    assert revoked.status_code == 200
    assert revoked.json()["glossary"]["approved"] is False
    assert revoked.json()["glossary"]["record_version"] == current_version + 1


def test_checked_in_openapi_matches_routes_schemas_security_and_version() -> None:
    artifact = json.loads(
        (ROOT / "docs" / "api" / "openapi.json").read_text(encoding="utf-8")
    )
    generated = app.openapi()

    assert artifact == generated
    assert artifact["info"]["version"] == importlib.metadata.version("edc-translation")
    assert artifact["openapi"] == "3.1.0"
    assert {"bearerAuth", "sessionCookie"} <= set(
        artifact["components"]["securitySchemes"]
    )
    assert (
        "503"
        in artifact["paths"]["/api/v1/translation/files/batch"]["post"]["responses"]
    )

    for path, path_item in artifact["paths"].items():
        for method, operation in path_item.items():
            if method not in HTTP_METHODS:
                continue
            public = path in PUBLIC_PATHS or (
                path in SESSION_BOOTSTRAP_PATHS and method.upper() in {"POST", "DELETE"}
            )
            expected = [] if public else [{"bearerAuth": []}, {"sessionCookie": []}]
            assert operation["security"] == expected, f"{method.upper()} {path}"


def test_interactive_openapi_http_routes_remain_disabled() -> None:
    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None

    client = TestClient(app)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_operator_index_links_nonclaiming_runbooks_and_openapi() -> None:
    index = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    upgrade = (ROOT / "docs" / "runbooks" / "upgrade_rollback.md").read_text(
        encoding="utf-8"
    )
    incident = (ROOT / "docs" / "runbooks" / "incident_response.md").read_text(
        encoding="utf-8"
    )

    assert "runbooks/upgrade_rollback.md" in index
    assert "runbooks/incident_response.md" in index
    assert "api/openapi.json" in index
    assert "There is no automated schema downgrade" in upgrade
    assert "does not establish a live platform" in upgrade
    assert "must supply its own" in incident
    assert "not proof of a resolved staging/production incident" in incident
