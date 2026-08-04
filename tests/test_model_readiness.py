from __future__ import annotations

import json
from hashlib import sha256
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request

import pytest
from fastapi.testclient import TestClient

import edc_translation.readiness as readiness
from edc_translation.api import app, evaluate_readyz_dependencies
from edc_translation.http_json import JsonHttpClient, JsonHttpError
from edc_translation.llm_live import LIVE_SMOKE_ENV
from edc_translation.readiness import (
    model_runtime_probes,
    probe_gpu_requirement,
    probe_local_provider,
    probe_model_requirements,
)


class _ProviderResponse:
    def __init__(self, model_ids: list[str]) -> None:
        self.payload = json.dumps({"data": [{"id": item} for item in model_ids]})

    def __enter__(self) -> _ProviderResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self.payload.encode("utf-8")[:size]


def _runtime_model(path: Path) -> None:
    path.mkdir(parents=True)
    model_bytes = b"runtime-shape-only"
    (path / "model.bin").write_bytes(model_bytes)
    for name in ("config.json", "source.spm", "target.spm"):
        (path / name).write_bytes(b"runtime-shape-only")
    provenance = {
        "slsa_provenance_uri": "https://models.example/slsa.jsonl",
        "intoto_attestation_sha256": "a" * 64,
        "sbom_sha256": "b" * 64,
        "weights_sha256": sha256(model_bytes).hexdigest(),
        "license": "CC-BY-4.0",
        "runtime_version": "4.5.0",
    }
    (path / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")


def _trust_runtime_model(
    monkeypatch, cache: Path, model: Path
) -> dict[str, str]:
    files = {
        path.name: sha256(path.read_bytes()).hexdigest()
        for path in model.iterdir()
        if path.is_file()
    }
    provenance = json.loads((model / "provenance.json").read_text(encoding="utf-8"))
    manifest = cache / "trust-manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "models": {
                    "local_ct2_opus": {
                        "files": files,
                        "provenance_sha256": files["provenance.json"],
                        "weights_sha256": provenance["weights_sha256"],
                        "license": provenance["license"],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    trust_env = {
        "EDC_TRANSLATION_MODEL_TRUST_MANIFEST": str(manifest),
        "EDC_TRANSLATION_MODEL_TRUST_MANIFEST_SHA256": sha256(
            manifest.read_bytes()
        ).hexdigest(),
    }
    for name, value in trust_env.items():
        monkeypatch.setenv(name, value)
    return trust_env


def _request_url(value: object) -> str:
    return value.full_url if isinstance(value, Request) else str(value)


def test_unconfigured_model_runtime_dependencies_are_not_required():
    probes = model_runtime_probes({})

    assert probes["model_cache"]["detail"] == "not_configured"
    assert probes["gpu_runtime"]["detail"] == "not_required"
    assert probes["local_provider"]["detail"] == "not_configured"
    assert all(probe["required"] is False for probe in probes.values())
    assert all(probe["ok"] is True for probe in probes.values())


def test_configured_missing_model_directory_fails_readyz(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(tmp_path / "missing")
    )

    response = TestClient(app).get("/readyz")
    ready, dependencies = evaluate_readyz_dependencies()

    assert response.status_code == 503
    assert ready is False
    assert response.json()["detail"]["checks"]["model_cache"] == "unavailable"
    probe = dependencies["probes"]["model_cache"]
    assert probe["required"] is True
    assert probe["configured"] is True
    assert probe["ok"] is False
    assert "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR_unavailable" in probe["detail"]


def test_configured_cache_and_runtime_model_are_available(monkeypatch, tmp_path):
    cache = tmp_path / "models"
    model = cache / "opus"
    _runtime_model(model)
    _trust_runtime_model(monkeypatch, cache, model)
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_REQUIRED", "true")
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(model))
    monkeypatch.setattr(readiness, "_DEFAULT_CT2_IMPORT_ERRORS", ())

    ready, dependencies = evaluate_readyz_dependencies()

    assert ready is True
    probe = dependencies["probes"]["model_cache"]
    assert probe["ok"] is True
    assert probe["configured_model_count"] == 1
    assert probe["detail"] == "configured_paths_available"


@pytest.mark.parametrize("mutation", ["missing_provenance", "tampered_weights", "wrong_license"])
def test_ct2_readiness_reuses_strict_runtime_bundle_validation(
    mutation, monkeypatch, tmp_path
):
    cache = tmp_path / "models"
    model = cache / "opus"
    _runtime_model(model)
    trust_env = _trust_runtime_model(monkeypatch, cache, model)
    if mutation == "missing_provenance":
        (model / "provenance.json").unlink()
    elif mutation == "tampered_weights":
        (model / "model.bin").write_bytes(b"tampered")
    else:
        payload = json.loads((model / "provenance.json").read_text(encoding="utf-8"))
        payload["license"] = "LicenseRef-Unknown"
        (model / "provenance.json").write_text(json.dumps(payload), encoding="utf-8")

    probe = probe_model_requirements(
        {
            "EDC_TRANSLATION_MODEL_CACHE_DIR": str(cache),
            "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR": str(model),
            **trust_env,
        },
        module_importer=lambda _name: object(),
    )

    assert probe["ok"] is False
    assert "model_bundle_invalid" in probe["detail"]


def test_ct2_readiness_uses_only_supplied_environment(monkeypatch, tmp_path):
    cache = tmp_path / "models"
    model = cache / "opus"
    _runtime_model(model)
    trust_env = _trust_runtime_model(monkeypatch, cache, model)
    for name in trust_env:
        monkeypatch.delenv(name)

    probe = probe_model_requirements(
        {
            "EDC_TRANSLATION_MODEL_CACHE_DIR": str(cache),
            "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR": str(model),
            **trust_env,
        },
        module_importer=lambda _name: object(),
    )

    assert probe["ok"] is True
    assert probe["detail"] == "configured_paths_available"


def test_ct2_model_requires_complete_readable_runtime_and_dependencies(tmp_path):
    cache = tmp_path / "models"
    model = cache / "opus"
    _runtime_model(model)
    (model / "target.spm").unlink()

    probe = probe_model_requirements(
        {
            "EDC_TRANSLATION_MODEL_CACHE_DIR": str(cache),
            "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR": str(model),
        },
        module_importer=lambda _name: object(),
    )

    assert probe["ok"] is False
    assert "target.spm" in probe["detail"]


def test_ct2_model_requires_cache_containment_and_importable_modules(tmp_path):
    model = tmp_path / "opus"
    _runtime_model(model)

    def missing_sentencepiece(name: str) -> object:
        if name == "sentencepiece":
            raise ImportError(name)
        return object()

    probe = probe_model_requirements(
        {"EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR": str(model)},
        module_importer=missing_sentencepiece,
    )

    assert probe["ok"] is False
    assert "model_cache_required" in probe["detail"]
    assert "sentencepiece_unavailable" in probe["detail"]


def test_model_outside_required_cache_is_rejected(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    model = tmp_path / "other" / "opus"
    _runtime_model(model)

    probes = model_runtime_probes(
        {
            "EDC_TRANSLATION_MODEL_CACHE_REQUIRED": "true",
            "EDC_TRANSLATION_MODEL_CACHE_DIR": str(cache),
            "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR": str(model),
        }
    )

    assert probes["model_cache"]["ok"] is False
    assert "outside_model_cache" in probes["model_cache"]["detail"]


def test_runtime_file_symlink_outside_cache_is_rejected(tmp_path):
    cache = tmp_path / "cache"
    model = cache / "opus"
    _runtime_model(model)
    outside = tmp_path / "outside-model.bin"
    outside.write_bytes(b"outside")
    (model / "model.bin").unlink()
    try:
        (model / "model.bin").symlink_to(outside)
    except OSError:
        pytest.skip("this host does not permit test symlinks")

    probe = probe_model_requirements(
        {
            "EDC_TRANSLATION_MODEL_CACHE_DIR": str(cache),
            "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR": str(model),
        },
        module_importer=lambda _name: object(),
    )

    assert probe["ok"] is False
    assert "model.bin_outside_model_cache" in probe["detail"]


def test_cuda_requires_observed_gpu():
    probe = probe_gpu_requirement(
        {"EDC_TRANSLATION_CT2_DEVICE": "cuda"},
        probe=lambda: {
            "probe": "nvidia-smi",
            "available": False,
            "gpu_count": 0,
        },
    )

    assert probe == {
        "required": True,
        "configured": True,
        "ok": False,
        "detail": "required_gpu_unavailable",
        "device": "cuda",
        "probe": "nvidia-smi",
        "gpu_count": 0,
    }


def test_gpu_probe_malformed_count_fails_closed():
    probe = probe_gpu_requirement(
        {"EDC_TRANSLATION_CT2_DEVICE": "cuda"},
        probe=lambda: {"available": True, "gpu_count": "many"},
    )

    assert probe["ok"] is False
    assert probe["gpu_count"] == 0


def test_local_provider_requires_advertised_configured_models():
    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        return _ProviderResponse(["other-model"])

    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "required-model",
        },
        opener=opener,
    )

    assert probe["required"] is True
    assert probe["configured"] is True
    assert probe["ok"] is False
    assert probe["detail"] == "configured_local_provider_models_unavailable"
    assert probe["missing_configured_model_ids"] == ["required-model"]


