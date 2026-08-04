"""Fail-closed readiness probes for configured model runtime dependencies."""

from __future__ import annotations

import importlib
import json
import os
import urllib.request
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from edc_translation.http_json import open_http_no_redirect
from edc_translation.ct2_evidence import CT2_ENGINE_LICENSES, CT2_MODEL_DIR_ENV_VARS
from edc_translation.engines.ct2_sentencepiece import validate_ct2_model_bundle
from edc_translation.llm_live import (
    LOCAL_LLM_API_KEY_ENV,
    gpu_readiness_probe,
    validate_local_provider_configuration,
)

MODEL_DIRECTORY_ENV_VARS = (
    "TRANSLATION_CT2_MODEL_DIR",
    "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
    "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
    "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
)
REQUIRED_RUNTIME_MODEL_FILES = (
    "model.bin",
    "config.json",
    "source.spm",
    "target.spm",
)
_LICENSE_BY_MODEL_ENV = {
    env_name: CT2_ENGINE_LICENSES[engine_id]
    for engine_id, env_name in CT2_MODEL_DIR_ENV_VARS.items()
}
_ENGINE_BY_MODEL_ENV = {
    env_name: engine_id for engine_id, env_name in CT2_MODEL_DIR_ENV_VARS.items()
}
REQUIRED_CT2_MODULES = ("ctranslate2", "sentencepiece")
MAX_PROVIDER_RESPONSE_BYTES = 64 * 1024
MAX_PROVIDER_MODEL_ITEMS = 100
GPU_PROBE_TIMEOUT_SECONDS = 1
LOCAL_PROVIDER_TIMEOUT_SECONDS = 0.75


def _ct2_import_errors(
    module_importer: Callable[[str], object],
) -> tuple[str, ...]:
    errors: list[str] = []
    for module_name in REQUIRED_CT2_MODULES:
        try:
            module_importer(module_name)
        except Exception:
            errors.append(f"{module_name}_unavailable")
    return tuple(errors)


# Importing native CT2 modules can take several seconds on a cold process.
# Validate once during application startup so HTTP readiness remains inside its
# four-second aggregate budget without weakening the actual importability check.
_DEFAULT_CT2_IMPORT_ERRORS = _ct2_import_errors(importlib.import_module)


class _Response(Protocol):
    def __enter__(self) -> _Response: ...
    def __exit__(self, *args: object) -> None: ...
    def read(self, size: int = -1) -> bytes: ...


def _flag(env: Mapping[str, str], name: str) -> bool:
    return env.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def probe_model_requirements(
    env: Mapping[str, str],
    *,
    module_importer: Callable[[str], object] = importlib.import_module,
) -> dict[str, Any]:
    """Check cache/model path availability without loading model weights."""

    cache_value = env.get("EDC_TRANSLATION_MODEL_CACHE_DIR", "").strip()
    cache_required = _flag(env, "EDC_TRANSLATION_MODEL_CACHE_REQUIRED")
    models = {
        name: value
        for name in MODEL_DIRECTORY_ENV_VARS
        if (value := env.get(name, "").strip())
    }
    if not (cache_required or cache_value or models):
        return {
            "required": False,
            "configured": False,
            "ok": True,
            "detail": "not_configured",
            "configured_model_count": 0,
        }

    errors: list[str] = []
    cache = Path(cache_value) if cache_value else None
    if (cache_required or models) and cache is None:
        errors.append("model_cache_required")
    elif cache is not None and (
        not cache.is_dir() or not os.access(cache, os.R_OK | os.X_OK)
    ):
        errors.append("model_cache_unavailable")

    for env_name, value in models.items():
        model = Path(value)
        if not model.is_dir() or not os.access(model, os.R_OK | os.X_OK):
            errors.append(f"{env_name}_unavailable")
            continue
        resolved_cache: Path | None = None
        if cache is not None:
            try:
                resolved_cache = cache.resolve(strict=True)
                model.resolve(strict=True).relative_to(resolved_cache)
            except (OSError, ValueError):
                errors.append(f"{env_name}_outside_model_cache")
        missing = []
        for name in REQUIRED_RUNTIME_MODEL_FILES:
            artifact = model / name
            if not artifact.is_file() or not os.access(artifact, os.R_OK):
                missing.append(name)
                continue
            if resolved_cache is not None:
                try:
                    artifact.resolve(strict=True).relative_to(resolved_cache)
                except (OSError, ValueError):
                    errors.append(f"{env_name}_{name}_outside_model_cache")
        if missing:
            errors.append(f"{env_name}_missing_runtime_files:{','.join(missing)}")
            continue
        engine_id = _ENGINE_BY_MODEL_ENV.get(env_name)
        if engine_id is None:
            errors.append(f"{env_name}_model_bundle_identity_unknown")
            continue
        try:
            validate_ct2_model_bundle(
                model,
                engine_id=engine_id,
                expected_license=_LICENSE_BY_MODEL_ENV[env_name],
                env=env,
            )
        except Exception:
            errors.append(f"{env_name}_model_bundle_invalid")

    if models:
        import_errors = (
            _DEFAULT_CT2_IMPORT_ERRORS
            if module_importer is importlib.import_module
            else _ct2_import_errors(module_importer)
        )
        errors.extend(import_errors)

    return {
        "required": True,
        "configured": bool(cache_value or models),
        "ok": not errors,
        "detail": "configured_paths_available" if not errors else ";".join(errors),
        "cache_dir_configured": bool(cache_value),
        "configured_model_count": len(models),
        "configured_model_env_vars": sorted(models),
    }


