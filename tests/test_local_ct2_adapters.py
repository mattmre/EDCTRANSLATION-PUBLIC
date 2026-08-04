from __future__ import annotations

import json
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from edc_translation.engines import ENGINE_REGISTRY
from edc_translation.engines.local_ct2_madlad import LocalCT2MADLADEngine
from edc_translation.engines.local_ct2_nllb import LocalCT2NLLBEngine
from edc_translation.engines.local_ct2_opus import LocalCT2OpusEngine
from edc_translation.service import list_engine_providers

ENGINE_CASES = (
    (LocalCT2OpusEngine, "local_ct2_opus", "CC-BY-4.0"),
    (LocalCT2NLLBEngine, "local_ct2_nllb", "CC-BY-NC-4.0"),
    (LocalCT2MADLADEngine, "local_ct2_madlad", "Apache-2.0"),
)


def _write_runtime_bundle(model_dir, license):
    model_bytes = b"verified-ct2-model"
    (model_dir / "source.spm").write_text("source", encoding="utf-8")
    (model_dir / "target.spm").write_text("target", encoding="utf-8")
    (model_dir / "model.bin").write_bytes(model_bytes)
    (model_dir / "config.json").write_text("{}", encoding="utf-8")
    (model_dir / "provenance.json").write_text(
        json.dumps(
            {
                "slsa_provenance_uri": "https://models.example/slsa.jsonl",
                "intoto_attestation_sha256": "a" * 64,
                "sbom_sha256": "b" * 64,
                "weights_sha256": sha256(model_bytes).hexdigest(),
                "license": license,
                "runtime_version": "4.5.0",
            }
        ),
        encoding="utf-8",
    )


def _configure_trust(monkeypatch, model_dir, engine_id, license_value):
    files = {
        name: sha256((model_dir / name).read_bytes()).hexdigest()
        for name in (
            "source.spm",
            "target.spm",
            "model.bin",
            "config.json",
            "provenance.json",
        )
    }
    manifest = model_dir.parent / f"{engine_id}-approved-manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "models": {
                    engine_id: {
                        "weights_sha256": files["model.bin"],
                        "provenance_sha256": files["provenance.json"],
                        "license": license_value,
                        "files": files,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(model_dir.parent))
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_TRUST_MANIFEST", str(manifest))
    monkeypatch.setenv(
        "EDC_TRANSLATION_MODEL_TRUST_MANIFEST_SHA256",
        sha256(manifest.read_bytes()).hexdigest(),
    )


def _clear_model_envs(monkeypatch):
    for engine_cls, _engine_id, _license in ENGINE_CASES:
        monkeypatch.delenv(engine_cls.model_dir_env, raising=False)


@pytest.mark.parametrize(("engine_cls", "engine_id", "license"), ENGINE_CASES)
def test_ct2_adapter_metadata_is_registered(
    engine_cls, engine_id, license, monkeypatch
):
    _clear_model_envs(monkeypatch)

    assert ENGINE_REGISTRY[engine_id] is engine_cls

    entry = next(
        provider for provider in list_engine_providers() if provider["id"] == engine_id
    )
    assert entry["family"] == "ct2_nmt"
    assert entry["is_local"] is True
    assert entry["is_cloud"] is False
    assert entry["license"] == license
    assert entry["provider_retention_class"] == "local_only"
    assert entry["weights_sha256"] == "not_loaded"


@pytest.mark.parametrize(("engine_cls", "engine_id", "_license"), ENGINE_CASES)
def test_ct2_adapters_fail_closed_without_model_dir(
    engine_cls,
    engine_id,
    _license,
    monkeypatch,
):
    _clear_model_envs(monkeypatch)

    with pytest.raises(RuntimeError, match=engine_id):
        engine_cls().translate_text(
            "hello",
            source_language="en",
            target_language="fr",
        )


@pytest.mark.parametrize(("engine_cls", "engine_id", "license"), ENGINE_CASES)
def test_ct2_adapters_read_model_sha256(engine_cls, engine_id, license, tmp_path):
    model_dir = tmp_path / engine_id
    model_dir.mkdir()
    digest = "d" * 64
    (model_dir / "MODEL_SHA256").write_text(f"{digest}\n", encoding="utf-8")

    provenance = engine_cls(model_dir=model_dir).model_provenance()

    assert provenance["weights_sha256"] == digest
    assert provenance["license"] == license
    assert provenance["runtime"] == "ctranslate2"
    assert provenance["runtime_version"] == "not_loaded"
    assert provenance["model_dir_env"] == engine_cls.model_dir_env


@pytest.mark.parametrize(("engine_cls", "engine_id", "_license"), ENGINE_CASES)
def test_ct2_adapters_use_fake_runtime(
    engine_cls, engine_id, _license, tmp_path, monkeypatch
):
    model_dir = tmp_path / engine_id
    model_dir.mkdir()
    _write_runtime_bundle(model_dir, _license)
    _configure_trust(monkeypatch, model_dir, engine_id, _license)

    class _Translator:
        def __init__(self, model_path: str, device: str) -> None:
            assert model_path != str(model_dir)
            assert (Path(model_path) / "model.bin").read_bytes() == b"verified-ct2-model"
            assert device == "cpu"

        def translate_batch(self, batch, **kwargs):
            assert batch == [["Hello", "world"]]
            assert kwargs["beam_size"] == 4
            return [SimpleNamespace(hypotheses=[[engine_id, "Bonjour", "monde"]])]

    class _SentencePiece:
        def __init__(self, model_file: str) -> None:
            self.model_file = model_file

        def encode(self, text: str, out_type=str):
            assert text == "Hello world"
            assert out_type is str
            return ["Hello", "world"]

        def decode(self, pieces):
            return " ".join(pieces)

    monkeypatch.setitem(
        sys.modules,
        "ctranslate2",
        SimpleNamespace(Translator=_Translator, __version__="4.5.0"),
    )
    monkeypatch.setitem(
        sys.modules,
        "sentencepiece",
        SimpleNamespace(SentencePieceProcessor=_SentencePiece),
    )

    result = engine_cls(model_dir=model_dir).translate_text(
        "Hello world",
        source_language="en",
        target_language="fr",
    )

    assert result.translated_text == f"{engine_id} Bonjour monde"
    assert result.confidence == 0.85
