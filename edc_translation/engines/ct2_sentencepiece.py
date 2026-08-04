"""Shared lazy CTranslate2/SentencePiece adapter machinery."""

from __future__ import annotations

import json
import os
import stat
import tempfile
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from typing import Any, ClassVar

from edc_translation.engines.base import EngineTranslation, TranslationEngine
from edc_translation.provenance import load_model_provenance_from_dir

DEVICE_ENV = "EDC_TRANSLATION_CT2_DEVICE"
MODEL_CACHE_ENV = "EDC_TRANSLATION_MODEL_CACHE_DIR"
TRUST_MANIFEST_ENV = "EDC_TRANSLATION_MODEL_TRUST_MANIFEST"
TRUST_MANIFEST_SHA_ENV = "EDC_TRANSLATION_MODEL_TRUST_MANIFEST_SHA256"
CT2_RUNTIME_ARTIFACTS = (
    "source.spm",
    "target.spm",
    "model.bin",
    "config.json",
    "provenance.json",
)


def validate_ct2_model_bundle(
    model_dir: str | os.PathLike[str],
    *,
    engine_id: str,
    expected_license: str,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Apply the runtime trust boundary without constructing native CT2 objects."""
    snapshot, _snapshot_dir, provenance = _validated_runtime_snapshot(
        Path(model_dir),
        engine_id=engine_id,
        expected_license=expected_license,
        artifact_names=CT2_RUNTIME_ARTIFACTS,
        env=env,
    )
    snapshot.cleanup()
    return provenance


class CT2SentencePieceEngine(TranslationEngine):
    """Base class for local CT2 engines with SentencePiece tokenizers."""

    model_dir_env: ClassVar[str]
    tokenizer_files: ClassVar[tuple[str, str]] = ("source.spm", "target.spm")
    confidence: ClassVar[float] = 0.85

    def __init__(
        self,
        model_dir: str | os.PathLike[str] | None = None,
        *,
        device: str | None = None,
    ) -> None:
        configured_dir = (
            str(model_dir)
            if model_dir is not None
            else os.getenv(self.model_dir_env, "")
        )
        self._model_dir = Path(configured_dir) if configured_dir else None
        self._device = device or os.getenv(DEVICE_ENV, "cpu")
        self._translator: Any | None = None
        self._source_tokenizer: Any | None = None
        self._target_tokenizer: Any | None = None
        self._runtime_version = "not_loaded"
        self._provenance: dict[str, Any] | None = None
        self._runtime_snapshot: tempfile.TemporaryDirectory[str] | None = None

    def close(self) -> None:
        """Release the private verified runtime snapshot."""

        self._translator = None
        self._source_tokenizer = None
        self._target_tokenizer = None
        if self._runtime_snapshot is not None:
            self._runtime_snapshot.cleanup()
            self._runtime_snapshot = None

    def translate_text(
        self,
        text: str,
        *,
        source_language: str,
        target_language: str,
    ) -> EngineTranslation:
        """Translate one span with the loaded CT2 model.

        Local CT2 decoding intentionally uses a fixed ``beam_size=4`` (and
        ``max_decoding_length=256``). The ``beam_size`` / ``seed`` / ``glossary``
        parameters accepted by ``translate_spans`` / ``span_adapter.translate_spans``
        exist to mirror the external OCR contract and are not threaded into the
        local decoder; non-default values passed there do not affect CT2 output.
        """

        del source_language, target_language

        self._ensure_loaded()
        assert self._translator is not None
        assert self._source_tokenizer is not None
        assert self._target_tokenizer is not None

        tokenized = self._source_tokenizer.encode(text, out_type=str)
        # Fixed local decoding parameters; the span-adapter beam_size is not
        # threaded here (see translate_text docstring / OCR-contract note).
        result = self._translator.translate_batch(
            [tokenized],
            beam_size=4,
            max_decoding_length=256,
            replace_unknowns=True,
        )[0]
        translated_text = self._target_tokenizer.decode(result.hypotheses[0])
        return EngineTranslation(
            translated_text=translated_text,
            confidence=self.confidence,
            quality_score=None,
        )

    def model_provenance(self) -> dict[str, Any]:
        if self._provenance is not None:
            return self._provenance

        payload = self._load_model_provenance_file()
        if payload is None:
            payload = {
                "weights_sha256": self._model_sha256(),
                "license": self.capability.license,
                "runtime": "ctranslate2",
                "runtime_version": self.runtime_info()["version"],
                "model_dir_env": self.model_dir_env,
                "model_dir_configured": self._model_dir is not None,
            }
        self._provenance = payload
        return self._provenance

    def runtime_info(self) -> dict[str, str]:
        return {"runtime": "ctranslate2", "version": self._runtime_version}

    def _ensure_loaded(self) -> None:
        if self._translator is not None:
            return
        if self._model_dir is None:
            raise RuntimeError(
                f"{self.capability.id} requires a model directory. "
                f"Set {self.model_dir_env} or pass model_dir explicitly."
            )

        source_file, target_file = self.tokenizer_files
        snapshot, snapshot_dir, provenance = _validated_runtime_snapshot(
            self._model_dir,
            engine_id=self.capability.id,
            expected_license=self.capability.license,
            artifact_names=(
                source_file,
                target_file,
                "model.bin",
                "config.json",
                "provenance.json",
            ),
        )
        source_spm = snapshot_dir / source_file
        target_spm = snapshot_dir / target_file

        try:
            try:
                import ctranslate2
                import sentencepiece as spm
            except ImportError as exc:
                raise RuntimeError(
                    f"{self.capability.id} requires optional dependencies: "
                    "ctranslate2 and sentencepiece"
                ) from exc

            self._runtime_version = str(
                getattr(ctranslate2, "__version__", "unknown")
            )
            self._translator = ctranslate2.Translator(
                str(snapshot_dir),
                device=self._device,
            )
            self._source_tokenizer = spm.SentencePieceProcessor(
                model_file=str(source_spm)
            )
            self._target_tokenizer = spm.SentencePieceProcessor(
                model_file=str(target_spm)
            )
        except Exception:
            self._translator = None
            self._source_tokenizer = None
            self._target_tokenizer = None
            snapshot.cleanup()
            raise
        self._runtime_snapshot = snapshot
        self._provenance = provenance

    def _trusted_runtime_artifacts(
        self, names: tuple[str, ...]
    ) -> tuple[Path, dict[str, Path]]:
        assert self._model_dir is not None
        return _trusted_runtime_artifacts(self._model_dir, names)

    def _load_model_provenance_file(self) -> dict[str, Any] | None:
        if self._model_dir is None:
            return None

        try:
            return load_model_provenance_from_dir(self._model_dir)
        except FileNotFoundError:
            return None

    def _model_sha256(self) -> str:
        if self._model_dir is None:
            return "not_loaded"

        sha_path = self._model_dir / "MODEL_SHA256"
        if not sha_path.is_file():
            return "not_loaded"
        return sha_path.read_text(encoding="utf-8").strip() or "not_loaded"


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _trusted_runtime_artifacts(
    configured_dir: Path,
    names: tuple[str, ...],
    *,
    env: Mapping[str, str] | None = None,
) -> tuple[Path, dict[str, Path]]:
    runtime_env = os.environ if env is None else env
    cache_value = runtime_env.get(MODEL_CACHE_ENV, "").strip()
    if not cache_value:
        raise RuntimeError(f"{MODEL_CACHE_ENV} is required for CT2 runtime loading")
    cache = Path(cache_value).resolve(strict=True)
    if configured_dir.is_symlink():
        raise RuntimeError("CT2 model directory must not be a symlink")
    model_dir = configured_dir.resolve(strict=True)
    try:
        model_dir.relative_to(cache)
    except ValueError as exc:
        raise RuntimeError("CT2 model directory is outside the trusted model cache") from exc
    artifacts: dict[str, Path] = {}
    for name in names:
        candidate = model_dir / name
        if candidate.is_symlink():
            raise RuntimeError(f"CT2 runtime artifact must not be a symlink: {name}")
        resolved = candidate.resolve(strict=True)
        try:
            resolved.relative_to(cache)
        except ValueError as exc:
            raise RuntimeError(
                f"CT2 runtime artifact is outside the trusted model cache: {name}"
            ) from exc
        artifacts[name] = resolved
    return model_dir, artifacts


def _validated_runtime_snapshot(
    configured_dir: Path,
    *,
    engine_id: str,
    expected_license: str,
    artifact_names: tuple[str, ...],
    env: Mapping[str, str] | None = None,
) -> tuple[tempfile.TemporaryDirectory[str], Path, dict[str, Any]]:
    model_dir, artifacts = _trusted_runtime_artifacts(
        configured_dir,
        artifact_names,
        env=env,
    )
    approved = _load_trust_anchor(engine_id, model_dir, env=env)
    snapshot, snapshot_dir = _verified_runtime_snapshot(artifacts, approved["files"])
    try:
        provenance = load_model_provenance_from_dir(
            snapshot_dir,
            enforce_supply_chain=True,
            allow_unloaded_weights=False,
        )
        actual_digest = _file_sha256(snapshot_dir / "model.bin")
        if (
            provenance["weights_sha256"] != actual_digest
            or approved["weights_sha256"] != actual_digest
        ):
            raise RuntimeError("CT2 model.bin checksum mismatch")
        if (
            provenance["license"] != expected_license
            or approved["license"] != expected_license
        ):
            raise RuntimeError("CT2 model license does not match approved engine license")
        return snapshot, snapshot_dir, provenance
    except Exception:
        snapshot.cleanup()
        raise


def _load_trust_anchor(
    engine_id: str,
    model_dir: Path,
    *,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    runtime_env = os.environ if env is None else env
    manifest_value = runtime_env.get(TRUST_MANIFEST_ENV, "").strip()
    expected_digest = runtime_env.get(TRUST_MANIFEST_SHA_ENV, "").strip().lower()
    if not manifest_value or not expected_digest:
        raise RuntimeError(
            f"{TRUST_MANIFEST_ENV} and {TRUST_MANIFEST_SHA_ENV} are required"
        )
    manifest_path = Path(manifest_value).resolve(strict=True)
    if manifest_path == model_dir or manifest_path.is_relative_to(model_dir):
        raise RuntimeError("model trust manifest must be outside the model directory")
    manifest_bytes = manifest_path.read_bytes()
    if sha256(manifest_bytes).hexdigest() != expected_digest:
        raise RuntimeError("model trust manifest checksum mismatch")
    try:
        payload = json.loads(manifest_bytes)
        entry = payload["models"][engine_id]
        approved_files = entry["files"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise RuntimeError(
            "model trust manifest is invalid or missing the engine"
        ) from exc
    if not isinstance(approved_files, dict):
        raise RuntimeError("model trust manifest files must be an object")
    provenance_digest = str(approved_files.get("provenance.json", "")).lower()
    if str(entry.get("provenance_sha256", "")).lower() != provenance_digest:
        raise RuntimeError("approved provenance checksum mismatch")
    return {
        "weights_sha256": str(entry.get("weights_sha256", "")).lower(),
        "license": str(entry.get("license", "")),
        "files": {
            str(name): str(digest).lower()
            for name, digest in approved_files.items()
        },
    }


def _verified_runtime_snapshot(
    artifacts: dict[str, Path], approved_files: dict[str, str]
) -> tuple[tempfile.TemporaryDirectory[str], Path]:
    """Copy digest-approved open file handles into a private runtime directory."""

    missing = sorted(set(artifacts) - set(approved_files))
    if missing:
        raise RuntimeError(
            "model trust manifest is missing required artifacts: " + ", ".join(missing)
        )
    snapshot = tempfile.TemporaryDirectory(prefix="edc-translation-ct2-")
    snapshot_dir = Path(snapshot.name)
    try:
        snapshot_dir.chmod(0o700)
        for name, source_path in artifacts.items():
            before = os.stat(source_path, follow_symlinks=False)
            if not stat.S_ISREG(before.st_mode):
                raise RuntimeError(f"CT2 runtime artifact is not a regular file: {name}")
            destination = snapshot_dir / name
            digest = sha256()
            with source_path.open("rb") as source, destination.open("xb") as target:
                opened = os.fstat(source.fileno())
                if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
                    raise RuntimeError(f"CT2 runtime artifact changed before open: {name}")
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
            after = os.stat(source_path, follow_symlinks=False)
            if (after.st_dev, after.st_ino) != (opened.st_dev, opened.st_ino):
                # The snapshot still contains the verified open-handle bytes,
                # but fail closed because the configured cache changed mid-load.
                raise RuntimeError(f"CT2 runtime artifact changed during copy: {name}")
            if digest.hexdigest() != approved_files[name]:
                raise RuntimeError(f"approved model artifact checksum mismatch: {name}")
            destination.chmod(0o400)
        return snapshot, snapshot_dir
    except Exception:
        snapshot.cleanup()
        raise
