"""Encoding-aware local text file batch translation jobs."""

from __future__ import annotations

import codecs
import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Lock, Thread
from typing import Any
from uuid import uuid4

from edc_translation.errors import (
    PUBLIC_TEXT_FILE_BATCH_FAILED_MESSAGE,
    TEXT_FILE_BATCH_FAILED,
    public_exception_message,
    public_job_error,
)
from edc_translation.jobs import utc_now_iso
from edc_translation.language_id import detect_language


TERMINAL_BATCH_STATUSES = {"succeeded", "completed_with_errors", "failed"}
DEFAULT_TEXT_EXTENSIONS = [".txt"]
SUPPORTED_OUTPUT_ENCODINGS = {
    "utf-8",
    "utf-8-sig",
    "utf-16",
    "utf-16-le",
    "utf-16-be",
    "cp1252",
    "ansi",
    "match-source",
}


@dataclass(frozen=True)
class TextEncodingDetection:
    encoding: str
    confidence: float
    source: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DecodedTextFile:
    text: str
    encoding: str
    confidence: float
    detection_source: str
    sha256: str
    size_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TextFileBatchJob:
    job_id: str
    status: str
    source_path: str
    output_dir: str
    source_language: str
    target_language: str
    provider_id: str
    created_at: str
    updated_at: str
    completed_at: str | None = None
    total_files: int = 0
    processed_files: int = 0
    failed_files: int = 0
    files: list[dict[str, Any]] = field(default_factory=list)
    logs: list[dict[str, Any]] = field(default_factory=list)
    settings: dict[str, Any] = field(default_factory=dict)
    error: dict[str, Any] | None = None
    manifest_path: str | None = None

    def status_payload(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "source_path": self.source_path,
            "output_dir": self.output_dir,
            "source_language": self.source_language,
            "target_language": self.target_language,
            "provider_id": self.provider_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "total_files": self.total_files,
            "processed_files": self.processed_files,
            "failed_files": self.failed_files,
            "settings": self.settings,
            "manifest_path": self.manifest_path,
            "error": self.error,
            "terminal": self.status in TERMINAL_BATCH_STATUSES,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.status_payload()
        payload["files"] = self.files
        payload["logs"] = self.logs
        return payload


class TextFileBatchRepository:
    """Process-local batch job store for desktop/local workflows."""

    def __init__(self) -> None:
        self._jobs: dict[str, TextFileBatchJob] = {}
        self._lock = Lock()

    def create(
        self,
        *,
        source_path: str,
        output_dir: str,
        source_language: str,
        target_language: str,
        provider_id: str,
        settings: dict[str, Any],
    ) -> TextFileBatchJob:
        now = utc_now_iso()
        job = TextFileBatchJob(
            job_id=f"tfjob_{uuid4().hex}",
            status="queued",
            source_path=source_path,
            output_dir=output_dir,
            source_language=source_language,
            target_language=target_language,
            provider_id=provider_id,
            created_at=now,
            updated_at=now,
            settings=settings,
        )
        with self._lock:
            self._jobs[job.job_id] = job
        return job

    def get(self, job_id: str) -> TextFileBatchJob:
        with self._lock:
            return self._jobs[job_id]

    def list(self) -> list[TextFileBatchJob]:
        with self._lock:
            return list(self._jobs.values())

    def clear(self) -> None:
        with self._lock:
            self._jobs.clear()

    def mark_running(self, job_id: str) -> TextFileBatchJob:
        return self._update(job_id, status="running")

    def set_total(self, job_id: str, total_files: int) -> TextFileBatchJob:
        return self._update(job_id, total_files=total_files)

    def append_log(
        self,
        job_id: str,
        *,
        message: str,
        level: str = "info",
        file_path: str | None = None,
        output_path: str | None = None,
    ) -> TextFileBatchJob:
        entry = {
            "timestamp": utc_now_iso(),
            "level": level,
            "message": message,
        }
        if file_path is not None:
            entry["file_path"] = file_path
        if output_path is not None:
            entry["output_path"] = output_path
        with self._lock:
            job = self._jobs[job_id]
            job.logs.append(entry)
            job.updated_at = utc_now_iso()
            return job

    def add_file_result(self, job_id: str, result: dict[str, Any]) -> TextFileBatchJob:
        with self._lock:
            job = self._jobs[job_id]
            job.files.append(result)
            job.processed_files += 1
            if result["status"] != "succeeded":
                job.failed_files += 1
            job.updated_at = utc_now_iso()
            return job

    def mark_succeeded(
        self,
        job_id: str,
        *,
        manifest_path: str | None = None,
    ) -> TextFileBatchJob:
        now = utc_now_iso()
        return self._update(
            job_id,
            status="succeeded",
            updated_at=now,
            completed_at=now,
            manifest_path=manifest_path,
            error=None,
        )

    def mark_completed_with_errors(
        self,
        job_id: str,
        *,
        manifest_path: str | None = None,
    ) -> TextFileBatchJob:
        now = utc_now_iso()
        return self._update(
            job_id,
            status="completed_with_errors",
            updated_at=now,
            completed_at=now,
            manifest_path=manifest_path,
            error=None,
        )

    def mark_failed(self, job_id: str, *, error: dict[str, Any]) -> TextFileBatchJob:
        now = utc_now_iso()
        return self._update(
            job_id,
            status="failed",
            updated_at=now,
            completed_at=now,
            error=error,
        )

    def _update(self, job_id: str, **changes: Any) -> TextFileBatchJob:
        with self._lock:
            job = self._jobs[job_id]
            for key, value in changes.items():
                setattr(job, key, value)
            if "updated_at" not in changes:
                job.updated_at = utc_now_iso()
            return job


def normalize_text_encoding(encoding: str) -> str:
    lowered = encoding.strip().lower().replace("_", "-")
    aliases = {
        "auto": "auto",
        "utf8": "utf-8",
        "utf-8-bom": "utf-8-sig",
        "utf16": "utf-16",
        "utf16-le": "utf-16-le",
        "utf16-be": "utf-16-be",
        "windows-1252": "cp1252",
        "ansi": "cp1252",
        "match": "match-source",
    }
    return aliases.get(lowered, lowered)


def detect_text_encoding(raw: bytes) -> TextEncodingDetection:
    if raw.startswith(codecs.BOM_UTF8):
        return TextEncodingDetection("utf-8-sig", 1.0, "bom")
    if raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE):
        return TextEncodingDetection("utf-16", 1.0, "bom")

    utf16_guess = _detect_utf16_without_bom(raw)
    if utf16_guess is not None:
        return utf16_guess

    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    else:
        return TextEncodingDetection("utf-8", 0.95, "strict-utf8")

    try:
        raw.decode("cp1252")
    except UnicodeDecodeError:
        normalized = _detect_with_charset_normalizer(raw)
        if normalized is not None:
            return normalized
        return TextEncodingDetection("latin-1", 0.25, "fallback")
    return TextEncodingDetection("cp1252", 0.65, "ansi-fallback")


