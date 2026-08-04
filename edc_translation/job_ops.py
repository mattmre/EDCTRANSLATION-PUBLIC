"""Job operations helpers: priority, checkpoints, hang, stats, correction (J1–J8)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Mapping

from edc_translation.errors import structured_error

PRIORITY_MIN = 1
PRIORITY_MAX = 100
DEFAULT_PRIORITY = 50
HANG_REASON = "no_progress_within_window"
# Bound operator-action history and correction detail blobs so authenticated
# job-control routes cannot inflate durable job metadata / list payloads
# without limit (DOS-JOB-CONTROL-METADATA-UNBOUNDED-LIST residual of lean list).
MAX_OPERATOR_ACTIONS = 32
MAX_CORRECTION_DETAILS_BYTES = 8_192
MAX_CORRECTION_REASON_CHARS = 1_024
# Residual after c11 field-allowlist + history/details caps: checkpoint *values*,
# resume reason, priority scope, and actor strings were still unbounded and
# re-inflated GET /jobs list + durable metadata (single large note defeated lean).
MAX_CHECKPOINT_NOTE_CHARS = 1_024
MAX_CHECKPOINT_SPAN_CURSOR_CHARS = 256
MAX_CHECKPOINT_JSON_BYTES = 4_096
MAX_PRIORITY_SCOPE_CHARS = 64
MAX_OPERATOR_ACTOR_CHARS = 256
CHECKPOINT_ALLOWED_FIELDS = frozenset(
    {"segment_index", "completed_count", "span_cursor", "note"}
)
# List-safe checkpoint keeps progress scalars only (drop free-text note).
CHECKPOINT_LIST_FIELDS = frozenset({"segment_index", "completed_count", "span_cursor"})


def clamp_priority(value: Any, *, default: int = DEFAULT_PRIORITY) -> int:
    """Normalize operator priority to the inclusive 1–100 scale."""

    if value is None or value == "":
        return int(default)
    # float('inf') / 1e309 and bool must not reach int() OverflowError or
    # silent True→1; reject non-integral / non-finite before int() (c14-a12).
    if isinstance(value, bool):
        raise ValueError("priority must be an integer from 1 to 100")
    if isinstance(value, float):
        raise ValueError("priority must be an integer from 1 to 100")
    try:
        priority = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("priority must be an integer from 1 to 100") from exc
    if priority < PRIORITY_MIN or priority > PRIORITY_MAX:
        raise ValueError("priority must be an integer from 1 to 100")
    return priority


def priority_from_metadata(metadata: Mapping[str, Any] | None) -> int:
    meta = dict(metadata or {})
    if "priority" not in meta:
        return DEFAULT_PRIORITY
    return clamp_priority(meta.get("priority"))


def _bounded_operator_actor(actor: Any) -> str:
    text = str(actor).strip()
    if not text:
        raise ValueError("operator actor is required")
    if len(text) > MAX_OPERATOR_ACTOR_CHARS:
        raise ValueError(
            f"operator actor exceeds {MAX_OPERATOR_ACTOR_CHARS} characters"
        )
    return text


def _bounded_operator_reason(
    reason: Any, *, required: bool, field: str = "reason"
) -> str | None:
    if reason is None:
        if required:
            raise ValueError(f"{field} is required")
        return None
    text = str(reason).strip()
    if not text:
        if required:
            raise ValueError(f"{field} is required")
        return None
    if len(text) > MAX_CORRECTION_REASON_CHARS:
        raise ValueError(
            f"{field} exceeds {MAX_CORRECTION_REASON_CHARS} characters"
        )
    return text


def _bounded_priority_scope(scope: Any) -> str:
    if scope is None or scope == "":
        return "job"
    if not isinstance(scope, str):
        raise ValueError("priority scope must be a string")
    text = scope.strip() or "job"
    if len(text) > MAX_PRIORITY_SCOPE_CHARS:
        raise ValueError(
            f"priority scope exceeds {MAX_PRIORITY_SCOPE_CHARS} characters"
        )
    return text


def normalize_checkpoint(checkpoint: Any) -> dict[str, Any]:
    """Validate a client- or metadata-supplied checkpoint (allowlist + typed bounds)."""

    if not isinstance(checkpoint, Mapping):
        raise ValueError("checkpoint must be an object")
    unknown = set(checkpoint) - CHECKPOINT_ALLOWED_FIELDS
    if unknown:
        raise ValueError(f"checkpoint has unsupported fields: {sorted(unknown)}")
    normalized: dict[str, Any] = {}
    if "segment_index" in checkpoint:
        value = checkpoint["segment_index"]
        # bool is int subclass — reject so True does not become 1 silently.
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("checkpoint.segment_index must be an integer")
        if value < 0:
            raise ValueError("checkpoint.segment_index must be non-negative")
        normalized["segment_index"] = value
    if "completed_count" in checkpoint:
        value = checkpoint["completed_count"]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("checkpoint.completed_count must be an integer")
        if value < 0:
            raise ValueError("checkpoint.completed_count must be non-negative")
        normalized["completed_count"] = value
    if "span_cursor" in checkpoint:
        value = checkpoint["span_cursor"]
        if not isinstance(value, str):
            raise ValueError("checkpoint.span_cursor must be a string")
        if len(value) > MAX_CHECKPOINT_SPAN_CURSOR_CHARS:
            raise ValueError(
                "checkpoint.span_cursor exceeds "
                f"{MAX_CHECKPOINT_SPAN_CURSOR_CHARS} characters"
            )
        normalized["span_cursor"] = value
    if "note" in checkpoint:
        value = checkpoint["note"]
        if not isinstance(value, str):
            raise ValueError("checkpoint.note must be a string")
        if len(value) > MAX_CHECKPOINT_NOTE_CHARS:
            raise ValueError(
                f"checkpoint.note exceeds {MAX_CHECKPOINT_NOTE_CHARS} characters"
            )
        normalized["note"] = value
    try:
        encoded = json.dumps(
            normalized, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("checkpoint must be JSON-serializable") from exc
    if len(encoded) > MAX_CHECKPOINT_JSON_BYTES:
        raise ValueError(
            f"checkpoint exceeds {MAX_CHECKPOINT_JSON_BYTES} bytes"
        )
    return normalized


def extract_checkpoint(metadata: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Return a resume checkpoint if present (segment index, count, or span cursor)."""

    meta = dict(metadata or {})
    raw = meta.get("checkpoint")
    if raw is None:
        return None
    return normalize_checkpoint(raw)


