"""Optional live LLM provider discovery and smoke helpers."""

from __future__ import annotations

import csv
import os
import subprocess
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, cast
from urllib.parse import quote, urljoin, urlparse

from edc_translation.http_json import JsonHttpClient, JsonHttpError
from edc_translation.quality import score_translation_pair

LIVE_SMOKE_ENV = "EDC_TRANSLATION_LIVE_SMOKE"
DEFAULT_SMOKE_TEXT = "Translate this sentence."
DEFAULT_MAX_TOKENS = 64
DEFAULT_MAX_INPUT_CHARS = 8000
NVIDIA_SMI_TIMEOUT_SECONDS = 5

LOCAL_BASE_URL_ENV = "EDC_TRANSLATION_LOCAL_LLM_BASE_URL"
LOCAL_MODEL_IDS_ENV = "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS"
LOCAL_LLM_API_KEY_ENV = "EDC_TRANSLATION_LOCAL_LLM_API_KEY"
MAX_LOCAL_PROVIDER_MODEL_IDS = 32
MAX_LOCAL_PROVIDER_MODEL_ID_CHARS = 256
OPENROUTER_API_KEY_ENV = "OPENROUTER_API_KEY"
OPENROUTER_MODEL_IDS_ENV = "EDC_TRANSLATION_OPENROUTER_MODEL_IDS"
GOOGLE_API_KEY_ENVS = ("GOOGLE_API_KEY", "GEMINI_API_KEY")
GOOGLE_MODEL_ID_ENV = "EDC_TRANSLATION_GOOGLE_MODEL_ID"

# Loopback/local hosts that satisfy the local_openai_compat ``local_only``
# retention guarantee. Canonical here so both the engine translate path and the
# CLI/smoke ``_translate_for_provider`` path enforce the identical set.
_LOCAL_HOSTS = {
    "localhost",
    "127.0.0.1",
    "::1",
    "host.docker.internal",
    # docker-compose.local.yml lab OpenAI-compat double (service name lab-llm).
    # Must not contain the substring "mock" (see _is_mock_local_runtime).
    "lab-llm",
}


def local_base_url_is_allowed(base_url: str) -> bool:
    """Return whether *base_url* is a canonical local OpenAI HTTP endpoint.

    The local provider promises local-only retention, so URLs containing
    credentials, query/fragment data, arbitrary paths, or hosts outside the
    loopback/explicit Docker host bridge allowlist are rejected before any
    request is attempted.
    """

    try:
        parsed = urlparse(base_url)
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme in {"http", "https"}
        and (parsed.hostname or "").casefold() in _LOCAL_HOSTS
        and parsed.username is None
        and parsed.password is None
        and parsed.query == ""
        and parsed.fragment == ""
        and parsed.params == ""
        and parsed.path.rstrip("/") in {"", "/v1"}
        and (port is None or 1 <= port <= 65535)
    )


# Internal compatibility name used by the engine module. Keep it as an alias so
# runtime calls and readiness are guaranteed to share the same policy function.
_base_url_is_local = local_base_url_is_allowed

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
MOCK_LOCAL_MODEL_IDS = {"edc-local-smoke"}
TRANSLATION_CT2_MODEL_DIR_ENV = "TRANSLATION_CT2_MODEL_DIR"
TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE_ENV = "TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE"

SINGLE_GPU_VRAM_PROFILES = {
    "single-gpu-16gb": 16 * 1024,
    "single-gpu-24gb": 24 * 1024,
}
OPERATOR_GPU_PROFILES = {
    "gpu-2x": 2,
    "gpu-4x": 4,
    "gpu-8x": 8,
    "dgx": 8,
}


@dataclass
class ProviderSmokeResult:
    provider_id: str
    configured: bool
    live_enabled: bool
    attempted: bool
    success: bool
    model_id: str | None = None
    latency_ms: int | None = None
    quality_score: float | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LocalProviderConfiguration:
    present: bool
    valid: bool
    detail: str
    reason: str
    base_url: str
    model_ids: tuple[str, ...]
    live_enabled: bool
    api_key_configured: bool


