"""Local OpenAI-compatible chat translation adapter."""

from __future__ import annotations

import os
from typing import Any

from edc_translation.engines import register_engine
from edc_translation.engines.base import EngineTranslation, TranslationEngine
from edc_translation.llm_live import (
    DEFAULT_MAX_TOKENS,
    LOCAL_BASE_URL_ENV,
    LOCAL_LLM_API_KEY_ENV,
    LOCAL_MODEL_IDS_ENV,
    _base_url_is_local,
    local_provider_config_status,
    split_model_ids,
    translate_with_openai_compatible_chat,
    validate_local_provider_configuration,
)
from edc_translation.models import EngineCapability


@register_engine
class LocalOpenAICompatEngine(TranslationEngine):
    provider_family = "llm_local"
    capability = EngineCapability(
        id="local_openai_compat",
        is_local=True,
        is_cloud=False,
        supports_pairs="any",
        quality_class="standard",
        latency_class="standard",
        license="operator-configured",
        provider_retention_class="local_only",
        deployment_envs=["local", "single-server"],
        cost_per_1m_tokens_usd=0.0,
    )

    def translate_text(
        self,
        text: str,
        *,
        source_language: str,
        target_language: str,
    ) -> EngineTranslation:
        configuration = validate_local_provider_configuration(
            require_model_ids=True,
            require_live_gate=True,
            reject_mock_runtime=True,
        )
        if not configuration.valid:
            raise RuntimeError(configuration.reason)
        base_url = configuration.base_url
        model_ids = list(configuration.model_ids)
        api_key = os.environ.get(LOCAL_LLM_API_KEY_ENV, "").strip() or None
        translated = translate_with_openai_compatible_chat(
            base_url=base_url,
            model_id=model_ids[0],
            text=text,
            source_language=source_language,
            target_language=target_language,
            api_key=api_key,
            max_tokens=DEFAULT_MAX_TOKENS,
        )
        return EngineTranslation(translated_text=translated, confidence=0.8)

    def model_provenance(self) -> dict[str, str]:
        model_ids = split_model_ids(os.environ.get(LOCAL_MODEL_IDS_ENV))
        return {
            "weights_sha256": "operator-managed",
            "license": self.capability.license,
            "runtime": "openai_compatible_local",
            "runtime_version": "operator-managed",
            "model_id": model_ids[0] if model_ids else "unconfigured",
        }

    def configuration_status(self) -> dict[str, Any]:
        status = local_provider_config_status()
        base_url = os.environ.get(LOCAL_BASE_URL_ENV, "").strip()
        base_url_is_local = bool(base_url) and _base_url_is_local(base_url)
        status["base_url_is_local"] = base_url_is_local
        if base_url and not base_url_is_local:
            status["base_url_reason"] = (
                f"{LOCAL_BASE_URL_ENV} is not a loopback/local endpoint; "
                "local_only retention is not honored"
            )
        return status
