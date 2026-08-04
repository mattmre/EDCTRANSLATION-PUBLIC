from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

import edc_translation.api as api_module
from edc_translation.api import app
from edc_translation.jobs import IdempotencyConflictError

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "edc_contracts"


def test_health_endpoint():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_text_job_submit_forwards_normalized_idempotency_key(monkeypatch):
    captured: dict[str, Any] = {}

    def fake_submit(text: str, **kwargs: Any) -> dict[str, Any]:
        captured.update({"text": text, **kwargs})
        return {"job_id": "trjob_idem_test", "status": "queued"}

    monkeypatch.setattr(api_module, "submit_text_job", fake_submit)
    response = TestClient(app).post(
        "/api/v1/translation/jobs/text",
        json={
            "text": "Local idempotency",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "idempotency_key": "  request-7  ",
        },
    )

    assert response.status_code == 202
    assert captured["idempotency_key"] == "request-7"
    assert "request-7" not in repr(
        api_module.TranslateTextRequest(
            text="Local idempotency",
            source_language="en",
            target_language="fr",
            idempotency_key="request-7",
        )
    )


def test_text_job_submit_never_exposes_caller_idempotency_key() -> None:
    caller_key = "caller-secret-idempotency-value"

    response = TestClient(app).post(
        "/api/v1/translation/jobs/text",
        json={
            "text": "Local idempotency response redaction",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "idempotency_key": caller_key,
        },
    )

    assert response.status_code == 202
    assert caller_key not in response.text
    assert "idempotency_key" not in response.json()["job"]["metadata"]


def test_text_job_idempotency_conflict_is_deterministic_http_409(
    monkeypatch,
) -> None:
    caller_key = "caller-secret-conflict-value"

    def conflict(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise IdempotencyConflictError()

    monkeypatch.setattr(api_module, "submit_text_job", conflict)
    response = TestClient(app).post(
        "/api/v1/translation/jobs/text",
        json={
            "text": "Conflicting request",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "idempotency_key": caller_key,
        },
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": {
            "code": "idempotency_key_conflict",
            "message": "idempotency key is already bound to a different request",
        }
    }
    assert caller_key not in response.text


