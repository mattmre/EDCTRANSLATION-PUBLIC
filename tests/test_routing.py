from __future__ import annotations

import json
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from edc_translation.contracts import validate_payload
from edc_translation.engines.local_ct2_opus import LocalCT2OpusEngine
from edc_translation.models import TranslationRequest
from edc_translation.routing import (
    AUTO_PROVIDER_ID,
    EngineRoutingPolicy,
    RoutingError,
    diagnose_auto_route,
    engine_availability,
    enforce_nc_license_policy,
    resolve_provider_id,
    select_auto_provider_id,
)
from edc_translation.service import translate_document_bundle

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


def _request(src: str = "en", tgt: str = "fr") -> TranslationRequest:
    return TranslationRequest(src_lang=src, tgt_lang=tgt, tenant_id="test")


def _document_bundle() -> dict:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _model_dir(tmp_path: Path, name: str) -> Path:
    model_dir = tmp_path / name
    model_dir.mkdir()
    (model_dir / "source.spm").write_text("source", encoding="utf-8")
    (model_dir / "target.spm").write_text("target", encoding="utf-8")
    model_bytes = b"trusted-routing-test-model"
    (model_dir / "model.bin").write_bytes(model_bytes)
    (model_dir / "config.json").write_text("{}", encoding="utf-8")
    license_value = {
        "opus": "CC-BY-4.0",
        "nllb": "CC-BY-NC-4.0",
        "madlad": "Apache-2.0",
    }[name]
    (model_dir / "provenance.json").write_text(
        json.dumps(
            {
                "slsa_provenance_uri": "https://models.example/test.intoto.jsonl",
                "intoto_attestation_sha256": "a" * 64,
                "sbom_sha256": "b" * 64,
                "weights_sha256": sha256(model_bytes).hexdigest(),
                "license": license_value,
                "runtime_version": "4.5.0",
            }
        ),
        encoding="utf-8",
    )
    return model_dir


def _trust_model(
    monkeypatch, model_dir: Path, engine_id: str, license_value: str
) -> None:
    names = ("source.spm", "target.spm", "model.bin", "config.json", "provenance.json")
    files = {
        name: sha256((model_dir / name).read_bytes()).hexdigest() for name in names
    }
    manifest = model_dir.parent / "approved-models.json"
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


def _install_fake_ct2(monkeypatch, model_dir: Path, marker: str = "auto") -> None:
    class _Translator:
        def __init__(self, model_path: str, device: str) -> None:
            # Runtime loading uses a digest-verified private snapshot rather
            # than handing the mutable configured directory to CT2.
            runtime_dir = Path(model_path).resolve()
            assert runtime_dir != model_dir.resolve()
            assert {path.name for path in runtime_dir.iterdir() if path.is_file()} == {
                "source.spm",
                "target.spm",
                "model.bin",
                "config.json",
                "provenance.json",
            }
            assert (runtime_dir / "model.bin").read_bytes() == (
                model_dir / "model.bin"
            ).read_bytes()
            assert device == "cpu"

        def translate_batch(self, batch, **kwargs):
            del kwargs
            return [
                SimpleNamespace(hypotheses=[[marker] + tokenized])
                for tokenized in batch
            ]

    class _SentencePiece:
        def __init__(self, model_file: str) -> None:
            self.model_file = model_file

        def encode(self, text: str, out_type=str):
            assert out_type is str
            return text.split()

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


def test_explicit_provider_id_bypasses_auto_routing(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)

    assert resolve_provider_id("stub", _request()) == "stub"


def test_auto_routes_same_language_to_passthrough(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)

    assert select_auto_provider_id(_request(src="en", tgt="en")) == "passthrough"


def test_diagnose_auto_route_explains_same_language_passthrough(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)

    diagnostics = diagnose_auto_route(_request(src="en", tgt="en"))

    assert diagnostics["selected_provider_id"] == "passthrough"
    assert diagnostics["candidates"][0]["id"] == "passthrough"
    assert diagnostics["candidates"][0]["reason"] == "same-language passthrough"


def test_auto_rejects_cross_language_when_no_model_dirs_configured(monkeypatch):
    for env in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(env, raising=False)

    with pytest.raises(RoutingError, match="No auto-routeable"):
        select_auto_provider_id(_request())


def test_auto_routing_error_carries_diagnostics(monkeypatch):
    for env in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(env, raising=False)

    with pytest.raises(RoutingError) as exc_info:
        select_auto_provider_id(_request())

    diagnostics = exc_info.value.diagnostics
    assert diagnostics["provider_id"] == "auto"
    assert diagnostics["source_language"] == "en"
    assert diagnostics["target_language"] == "fr"
    assert diagnostics["selected_provider_id"] is None
    assert any(
        candidate["id"] == "local_ct2_opus"
        and candidate["reason"] == "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR is unset"
        for candidate in diagnostics["candidates"]
    )


