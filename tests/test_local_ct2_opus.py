from __future__ import annotations

import json
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from edc_translation.contracts import validate_payload
from edc_translation.engines import ENGINE_REGISTRY, get_engine
from edc_translation.engines.local_ct2_opus import LocalCT2OpusEngine
from edc_translation.provenance import ProvenanceMissingError
from edc_translation.service import list_engine_providers, translate_document_bundle

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


def _write_runtime_bundle(model_dir: Path, *, license: str = "CC-BY-4.0") -> None:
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


def _configure_trust(
    monkeypatch, model_dir: Path, *, engine_id: str = "local_ct2_opus"
) -> None:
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
    provenance = json.loads((model_dir / "provenance.json").read_text(encoding="utf-8"))
    manifest = model_dir.parent / f"{engine_id}-approved-manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "models": {
                    engine_id: {
                        "weights_sha256": files["model.bin"],
                        "provenance_sha256": files["provenance.json"],
                        "license": provenance["license"],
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


def test_local_ct2_opus_is_registered_with_local_metadata(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)

    assert ENGINE_REGISTRY["local_ct2_opus"] is LocalCT2OpusEngine

    entry = next(
        provider
        for provider in list_engine_providers()
        if provider["id"] == "local_ct2_opus"
    )

    assert entry["family"] == "ct2_nmt"
    assert entry["is_local"] is True
    assert entry["is_cloud"] is False
    assert entry["license"] == "CC-BY-4.0"
    assert entry["provider_retention_class"] == "local_only"
    assert entry["weights_sha256"] == "not_loaded"


def test_local_ct2_opus_fails_closed_without_model_dir(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)
    engine = get_engine("local_ct2_opus")()

    with pytest.raises(RuntimeError, match="model directory"):
        engine.translate_text(
            "hello",
            source_language="en",
            target_language="fr",
        )


def test_local_ct2_opus_fails_closed_without_optional_runtime(tmp_path, monkeypatch):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    _write_runtime_bundle(model_dir)
    _configure_trust(monkeypatch, model_dir)

    with mock.patch.dict(
        sys.modules,
        {"ctranslate2": None, "sentencepiece": None},
    ):
        engine = LocalCT2OpusEngine(model_dir=model_dir)
        with pytest.raises(RuntimeError, match="ctranslate2"):
            engine.translate_text(
                "hello",
                source_language="en",
                target_language="fr",
            )


def test_local_ct2_opus_model_provenance_reads_model_files(tmp_path):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    digest = "a" * 64
    (model_dir / "MODEL_SHA256").write_text(f"{digest}\n", encoding="utf-8")

    provenance = LocalCT2OpusEngine(model_dir=model_dir).model_provenance()

    assert provenance["weights_sha256"] == digest
    assert provenance["license"] == "CC-BY-4.0"
    assert provenance["runtime"] == "ctranslate2"
    assert provenance["runtime_version"] == "not_loaded"
    assert provenance["model_dir_configured"] is True


def test_local_ct2_opus_loads_valid_provenance_json(tmp_path):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    payload = {
        "slsa_provenance_uri": "https://models.example/opus/slsa.intoto.jsonl",
        "intoto_attestation_sha256": "A" * 64,
        "sbom_sha256": "B" * 64,
        "weights_sha256": "C" * 64,
        "license": "CC-BY-4.0",
        "runtime_version": "4.6.1",
        "extra": "preserved",
    }
    (model_dir / "provenance.json").write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    provenance = LocalCT2OpusEngine(model_dir=model_dir).model_provenance()

    assert provenance["weights_sha256"] == "c" * 64
    assert provenance["intoto_attestation_sha256"] == "a" * 64
    assert provenance["sbom_sha256"] == "b" * 64
    assert provenance["runtime_version"] == "4.6.1"
    assert provenance["extra"] == "preserved"


def test_local_ct2_opus_rejects_incomplete_provenance_json(tmp_path):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    payload = {
        "weights_sha256": "c" * 64,
        "license": "CC-BY-4.0",
        "runtime_version": "4.6.1",
    }
    (model_dir / "provenance.json").write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    with pytest.raises(ProvenanceMissingError, match="slsa_provenance_uri"):
        LocalCT2OpusEngine(model_dir=model_dir).model_provenance()


def test_local_ct2_opus_runtime_rejects_missing_provenance_before_import(
    tmp_path,
    monkeypatch,
):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    _write_runtime_bundle(model_dir)
    (model_dir / "provenance.json").unlink()
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(tmp_path))
    monkeypatch.setitem(sys.modules, "ctranslate2", None)
    monkeypatch.setitem(sys.modules, "sentencepiece", None)

    with pytest.raises(FileNotFoundError, match="provenance.json"):
        LocalCT2OpusEngine(model_dir=model_dir).translate_text(
            "hello", source_language="en", target_language="fr"
        )