def test_local_provider_rejects_mock_model_without_request() -> None:
    requested: list[str] = []

    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        requested.append(_request_url(args[0]))
        return _ProviderResponse(["edc-local-smoke"])

    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "edc-local-smoke",
        },
        opener=opener,
    )

    assert probe == {
        "required": True,
        "configured": True,
        "ok": False,
        "detail": "mock_local_provider_rejected",
    }
    assert requested == []


def test_local_provider_probe_reports_observed_models_without_live_claim():
    requested: list[str] = []

    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        requested.append(_request_url(args[0]))
        return _ProviderResponse(["required-model"])

    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081/v1",
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "required-model",
        },
        opener=opener,
    )

    assert probe["ok"] is True
    assert probe["detail"] == "local_provider_models_available"
    assert "production_evidence" not in probe
    assert requested == ["http://127.0.0.1:8081/v1/models"]


def test_local_provider_requires_explicit_model_ids_without_request():
    requested: list[str] = []

    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        requested.append(_request_url(args[0]))
        return _ProviderResponse(["discovered-model"])

    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
        },
        opener=opener,
    )

    assert probe["ok"] is False
    assert probe["detail"] == "local_provider_model_ids_missing"
    assert requested == []


@pytest.mark.parametrize("gate", [None, " 1 ", "1\n", "true"])
def test_local_provider_requires_exact_live_gate_without_request(
    gate: str | None,
) -> None:
    requested: list[str] = []

    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        requested.append(_request_url(args[0]))
        return _ProviderResponse(["required-model"])

    env = {
        "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
        "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "required-model",
    }
    if gate is not None:
        env[LIVE_SMOKE_ENV] = gate

    probe = probe_local_provider(env, opener=opener)

    assert probe == {
        "required": True,
        "configured": True,
        "ok": False,
        "detail": "local_provider_live_smoke_gate_disabled",
        "live_smoke_enabled": False,
    }
    assert requested == []