def test_local_text_job_idempotency_key_returns_same_job_id_and_409_on_conflict() -> None:
    """End-to-end local default path (no monkeypatch of submit)."""

    client = TestClient(app)
    caller_key = f"e2e-local-idem-{time.time_ns()}"
    body = {
        "text": "Local process-local idempotency",
        "source_language": "en",
        "target_language": "fr",
        "provider_id": "deterministic_ci",
        "idempotency_key": caller_key,
    }
    first = client.post("/api/v1/translation/jobs/text", json=body)
    second = client.post("/api/v1/translation/jobs/text", json=body)
    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["job"]["job_id"] == second.json()["job"]["job_id"]
    assert caller_key not in first.text
    assert caller_key not in second.text

    conflict = client.post(
        "/api/v1/translation/jobs/text",
        json={
            **body,
            "target_language": "de",
        },
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "idempotency_key_conflict"
    assert caller_key not in conflict.text


def test_submit_rate_limit_rejects_jobs_text_before_service(monkeypatch) -> None:
    """Per-principal submit limiter returns 429 with Retry-After before work."""

    limiter = api_module._SUBMIT_RATE_LIMITER
    limiter.reset()
    # Disabled-auth principal source: tenant:subject (no token_id).
    source = "standalone:local-dev-disabled-auth"
    for _ in range(limiter.per_source):
        assert limiter.try_acquire(source) is True
        limiter.release()

    service_called = False

    def fail_if_called(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        nonlocal service_called
        service_called = True
        raise AssertionError("submit must not run after rate limit")

    monkeypatch.setattr(api_module, "submit_text_job", fail_if_called)
    try:
        response = TestClient(app).post(
            "/api/v1/translation/jobs/text",
            json={
                "text": "rate limited",
                "source_language": "en",
                "target_language": "fr",
                "provider_id": "deterministic_ci",
            },
        )
    finally:
        limiter.reset()

    assert response.status_code == 429
    assert response.headers["retry-after"] == str(api_module.SUBMIT_RATE_WINDOW_SECONDS)
    body = response.json()
    assert body["detail"]["code"] == "submit_rate_limited"
    assert "Retry after" in body["detail"]["message"]
    assert service_called is False


def test_submit_rate_limit_is_per_principal_source(monkeypatch) -> None:
    """A saturated principal does not block a different tenant/subject key."""

    limiter = api_module._SUBMIT_RATE_LIMITER
    limiter.reset()
    saturated = "standalone:local-dev-disabled-auth"
    for _ in range(limiter.per_source):
        assert limiter.try_acquire(saturated) is True
        limiter.release()

    captured: dict[str, Any] = {}

    def fake_submit(text: str, **kwargs: Any) -> dict[str, Any]:
        captured.update({"text": text, **kwargs})
        return {"job_id": "trjob_rate_other_tenant", "status": "queued"}

    monkeypatch.setattr(api_module, "submit_text_job", fake_submit)
    try:
        # Different tenant → different limiter source under disabled auth.
        # Body tenant_id is required: TranslateTextRequest defaults tenant_id
        # to "standalone", which would re-bind via bind_request_tenant.
        response = TestClient(app).post(
            "/api/v1/translation/jobs/text",
            json={
                "text": "other tenant",
                "source_language": "en",
                "target_language": "fr",
                "provider_id": "deterministic_ci",
                "tenant_id": "tenant-b",
            },
            headers={"X-EDC-Tenant-ID": "tenant-b"},
        )
    finally:
        limiter.reset()

    assert response.status_code == 202
    assert captured["text"] == "other tenant"
    assert captured["tenant_id"] == "tenant-b"


def test_healthz_and_readyz_aliases_are_public(monkeypatch):
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "test-secret-for-readyz-public")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "local")
    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_DSN", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_QUEUE_BACKEND", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", raising=False)
    client = TestClient(app)

    health_response = client.get("/healthz")
    ready_response = client.get("/readyz")

    assert health_response.status_code == 200
    assert health_response.json()["status"] == "healthy"
    # Public means no 401; complete configured identity remains required for 200.
    assert ready_response.status_code == 200
    assert ready_response.json()["readiness"] == "ready"


def test_engine_list_endpoint():
    client = TestClient(app)
    response = client.get("/api/v1/translation/engines")
    assert response.status_code == 200
    ids = {engine["id"] for engine in response.json()["engines"]}
    assert "deterministic_ci" in ids


def test_language_catalog_endpoint_exposes_broad_provider_capabilities():
    client = TestClient(app)
    response = client.get("/api/v1/translation/languages")

    assert response.status_code == 200
    payload = response.json()
    codes = {language["code"] for language in payload["languages"]}
    assert {"auto", "en", "fr", "eng_Latn", "fra_Latn", "zho_Hans"}.issubset(
        codes
    )
    assert {"ace_Arab", "wol_Latn", "yor_Latn", "zul_Latn"}.issubset(codes)
    assert payload["language_count"] >= 300
    assert payload["free_form_supported"] is True
    assert payload["catalogs"]["flores_200"]["language_count"] >= 200
    assert payload["provider_capabilities"]["fasttext_lid"]["language_count"] == 176
    assert payload["provider_capabilities"]["nllb_200"]["language_count"] == 200
    assert payload["provider_capabilities"]["madlad_400"]["language_count"] == 419
    matrices = payload["provider_language_matrices"]
    assert matrices["passthrough"]["target_strategy"] == "same_as_source"
    assert "est_Latn" in matrices["local_ct2_nllb"]["source_codes"]
    assert "eng_Latn" in matrices["local_ct2_nllb"]["target_codes"]
    assert matrices["local_ct2_opus"]["matrix_type"] == "configured_model_specific"
    assert "est_Latn" in payload["equivalent_codes"]["et"]