def probe_gpu_requirement(
    env: Mapping[str, str],
    *,
    probe: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    device = env.get("EDC_TRANSLATION_CT2_DEVICE", "cpu").strip().lower() or "cpu"
    required = _flag(env, "EDC_TRANSLATION_GPU_REQUIRED") or device == "cuda"
    if not required:
        return {
            "required": False,
            "configured": device != "cpu",
            "ok": True,
            "detail": "not_required",
            "device": device,
        }

    try:
        run_probe = probe or (
            lambda: gpu_readiness_probe(timeout_seconds=GPU_PROBE_TIMEOUT_SECONDS)
        )
        result = run_probe()
        raw_gpu_count = result.get("gpu_count")
        gpu_count = int(raw_gpu_count) if raw_gpu_count is not None else 0
        if gpu_count < 0:
            gpu_count = 0
        ok = result.get("available") is True and gpu_count >= 1
        probe_name = str(result.get("probe") or "nvidia-smi")
    except Exception:
        gpu_count = 0
        ok = False
        probe_name = "nvidia-smi"
    return {
        "required": True,
        "configured": True,
        "ok": ok,
        "detail": "nvidia_smi_available" if ok else "required_gpu_unavailable",
        "device": device,
        "probe": probe_name,
        "gpu_count": gpu_count,
    }


def probe_local_provider(
    env: Mapping[str, str],
    *,
    opener: Callable[..., _Response] = open_http_no_redirect,
) -> dict[str, Any]:
    configuration = validate_local_provider_configuration(
        env,
        require_model_ids=True,
        require_live_gate=True,
        reject_mock_runtime=True,
    )
    if not configuration.present:
        return {
            "required": False,
            "configured": False,
            "ok": True,
            "detail": "not_configured",
        }
    if not configuration.valid:
        result = {
            "required": True,
            "configured": True,
            "ok": False,
            "detail": configuration.detail,
        }
        if configuration.detail == "local_provider_live_smoke_gate_disabled":
            result["live_smoke_enabled"] = False
        return result

    base_url = configuration.base_url
    model_ids = list(configuration.model_ids)
    normalized = base_url.rstrip("/")
    endpoint = f"{normalized}/models" if normalized.endswith("/v1") else f"{normalized}/v1/models"
    api_key = env.get(LOCAL_LLM_API_KEY_ENV, "").strip()
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    request = urllib.request.Request(endpoint, headers=headers, method="GET")
    try:
        with opener(request, timeout=LOCAL_PROVIDER_TIMEOUT_SECONDS) as response:
            body = response.read(MAX_PROVIDER_RESPONSE_BYTES + 1)
            if len(body) > MAX_PROVIDER_RESPONSE_BYTES:
                raise ValueError("provider response exceeds readiness limit")
            payload = json.loads(body.decode("utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("provider response has invalid shape")
            items = payload["data"]
            if len(items) > MAX_PROVIDER_MODEL_ITEMS:
                raise ValueError("provider response has too many model items")
            available = {
                model_id
                for item in items
                if isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and (model_id := item["id"].strip())
            }
            missing = sorted(set(model_ids) - available)
            ok = bool(available) and not missing
    except Exception as exc:
        return {
            "required": True,
            "configured": True,
            "ok": False,
            "detail": f"local_provider_probe_failed:{type(exc).__name__}",
        }
    return {
        "required": True,
        "configured": True,
        "ok": ok,
        "detail": (
            "local_provider_models_available"
            if ok
            else "configured_local_provider_models_unavailable"
        ),
        "configured_model_count": len(model_ids),
        "available_model_count": len(available),
        "missing_configured_model_ids": missing,
    }


def model_runtime_probes(
    env: Mapping[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    active_env = os.environ if env is None else env
    probes: dict[str, dict[str, Any]] = {}
    callbacks: tuple[
        tuple[str, Callable[[Mapping[str, str]], dict[str, Any]]], ...
    ] = (
        ("model_cache", probe_model_requirements),
        ("gpu_runtime", probe_gpu_requirement),
        ("local_provider", probe_local_provider),
    )
    for name, callback in callbacks:
        try:
            probes[name] = callback(active_env)
        except Exception:
            probes[name] = {
                "required": True,
                "configured": True,
                "ok": False,
                "detail": "probe_failed",
            }
    return probes