def read_text_file(path: str | Path, *, input_encoding: str = "auto") -> DecodedTextFile:
    source = Path(path)
    # Refuse symlink leaf/ancestors; prefer O_NOFOLLOW open so a final-component
    # rebind cannot redirect the read after the static check.
    _refuse_symlink_path_components(source)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow:
        try:
            fd = os.open(str(source), os.O_RDONLY | nofollow)
        except OSError as exc:
            raise ValueError(f"refusing to read symlink batch source: {source}") from exc
        try:
            with os.fdopen(fd, "rb") as handle:
                raw = handle.read()
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
    else:
        raw = source.read_bytes()
    normalized = normalize_text_encoding(input_encoding)
    detection = (
        detect_text_encoding(raw)
        if normalized == "auto"
        else TextEncodingDetection(normalized, 1.0, "caller")
    )
    text = raw.decode(detection.encoding, errors="replace")
    return DecodedTextFile(
        text=text,
        encoding=detection.encoding,
        confidence=detection.confidence,
        detection_source=detection.source,
        sha256=hashlib.sha256(raw).hexdigest(),
        size_bytes=len(raw),
    )


def _refuse_symlink_path_components(path: Path) -> None:
    """Fail closed if the leaf or any existing ancestor is a symlink.

    Complements openat(O_NOFOLLOW) with an early, clear ValueError before mkdir.
    is_symlink() is checked without requiring exists() so broken intermediate
    symlinks are also refused.
    """
    try:
        if path.is_symlink():
            raise ValueError(f"refusing to write through symlink path: {path}")
        for ancestor in [path.parent, *path.parent.parents]:
            if ancestor.is_symlink():
                raise ValueError(
                    f"refusing to write through intermediate symlink dir: {ancestor}"
                )
            if ancestor == ancestor.parent:
                break
    except OSError as exc:
        raise ValueError(f"invalid output path: {path}") from exc