def test_language_catalog_endpoint_can_expose_configured_opus_pairs(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv(
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        str(tmp_path / "opus-et-en"),
    )
    client = TestClient(app)
    response = client.get("/api/v1/translation/languages")

    assert response.status_code == 200
    matrix = response.json()["provider_language_matrices"]["local_ct2_opus"]
    assert matrix["known_matrix"] is True
    assert matrix["pairs"] == {"et": ["en"]}


def test_engine_list_endpoint_can_include_routing_diagnostics():
    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/engines",
        params={
            "include_routing_diagnostics": "true",
            "source_language": "en",
            "target_language": "fr",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["routing_diagnostics"]["provider_id"] == "auto"
    assert "auto_routing" in payload["engines"][0]


def test_routing_diagnostics_endpoint():
    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/routing/diagnostics",
        params={
            "source_language": "en",
            "target_language": "fr",
        },
    )

    assert response.status_code == 200
    diagnostics = response.json()["routing_diagnostics"]
    assert diagnostics["provider_id"] == "auto"
    assert diagnostics["source_language"] == "en"
    assert diagnostics["target_language"] == "fr"


def test_auto_route_readiness_endpoint_ready_for_same_language(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)

    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/readiness/auto-route",
        params={
            "source_language": "en",
            "target_language": "en",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["routing_diagnostics"]["selected_provider_id"] == "passthrough"


def test_auto_route_readiness_endpoint_reports_unavailable(monkeypatch):
    for env in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(env, raising=False)

    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/readiness/auto-route",
        params={
            "source_language": "en",
            "target_language": "fr",
        },
    )

    assert response.status_code == 503
    error = response.json()["detail"]["error"]
    assert error["code"] == "auto_route_unavailable"
    assert error["routing_diagnostics"]["selected_provider_id"] is None


def test_translate_bundle_endpoint():
    client = TestClient(app)
    document_bundle = json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    response = client.post(
        "/api/v1/translation/bundles",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "provider_id": "stub",
        },
    )
    assert response.status_code == 200
    bundle = response.json()["translation_bundle"]
    assert bundle["schema_version"] == "translation-bundle-v1"
    assert bundle["engine_provider"]["id"] == "stub"


def test_translate_bundle_endpoint_accepts_auto_provider_for_same_language():
    client = TestClient(app)
    document_bundle = json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    response = client.post(
        "/api/v1/translation/bundles",
        json={
            "document_bundle": document_bundle,
            "target_language": "en",
            "provider_id": "auto",
        },
    )

    assert response.status_code == 200
    bundle = response.json()["translation_bundle"]
    assert bundle["engine_provider"]["id"] == "passthrough"


def test_translate_bundle_unknown_provider_is_400_not_500():
    """Unknown provider must be client 400, not uncaught KeyError → 500.

    C10 ERROR-API-UNKNOWN-PROVIDER-KEYERROR-500 closeout.
    """

    client = TestClient(app, raise_server_exceptions=False)
    document_bundle = json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    response = client.post(
        "/api/v1/translation/bundles",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "provider_id": "no_such_engine",
        },
    )
    assert response.status_code == 400
    detail = str(response.json().get("detail", ""))
    assert "unknown translation provider" in detail


def test_tenant_policy_rejects_non_string_default_provider_with_400():
    """Gov string fields reject type confusion with HTTP 400 (not store+500)."""

    client = TestClient(app, raise_server_exceptions=False)
    response = client.put(
        "/api/v1/translation/tenant-policy/standalone",
        json={"default_provider_id": ["evil"]},
    )
    assert response.status_code == 400
    assert "default_provider_id must be a string" in str(response.json().get("detail", ""))

    response = client.put(
        "/api/v1/translation/tenant-policy/standalone",
        json={"retention_policy": {"x": 1}},
    )
    assert response.status_code == 400
    assert "retention_policy must be a string" in str(response.json().get("detail", ""))