def test_diagnose_auto_route_reports_unconfigured_candidates(monkeypatch):
    for env in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(env, raising=False)

    diagnostics = diagnose_auto_route(_request())
    reasons = {
        candidate["id"]: candidate["reason"] for candidate in diagnostics["candidates"]
    }

    assert diagnostics["selected_provider_id"] is None
    assert (
        reasons["local_ct2_opus"] == "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR is unset"
    )
    assert reasons["local_ct2_nllb"] == "NC license blocked"


def test_engine_availability_requires_tokenizer_files(tmp_path, monkeypatch):
    model_dir = tmp_path / "missing-tokenizers"
    model_dir.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(model_dir))

    availability = engine_availability(LocalCT2OpusEngine)

    assert availability.available is False
    assert "source.spm" in availability.reason
    assert "target.spm" in availability.reason


def test_auto_routes_to_configured_opus_model_dir(tmp_path, monkeypatch):
    model_dir = _model_dir(tmp_path, "opus")
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(model_dir))
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR", raising=False)

    selected = select_auto_provider_id(_request())

    assert selected == "local_ct2_opus"


def test_diagnose_auto_route_marks_selected_engine(tmp_path, monkeypatch):
    model_dir = _model_dir(tmp_path, "opus")
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(model_dir))
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR", raising=False)

    diagnostics = diagnose_auto_route(_request())
    selected = next(
        candidate
        for candidate in diagnostics["candidates"]
        if candidate["id"] == "local_ct2_opus"
    )

    assert diagnostics["selected_provider_id"] == "local_ct2_opus"
    assert selected["eligible"] is True
    assert selected["selected"] is True
    assert selected["reason"] == "selected"


def test_auto_blocks_nc_licensed_nllb_by_default(tmp_path, monkeypatch):
    model_dir = _model_dir(tmp_path, "nllb")
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR", str(model_dir))
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR", raising=False)

    with pytest.raises(RoutingError, match="NC license blocked"):
        select_auto_provider_id(
            _request(),
            policy=EngineRoutingPolicy(preferred_engine_ids=("local_ct2_nllb",)),
        )


def test_auto_can_allow_nc_licensed_nllb(tmp_path, monkeypatch):
    model_dir = _model_dir(tmp_path, "nllb")
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR", str(model_dir))
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR", raising=False)

    selected = select_auto_provider_id(
        _request(),
        policy=EngineRoutingPolicy(
            allow_nc_licensed=True,
            preferred_engine_ids=("local_ct2_nllb",),
        ),
    )

    assert selected == "local_ct2_nllb"


def test_translate_document_bundle_auto_uses_routed_engine(tmp_path, monkeypatch):
    model_dir = _model_dir(tmp_path, "opus")
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(model_dir))
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR", raising=False)
    _trust_model(monkeypatch, model_dir, "local_ct2_opus", "CC-BY-4.0")
    _install_fake_ct2(monkeypatch, model_dir)

    bundle = translate_document_bundle(
        _document_bundle(),
        target_language="fr",
        provider_id=AUTO_PROVIDER_ID,
    )

    validate_payload(bundle, "translation-bundle-v1")
    assert bundle["engine_provider"]["id"] == "local_ct2_opus"
    assert bundle["translated_spans"][0]["translated_text"].startswith("auto")


def test_explicit_nc_provider_blocked_without_allow_nc(monkeypatch):
    """Explicit CC-BY-NC engines must not fail open past EngineRoutingPolicy."""

    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR", raising=False)

    with pytest.raises(RoutingError, match="NC license blocked") as exc_info:
        resolve_provider_id(
            "local_ct2_nllb",
            _request(),
            policy=EngineRoutingPolicy(allow_nc_licensed=False),
        )

    assert exc_info.value.diagnostics["reason"] == "NC license blocked"
    assert exc_info.value.diagnostics["provider_id"] == "local_ct2_nllb"


def test_explicit_nc_provider_allowed_with_policy_flag():
    """Allowed path resolves without requiring a model download/availability check."""

    selected = resolve_provider_id(
        "local_ct2_nllb",
        _request(),
        policy=EngineRoutingPolicy(allow_nc_licensed=True),
    )
    assert selected == "local_ct2_nllb"
    # Re-check helper is a no-op when NC is authorized.
    enforce_nc_license_policy(
        "local_ct2_nllb",
        policy=EngineRoutingPolicy(allow_nc_licensed=True),
    )


def test_explicit_non_nc_provider_unaffected_by_nc_policy():
    assert (
        resolve_provider_id(
            "stub",
            _request(),
            policy=EngineRoutingPolicy(allow_nc_licensed=False),
        )
        == "stub"
    )
