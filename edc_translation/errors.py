"""Shared structured error payloads for EDC_TRANSLATION surfaces."""

from __future__ import annotations

import re
from typing import Any, Mapping
from uuid import uuid4

AUTO_ROUTE_UNAVAILABLE = "auto_route_unavailable"
PROCESSING_DEADLINE_EXCEEDED = "processing_deadline_exceeded"
LEASE_EXPIRED_MAX_ATTEMPTS = "lease_expired_max_attempts"
TRANSLATION_JOB_FAILED = "translation_job_failed"
TRANSLATION_WORKER_FAILED = "translation_worker_failed"
TEXT_FILE_BATCH_FAILED = "text_file_batch_failed"
KAFKA_PUBLISH_FAILED = "kafka_publish_failed"

PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE = "Translation job failed"
PUBLIC_TRANSLATION_WORKER_FAILED_MESSAGE = "Translation worker failed"
PUBLIC_TEXT_FILE_BATCH_FAILED_MESSAGE = "Text file batch failed"
PUBLIC_KAFKA_PUBLISH_FAILED_MESSAGE = "Kafka publish failed"
PUBLIC_OS_ERROR_MESSAGE = "A filesystem or OS error occurred"

# Absolute / home / UNC path tokens that must not appear on client job surfaces.
_ABS_PATH_RE = re.compile(
    r"(?:"
    r"(?<![A-Za-z0-9_])(/(?:[^\s\"'`,:;<>|]+/)+[^\s\"'`,:;<>|]+)"  # /a/b(+)
    r"|(?<![A-Za-z0-9_])(/"
    r"(?:etc|var|tmp|home|usr|opt|root|mnt|media|data|secret|private|"
    r"proc|sys|boot|lib|sbin|Users|System|Windows)"
    r"(?:/[^\s\"'`,:;<>|]*)?)"
    r"|(?<![A-Za-z0-9_])([A-Za-z]:\\[^\s\"']+)"  # C:\...
    r"|(?<![A-Za-z0-9_])(\\\\[^\s\"']+)"  # \\unc\share
    r"|(?<![A-Za-z0-9_])(~/[^\s\"'`,:;<>|]+)"  # ~/...
    r")"
)
_PATH_PLACEHOLDER = "[path]"


def redact_filesystem_paths(text: str) -> str:
    """Replace absolute/home filesystem path tokens with a stable placeholder."""

    if not text:
        return text
    return _ABS_PATH_RE.sub(_PATH_PLACEHOLDER, text)


def contains_filesystem_path(text: str) -> bool:
    """Return True when *text* appears to embed an absolute filesystem path."""

    return bool(text and _ABS_PATH_RE.search(text))


def public_exception_message(
    exc: BaseException,
    *,
    generic_message: str,
) -> str:
    """Return a client-safe exception message (no host path disclosure).

    Policy:
    - ``public_message`` attribute wins (product-authored catalog).
    - ``OSError`` and subclasses never pass through raw ``str(exc)`` (paths).
    - Product ``ValueError`` catalog text is kept when free of path tokens;
      path tokens are redacted, falling back to *generic_message* when the
      residual text is not useful.
    - All other exception types use *generic_message* (stable public surface);
      full ``str(exc)`` stays server-side only (logs).
    """

    public_attr = getattr(exc, "public_message", None)
    if isinstance(public_attr, str) and public_attr.strip():
        return public_attr.strip()

    if isinstance(exc, OSError):
        return generic_message

    # Allowlist product domain catalog messages (ValueError family only).
    if not isinstance(exc, ValueError):
        return generic_message

    raw = str(exc).strip()
    if not raw:
        return generic_message

    if not contains_filesystem_path(raw):
        return raw

    sanitized = redact_filesystem_paths(raw)
    if contains_filesystem_path(sanitized):
        return generic_message
    residual = sanitized.replace(_PATH_PLACEHOLDER, "").strip(" :.-\"'")
    if len(residual) < 8:
        return generic_message
    return sanitized


def public_job_error(
    exc: BaseException,
    *,
    code: str,
    generic_message: str,
    retryable: bool = False,
    job_id: str | None = None,
    work_id: str | None = None,
    correlation_id: str | None = None,
    suggested_action: str | None = None,
    details: Mapping[str, Any] | None = None,
    include_error_type: bool = True,
    use_structured: bool = True,
) -> dict[str, Any]:
    """Build a client-safe job/worker error payload from an exception.

    Prefer this over ``message=str(exc)`` on any status surface returned to
    clients (job status, batch status, worker result). Full exception text
    remains for server-side logs only.
    """

    message = public_exception_message(exc, generic_message=generic_message)
    merged: dict[str, Any] = dict(details or {})
    if include_error_type:
        merged.setdefault("error_type", type(exc).__name__)
    if use_structured:
        return structured_error(
            code=code,
            message=message,
            retryable=retryable,
            job_id=job_id,
            work_id=work_id,
            correlation_id=correlation_id,
            suggested_action=suggested_action,
            details=merged or None,
        )
    payload: dict[str, Any] = {
        "code": str(code),
        "message": message,
    }
    if merged:
        payload["details"] = merged
    return payload


def structured_error(
    *,
    code: str,
    message: str,
    retryable: bool = False,
    job_id: str | None = None,
    work_id: str | None = None,
    correlation_id: str | None = None,
    suggested_action: str | None = None,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a machine-usable operator-facing error object (J9 baseline).

    Surfaces should return this shape (or nest it under ``error``) so operators
    are not limited to opaque stderr dumps. Callers that map raw exceptions
    should use :func:`public_job_error` so messages stay free of host paths.
    """

    payload: dict[str, Any] = {
        "code": str(code),
        "message": str(message),
        "retryable": bool(retryable),
        "correlation_id": str(correlation_id or uuid4()),
    }
    if job_id is not None and str(job_id).strip():
        payload["job_id"] = str(job_id)
    if work_id is not None and str(work_id).strip():
        payload["work_id"] = str(work_id)
    if suggested_action is not None and str(suggested_action).strip():
        payload["suggested_action"] = str(suggested_action)
    if details:
        payload["details"] = dict(details)
    return payload


def structured_error_envelope(
    *,
    code: str,
    message: str,
    retryable: bool = False,
    job_id: str | None = None,
    work_id: str | None = None,
    correlation_id: str | None = None,
    suggested_action: str | None = None,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return ``{"error": structured_error(...)}`` for API/CLI envelopes."""

    return {
        "error": structured_error(
            code=code,
            message=message,
            retryable=retryable,
            job_id=job_id,
            work_id=work_id,
            correlation_id=correlation_id,
            suggested_action=suggested_action,
            details=details,
        )
    }


def auto_route_unavailable_message(
    source_language: str,
    target_language: str,
    diagnostics: dict[str, object],
) -> str:
    """Build the stable human-readable message for failed auto routing."""

    candidates = diagnostics.get("candidates", [])
    detail = "; ".join(
        f"{candidate['id']}: {candidate['reason']}"
        for candidate in (candidates if isinstance(candidates, list) else [])
        if isinstance(candidate, dict)
    )
    if not detail:
        detail = "no candidate engines configured"
    return (
        "No auto-routeable translation engine for "
        f"{source_language}->{target_language}: {detail}"
    )


def auto_route_error_payload(
    message: str,
    diagnostics: dict[str, object],
) -> dict[str, Any]:
    """Return the stable API/CLI/MCP error payload for failed auto routing."""

    return {
        "error": {
            "code": AUTO_ROUTE_UNAVAILABLE,
            "message": message,
            "retryable": False,
            "routing_diagnostics": diagnostics,
        }
    }