def _resolve_batch_path_nofollow(path: str | Path, *, label: str) -> Path:
    """Resolve a pinned batch path only if the path string is not a symlink rebind.

    Path.resolve() follows a replace-the-directory-with-symlink TOCTOU that can
    redirect worker writes and save_batch_log dest_confine to a sibling tree
    still under BATCH_ROOT (in-jail integrity break). Refuse symlink components
    first so dual-fence dest stays the real job output dir.
    """
    candidate = Path(path)
    try:
        _refuse_symlink_path_components(candidate)
    except ValueError as exc:
        raise ValueError(f"{label} rebinding refused: {exc}") from exc
    try:
        return candidate.resolve()
    except OSError as exc:
        raise ValueError(f"invalid {label}: {exc}") from exc


def _open_write_nofollow_components(path: Path, mode: int = 0o644) -> int:
    """Open path for write without following intermediate or final symlinks.

    Walks absolute path components with openat(O_DIRECTORY|O_NOFOLLOW) so a
    concurrent swap of an intermediate directory to a symlink cannot redirect
    the write after a check-then-open race (CWE-367). Final component uses
    O_CREAT|O_TRUNC|O_NOFOLLOW relative to the last directory fd.

    Falls back to plain os.open(..., O_NOFOLLOW) when openat/dir_fd is
    unavailable; falls back further to plain creat when O_NOFOLLOW is absent.
    """
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    o_directory = getattr(os, "O_DIRECTORY", 0)
    absolute = path if path.is_absolute() else path.absolute()
    if any(part == ".." for part in absolute.parts):
        raise ValueError(f"output path must not traverse parent directories: {path}")

    if not nofollow:
        return os.open(str(absolute), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)

    parts = absolute.parts
    if len(parts) < 2:
        raise ValueError(f"invalid output path: {path}")

    # Prefer component openat walk. Platforms without dir_fd support fall back.
    try:
        dir_fd = os.open(parts[0], os.O_RDONLY | o_directory)
    except (OSError, TypeError, AttributeError, NotImplementedError, ValueError):
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | nofollow
        return os.open(str(absolute), flags, mode)

    try:
        for part in parts[1:-1]:
            if part in ("", "."):
                continue
            if part == "..":
                raise ValueError(
                    f"output path must not traverse parent directories: {path}"
                )
            try:
                next_fd = os.open(
                    part,
                    os.O_RDONLY | o_directory | nofollow,
                    dir_fd=dir_fd,
                )
            except OSError as exc:
                raise ValueError(
                    f"refusing to write through intermediate symlink dir: {absolute}"
                ) from exc
            os.close(dir_fd)
            dir_fd = next_fd
        final = parts[-1]
        if final in ("", ".", ".."):
            raise ValueError(f"invalid output path: {path}")
        try:
            return os.open(
                final,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC | nofollow,
                mode,
                dir_fd=dir_fd,
            )
        except OSError as exc:
            raise ValueError(f"refusing to write through symlink path: {path}") from exc
    finally:
        try:
            os.close(dir_fd)
        except OSError:
            pass