def test_local_ct2_runtime_requires_external_trust_anchor(tmp_path, monkeypatch):
    model_dir = tmp_path / "cache" / "opus"
    model_dir.mkdir(parents=True)
    _write_runtime_bundle(model_dir)
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(model_dir.parent))
    monkeypatch.delenv("EDC_TRANSLATION_MODEL_TRUST_MANIFEST", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_MODEL_TRUST_MANIFEST_SHA256", raising=False)

    with pytest.raises(RuntimeError, match="MODEL_TRUST_MANIFEST"):
        LocalCT2OpusEngine(model_dir=model_dir).translate_text(
            "hello", source_language="en", target_language="fr"
        )


def test_local_ct2_runtime_rejects_symlinked_artifact_escape(tmp_path, monkeypatch):
    model_dir = tmp_path / "cache" / "opus"
    model_dir.mkdir(parents=True)
    _write_runtime_bundle(model_dir)
    outside = tmp_path / "outside.bin"
    outside.write_bytes((model_dir / "model.bin").read_bytes())
    (model_dir / "model.bin").unlink()
    try:
        (model_dir / "model.bin").symlink_to(outside)
    except OSError:
        pytest.skip("host does not permit symlink creation")
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(model_dir.parent))

    with pytest.raises(RuntimeError, match="must not be a symlink"):
        LocalCT2OpusEngine(model_dir=model_dir).translate_text(
            "hello", source_language="en", target_language="fr"
        )