def live_smoke_enabled(env: Mapping[str, str] | None = None) -> bool:
    if env is None:
        env = os.environ
    return env.get(LIVE_SMOKE_ENV) == "1"


def split_model_ids(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def validate_local_provider_configuration(
    env: Mapping[str, str] | None = None,
    *,
    require_model_ids: bool = True,
    require_live_gate: bool = False,
    reject_mock_runtime: bool = False,
) -> LocalProviderConfiguration:
    """Validate local provider config without performing provider or model I/O."""

    if env is None:
        env = os.environ
    base_url = env.get(LOCAL_BASE_URL_ENV, "").strip()
    raw_model_ids = env.get(LOCAL_MODEL_IDS_ENV, "")
    raw_parts = raw_model_ids.split(",") if raw_model_ids.strip() else []
    model_ids = tuple(part.strip() for part in raw_parts if part.strip())
    api_key_configured = bool(env.get(LOCAL_LLM_API_KEY_ENV, "").strip())
    live_value = env.get(LIVE_SMOKE_ENV, "")
    live_enabled = live_smoke_enabled(env)
    present = bool(
        base_url
        or raw_model_ids.strip()
        or api_key_configured
        or live_value not in {"", "0"}
    )

    def result(*, valid: bool, detail: str, reason: str) -> LocalProviderConfiguration:
        return LocalProviderConfiguration(
            present=present,
            valid=valid,
            detail=detail,
            reason=reason,
            base_url=base_url,
            model_ids=model_ids,
            live_enabled=live_enabled,
            api_key_configured=api_key_configured,
        )

    if not present:
        return result(
            valid=False,
            detail="not_configured",
            reason=f"{LOCAL_BASE_URL_ENV} is unset",
        )
    if not base_url:
        return result(
            valid=False,
            detail="local_provider_base_url_missing",
            reason=f"{LOCAL_BASE_URL_ENV} is unset",
        )
    if not local_base_url_is_allowed(base_url):
        return result(
            valid=False,
            detail="local_provider_base_url_rejected",
            reason=(
                f"{LOCAL_BASE_URL_ENV} must be a loopback/local endpoint to honor "
                "local_only retention"
            ),
        )
    if raw_parts and any(not part.strip() for part in raw_parts):
        return result(
            valid=False,
            detail="invalid_configured_local_provider_model_id",
            reason=f"{LOCAL_MODEL_IDS_ENV} contains an empty model ID",
        )
    if require_model_ids and not model_ids:
        return result(
            valid=False,
            detail="local_provider_model_ids_missing",
            reason=f"{LOCAL_MODEL_IDS_ENV} is unset",
        )
    if len(model_ids) > MAX_LOCAL_PROVIDER_MODEL_IDS:
        return result(
            valid=False,
            detail="too_many_configured_local_provider_models",
            reason=(
                f"{LOCAL_MODEL_IDS_ENV} must contain no more than "
                f"{MAX_LOCAL_PROVIDER_MODEL_IDS} model IDs"
            ),
        )
    if any(
        len(model_id) > MAX_LOCAL_PROVIDER_MODEL_ID_CHARS
        or any(ord(character) < 32 or ord(character) == 127 for character in model_id)
        for model_id in model_ids
    ):
        return result(
            valid=False,
            detail="invalid_configured_local_provider_model_id",
            reason=f"{LOCAL_MODEL_IDS_ENV} contains an invalid model ID",
        )
    if len(set(model_ids)) != len(model_ids):
        return result(
            valid=False,
            detail="duplicate_configured_local_provider_model_id",
            reason=f"{LOCAL_MODEL_IDS_ENV} contains duplicate model IDs",
        )
    if reject_mock_runtime and _is_mock_local_runtime(base_url, list(model_ids)):
        return result(
            valid=False,
            detail="mock_local_provider_rejected",
            reason="mock local provider configuration is not allowed for live calls",
        )
    if require_live_gate and not live_enabled:
        return result(
            valid=False,
            detail="local_provider_live_smoke_gate_disabled",
            reason=f"{LIVE_SMOKE_ENV}=1 is required for local provider calls",
        )
    return result(valid=True, detail="configured", reason="configured")


def gpu_readiness_probe(
    *,
    runner: Callable[[list[str], int], Any] | None = None,
    timeout_seconds: int = NVIDIA_SMI_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Return a bounded local NVIDIA readiness probe without loading models."""

    command = [
        "nvidia-smi",
        "--query-gpu=index,name,memory.total,memory.used,memory.free,driver_version",
        "--format=csv,noheader,nounits",
    ]
    run = runner or _run_nvidia_smi
    try:
        completed = run(command, timeout_seconds)
    except FileNotFoundError:
        return _gpu_probe_unavailable("nvidia-smi was not found", command)
    except subprocess.TimeoutExpired:
        return _gpu_probe_unavailable("nvidia-smi timed out", command)
    except OSError as exc:
        return _gpu_probe_unavailable(str(exc), command)

    stdout = str(getattr(completed, "stdout", "") or "")
    stderr = str(getattr(completed, "stderr", "") or "")
    returncode = int(getattr(completed, "returncode", 1))
    if returncode != 0:
        error = (stderr or stdout or f"nvidia-smi exited {returncode}").strip()
        return _gpu_probe_unavailable(error, command)

    gpus = _parse_nvidia_smi_query(stdout)
    return {
        "probe": "nvidia-smi",
        "command": " ".join(command),
        "attempted": True,
        "available": bool(gpus),
        "gpu_count": len(gpus),
        "gpus": gpus,
        "error": None if gpus else "nvidia-smi returned no GPUs",
    }


def _gpu_probe_not_run(reason: str) -> dict[str, Any]:
    return {
        "probe": "nvidia-smi",
        "command": "",
        "attempted": False,
        "available": False,
        "gpu_count": 0,
        "gpus": [],
        "error": reason,
    }


def local_runtime_readiness(
    *,
    provider_id: str = "local_openai_compat",
    env: Mapping[str, str] | None = None,
    runner: Callable[[list[str], int], Any] | None = None,
) -> dict[str, Any]:
    """Report whether a local provider can support approved GPU smoke evidence."""

    if env is None:
        env = os.environ
    evidence_refs = _runtime_evidence_refs(env)
    if provider_id != "local_openai_compat":
        status = _provider_config_status(provider_id, env)
        gpu = _gpu_probe_not_run("provider configuration is unsupported")
        return {
            "provider_id": provider_id,
            "runtime_kind": "unsupported",
            "configured": bool(status["configured"]),
            "live_smoke_gate": live_smoke_enabled(env),
            "ready": False,
            "reason": "runtime readiness currently supports local_openai_compat only",
            "mock_runtime": False,
            "model_count": int(status.get("model_count", 0) or 0),
            "model_ids": [],
            "gpu_readiness": gpu,
            "gpu_profiles": gpu_profile_readiness(gpu),
            "evidence_refs": evidence_refs,
        }

    configuration = validate_local_provider_configuration(
        env,
        require_model_ids=True,
        require_live_gate=True,
        reject_mock_runtime=True,
    )
    base_url = configuration.base_url
    model_ids = list(configuration.model_ids)
    mock_runtime = _is_mock_local_runtime(base_url, model_ids)
    blockers: list[str] = []
    if not configuration.valid:
        blockers.append(configuration.reason)
    if mock_runtime:
        blockers.append("mock local OpenAI-compatible endpoint is not approved runtime smoke evidence")
    if blockers:
        gpu = _gpu_probe_not_run("provider configuration was rejected before GPU probing")
    else:
        gpu = gpu_readiness_probe(runner=runner)
        if not gpu["available"] or int(gpu["gpu_count"]) < 1:
            blockers.append("no NVIDIA GPU detected by nvidia-smi")

    return {
        "provider_id": provider_id,
        "runtime_kind": "local_openai_compatible_gpu",
        "configured": configuration.present,
        "live_smoke_gate": configuration.live_enabled,
        "ready": not blockers,
        "reason": "ready" if not blockers else "; ".join(blockers),
        "mock_runtime": mock_runtime,
        "model_count": len(model_ids),
        "model_ids": model_ids,
        "base_url_configured": bool(base_url),
        "gpu_readiness": gpu,
        "gpu_profiles": gpu_profile_readiness(gpu),
        "evidence_refs": evidence_refs,
    }


def gpu_profile_readiness(gpu_readiness: dict[str, Any]) -> dict[str, Any]:
    """Map probed GPU facts to single-card readiness and operator handoff profiles."""

    gpus = [
        gpu
        for gpu in gpu_readiness.get("gpus", [])
        if isinstance(gpu, dict)
    ]
    memory_totals = [
        int(gpu["memory_total_mib"])
        for gpu in gpus
        if isinstance(gpu.get("memory_total_mib"), int)
    ]
    largest_gpu_mib = max(memory_totals, default=0)
    available_count = int(gpu_readiness.get("gpu_count") or 0)
    single_card = {
        profile: {
            "status": "validated" if largest_gpu_mib >= required_mib else "blocked",
            "required_memory_mib": required_mib,
            "observed_largest_gpu_memory_mib": largest_gpu_mib,
            "command": gpu_readiness.get("command", ""),
        }
        for profile, required_mib in SINGLE_GPU_VRAM_PROFILES.items()
    }
    operator_handoff = {
        profile: {
            "status": "requires_cluster_operator_evidence",
            "required_gpu_count": required_count,
            "observed_local_gpu_count": available_count,
            "evidence_owner": "Agent 1 Platform / Kubernetes / GitOps",
            "expected_evidence": "Helm GPU profile, KEDA scaling, GPU operator, and scheduled worker pod evidence",
        }
        for profile, required_count in OPERATOR_GPU_PROFILES.items()
    }
    return {
        "single_card": single_card,
        "operator_handoff": operator_handoff,
    }


def local_provider_config_status(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    configuration = validate_local_provider_configuration(
        env,
        require_model_ids=True,
        require_live_gate=False,
        reject_mock_runtime=True,
    )
    if not configuration.valid:
        return {
            "configured": False,
            "configuration_present": configuration.present,
            "reason": configuration.reason,
            "detail": configuration.detail,
        }
    return {
        "configured": True,
        "reason": "configured",
        "detail": configuration.detail,
        "model_count": len(configuration.model_ids),
        "api_key_configured": configuration.api_key_configured,
    }


def openrouter_provider_config_status(
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    if env is None:
        env = os.environ
    if not env.get(OPENROUTER_API_KEY_ENV, "").strip():
        return {"configured": False, "reason": f"{OPENROUTER_API_KEY_ENV} is unset"}
    models = split_model_ids(env.get(OPENROUTER_MODEL_IDS_ENV))
    return {
        "configured": True,
        "reason": "configured" if models else "configured; model discovery required",
        "model_count": len(models),
    }


def gemini_provider_config_status(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    if env is None:
        env = os.environ
    if not _google_api_key(env):
        return {
            "configured": False,
            "reason": f"{' or '.join(GOOGLE_API_KEY_ENVS)} is unset",
        }
    configured_model = env.get(GOOGLE_MODEL_ID_ENV, "").strip()
    return {
        "configured": True,
        "reason": "configured"
        if configured_model
        else "configured; model discovery required",
        "model_count": 1 if configured_model else 0,
    }


def discover_local_openai_models(
    base_url: str,
    *,
    client: Any | None = None,
    api_key: str | None = None,
) -> list[str]:
    headers: dict[str, str] = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = (client or JsonHttpClient()).get_json(
        _join_url(base_url, "/v1/models"), headers=headers
    )
    models = payload.get("data", [])
    if not isinstance(models, list):
        return []
    out: list[str] = []
    for model in models:
        if isinstance(model, dict) and isinstance(model.get("id"), str):
            out.append(model["id"])
    return out


def discover_openrouter_free_models(
    *,
    client: Any | None = None,
    api_key: str | None = None,
    max_models: int = 8,
) -> list[str]:
    headers = _openrouter_headers(api_key or "")
    payload = (client or JsonHttpClient()).get_json(
        f"{OPENROUTER_BASE_URL}/models",
        headers=headers,
    )
    models = payload.get("data", [])
    if not isinstance(models, list):
        return []
    free_models: list[str] = []
    for model in models:
        if not isinstance(model, dict) or not isinstance(model.get("id"), str):
            continue
        pricing = model.get("pricing", {})
        prompt_price = str(pricing.get("prompt", "")) if isinstance(pricing, dict) else ""
        completion_price = (
            str(pricing.get("completion", "")) if isinstance(pricing, dict) else ""
        )
        is_free = model["id"].endswith(":free") or (
            prompt_price in {"0", "0.0", "0.000000"}
            and completion_price in {"0", "0.0", "0.000000"}
        )
        if is_free:
            free_models.append(model["id"])
    return free_models[:max_models]


def discover_gemini_text_models(
    *,
    client: Any | None = None,
    api_key: str,
) -> list[str]:
    payload = (client or JsonHttpClient()).get_json(
        f"{GEMINI_BASE_URL}/models?key={quote(api_key)}"
    )
    models = payload.get("models", [])
    if not isinstance(models, list):
        return []
    out: list[str] = []
    for model in models:
        if not isinstance(model, dict):
            continue
        actions = model.get("supportedGenerationMethods", [])
        name = model.get("name")
        if isinstance(name, str) and "generateContent" in actions:
            out.append(name.removeprefix("models/"))
    return sorted(out, key=_gemini_preference_key)


def translate_with_openai_compatible_chat(
    *,
    base_url: str,
    model_id: str,
    text: str,
    source_language: str,
    target_language: str,
    api_key: str | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    max_input_chars: int = DEFAULT_MAX_INPUT_CHARS,
    client: Any | None = None,
) -> str:
    if len(text) > max_input_chars:
        raise ValueError(
            f"input span exceeds {max_input_chars} chars ({len(text)})"
        )
    headers: dict[str, str] = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model_id,
        "messages": _translation_messages(text, source_language, target_language),
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    response = (client or JsonHttpClient()).post_json(
        _chat_completions_url(base_url),
        payload,
        headers=headers,
    )
    return _extract_openai_chat_text(response)


def translate_with_gemini(
    *,
    model_id: str,
    text: str,
    source_language: str,
    target_language: str,
    api_key: str,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    max_input_chars: int = DEFAULT_MAX_INPUT_CHARS,
    client: Any | None = None,
) -> str:
    if len(text) > max_input_chars:
        raise ValueError(
            f"input span exceeds {max_input_chars} chars ({len(text)})"
        )
    normalized_model_id = model_id.removeprefix("models/")
    prompt = (
        f"Translate from {source_language} to {target_language}. "
        "Return only the translated text.\n\n"
        f"{text}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": max_tokens},
    }
    response = (client or JsonHttpClient()).post_json(
        f"{GEMINI_BASE_URL}/models/{quote(normalized_model_id, safe='')}:generateContent?key={quote(api_key, safe='')}",
        payload,
    )
    return _extract_gemini_text(response)


def smoke_provider(
    provider_id: str,
    *,
    source_language: str = "en",
    target_language: str = "fr",
    text: str = DEFAULT_SMOKE_TEXT,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    client: Any | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    if env is None:
        env = os.environ
    enabled = live_smoke_enabled(env)
    token_cap = min(max(1, int(max_tokens)), DEFAULT_MAX_TOKENS)
    status = _provider_config_status(provider_id, env)
    if not status["configured"]:
        return ProviderSmokeResult(
            provider_id=provider_id,
            configured=False,
            live_enabled=enabled,
            attempted=False,
            success=False,
            error=status["reason"],
        ).to_dict()
    if not enabled:
        return ProviderSmokeResult(
            provider_id=provider_id,
            configured=True,
            live_enabled=False,
            attempted=False,
            success=False,
            error=f"{LIVE_SMOKE_ENV}=1 is required for live smoke",
        ).to_dict()

    try:
        start = time.perf_counter()
        model_id, translated = _translate_for_provider(
            provider_id,
            source_language=source_language,
            target_language=target_language,
            text=text,
            max_tokens=token_cap,
            client=client,
            env=env,
        )
        latency_ms = int((time.perf_counter() - start) * 1000)
        quality = score_translation_pair(
            text,
            translated,
            source_language=source_language,
            target_language=target_language,
        )
        return ProviderSmokeResult(
            provider_id=provider_id,
            configured=True,
            live_enabled=True,
            attempted=True,
            success=True,
            model_id=model_id,
            latency_ms=latency_ms,
            quality_score=float(cast(float, quality["score"])),
        ).to_dict()
    except (JsonHttpError, RuntimeError, KeyError, ValueError) as exc:
        return ProviderSmokeResult(
            provider_id=provider_id,
            configured=True,
            live_enabled=True,
            attempted=True,
            success=False,
            error=str(exc),
        ).to_dict()


def rank_local_models(
    *,
    source_language: str = "en",
    target_language: str = "fr",
    text: str = DEFAULT_SMOKE_TEXT,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    max_models: int = 4,
    client: Any | None = None,
    env: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    if env is None:
        env = os.environ
    configuration = validate_local_provider_configuration(
        env,
        require_model_ids=False,
        require_live_gate=True,
        reject_mock_runtime=True,
    )
    if not configuration.valid:
        return []
    model_ids = list(configuration.model_ids)
    if not model_ids:
        model_ids = discover_local_openai_models(
            configuration.base_url,
            client=client,
            api_key=env.get(LOCAL_LLM_API_KEY_ENV, "").strip() or None,
        )
        discovered_env = dict(env)
        discovered_env[LOCAL_MODEL_IDS_ENV] = ",".join(model_ids)
        configuration = validate_local_provider_configuration(
            discovered_env,
            require_model_ids=True,
            require_live_gate=True,
            reject_mock_runtime=True,
        )
        if not configuration.valid:
            return []
        model_ids = list(configuration.model_ids)
    results: list[dict[str, Any]] = []
    for model_id in model_ids[:max_models]:
        smoke_env = dict(env)
        smoke_env[LOCAL_MODEL_IDS_ENV] = model_id
        result = smoke_provider(
            "local_openai_compat",
            source_language=source_language,
            target_language=target_language,
            text=text,
            max_tokens=max_tokens,
            client=client,
            env=smoke_env,
        )
        results.append(result)
    return sorted(
        results,
        key=lambda item: (
            not bool(item.get("success")),
            -(float(item.get("quality_score") or 0)),
            int(item.get("latency_ms") or 999999),
        ),
    )


def discover_env_variable_names(
    *,
    root: str | Path = "D:/GITHUB",
) -> list[dict[str, Any]]:
    target_names = {
        LIVE_SMOKE_ENV,
        LOCAL_BASE_URL_ENV,
        LOCAL_MODEL_IDS_ENV,
        OPENROUTER_API_KEY_ENV,
        OPENROUTER_MODEL_IDS_ENV,
        *GOOGLE_API_KEY_ENVS,
        GOOGLE_MODEL_ID_ENV,
        "GOOGLE_APPLICATION_CREDENTIALS",
        "TRANSLATION_CLOUD_RESIDENCY_EVIDENCE",
        TRANSLATION_CT2_MODEL_DIR_ENV,
        "TRANSLATION_TSA_URL",
        "KUBECONFIG",
        "PLUGIN_SANDBOX_RUNTIME_PROOF",
        TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE_ENV,
    }
    root_path = Path(root)
    candidates = list(root_path.glob(".env*")) + list(root_path.glob("*/.env*"))
    out: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    root_resolved = root_path.resolve()
    for path in sorted(candidates):
        # Refuse symlinks so nested escapes cannot open files outside root.
        if path.is_symlink():
            skipped.append({"skipped_path": str(path), "error": "symlink_refused"})
            continue
        if not path.is_file():
            continue
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(root_resolved):
                skipped.append(
                    {"skipped_path": str(path), "error": "path_escapes_root"}
                )
                continue
        except OSError as exc:
            skipped.append({"skipped_path": str(path), "error": str(exc)})
            continue
        names: set[str] = set()
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError as exc:
            # Record (path-only, no file contents) rather than silently dropping
            # an unreadable .env: a configured-but-unreadable file should not
            # masquerade as contributing no variables.
            skipped.append({"skipped_path": str(path), "error": str(exc)})
            continue
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            name = stripped.split("=", 1)[0].strip()
            if name in target_names:
                names.add(name)
        if names:
            out.append({"path": str(path), "variables": sorted(names)})
    return out + skipped


def _provider_config_status(provider_id: str, env: Mapping[str, str]) -> dict[str, Any]:
    if provider_id == "local_openai_compat":
        return local_provider_config_status(env)
    if provider_id == "openrouter_llm":
        return openrouter_provider_config_status(env)
    if provider_id == "google_gemini":
        return gemini_provider_config_status(env)
    return {"configured": False, "reason": f"unknown live provider: {provider_id}"}


def _runtime_evidence_refs(env: Mapping[str, str]) -> dict[str, Any]:
    ct2_model_dir = env.get(TRANSLATION_CT2_MODEL_DIR_ENV, "").strip()
    gpu_model_provenance = env.get(
        TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE_ENV,
        "",
    ).strip()
    return {
        "ct2_model_dir_env": TRANSLATION_CT2_MODEL_DIR_ENV,
        "ct2_model_dir_configured": bool(ct2_model_dir),
        "gpu_model_provenance_env": TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE_ENV,
        "gpu_model_provenance_configured": bool(gpu_model_provenance),
    }


def _translate_for_provider(
    provider_id: str,
    *,
    source_language: str,
    target_language: str,
    text: str,
    max_tokens: int,
    client: Any | None,
    env: Mapping[str, str],
) -> tuple[str, str]:
    if provider_id == "local_openai_compat":
        configuration = validate_local_provider_configuration(
            env,
            require_model_ids=True,
            require_live_gate=True,
            reject_mock_runtime=True,
        )
        if not configuration.valid:
            raise RuntimeError(configuration.reason)
        base_url = configuration.base_url
        models = list(configuration.model_ids)
        api_key = env.get(LOCAL_LLM_API_KEY_ENV, "").strip() or None
        model_id = models[0]
        return model_id, translate_with_openai_compatible_chat(
            base_url=base_url,
            model_id=model_id,
            text=text,
            source_language=source_language,
            target_language=target_language,
            api_key=api_key,
            max_tokens=max_tokens,
            client=client,
        )
    if provider_id == "openrouter_llm":
        api_key = env[OPENROUTER_API_KEY_ENV].strip()
        models = split_model_ids(env.get(OPENROUTER_MODEL_IDS_ENV))
        if not models:
            models = discover_openrouter_free_models(
                client=client,
                api_key=api_key,
                max_models=1,
            )
        if not models:
            raise RuntimeError("no free OpenRouter model discovered")
        model_id = models[0]
        return model_id, translate_with_openai_compatible_chat(
            base_url=OPENROUTER_BASE_URL,
            model_id=model_id,
            text=text,
            source_language=source_language,
            target_language=target_language,
            api_key=api_key,
            max_tokens=max_tokens,
            client=client,
        )
    if provider_id == "google_gemini":
        api_key = _google_api_key(env)
        if not api_key:
            raise RuntimeError(f"{' or '.join(GOOGLE_API_KEY_ENVS)} is unset")
        model_id = env.get(GOOGLE_MODEL_ID_ENV, "").strip()
        if not model_id:
            models = discover_gemini_text_models(client=client, api_key=api_key)
            if not models:
                raise RuntimeError("no Gemini text-generation model discovered")
            model_id = models[0]
        return model_id, translate_with_gemini(
            model_id=model_id,
            text=text,
            source_language=source_language,
            target_language=target_language,
            api_key=api_key,
            max_tokens=max_tokens,
            client=client,
        )
    raise RuntimeError(f"unknown live provider: {provider_id}")


def _translation_messages(
    text: str,
    source_language: str,
    target_language: str,
) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "Translate faithfully. Return only translated text. "
                "Do not add explanations."
            ),
        },
        {
            "role": "user",
            "content": f"Translate from {source_language} to {target_language}: {text}",
        },
    ]


_BAD_FINISH_REASONS = {
    "length",
    "max_tokens",
    "content_filter",
    "safety",
    "recitation",
}


def _check_finish_reason(reason: Any) -> None:
    """Fail closed on non-normal completion reasons; treat missing/None/stop as OK."""

    if not isinstance(reason, str):
        return
    if reason.casefold() in _BAD_FINISH_REASONS:
        raise JsonHttpError(f"provider response truncated (finish_reason={reason})")


def _extract_openai_chat_text(response: dict[str, Any]) -> str:
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices:
        raise JsonHttpError("provider response missing choices")
    if isinstance(choices[0], dict):
        _check_finish_reason(choices[0].get("finish_reason"))
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise JsonHttpError("provider response missing message content")
    return content.strip()


def _extract_gemini_text(response: dict[str, Any]) -> str:
    candidates = response.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise JsonHttpError("Gemini response missing candidates")
    if isinstance(candidates[0], dict):
        _check_finish_reason(candidates[0].get("finishReason"))
    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        raise JsonHttpError("Gemini response missing content parts")
    text = "".join(
        part.get("text", "")
        for part in parts
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    ).strip()
    if not text:
        raise JsonHttpError("Gemini response missing text")
    return text


def _openrouter_headers(api_key: str) -> dict[str, str]:
    headers = {
        "HTTP-Referer": "https://localhost/edc-translation",
        "X-Title": "EDC_TRANSLATION",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _google_api_key(env: Mapping[str, str]) -> str:
    for name in GOOGLE_API_KEY_ENVS:
        value = env.get(name, "").strip()
        if value:
            return value
    return ""


def _gemini_preference_key(model_id: str) -> tuple[int, str]:
    lowered = model_id.lower()
    if "flash" in lowered and ("8b" in lowered or "lite" in lowered):
        return (0, model_id)
    if "flash" in lowered:
        return (1, model_id)
    return (2, model_id)


def _run_nvidia_smi(command: list[str], timeout_seconds: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )


def _gpu_probe_unavailable(error: str, command: list[str]) -> dict[str, Any]:
    return {
        "probe": "nvidia-smi",
        "command": " ".join(command),
        "attempted": True,
        "available": False,
        "gpu_count": 0,
        "gpus": [],
        "error": error,
    }


def _parse_nvidia_smi_query(stdout: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in csv.reader(stdout.splitlines()):
        if len(row) < 6:
            continue
        out.append(
            {
                "index": _optional_int(row[0]),
                "name": row[1].strip(),
                "memory_total_mib": _optional_int(row[2]),
                "memory_used_mib": _optional_int(row[3]),
                "memory_free_mib": _optional_int(row[4]),
                "driver_version": row[5].strip(),
            }
        )
    return out


def _optional_int(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except ValueError:
        return None


def _is_mock_local_runtime(base_url: str, model_ids: list[str]) -> bool:
    lowered_url = base_url.lower()
    lowered_mock_ids = {model_id.casefold() for model_id in MOCK_LOCAL_MODEL_IDS}
    return (
        "mock" in lowered_url
        or any(model_id.casefold() in lowered_mock_ids for model_id in model_ids)
    )


def _join_url(base_url: str, path: str) -> str:
    return urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))


def _chat_completions_url(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/v1"):
        return f"{normalized}/chat/completions"
    return _join_url(base_url, "/v1/chat/completions")