def test_configured_local_provider_without_live_gate_fails_readyz(monkeypatch):
    monkeypatch.setenv(
        "EDC_TRANSLATION_LOCAL_LLM_BASE_URL", "http://127.0.0.1:8081"
    )
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS", "required-model")
    monkeypatch.delenv(LIVE_SMOKE_ENV, raising=False)

    response = TestClient(app).get("/readyz")
    ready, dependencies = evaluate_readyz_dependencies()

    assert response.status_code == 503
    assert response.json()["detail"]["checks"]["local_provider"] == "unavailable"
    assert ready is False
    assert dependencies["probes"]["local_provider"]["detail"] == (
        "local_provider_live_smoke_gate_disabled"
    )


def test_local_provider_rejects_malformed_configured_model_id_without_request():
    requested: list[str] = []

    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        requested.append(_request_url(args[0]))
        return _ProviderResponse(["model"])

    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "model\nheader",
        },
        opener=opener,
    )

    assert probe["ok"] is False
    assert probe["detail"] == "invalid_configured_local_provider_model_id"
    assert requested == []


def test_local_provider_rejects_duplicate_model_ids_without_request():
    requested: list[str] = []

    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        requested.append(_request_url(args[0]))
        return _ProviderResponse(["duplicate"])

    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "duplicate,duplicate",
        },
        opener=opener,
    )

    assert probe["ok"] is False
    assert probe["detail"] == "duplicate_configured_local_provider_model_id"
    assert requested == []


@pytest.mark.parametrize(
    "base_url",
    [
        "http://169.254.169.254/latest/meta-data",
        "http://example.com/v1",
        "http://0.0.0.0:8081/v1",
        "file:///tmp/provider",
        "http://127.0.0.1:8081/admin",
        "http://user:password@127.0.0.1:8081/v1",
        "http://127.0.0.1:bad/v1",
    ],
)
def test_local_provider_rejects_noncanonical_endpoint_without_request(
    base_url: str,
) -> None:
    requested: list[str] = []

    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        requested.append(_request_url(args[0]))
        return _ProviderResponse(["required-model"])

    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": base_url,
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "required-model",
        },
        opener=opener,
    )

    assert probe["ok"] is False
    assert probe["detail"] == "local_provider_base_url_rejected"
    assert requested == []


def test_local_provider_readiness_sends_configured_api_key_without_leaking_it():
    observed_authorization: list[str | None] = []

    def opener(*args: object, **kwargs: object) -> _ProviderResponse:
        request = args[0]
        assert isinstance(request, Request)
        observed_authorization.append(request.get_header("Authorization"))
        return _ProviderResponse(["required-model"])

    secret = "readiness-only-secret"
    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "required-model",
            "EDC_TRANSLATION_LOCAL_LLM_API_KEY": secret,
        },
        opener=opener,
    )

    assert probe["ok"] is True
    assert observed_authorization == [f"Bearer {secret}"]
    assert secret not in json.dumps(probe)