def test_translate_bundle_endpoint_reports_auto_route_failure(monkeypatch):
    for env in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(env, raising=False)

    client = TestClient(app)
    document_bundle = json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    response = client.post(
        "/api/v1/translation/bundles",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "provider_id": "auto",
        },
    )

    assert response.status_code == 409
    error = response.json()["detail"]["error"]
    diagnostics = error["routing_diagnostics"]
    assert error["code"] == "auto_route_unavailable"
    assert "No auto-routeable translation engine" in error["message"]
    assert diagnostics["provider_id"] == "auto"
    assert diagnostics["source_language"] == "en"
    assert diagnostics["target_language"] == "fr"
    assert diagnostics["selected_provider_id"] is None
    assert any(
        candidate["reason"] == "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR is unset"
        for candidate in diagnostics["candidates"]
    )


def test_translation_job_submit_status_and_bundle_endpoints():
    client = TestClient(app)
    document_bundle = json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )

    submit = client.post(
        "/api/v1/translation/jobs",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )

    assert submit.status_code == 202
    job = submit.json()["job"]
    assert job["status"] == "succeeded"
    assert job["translation_bundle_available"] is True

    status = client.get(f"/api/v1/translation/jobs/{job['job_id']}")
    assert status.status_code == 200
    assert status.json()["job"]["status"] == "succeeded"

    bundle_response = client.get(f"/api/v1/translation/jobs/{job['job_id']}/bundle")
    assert bundle_response.status_code == 200
    bundle = bundle_response.json()["translation_bundle"]
    assert bundle["schema_version"] == "translation-bundle-v1"
    assert bundle["engine_provider"]["id"] == "deterministic_ci"


def test_translation_job_endpoints_report_missing_job():
    client = TestClient(app)

    status = client.get("/api/v1/translation/jobs/trjob_missing")
    bundle = client.get("/api/v1/translation/jobs/trjob_missing/bundle")

    assert status.status_code == 404
    assert bundle.status_code == 404


def test_text_file_batch_api_returns_json_job_logs_and_outputs(tmp_path: Path):
    source = tmp_path / "input"
    output = tmp_path / "output"
    source.mkdir()
    (source / "utf8.txt").write_text("Hello.", encoding="utf-8")
    (source / "utf16.txt").write_text("World.", encoding="utf-16")
    (source / "ansi.txt").write_bytes("Café.".encode("cp1252"))
    client = TestClient(app)

    submit = client.post(
        "/api/v1/translation/files/batch",
        json={
            "source_path": str(source),
            "output_dir": str(output),
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "input_encoding": "auto",
            "output_encoding": "utf-8",
            "file_extensions": [".txt"],
        },
    )
    assert submit.status_code == 202
    job_id = submit.json()["job"]["job_id"]

    status_payload = _wait_for_batch(client, job_id)
    logs = client.get(f"/api/v1/translation/files/batch/{job_id}/logs")
    log_text = client.get(f"/api/v1/translation/files/batch/{job_id}/logs/text")
    save_log = client.post(
        f"/api/v1/translation/files/batch/{job_id}/logs/save",
        json={"log_path": str(output / "saved.log")},
    )
    outputs = client.get(f"/api/v1/translation/files/batch/{job_id}/outputs")

    assert status_payload["status"] == "succeeded"
    assert status_payload["total_files"] == 3
    assert logs.status_code == 200
    assert any("Converted file" in entry["message"] for entry in logs.json()["logs"])
    assert log_text.status_code == 200
    assert "Converted file" in log_text.text
    assert save_log.status_code == 200
    assert Path(save_log.json()["log"]["log_path"]).is_file()
    assert outputs.status_code == 200
    assert len(outputs.json()["files"]) == 3
    assert (output / "utf8.txt").read_text(encoding="utf-8") == "Hello. [en->fr]"
    assert (output / "utf16.txt.translation-bundle.json").is_file()