def write_text_file(
    path: str | Path,
    text: str,
    *,
    output_encoding: str,
    source_encoding: str,
    confine_root: str | Path | None = None,
) -> str:
    normalized = normalize_text_encoding(output_encoding)
    resolved_encoding = source_encoding if normalized == "match-source" else normalized
    resolved_encoding = normalize_text_encoding(resolved_encoding)
    if resolved_encoding not in SUPPORTED_OUTPUT_ENCODINGS - {"match-source", "ansi"}:
        if normalized == "match-source":
            # Auto-detected source encodings (e.g. the latin-1 fallback) may not be
            # in the supported output set. utf-8 can losslessly encode the
            # replace-decoded str, so fall back to it rather than failing the write.
            resolved_encoding = "utf-8"
        else:
            raise ValueError(f"Unsupported output encoding: {output_encoding}")
    output = Path(path)
    # Refuse symlink leaf/ancestors before mkdir (static plant + clear errors).
    _refuse_symlink_path_components(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Re-check after mkdir: a race could have replaced an intermediate component
    # during directory creation (TOCTOU-BATCH-WRITE-INTERMEDIATE-DIR).
    _refuse_symlink_path_components(output)
    if confine_root is not None:
        # Nofollow confine so a symlink rebind of the jail root string cannot
        # expand the allowed write set (defense-in-depth with submit pin).
        root = _resolve_batch_path_nofollow(confine_root, label="confine_root")
        try:
            _refuse_symlink_path_components(output)
            resolved = output.resolve()
        except OSError as exc:
            raise ValueError(f"invalid output path: {output}") from exc
        if not resolved.is_relative_to(root):
            raise ValueError(f"output path escapes confine_root: {output}")
    # Atomic intermediate+final nofollow open closes the remaining race between
    # the post-mkdir re-check and write (O_NOFOLLOW alone only covers the leaf).
    fd = _open_write_nofollow_components(output, 0o644)
    with os.fdopen(fd, "w", encoding=resolved_encoding) as handle:
        handle.write(text)
    return resolved_encoding


def discover_text_files(
    source_path: str | Path,
    *,
    output_dir: str | Path,
    recursive: bool = True,
    file_extensions: list[str] | None = None,
    confine_root: str | Path | None = None,
) -> list[Path]:
    source = Path(source_path)
    if not source.exists():
        raise FileNotFoundError(f"Source path does not exist: {source}")
    # Nofollow resolve so discovery exclude/output checks do not slide through a
    # symlink rebind of output_dir / confine_root (fail closed, no resolve fallback).
    output = _resolve_batch_path_nofollow(output_dir, label="batch output_dir")
    if confine_root is not None:
        if isinstance(confine_root, Path):
            # Already resolved Path from worker (may be nofollow pin).
            root = confine_root
            try:
                _refuse_symlink_path_components(root)
            except ValueError:
                raise
        else:
            root = _resolve_batch_path_nofollow(confine_root, label="confine_root")
    else:
        root = None
    extensions = _normalize_extensions(file_extensions)
    if source.is_file():
        if source.is_symlink():
            return []
        if root is not None:
            try:
                if not source.resolve().is_relative_to(root):
                    return []
            except OSError:
                return []
        return [source] if _matches_extension(source, extensions) else []
    pattern = "**/*" if recursive else "*"
    files: list[Path] = []
    for candidate in source.glob(pattern):
        # Skip symlinks so discovery cannot follow nested escapes out of jail.
        if candidate.is_symlink():
            continue
        if not candidate.is_file() or not _matches_extension(candidate, extensions):
            continue
        try:
            resolved = candidate.resolve()
            if resolved.is_relative_to(output):
                continue
            if root is not None and not resolved.is_relative_to(root):
                continue
        except OSError:
            continue
        files.append(candidate)
    return sorted(files)


def submit_text_file_batch_job(
    *,
    source_path: str | Path,
    output_dir: str | Path,
    source_language: str,
    target_language: str,
    provider_id: str = "deterministic_ci",
    input_encoding: str = "auto",
    output_encoding: str = "utf-8",
    recursive: bool = True,
    file_extensions: list[str] | None = None,
    allow_nc_licensed: bool = False,
    certified: bool = False,
    tenant_id: str = "standalone",
    glossary_ids: list[str] | None = None,
    instruction_set_id: str | None = None,
    write_translation_bundles: bool = True,
    write_manifest: bool = True,
    continue_on_error: bool = True,
    batch_root: str | Path | None = None,
    repository: TextFileBatchRepository,
    run_async: bool = True,
) -> dict[str, Any]:
    # Pin resolved paths at submit time so worker open cannot follow a later
    # rename/symlink rebind of the original caller strings. Refuse symlink leaf
    # and intermediate components at pin time as well: Path.resolve() alone
    # follows a plant-at-submit symlink into a co-tenant sibling still under
    # BATCH_ROOT (in-jail integrity break; C12).
    try:
        pinned_source = str(
            _resolve_batch_path_nofollow(source_path, label="batch source_path")
        )
        pinned_output = str(
            _resolve_batch_path_nofollow(output_dir, label="batch output_dir")
        )
        pinned_batch_root = (
            str(_resolve_batch_path_nofollow(batch_root, label="batch_root"))
            if batch_root is not None
            else None
        )
    except ValueError:
        raise
    except OSError as exc:
        raise ValueError(f"invalid batch path: {exc}") from exc
    from edc_translation.governance import _coerce_strict_bool

    # Persist only real bools so worker re-read cannot revive stringly truthiness
    # via bool("false") on recursive / write flags (C17–C19 residual).
    settings = {
        "input_encoding": normalize_text_encoding(input_encoding),
        "output_encoding": normalize_text_encoding(output_encoding),
        "recursive": _coerce_strict_bool(recursive, field="recursive"),
        "file_extensions": _normalize_extensions(file_extensions),
        "allow_nc_licensed": _coerce_strict_bool(
            allow_nc_licensed, field="allow_nc_licensed"
        ),
        "certified": _coerce_strict_bool(certified, field="certified"),
        "tenant_id": tenant_id,
        # Preserve None so translate applies tenant policy.glossary_ids defaults;
        # only explicit [] means "no glossaries" (API-GLOSSARY-IDS-DEFAULT fix).
        "glossary_ids": list(glossary_ids) if glossary_ids is not None else None,
        "instruction_set_id": instruction_set_id,
        "write_translation_bundles": _coerce_strict_bool(
            write_translation_bundles, field="write_translation_bundles"
        ),
        "write_manifest": _coerce_strict_bool(write_manifest, field="write_manifest"),
        "continue_on_error": _coerce_strict_bool(
            continue_on_error, field="continue_on_error"
        ),
        "persistence": "process_local_in_memory",
        "language_detection": "facebook-fasttext-lid optional via EDC_TRANSLATION_FASTTEXT_LID_MODEL, fallback heuristic",
        "pinned_source_path": pinned_source,
        "pinned_output_dir": pinned_output,
        "batch_root": pinned_batch_root,
    }
    job = repository.create(
        source_path=pinned_source,
        output_dir=pinned_output,
        source_language=source_language,
        target_language=target_language,
        provider_id=provider_id,
        settings=settings,
    )
    args = {
        "job_id": job.job_id,
        "source_path": pinned_source,
        "output_dir": pinned_output,
        "source_language": source_language,
        "target_language": target_language,
        "provider_id": provider_id,
        "settings": settings,
        "repository": repository,
    }
    if run_async:
        Thread(target=_run_text_file_batch_job, kwargs=args, daemon=True).start()
    else:
        _run_text_file_batch_job(
            job_id=job.job_id,
            source_path=pinned_source,
            output_dir=pinned_output,
            source_language=source_language,
            target_language=target_language,
            provider_id=provider_id,
            settings=settings,
            repository=repository,
        )
    return repository.get(job.job_id).status_payload()


def _run_text_file_batch_job(
    *,
    job_id: str,
    source_path: str,
    output_dir: str,
    source_language: str,
    target_language: str,
    provider_id: str,
    settings: dict[str, Any],
    repository: TextFileBatchRepository,
) -> None:
    from edc_translation.service import raw_text_to_document_bundle, translate_document_bundle

    repository.mark_running(job_id)
    repository.append_log(job_id, message="Batch translation started")
    try:
        if target_language == "auto":
            raise ValueError(
                "target_language=auto is not supported for translation; select a target language"
            )
        # Prefer nofollow pin roots for discovery confine (same submit-time plant
        # defense as worker write/read loops).
        discover_source = settings.get("pinned_source_path") or source_path
        discover_output = settings.get("pinned_output_dir") or output_dir
        batch_root_setting = settings.get("batch_root")
        if batch_root_setting:
            confine = _resolve_batch_path_nofollow(
                batch_root_setting, label="batch_root"
            )
        else:
            confine = _resolve_batch_path_nofollow(
                discover_source, label="batch source_path"
            )
        from edc_translation.governance import _coerce_strict_bool

        # Re-coerce on run so revived/hand-edited settings cannot stringly-enable
        # recursive discovery or write flags (C20 residual after submit-time strict).
        recursive = _coerce_strict_bool(settings["recursive"], field="recursive")
        write_translation_bundles = _coerce_strict_bool(
            settings["write_translation_bundles"], field="write_translation_bundles"
        )
        write_manifest = _coerce_strict_bool(
            settings["write_manifest"], field="write_manifest"
        )
        continue_on_error = _coerce_strict_bool(
            settings["continue_on_error"], field="continue_on_error"
        )
        files = discover_text_files(
            discover_source,
            output_dir=discover_output,
            recursive=recursive,
            file_extensions=list(settings["file_extensions"]),
            confine_root=confine,
        )
        repository.set_total(job_id, len(files))
        repository.append_log(job_id, message=f"Discovered {len(files)} text file(s)")
        if not files:
            raise FileNotFoundError("No matching text files were found")

        source_root = _resolve_batch_path_nofollow(
            settings.get("pinned_source_path") or source_path,
            label="batch source_path",
        )
        output_root = _resolve_batch_path_nofollow(
            settings.get("pinned_output_dir") or output_dir,
            label="batch output_dir",
        )
        batch_root = settings.get("batch_root")
        # Nofollow re-resolve of pinned batch_root so a post-submit symlink
        # rebind of the jail root string cannot expand confine to a parent tree.
        confine = (
            _resolve_batch_path_nofollow(batch_root, label="batch_root")
            if batch_root
            else source_root
        )
        output_root.mkdir(parents=True, exist_ok=True)
        for path in files:
            # Re-check confinement at read time (TOCTOU defense-in-depth).
            if path.is_symlink():
                raise ValueError(f"refusing to read symlink batch source: {path}")
            try:
                resolved_path = path.resolve()
            except OSError as exc:
                raise ValueError(f"invalid batch source path: {path}") from exc
            allowed = False
            if confine.is_dir() and resolved_path.is_relative_to(confine):
                allowed = True
            elif confine.is_file() and resolved_path == confine:
                allowed = True
            elif source_root.is_dir() and resolved_path.is_relative_to(source_root):
                allowed = True
            elif source_root.is_file() and resolved_path == source_root:
                allowed = True
            if not allowed:
                raise ValueError(f"batch source escaped confine: {path}")
            relative_path = _relative_output_path(path, source_root)
            output_path = output_root / relative_path
            try:
                decoded = read_text_file(path, input_encoding=str(settings["input_encoding"]))
                repository.append_log(
                    job_id,
                    message=f"Reading as {decoded.encoding}",
                    file_path=str(path),
                )
                language_detection = (
                    detect_language(decoded.text)
                    if source_language == "auto"
                    else None
                )
                effective_source_language = (
                    language_detection.language
                    if language_detection is not None
                    else source_language
                )
                if language_detection is not None:
                    repository.append_log(
                        job_id,
                        message=(
                            "Detected source language "
                            f"{language_detection.language} "
                            f"({language_detection.confidence:.2f}, "
                            f"{language_detection.provider})"
                        ),
                        file_path=str(path),
                    )
                bundle = raw_text_to_document_bundle(
                    decoded.text,
                    source_language=effective_source_language,
                    source_name=str(relative_path),
                )
                raw_glossary_ids = settings.get("glossary_ids")
                selected_glossary_ids = (
                    list(raw_glossary_ids) if raw_glossary_ids is not None else None
                )
                translated = translate_document_bundle(
                    bundle,
                    target_language=target_language,
                    provider_id=provider_id,
                    # Strict bool: settings JSON string "false" must not enable NC.
                    allow_nc_licensed=_coerce_strict_bool(
                        settings["allow_nc_licensed"],
                        field="allow_nc_licensed",
                    ),
                    certified=_coerce_strict_bool(
                        settings["certified"],
                        field="certified",
                    ),
                    tenant_id=str(settings["tenant_id"]),
                    glossary_ids=selected_glossary_ids,
                    instruction_set_id=settings["instruction_set_id"],
                )
                translated_text = _bundle_to_text(translated)
                # Fence writes to batch_root when set so output_dir rename/symlink
                # rebind cannot escape the submit-time jail (write-side TOCTOU).
                write_confine = batch_root if batch_root is not None else output_root
                resolved_output_encoding = write_text_file(
                    output_path,
                    translated_text,
                    output_encoding=str(settings["output_encoding"]),
                    source_encoding=decoded.encoding,
                    confine_root=write_confine,
                )
                bundle_path = None
                if write_translation_bundles:
                    bundle_path = str(
                        output_path.with_suffix(
                            output_path.suffix + ".translation-bundle.json"
                        )
                    )
                    write_text_file(
                        bundle_path,
                        json.dumps(translated, ensure_ascii=False, indent=2) + "\n",
                        output_encoding="utf-8",
                        source_encoding="utf-8",
                        confine_root=write_confine,
                    )
                result = {
                    "status": "succeeded",
                    "source_path": str(path),
                    "relative_path": str(relative_path),
                    "output_path": str(output_path),
                    "bundle_path": bundle_path,
                    "input_encoding": decoded.encoding,
                    "input_encoding_confidence": decoded.confidence,
                    "input_encoding_source": decoded.detection_source,
                    "output_encoding": resolved_output_encoding,
                    "requested_source_language": source_language,
                    "effective_source_language": effective_source_language,
                    "target_language": target_language,
                    "language_detection": language_detection.to_dict()
                    if language_detection is not None
                    else {
                        "language": effective_source_language,
                        "confidence": 1.0,
                        "provider": "caller",
                        "model_id": None,
                    },
                    "source_sha256": decoded.sha256,
                    "source_size_bytes": decoded.size_bytes,
                    "translation_bundle_schema": translated["schema_version"],
                }
                repository.add_file_result(job_id, result)
                repository.append_log(
                    job_id,
                    message="Converted file",
                    file_path=str(path),
                    output_path=str(output_path),
                )
            except Exception as exc:
                safe_message = public_exception_message(
                    exc,
                    generic_message=PUBLIC_TEXT_FILE_BATCH_FAILED_MESSAGE,
                )
                result = {
                    "status": "failed",
                    "source_path": str(path),
                    "relative_path": str(relative_path),
                    "output_path": str(output_path),
                    "error": safe_message,
                    "error_type": type(exc).__name__,
                }
                repository.add_file_result(job_id, result)
                repository.append_log(
                    job_id,
                    level="error",
                    message=safe_message,
                    file_path=str(path),
                    output_path=str(output_path),
                )
                if not continue_on_error:
                    raise

        manifest_path = (
            str(output_root / "translation-batch-report.json")
            if write_manifest
            else None
        )
        job = repository.get(job_id)
        if job.failed_files:
            repository.mark_completed_with_errors(job_id, manifest_path=manifest_path)
        else:
            repository.mark_succeeded(job_id, manifest_path=manifest_path)
        repository.append_log(job_id, message="Batch translation completed")
        if manifest_path is not None:
            write_confine = batch_root if batch_root is not None else output_root
            _write_manifest(
                repository.get(job_id),
                manifest_path,
                confine_root=write_confine,
            )
    except Exception as exc:
        safe_error = public_job_error(
            exc,
            code=TEXT_FILE_BATCH_FAILED,
            generic_message=PUBLIC_TEXT_FILE_BATCH_FAILED_MESSAGE,
            retryable=False,
            use_structured=False,
        )
        repository.mark_failed(job_id, error=safe_error)
        repository.append_log(
            job_id,
            level="error",
            message=str(safe_error.get("message") or PUBLIC_TEXT_FILE_BATCH_FAILED_MESSAGE),
        )


def _bundle_to_text(translation_bundle: dict[str, Any]) -> str:
    spans = sorted(
        translation_bundle["translated_spans"],
        key=lambda span: (int(span["page_number"]), str(span["span_id"])),
    )
    return "\n".join(str(span["translated_text"]) for span in spans)


def _write_manifest(
    job: TextFileBatchJob,
    path: str | Path,
    *,
    confine_root: str | Path | None = None,
) -> None:
    write_text_file(
        path,
        json.dumps(job.to_dict(), ensure_ascii=False, indent=2) + "\n",
        output_encoding="utf-8",
        source_encoding="utf-8",
        confine_root=confine_root,
    )


def format_batch_log(job: TextFileBatchJob) -> str:
    lines = []
    for entry in job.logs:
        suffix = ""
        if entry.get("file_path"):
            suffix += f" :: {entry['file_path']}"
        if entry.get("output_path"):
            suffix += f" -> {entry['output_path']}"
        lines.append(
            f"{entry['timestamp']} {str(entry['level']).upper()} "
            f"{entry['message']}{suffix}"
        )
    return "\n".join(lines) + ("\n" if lines else "")


def save_batch_log(
    job: TextFileBatchJob,
    *,
    log_path: str | Path | None = None,
) -> str:
    # Dual fence (BATCH-SAVE-LOG-PATH-WIDE-BATCH-ROOT-WRITE + TOCTOU rebind):
    # 1) Destination must stay under job.output_dir (not the whole BATCH_ROOT).
    # 2) When submit pinned batch_root, output_dir must still resolve under it so a
    #    rename/symlink rebind cannot aim writes outside the jail; write_text_file
    #    also uses batch_root as confine_root when set (symlink/openat defense).
    # 3) Refuse symlink rebind of output_dir itself before resolve so dest_confine
    #    cannot slide to a sibling tree still under BATCH_ROOT (C11 dual fence).
    settings = getattr(job, "settings", None) or {}
    batch_root_raw = settings.get("batch_root") if isinstance(settings, dict) else None
    # Prefer submit-time pin when present so job.output_dir string drift is ignored.
    raw_output = (
        settings.get("pinned_output_dir")
        if isinstance(settings, dict) and settings.get("pinned_output_dir")
        else job.output_dir
    )
    base = _resolve_batch_path_nofollow(raw_output, label="job output_dir")
    batch_confine: Path | None = None
    if batch_root_raw:
        try:
            batch_confine = _resolve_batch_path_nofollow(
                str(batch_root_raw), label="batch_root"
            )
        except ValueError as exc:
            raise ValueError(f"invalid batch_root: {exc}") from exc
        if not base.is_relative_to(batch_confine) and base != batch_confine:
            raise ValueError(
                f"job output_dir escaped batch_root after rebind: {base}"
            )
    # Primary destination fence is always the job output directory.
    dest_confine = base
    # Outer write fence: batch_root when pinned (defeats leaf/intermediate symlink
    # escape past a rebind window); otherwise the resolved output dir.
    write_confine: Path = batch_confine if batch_confine is not None else base
    if log_path:
        candidate = Path(log_path)
        if any(part == ".." for part in candidate.parts):
            raise ValueError(f"log_path must not traverse parent directories: {log_path}")
        # Absolute log_path: resolve only after symlink refuse on its components.
        # Relative log_path: join under base (already nofollow-resolved).
        if candidate.is_absolute():
            output_path = _resolve_batch_path_nofollow(
                candidate, label="log_path"
            )
        else:
            output_path = (base / candidate).resolve()
        if not output_path.is_relative_to(dest_confine) and output_path != dest_confine:
            raise ValueError(
                f"log_path must be within the job output_dir: {log_path}"
            )
        if batch_confine is not None and not output_path.is_relative_to(batch_confine):
            raise ValueError(
                f"log_path must be within the job batch confine: {log_path}"
            )
    else:
        output_path = base / "translation-batch.log"
    write_text_file(
        output_path,
        format_batch_log(job),
        output_encoding="utf-8",
        source_encoding="utf-8",
        confine_root=write_confine,
    )
    return str(output_path)


def _relative_output_path(path: Path, source_root: Path) -> Path:
    if source_root.is_file():
        return Path(path.name)
    return path.relative_to(source_root)


def _normalize_extensions(file_extensions: list[str] | None) -> list[str]:
    values = file_extensions or DEFAULT_TEXT_EXTENSIONS
    out = []
    for value in values:
        item = value.strip().lower()
        if not item:
            continue
        out.append(item if item.startswith(".") else f".{item}")
    return out or DEFAULT_TEXT_EXTENSIONS


def _matches_extension(path: Path, extensions: list[str]) -> bool:
    return path.suffix.lower() in extensions


def _detect_utf16_without_bom(raw: bytes) -> TextEncodingDetection | None:
    if len(raw) < 4:
        return None
    even_nulls = raw[0::2].count(0)
    odd_nulls = raw[1::2].count(0)
    half_length = max(1, len(raw) // 2)
    if odd_nulls / half_length > 0.3 and even_nulls / half_length < 0.05:
        return TextEncodingDetection("utf-16-le", 0.8, "null-byte-pattern")
    if even_nulls / half_length > 0.3 and odd_nulls / half_length < 0.05:
        return TextEncodingDetection("utf-16-be", 0.8, "null-byte-pattern")
    return None


def _detect_with_charset_normalizer(raw: bytes) -> TextEncodingDetection | None:
    try:
        from charset_normalizer import from_bytes
    except ImportError:
        return None
    best = from_bytes(raw).best()
    if best is None or not best.encoding:
        return None
    encoding = normalize_text_encoding(best.encoding)
    confidence = max(0.0, min(1.0, 1.0 - float(best.chaos or 0.0)))
    return TextEncodingDetection(encoding, confidence, "charset-normalizer")