def _bounded_operator_history(
    prior: list[Any] | None, entry: Mapping[str, Any]
) -> list[dict[str, Any]]:
    history = [dict(item) for item in list(prior or []) if isinstance(item, Mapping)]
    history.append(dict(entry))
    if len(history) > MAX_OPERATOR_ACTIONS:
        history = history[-MAX_OPERATOR_ACTIONS:]
    return history


def _bounded_correction_details(
    details: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    if details is None:
        return None
    if not isinstance(details, Mapping):
        raise ValueError("correction details must be an object")
    payload = dict(details)
    try:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("correction details must be JSON-serializable") from exc
    if len(encoded) > MAX_CORRECTION_DETAILS_BYTES:
        raise ValueError(
            f"correction details exceed {MAX_CORRECTION_DETAILS_BYTES} bytes"
        )
    return payload


def lean_job_metadata_for_list(
    metadata: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Return list-safe metadata without unbounded operator history/detail blobs."""

    meta = dict(metadata or {})
    meta.pop("operator_actions", None)
    last = meta.get("last_correction")
    if isinstance(last, Mapping):
        trimmed = dict(last)
        trimmed.pop("details", None)
        meta["last_correction"] = trimmed
    checkpoint = meta.get("checkpoint")
    if isinstance(checkpoint, Mapping):
        # Drop free-text note from list payloads even if a pre-bound row exists.
        meta["checkpoint"] = {
            key: checkpoint[key]
            for key in CHECKPOINT_LIST_FIELDS
            if key in checkpoint
        }
    return meta


def build_resume_metadata(
    *,
    prior_metadata: Mapping[str, Any] | None,
    checkpoint: Mapping[str, Any] | None = None,
    actor: str,
    reason: str | None = None,
) -> dict[str, Any]:
    """Merge resume bookkeeping into job metadata without dropping prior fields."""

    meta = dict(prior_metadata or {})
    actor_text = _bounded_operator_actor(actor)
    reason_text = _bounded_operator_reason(reason, required=False, field="resume reason")
    normalized_checkpoint: dict[str, Any] | None = None
    if checkpoint is not None:
        normalized_checkpoint = normalize_checkpoint(checkpoint)
        meta["checkpoint"] = normalized_checkpoint
    entry = {
        "action": "resume",
        "actor": actor_text,
        "at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "reason": reason_text,
        "checkpoint": (
            dict(normalized_checkpoint)
            if normalized_checkpoint is not None
            else meta.get("checkpoint")
        ),
    }
    meta["operator_actions"] = _bounded_operator_history(
        meta.get("operator_actions"), entry
    )
    meta["resume_requested"] = True
    return meta


def build_priority_metadata(
    *,
    prior_metadata: Mapping[str, Any] | None,
    priority: int,
    actor: str,
    scope: str = "job",
) -> dict[str, Any]:
    priority = clamp_priority(priority)
    meta = dict(prior_metadata or {})
    actor_text = _bounded_operator_actor(actor)
    scope_text = _bounded_priority_scope(scope)
    entry = {
        "action": "set_priority",
        "actor": actor_text,
        "at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "priority": priority,
        "scope": scope_text,
    }
    meta["priority"] = priority
    meta["operator_actions"] = _bounded_operator_history(
        meta.get("operator_actions"), entry
    )
    return meta


def build_correction_metadata(
    *,
    prior_metadata: Mapping[str, Any] | None,
    action: str,
    actor: str,
    reason: str,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    allowed = {
        "retry",
        "requeue",
        "skip",
        "force_fail",
        "edit_checkpoint",
    }
    if action not in allowed:
        raise ValueError(f"unsupported correction action: {action}")
    actor_text = _bounded_operator_actor(actor)
    reason_text = _bounded_operator_reason(
        reason, required=True, field="correction reason"
    )
    assert reason_text is not None  # required=True
    meta = dict(prior_metadata or {})
    entry: dict[str, Any] = {
        "action": f"correct:{action}",
        "actor": actor_text,
        "at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "reason": reason_text,
    }
    bounded_details = _bounded_correction_details(details)
    if bounded_details is not None:
        entry["details"] = bounded_details
    meta["operator_actions"] = _bounded_operator_history(
        meta.get("operator_actions"), entry
    )
    meta["last_correction"] = entry
    return meta


@dataclass(frozen=True)
class HangAssessment:
    hanging: bool
    reason: str | None
    age_seconds: float
    window_seconds: float


def assess_hang(
    *,
    last_progress_at: datetime | None,
    now: datetime | None = None,
    window_seconds: float = 300.0,
) -> HangAssessment:
    """Detect no-progress hangs relative to a configured window (J3)."""

    import math

    # Reject bool (True→1.0) and non-finite floats so hang never silently
    # reports hanging=False under Infinity/NaN windows (C17–C19 residual).
    if isinstance(window_seconds, bool) or not isinstance(window_seconds, (int, float)):
        raise ValueError("window_seconds must be a positive finite number")
    window = float(window_seconds)
    if not math.isfinite(window) or window <= 0:
        raise ValueError("window_seconds must be a positive finite number")
    window_seconds = window
    current = now or datetime.now(UTC)
    if last_progress_at is None:
        return HangAssessment(
            hanging=True,
            reason=HANG_REASON,
            age_seconds=float(window_seconds),
            window_seconds=float(window_seconds),
        )
    progress = last_progress_at
    if progress.tzinfo is None:
        progress = progress.replace(tzinfo=UTC)
    age = max(0.0, (current - progress).total_seconds())
    hanging = age >= float(window_seconds)
    return HangAssessment(
        hanging=hanging,
        reason=HANG_REASON if hanging else None,
        age_seconds=age,
        window_seconds=float(window_seconds),
    )


def coerce_attempts_for_stats(value: Any) -> int:
    """Best-effort non-negative attempt count for billing stats.

    Observational only: never raise on corrupt metadata (string/list/bool/float).
    Worker success paths must not fail after a completed translation because a
    metadata field used only for stats cannot be int()-coerced.
    """

    if isinstance(value, bool) or isinstance(value, float):
        return 0
    if value is None or value == "":
        return 0
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, parsed)


def priority_from_metadata_soft(metadata: Mapping[str, Any] | None) -> int:
    """Like priority_from_metadata but never raises (stats/billing only)."""

    meta = dict(metadata or {})
    if "priority" not in meta:
        return DEFAULT_PRIORITY
    try:
        return clamp_priority(meta.get("priority"))
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_PRIORITY


def job_consumption_stats(
    *,
    job_id: str,
    tenant_id: str,
    attempts: int = 0,
    queue_wait_seconds: float | None = None,
    process_seconds: float | None = None,
    segments_completed: int | None = None,
    provider_id: str | None = None,
    model_id: str | None = None,
    priority: int | None = None,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a billable/attributable stats object for a job (J6/J7)."""

    stats: dict[str, Any] = {
        "job_id": job_id,
        "tenant_id": tenant_id,
        "attempts": coerce_attempts_for_stats(attempts),
        "priority": (
            priority_from_metadata_soft({"priority": priority})
            if priority is not None
            else None
        ),
        "provider_id": provider_id,
        "model_id": model_id,
        "queue_wait_seconds": queue_wait_seconds,
        "process_seconds": process_seconds,
        "segments_completed": segments_completed,
        "recorded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    if extra:
        stats["extra"] = dict(extra)
    return stats


def hang_error(
    *,
    job_id: str,
    work_id: str | None = None,
    age_seconds: float,
    window_seconds: float,
) -> dict[str, Any]:
    return structured_error(
        code="job_hang_detected",
        message=(
            f"job made no progress for {age_seconds:.1f}s "
            f"(window {window_seconds:.1f}s)"
        ),
        retryable=True,
        job_id=job_id,
        work_id=work_id,
        suggested_action="Inspect worker; requeue or correct after resolving the stall",
        details={
            "reason": HANG_REASON,
            "age_seconds": age_seconds,
            "window_seconds": window_seconds,
        },
    )


def resource_pressure_event(
    *,
    kind: str,
    severity: str,
    message: str,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Structured resource pressure signal for scale/OOM/CPU burden (J8)."""

    allowed_kinds = {"memory", "cpu", "gpu", "scale", "queue_depth"}
    if kind not in allowed_kinds:
        raise ValueError(f"unsupported pressure kind: {kind}")
    if severity not in {"info", "warning", "critical"}:
        raise ValueError("severity must be info, warning, or critical")
    event: dict[str, Any] = {
        "type": "resource_pressure",
        "kind": kind,
        "severity": severity,
        "message": message,
        "at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    if details:
        event["details"] = dict(details)
    return event