def test_text_file_batch_api_reports_missing_job():
    client = TestClient(app)

    status = client.get("/api/v1/translation/files/batch/tfjob_missing")
    logs = client.get("/api/v1/translation/files/batch/tfjob_missing/logs")
    outputs = client.get("/api/v1/translation/files/batch/tfjob_missing/outputs")

    assert status.status_code == 404
    assert logs.status_code == 404
    assert outputs.status_code == 404


def test_live_smoke_endpoint_reports_disabled_gate(monkeypatch):
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_LLM_BASE_URL", "http://127.0.0.1:1234")
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS", "local-model")
    monkeypatch.delenv("EDC_TRANSLATION_LIVE_SMOKE", raising=False)

    client = TestClient(app)
    response = client.post(
        "/api/v1/translation/live-smoke",
        json={"provider_id": "local_openai_compat"},
    )

    assert response.status_code == 200
    smoke = response.json()["smoke"]
    assert smoke["configured"] is True
    assert smoke["attempted"] is False
    assert smoke["success"] is False


def test_local_model_ranking_endpoint_reports_empty_when_unconfigured(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_LLM_BASE_URL", raising=False)

    client = TestClient(app)
    response = client.get("/api/v1/translation/local-model-ranking")

    assert response.status_code == 200
    assert response.json()["models"] == []


def test_env_discovery_endpoint_reports_names_without_values(tmp_path: Path, monkeypatch):
    (tmp_path / ".env").write_text(
        "OPENROUTER_API_KEY=secret\nEDC_TRANSLATION_LIVE_SMOKE=1\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(tmp_path))

    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/env-discovery",
        params={"root": str(tmp_path)},
    )
    rendered = response.text
    body = response.json()

    assert response.status_code == 200
    assert body["configured"] is True
    assert body["allowed"] is True
    assert body["env_files"][0]["variables"] == [
        "EDC_TRANSLATION_LIVE_SMOKE",
        "OPENROUTER_API_KEY",
    ]
    assert "secret" not in rendered


def test_env_discovery_endpoint_denies_root_outside_allowlist(tmp_path: Path, monkeypatch):
    (tmp_path / ".env").write_text(
        "OPENROUTER_API_KEY=secret\n",
        encoding="utf-8",
    )
    # Allowlist configured to a different path → deny requested root with 403.
    other = tmp_path / "allowed-only"
    other.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(other))

    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/env-discovery",
        params={"root": str(tmp_path)},
    )

    assert response.status_code == 403
    assert "allowlist" in str(response.json()["detail"]).lower()


def test_env_discovery_unconfigured_allowlist_is_not_success_empty(
    tmp_path: Path, monkeypatch
):
    """FE005 AC1: unconfigured must not look like zero files under a working tool."""
    monkeypatch.delenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", raising=False)
    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/env-discovery",
        params={"root": str(tmp_path)},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["allowed"] is False
    assert body["env_files"] == []
    assert "EDC_TRANSLATION_ENV_DISCOVERY_ROOTS" in body.get("reason", "")


def test_env_discovery_configured_empty_root_is_allowed_with_zero_files(
    tmp_path: Path, monkeypatch
):
    """Configured + allowed + no .env files is distinguishable from unconfigured."""
    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(tmp_path))
    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/env-discovery",
        params={"root": str(tmp_path)},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True
    assert body["allowed"] is True
    assert body["env_files"] == []