def test_local_ct2_runtime_rejects_coordinated_weights_and_provenance_replacement(
    tmp_path, monkeypatch
):
    model_dir = tmp_path / "cache" / "opus"
    model_dir.mkdir(parents=True)
    _write_runtime_bundle(model_dir)
    _configure_trust(monkeypatch, model_dir)
    replacement = b"attacker-controlled-model"
    (model_dir / "model.bin").write_bytes(replacement)
    provenance = json.loads((model_dir / "provenance.json").read_text(encoding="utf-8"))
    provenance["weights_sha256"] = sha256(replacement).hexdigest()
    (model_dir / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")

    with pytest.raises(RuntimeError, match="approved model artifact checksum mismatch"):
        LocalCT2OpusEngine(model_dir=model_dir).translate_text(
            "hello", source_language="en", target_language="fr"
        )


def test_local_ct2_opus_runtime_rejects_model_checksum_before_construction(
    tmp_path,
    monkeypatch,
):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    _write_runtime_bundle(model_dir)
    _configure_trust(monkeypatch, model_dir)
    (model_dir / "model.bin").write_bytes(b"tampered")

    class _Translator:
        def __init__(self, *args, **kwargs):
            raise AssertionError("unverified model must not reach CTranslate2")

    monkeypatch.setitem(
        sys.modules, "ctranslate2", SimpleNamespace(Translator=_Translator)
    )
    monkeypatch.setitem(sys.modules, "sentencepiece", SimpleNamespace())

    with pytest.raises(RuntimeError, match="checksum mismatch"):
        LocalCT2OpusEngine(model_dir=model_dir).translate_text(
            "hello", source_language="en", target_language="fr"
        )


def test_local_ct2_opus_runtime_rejects_unapproved_license(tmp_path, monkeypatch):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    _write_runtime_bundle(model_dir, license="LicenseRef-Unknown")
    _configure_trust(monkeypatch, model_dir)

    with pytest.raises(RuntimeError, match="does not match approved engine license"):
        LocalCT2OpusEngine(model_dir=model_dir).translate_text(
            "hello", source_language="en", target_language="fr"
        )


def test_local_ct2_opus_uses_fake_ct2_runtime(tmp_path, monkeypatch):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    _write_runtime_bundle(model_dir)
    _configure_trust(monkeypatch, model_dir)

    class _Translator:
        def __init__(self, model_path: str, device: str) -> None:
            assert model_path != str(model_dir)
            assert (Path(model_path) / "model.bin").read_bytes() == b"verified-ct2-model"
            assert device == "cpu"

        def translate_batch(self, batch, **kwargs):
            assert batch == [["Hello", "world"]]
            assert kwargs["beam_size"] == 4
            return [SimpleNamespace(hypotheses=[["Bonjour", "monde"]])]

    class _SentencePiece:
        def __init__(self, model_file: str) -> None:
            self.model_file = model_file

        def encode(self, text: str, out_type=str):
            assert text == "Hello world"
            assert out_type is str
            return ["Hello", "world"]

        def decode(self, pieces):
            assert pieces == ["Bonjour", "monde"]
            return "Bonjour monde"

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

    engine = LocalCT2OpusEngine(model_dir=model_dir)
    result = engine.translate_text(
        "Hello world",
        source_language="en",
        target_language="fr",
    )

    assert result.translated_text == "Bonjour monde"
    assert result.confidence == 0.85


def test_local_ct2_runtime_loads_verified_snapshot_when_cache_changes_at_boundary(
    tmp_path, monkeypatch
):
    model_dir = tmp_path / "cache" / "opus"
    model_dir.mkdir(parents=True)
    _write_runtime_bundle(model_dir)
    _configure_trust(monkeypatch, model_dir)

    class _Translator:
        def __init__(self, model_path: str, device: str) -> None:
            del device
            assert Path(model_path) != model_dir
            # Simulate a cache mutation precisely at native construction. The
            # constructor must already point at the approved private snapshot.
            (model_dir / "model.bin").write_bytes(b"swapped-after-verification")
            assert (Path(model_path) / "model.bin").read_bytes() == b"verified-ct2-model"

        def translate_batch(self, batch, **kwargs):
            del kwargs
            return [SimpleNamespace(hypotheses=[tokens]) for tokens in batch]

    class _SentencePiece:
        def __init__(self, model_file: str) -> None:
            assert Path(model_file).parent != model_dir
            assert Path(model_file).read_text(encoding="utf-8") in {"source", "target"}

        def encode(self, text, out_type=str):
            del out_type
            return [text]

        def decode(self, tokens):
            return " ".join(tokens)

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

    engine = LocalCT2OpusEngine(model_dir=model_dir)
    result = engine.translate_text("hello", source_language="en", target_language="fr")
    snapshot_path = Path(engine._runtime_snapshot.name)  # type: ignore[union-attr]

    assert result.translated_text == "hello"
    assert snapshot_path.is_dir()
    engine.close()
    assert not snapshot_path.exists()
    assert engine.runtime_info() == {"runtime": "ctranslate2", "version": "4.5.0"}


def test_local_ct2_opus_service_path_emits_valid_translation_bundle(
    tmp_path,
    monkeypatch,
):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    _write_runtime_bundle(model_dir)
    _configure_trust(monkeypatch, model_dir)
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(model_dir))
    snapshot_paths: list[Path] = []

    class _Translator:
        def __init__(self, model_path: str, device: str) -> None:
            snapshot_paths.append(Path(model_path))
            assert model_path != str(model_dir)
            assert (Path(model_path) / "model.bin").read_bytes() == b"verified-ct2-model"
            assert device == "cpu"

        def translate_batch(self, batch, **kwargs):
            del kwargs
            return [
                SimpleNamespace(hypotheses=[["fr:"] + tokenized]) for tokenized in batch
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
    document = json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )

    bundle = translate_document_bundle(
        document,
        target_language="fr",
        provider_id="local_ct2_opus",
    )

    validate_payload(bundle, "translation-bundle-v1")
    assert bundle["engine_provider"]["id"] == "local_ct2_opus"
    assert bundle["engine_provider"]["family"] == "ct2_nmt"
    assert bundle["translated_spans"][0]["translated_text"].startswith("fr:")
    assert len(snapshot_paths) == 1
    assert not snapshot_paths[0].exists()


def test_local_ct2_opus_service_path_cleans_snapshot_on_translation_failure(
    tmp_path,
    monkeypatch,
):
    model_dir = tmp_path / "opus"
    model_dir.mkdir()
    _write_runtime_bundle(model_dir)
    _configure_trust(monkeypatch, model_dir)
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", str(model_dir))
    snapshot_paths: list[Path] = []

    class _Translator:
        def __init__(self, model_path: str, device: str) -> None:
            del device
            snapshot_paths.append(Path(model_path))

        def translate_batch(self, batch, **kwargs):
            del batch, kwargs
            raise RuntimeError("native translation failed")

    class _SentencePiece:
        def __init__(self, model_file: str) -> None:
            del model_file

        def encode(self, text: str, out_type=str):
            del out_type
            return text.split()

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
    document = json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )

    with pytest.raises(RuntimeError, match="native translation failed"):
        translate_document_bundle(
            document,
            target_language="fr",
            provider_id="local_ct2_opus",
        )

    assert len(snapshot_paths) == 1
    assert not snapshot_paths[0].exists()