def test_local_provider_readiness_and_runtime_reject_redirect_hops():
    target_hits: list[str] = []

    class TargetHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            target_hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"data":[{"id":"required-model"}]}')

        def log_message(self, *_args: object) -> None:
            return None

    target = ThreadingHTTPServer(("127.0.0.2", 0), TargetHandler)
    target_thread = threading.Thread(target=target.serve_forever, daemon=True)
    target_thread.start()

    class RedirectHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(302)
            self.send_header(
                "Location",
                f"http://127.0.0.2:{target.server_port}/v1/models",
            )
            self.end_headers()

        def log_message(self, *_args: object) -> None:
            return None

    source = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    source_thread = threading.Thread(target=source.serve_forever, daemon=True)
    source_thread.start()
    base_url = f"http://127.0.0.1:{source.server_port}"
    try:
        probe = probe_local_provider(
            {
                LIVE_SMOKE_ENV: "1",
                "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": base_url,
                "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "required-model",
            }
        )
        assert probe["ok"] is False
        assert probe["detail"] == "local_provider_probe_failed:HTTPError"
        with pytest.raises(JsonHttpError, match="HTTP 302"):
            JsonHttpClient(timeout_seconds=0.75).get_json(f"{base_url}/v1/models")
        assert target_hits == []
    finally:
        source.shutdown()
        source.server_close()
        target.shutdown()
        target.server_close()


def test_local_provider_bounds_response_bytes_and_model_items():
    class OversizedResponse(_ProviderResponse):
        def read(self, size: int = -1) -> bytes:
            return b"x" * size

    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "required-model",
        },
        opener=lambda *args, **kwargs: OversizedResponse([]),
    )

    assert probe["ok"] is False
    assert probe["detail"] == "local_provider_probe_failed:ValueError"


def test_local_provider_bounds_model_item_count():
    probe = probe_local_provider(
        {
            LIVE_SMOKE_ENV: "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8081",
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "required-model",
        },
        opener=lambda *args, **kwargs: _ProviderResponse(
            [f"model-{index}" for index in range(101)]
        ),
    )

    assert probe["ok"] is False
    assert probe["detail"] == "local_provider_probe_failed:ValueError"


def test_model_runtime_probe_exception_is_structured_not_ready(monkeypatch):
    def explode(_env):
        raise RuntimeError("sensitive internal failure")

    monkeypatch.setattr("edc_translation.readiness.probe_local_provider", explode)
    probes = model_runtime_probes({})

    assert probes["local_provider"] == {
        "required": True,
        "configured": True,
        "ok": False,
        "detail": "probe_failed",
    }


def test_aggregate_readiness_budget_fails_closed(monkeypatch):
    timestamps = iter((10.0, 14.1))
    monkeypatch.setattr(
        "edc_translation.api.time.monotonic",
        lambda: next(timestamps),
    )

    ready, dependencies = evaluate_readyz_dependencies()

    assert ready is False
    assert dependencies["probes"]["aggregate_budget"] == {
        "required": True,
        "ok": False,
        "detail": "budget_exceeded",
    }


def test_aggregate_readiness_wall_clock_timeout_is_enforced(monkeypatch):
    def slow_probe(**_kwargs):
        time.sleep(0.1)
        return True, {"probes": {}}

    monkeypatch.setattr(
        "edc_translation.api._evaluate_readyz_dependencies",
        slow_probe,
    )
    monkeypatch.setattr(
        "edc_translation.api.READINESS_AGGREGATE_BUDGET_SECONDS",
        0.02,
    )
    started_at = time.monotonic()

    ready, dependencies = evaluate_readyz_dependencies()

    assert time.monotonic() - started_at < 0.08
    assert ready is False
    assert dependencies["probes"]["aggregate_budget"]["detail"] == "budget_exceeded"
    time.sleep(0.1)  # Let the bounded daemon probe release its concurrency slot.


def test_public_readyz_redacts_internal_probe_details(monkeypatch, tmp_path):
    secret_path = tmp_path / "sensitive-model-id"
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(secret_path))

    response = TestClient(app).get("/readyz")
    payload_text = response.text

    assert response.status_code == 503
    assert response.json()["detail"]["checks"]["model_cache"] == "unavailable"
    assert "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR" not in payload_text
    assert "sensitive-model-id" not in payload_text
    assert "dependencies" not in payload_text