def test_text_file_batch_rejects_path_outside_batch_root(tmp_path: Path, monkeypatch):
    root = tmp_path / "allowed"
    root.mkdir()
    (root / "in.txt").write_text("Hello.", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_BATCH_ROOT", str(root))

    client = TestClient(app)
    response = client.post(
        "/api/v1/translation/files/batch",
        json={
            "source_path": str(outside),
            "output_dir": str(root / "out"),
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "file_extensions": [".txt"],
        },
    )

    assert response.status_code == 400
    assert "EDC_TRANSLATION_BATCH_ROOT" in response.json()["detail"]


def test_bhs_evidence_status_endpoint_blocks_without_production_artifacts(monkeypatch):
    for name in (
        "TRANSLATION_CLOUD_RESIDENCY_EVIDENCE",
        "TRANSLATION_CT2_MODEL_DIR",
        "KUBECONFIG",
        "TRANSLATION_TSA_URL",
        "PLUGIN_SANDBOX_RUNTIME_PROOF",
    ):
        monkeypatch.delenv(name, raising=False)

    client = TestClient(app)
    response = client.get("/api/v1/translation/bhs/evidence-status")

    assert response.status_code == 200
    payload = response.json()["bhs"]
    assert payload["production_live"]["status"] == "blocked"
    assert "TRANSLATION_TSA_URL" in payload["production_live"]["missing"]


def test_admin_page_loads():
    client = TestClient(app)
    response = client.get("/api/v1/translation/admin")
    assert response.status_code == 200
    assert "EDC_TRANSLATION" in response.text
    assert "Batch Text Files" in response.text
    assert "/api/v1/translation/files/batch" in response.text
    assert "Full Log" in response.text
    assert 'name="source_language" data-language-role="source"' in response.text
    assert 'name="target_language" data-language-role="target"' in response.text
    assert 'data-default="en"' in response.text
    assert "targetLanguagesForProviderSource" in response.text
    assert "providerLanguageMatrices" in response.text
    assert "local_ct2_nllb" in response.text
    assert "/api/v1/translation/languages" in response.text
    assert (
        "True writes the translated text plus a per-file TranslationBundle v1 "
        "JSON sidecar"
        in response.text
    )
    assert "Source language for the input. Auto detects each file" in response.text
    assert "Encoding for translated text outputs" in response.text


def test_openapi_summary_lists_route_endpoints():
    client = TestClient(app)
    response = client.get("/api/v1/translation/openapi-summary")

    assert response.status_code == 200
    endpoints = set(response.json()["endpoints"])
    assert "/api/v1/translation/routing/diagnostics" in endpoints
    assert "/api/v1/translation/languages" in endpoints
    assert "/api/v1/translation/readiness/auto-route" in endpoints
    assert "/api/v1/translation/jobs" in endpoints
    assert "/api/v1/translation/files/batch" in endpoints
    assert "/api/v1/translation/files/batch/{job_id}/logs" in endpoints
    assert "/api/v1/translation/files/batch/{job_id}/logs/text" in endpoints
    assert "/api/v1/translation/files/batch/{job_id}/logs/save" in endpoints
    assert "/api/v1/translation/live-smoke" in endpoints
    assert "/api/v1/translation/bhs/evidence-status" in endpoints


def _wait_for_batch(client: TestClient, job_id: str) -> dict[str, object]:
    for _ in range(50):
        response = client.get(f"/api/v1/translation/files/batch/{job_id}")
        assert response.status_code == 200
        job = response.json()["job"]
        if job["terminal"]:
            return job
        time.sleep(0.05)
    raise AssertionError(f"Batch job did not finish: {job_id}")


def test_missing_translation_job_returns_structured_error_detail():
    response = TestClient(app).get("/api/v1/translation/jobs/does-not-exist-xyz")
    assert response.status_code == 404
    detail = response.json()["detail"]
    assert detail["code"] == "translation_job_not_found"
    assert detail["message"] == "translation job not found"
    assert detail["retryable"] is False
    assert detail["job_id"] == "does-not-exist-xyz"
    assert "correlation_id" in detail
    assert "suggested_action" in detail
