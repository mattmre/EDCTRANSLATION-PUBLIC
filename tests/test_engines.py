from __future__ import annotations

import json

import pytest

from edc_translation.engines import ENGINE_REGISTRY, get_engine, iter_engines
from edc_translation.engines.base import EngineTranslation, TranslationEngine
from edc_translation.llm_live import (
    LIVE_SMOKE_ENV,
    LOCAL_BASE_URL_ENV,
    LOCAL_MODEL_IDS_ENV,
)
from edc_translation.models import EngineCapability
from edc_translation.providers import get_provider, list_providers


def test_builtin_engines_are_registered():
    assert {
        "passthrough",
        "stub",
        "deterministic_ci",
        "local_ct2_opus",
        "local_ct2_nllb",
        "local_ct2_madlad",
        "local_openai_compat",
        "openrouter_llm",
        "google_gemini",
    }.issubset(ENGINE_REGISTRY)


def test_registered_engines_have_capabilities():
    for engine_id, engine_cls in iter_engines():
        assert issubclass(engine_cls, TranslationEngine)
        assert isinstance(engine_cls.capability, EngineCapability)
        assert engine_cls.capability.id == engine_id


def test_get_engine_unknown_raises():
    with pytest.raises(KeyError):
        get_engine("missing-engine")


def test_passthrough_engine_preserves_text():
    engine = get_engine("passthrough")()
    result = engine.translate_text(
        "hello",
        source_language="en",
        target_language="fr",
    )
    assert isinstance(result, EngineTranslation)
    assert result.translated_text == "hello"


def test_deterministic_ci_engine_marks_language_pair():
    engine = get_engine("deterministic_ci")()
    result = engine.translate_text(
        "hello",
        source_language="en",
        target_language="fr",
    )
    assert result.translated_text == "hello [en->fr]"
    assert result.quality_score == 1.0


def test_engine_model_provenance_includes_license():
    engine = get_engine("passthrough")()
    provenance = engine.model_provenance()
    assert provenance["weights_sha256"] == "n/a"
    assert provenance["license"] == engine.capability.license


def test_local_openai_compat_requires_live_smoke_gate(monkeypatch):
    monkeypatch.delenv(LIVE_SMOKE_ENV, raising=False)
    monkeypatch.setenv(LOCAL_BASE_URL_ENV, "http://127.0.0.1:1234")
    monkeypatch.setenv(LOCAL_MODEL_IDS_ENV, "local-model")
    engine = get_engine("local_openai_compat")()
    with pytest.raises(RuntimeError, match=f"{LIVE_SMOKE_ENV}=1 is required"):
        engine.translate_text("hello", source_language="en", target_language="fr")


@pytest.mark.parametrize("gate", [" 1 ", "1\n", "true"])
def test_local_openai_compat_rejects_noncanonical_live_gate_before_call(
    monkeypatch, gate: str
) -> None:
    monkeypatch.setenv(LIVE_SMOKE_ENV, gate)
    monkeypatch.setenv(LOCAL_BASE_URL_ENV, "http://127.0.0.1:1234")
    monkeypatch.setenv(LOCAL_MODEL_IDS_ENV, "local-model")

    def unexpected_call(**_kwargs):  # pragma: no cover - must not be called
        raise AssertionError("provider call must not run for a noncanonical gate")

    monkeypatch.setattr(
        "edc_translation.engines.local_openai_compat.translate_with_openai_compatible_chat",
        unexpected_call,
    )

    with pytest.raises(RuntimeError, match=f"{LIVE_SMOKE_ENV}=1 is required"):
        get_engine("local_openai_compat")().translate_text(
            "hello", source_language="en", target_language="fr"
        )


def test_local_openai_compat_rejects_non_local_base_url(monkeypatch):
    monkeypatch.setenv(LIVE_SMOKE_ENV, "1")
    monkeypatch.setenv(LOCAL_BASE_URL_ENV, "https://api.remote.example")
    monkeypatch.setenv(LOCAL_MODEL_IDS_ENV, "local-model")
    engine = get_engine("local_openai_compat")()
    with pytest.raises(RuntimeError, match="must be a loopback/local endpoint"):
        engine.translate_text("hello", source_language="en", target_language="fr")


def test_local_openai_compat_rejected_url_status_does_not_echo_credentials(
    monkeypatch,
) -> None:
    secret = "provider-password"
    rejected_url = f"http://user:{secret}@127.0.0.1:1234/v1"
    monkeypatch.setenv(LIVE_SMOKE_ENV, "1")
    monkeypatch.setenv(LOCAL_BASE_URL_ENV, rejected_url)
    monkeypatch.setenv(LOCAL_MODEL_IDS_ENV, "local-model")

    status = get_engine("local_openai_compat")().configuration_status()
    rendered = json.dumps(status)

    assert status["detail"] == "local_provider_base_url_rejected"
    assert secret not in rendered
    assert rejected_url not in rendered


def test_local_openai_compat_rejects_duplicate_models_before_call(monkeypatch):
    monkeypatch.setenv(LIVE_SMOKE_ENV, "1")
    monkeypatch.setenv(LOCAL_BASE_URL_ENV, "http://127.0.0.1:1234")
    monkeypatch.setenv(LOCAL_MODEL_IDS_ENV, "duplicate,duplicate")

    def unexpected_call(**_kwargs):  # pragma: no cover - must not be called
        raise AssertionError("provider call must not run for invalid configuration")

    monkeypatch.setattr(
        "edc_translation.engines.local_openai_compat.translate_with_openai_compatible_chat",
        unexpected_call,
    )
    engine = get_engine("local_openai_compat")()

    with pytest.raises(RuntimeError, match="contains duplicate model IDs"):
        engine.translate_text("hello", source_language="en", target_language="fr")


def test_local_openai_compat_rejects_mock_model_before_call(monkeypatch) -> None:
    monkeypatch.setenv(LIVE_SMOKE_ENV, "1")
    monkeypatch.setenv(LOCAL_BASE_URL_ENV, "http://127.0.0.1:1234")
    monkeypatch.setenv(LOCAL_MODEL_IDS_ENV, "edc-local-smoke")

    def unexpected_call(**_kwargs):  # pragma: no cover - must not be called
        raise AssertionError("provider call must not run for mock configuration")

    monkeypatch.setattr(
        "edc_translation.engines.local_openai_compat.translate_with_openai_compatible_chat",
        unexpected_call,
    )

    with pytest.raises(RuntimeError, match="mock local provider"):
        get_engine("local_openai_compat")().translate_text(
            "hello", source_language="en", target_language="fr"
        )


def test_local_openai_compat_configuration_status_flags_locality(monkeypatch):
    monkeypatch.setenv(LOCAL_MODEL_IDS_ENV, "local-model")
    monkeypatch.setenv(LOCAL_BASE_URL_ENV, "http://localhost:1234")
    engine = get_engine("local_openai_compat")()
    status = engine.configuration_status()
    assert status["base_url_is_local"] is True
    assert "base_url_reason" not in status

    monkeypatch.setenv(LOCAL_BASE_URL_ENV, "https://api.remote.example")
    status = engine.configuration_status()
    assert status["base_url_is_local"] is False
    assert "loopback/local" in status["base_url_reason"]


def test_provider_compatibility_uses_engine_registry():
    provider = get_provider("stub")
    assert provider.metadata.id == "stub"
    assert provider.translate(
        "hello",
        source_language="en",
        target_language="fr",
    ).translated_text == "[stub:fr] hello"
    ids = {metadata.id for metadata in list_providers()}
    assert "deterministic_ci" in ids
