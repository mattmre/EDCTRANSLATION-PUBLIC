"""Worker runtime for queued DocumentBundle translation execution."""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from time import perf_counter, sleep
from typing import Any, Callable, Mapping, Protocol

from edc_translation.contracts import (
    TRANSLATION_BUNDLE_SCHEMA,
    validate_payload,
)
from edc_translation.dependency_readiness import (
    evaluate_runtime_dependencies,
    public_checks,
)
from edc_translation.errors import (
    PROCESSING_DEADLINE_EXCEEDED,
    PUBLIC_TRANSLATION_WORKER_FAILED_MESSAGE,
    TRANSLATION_WORKER_FAILED,
    auto_route_error_payload,
    public_job_error,
    structured_error,
)
from edc_translation.jobs import TranslationWorkItem
from edc_translation.observability import (
    METRICS,
    QUEUE_OPERATIONS,
    WORK_DURATION,
    WORK_ITEMS,
    backend_label,
    bind_context,
    configure_json_logging,
)
from edc_translation.routing import RoutingError
from edc_translation.service import make_model_registry_store, translate_document_bundle
from edc_translation.stores import ModelRegistryStore


configure_json_logging()
LOGGER = logging.getLogger("edc_translation.worker")

SUPPORTED_QUEUE_BACKENDS = ("local", "postgres", "kafka")
SUPPORTED_DURABLE_QUEUE_BACKENDS = ("postgres", "kafka")
HEALTH_ENDPOINT_CONTRACT = ("/health", "/readyz", "/live")
DEFAULT_KAFKA_CONSUMER_GROUP = "edc-translation-workers"
DEFAULT_KAFKA_BOOTSTRAP_SERVERS = "localhost:19092"
DEFAULT_LEASE_TTL_SECONDS = 900
DEFAULT_REAP_INTERVAL_SECONDS = 30.0
LEASE_HEARTBEAT_ENV = "EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS"
LEASE_TTL_ENV = "EDC_TRANSLATION_LEASE_TTL_SECONDS"
PROCESSING_DEADLINE_ENV = "EDC_TRANSLATION_PROCESSING_DEADLINE_SECONDS"
REAP_INTERVAL_ENV = "EDC_TRANSLATION_REAP_INTERVAL_SECONDS"


def default_lease_heartbeat_seconds(lease_ttl_seconds: int) -> float:
    """Return the durable default renew interval: roughly lease TTL / 3."""

    ttl = max(1, int(lease_ttl_seconds))
    return max(1.0, float(ttl) / 3.0)


def resolve_lease_heartbeat_seconds(
    configured: float | None,
    *,
    lease_ttl_seconds: int,
) -> float:
    """Resolve heartbeat: None uses TTL/3; explicit 0 disables; >0 uses value."""

    if configured is None:
        return default_lease_heartbeat_seconds(lease_ttl_seconds)
    value = float(configured)
    if value < 0:
        raise ValueError("lease_heartbeat_seconds must be non-negative")
    return value


@dataclass(frozen=True)
class WorkerRuntimeSettings:
    """CLI/runtime settings shared by local and durable workers."""

    queue_backend: str = "local"
    worker_id: str = "local-worker"
    health_port: int | None = None
    model_profile: str = "local-cpu"
    max_items: int | None = None
    # None => auto (lease_ttl / 3) for durable daemons; 0 disables heartbeat.
    lease_heartbeat_seconds: float | None = None
    lease_ttl_seconds: int = DEFAULT_LEASE_TTL_SECONDS
    # None => align hard deadline with lease TTL on durable backends only.
    processing_deadline_seconds: float | None = None
    reap_interval_seconds: float = DEFAULT_REAP_INTERVAL_SECONDS

    def effective_lease_heartbeat_seconds(self) -> float:
        if self.lease_heartbeat_seconds is None:
            # Durable daemons auto-renew; local one-shot paths stay quiet.
            if self.queue_backend in SUPPORTED_DURABLE_QUEUE_BACKENDS:
                return default_lease_heartbeat_seconds(self.lease_ttl_seconds)
            return 0.0
        return resolve_lease_heartbeat_seconds(
            self.lease_heartbeat_seconds,
            lease_ttl_seconds=self.lease_ttl_seconds,
        )

    def effective_processing_deadline_seconds(self) -> float | None:
        if self.processing_deadline_seconds is None:
            if self.queue_backend in SUPPORTED_DURABLE_QUEUE_BACKENDS:
                return float(max(1, int(self.lease_ttl_seconds)))
            return None
        value = float(self.processing_deadline_seconds)
        if value < 0:
            raise ValueError("processing_deadline_seconds must be non-negative")
        if value == 0:
            return None
        return value

    def to_health_payload(self) -> dict[str, Any]:
        return {
            "queue_backend": self.queue_backend,
            "worker_id": self.worker_id,
            "health_port": self.health_port,
            "model_profile": self.model_profile,
            "max_items": self.max_items,
            "lease_heartbeat_seconds": self.effective_lease_heartbeat_seconds(),
            "lease_ttl_seconds": self.lease_ttl_seconds,
            "processing_deadline_seconds": self.effective_processing_deadline_seconds(),
            "reap_interval_seconds": self.reap_interval_seconds,
            "status": "configured",
        }


def _kafka_runtime_settings_from_env(
    environ: Mapping[str, str] | None = None,
) -> tuple[str, str, list[str] | None]:
    """Return bootstrap, consumer group, and optional consume topics for Kafka workers."""

    env = os.environ if environ is None else environ
    bootstrap = (
        env.get("KAFKA_BOOTSTRAP_SERVERS")
        or env.get("REDPANDA_BOOTSTRAP_SERVERS")
        or env.get("REDPANDA_BOOTSTRAP")
        or DEFAULT_KAFKA_BOOTSTRAP_SERVERS
    )
    consumer_group = (
        env.get("KAFKA_CONSUMER_GROUP")
        or env.get("EDC_TRANSLATION_KAFKA_CONSUMER_GROUP")
        or DEFAULT_KAFKA_CONSUMER_GROUP
    )
    raw_topics = (
        env.get("KAFKA_CONSUME_TOPICS")
        or env.get("EDC_TRANSLATION_KAFKA_CONSUME_TOPICS")
        or ""
    )
    consume_topics = [topic.strip() for topic in raw_topics.split(",") if topic.strip()]
    return bootstrap, consumer_group, consume_topics or None


@dataclass(frozen=True)
class WorkerRuntimeEvidence:
    """Structured local evidence for worker split and consumption semantics."""

    queue_backend: str
    worker_id: str
    health_endpoint_contract: dict[str, Any]
    max_items_bounded_loop: dict[str, Any]
    graceful_stop_drain_semantics: dict[str, Any]
    supported_durable_backends: tuple[str, ...]

    def validate(self) -> None:
        if self.queue_backend not in SUPPORTED_QUEUE_BACKENDS:
            raise ValueError(f"unsupported queue_backend: {self.queue_backend}")
        if not self.worker_id.strip():
            raise ValueError("worker_id must be non-empty")
        configured_limit = self.max_items_bounded_loop.get("configured_limit")
        if configured_limit is not None and configured_limit < 1:
            raise ValueError("max_items must be at least 1 when provided")
        endpoints = tuple(self.health_endpoint_contract.get("paths", ()))
        missing = set(HEALTH_ENDPOINT_CONTRACT) - set(endpoints)
        if missing:
            raise ValueError(
                "health endpoint contract missing paths: " + ", ".join(sorted(missing))
            )
        unsupported_durable = set(self.supported_durable_backends) - set(
            SUPPORTED_DURABLE_QUEUE_BACKENDS
        )
        if unsupported_durable:
            raise ValueError(
                "unsupported durable backends: "
                + ", ".join(sorted(unsupported_durable))
            )

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "queue_backend": self.queue_backend,
            "worker_id": self.worker_id,
            "health_endpoint_contract": self.health_endpoint_contract,
            "max_items_bounded_loop": self.max_items_bounded_loop,
            "graceful_stop_drain_semantics": self.graceful_stop_drain_semantics,
            "supported_durable_backends": list(self.supported_durable_backends),
        }


def worker_runtime_evidence(
    settings: WorkerRuntimeSettings,
) -> WorkerRuntimeEvidence:
    """Return validated local evidence for worker runtime behavior.

    This is intentionally local/static evidence. It describes code-level worker
    contracts and supported adapters; it does not prove a live production worker
    deployment or runtime smoke.
    """

    # Derive the documented payload fields from the actual health payload shape
    # so the evidence provably tracks WorkerRuntimeSettings.to_health_payload()
    # instead of duplicating a hand-maintained literal field list.
    payload_fields = list(settings.to_health_payload().keys())

    evidence = WorkerRuntimeEvidence(
        queue_backend=settings.queue_backend,
        worker_id=settings.worker_id,
        health_endpoint_contract={
            "paths": list(HEALTH_ENDPOINT_CONTRACT),
            "method": "GET",
            "content_type": "application/json",
            "payload_fields": payload_fields,
            "live_status": "alive",
        },
        max_items_bounded_loop={
            "supported": True,
            "configured_limit": settings.max_items,
            "validation": "None for unbounded daemon mode; positive integer bounds local or durable consumption",
            "applies_to": ["run_until_idle", "run_forever", "CLI --max-items"],
        },
        graceful_stop_drain_semantics={
            "supported": True,
            "stop_boundary": "checked before polling the next item",
            "in_flight_item": "run_once completes process plus ack/nack before the next stop check",
            "signals": ["SIGTERM", "SIGINT"],
            "testable_without_live_backend": True,
        },
        supported_durable_backends=(SUPPORTED_DURABLE_QUEUE_BACKENDS),
    )
    evidence.validate()
    return evidence


@dataclass(frozen=True)
class TranslationWorkerResult:
    """Queue-safe result shape emitted by a translation worker."""

    job_id: str
    work_id: str
    document_id: str
    status: str
    target_language: str
    provider_id: str
    tenant_id: str
    translation_bundle: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def succeeded(
        cls,
        item: TranslationWorkItem,
        translation_bundle: dict[str, Any],
    ) -> "TranslationWorkerResult":
        validate_payload(translation_bundle, TRANSLATION_BUNDLE_SCHEMA)
        return cls(
            job_id=item.resolved_job_id,
            work_id=item.resolved_work_id,
            document_id=item.document_id,
            status="succeeded",
            target_language=item.target_language,
            provider_id=item.provider_id,
            tenant_id=item.tenant_id,
            translation_bundle=translation_bundle,
            metadata={"output_contract": TRANSLATION_BUNDLE_SCHEMA},
        )

    @classmethod
    def failed(
        cls,
        item: TranslationWorkItem,
        error: dict[str, Any],
    ) -> "TranslationWorkerResult":
        return cls(
            job_id=item.resolved_job_id,
            work_id=item.resolved_work_id,
            document_id=item.document_id,
            status="failed",
            target_language=item.target_language,
            provider_id=item.provider_id,
            tenant_id=item.tenant_id,
            error=error,
        )

    def to_message(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "job_id": self.job_id,
            "work_id": self.work_id,
            "document_id": self.document_id,
            "status": self.status,
            "target_language": self.target_language,
            "provider_id": self.provider_id,
            "tenant_id": self.tenant_id,
            "metadata": self.metadata,
        }
        if self.translation_bundle is not None:
            payload["translation_bundle"] = self.translation_bundle
        if self.error is not None:
            payload["error"] = self.error
        return payload


class StaleLeaseError(RuntimeError):
    """Raised when a fenced lease operation no longer owns the work item."""

    code = "stale_lease"

    def __init__(self, message: str = "work item lease is no longer owned by this worker") -> None:
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class LeaseReceipt:
    """Opaque process-local lease handle. Ephemeral control state only.

    Never serialize into work payloads, Kafka records, governance snapshots,
    results, evidence, or logs. Token values are redacted in repr.
    """

    work_id: str
    worker_id: str
    lease_token: str
    lease_generation: int
    lease_expires_at: Any = None

    def __repr__(self) -> str:
        expires = self.lease_expires_at
        return (
            "LeaseReceipt("
            f"work_id={self.work_id!r}, worker_id={self.worker_id!r}, "
            "lease_token=***, "
            f"lease_generation={self.lease_generation!r}, "
            f"lease_expires_at={expires!r})"
        )

    def __str__(self) -> str:
        return self.__repr__()


@dataclass(frozen=True, slots=True)
class QueueClaim:
    """Worker-side claim handle: immutable work item plus opaque lease receipt."""

    item: TranslationWorkItem
    receipt: LeaseReceipt

    def __repr__(self) -> str:
        return (
            "QueueClaim("
            f"work_id={self.receipt.work_id!r}, "
            f"job_id={self.item.resolved_job_id!r}, "
            f"worker_id={self.receipt.worker_id!r}, "
            f"lease_generation={self.receipt.lease_generation!r})"
        )


class WorkQueue(Protocol):
    """Queue adapter boundary for local, Postgres, or Kafka consumers.

    Consumers exchange process-local QueueClaim handles. Lease metadata never
    enters the TranslationWorkItem message payload.
    """

    def poll(self) -> QueueClaim | None:
        """Claim the next available work item, or None if the queue is empty."""

    def renew(self, claim: QueueClaim) -> QueueClaim:
        """Refresh lease expiry for the same token/generation; return updated claim."""

    def ack(self, claim: QueueClaim, result: TranslationWorkerResult) -> None:
        """Mark a claimed work item as completed by this worker."""

    def nack(self, claim: QueueClaim, result: TranslationWorkerResult) -> None:
        """Mark a claimed work item as failed by this worker."""


class StopFlag(Protocol):
    """Minimal stop signal boundary shared by threading.Event-like flags."""

    def is_set(self) -> bool:
        """Return True when the worker should stop polling."""


class LocalWorkQueue:
    """Dependency-free priority queue for tests and local worker smoke runs.

    Higher metadata.priority (1–100) is claimed first; equal priority keeps
    insertion order. Lease tokens are ephemeral and never attached to payloads.
    """

    def __init__(
        self,
        items: list[TranslationWorkItem] | None = None,
        *,
        worker_id: str = "local-worker",
        lease_ttl_seconds: int = 900,
    ) -> None:
        self._items: list[TranslationWorkItem] = list(items or [])
        self._seq = 0
        self._order: dict[str, int] = {}
        for item in self._items:
            self._seq += 1
            self._order[item.resolved_work_id] = self._seq
        self.worker_id = worker_id
        self.lease_ttl_seconds = max(1, int(lease_ttl_seconds))
        self.acked: list[TranslationWorkerResult] = []
        self.nacked: list[TranslationWorkerResult] = []
        self._inflight: dict[str, QueueClaim] = {}
        self._generations: dict[str, int] = {}

    def push(self, item: TranslationWorkItem) -> None:
        item.validate()
        self._seq += 1
        self._order[item.resolved_work_id] = self._seq
        self._items.append(item)

    def _priority_key(self, item: TranslationWorkItem) -> tuple[int, int]:
        from edc_translation.job_ops import priority_from_metadata

        # Higher priority first; earlier insertion wins ties.
        return (-priority_from_metadata(item.metadata), self._order.get(item.resolved_work_id, 0))

    def poll(self) -> QueueClaim | None:
        if not self._items:
            return None
        self._items.sort(key=self._priority_key)
        item = self._items.pop(0)
        work_id = item.resolved_work_id
        generation = self._generations.get(work_id, 0) + 1
        self._generations[work_id] = generation
        import secrets
        from datetime import UTC, datetime, timedelta

        token = secrets.token_hex(16)
        expires = datetime.now(UTC) + timedelta(seconds=self.lease_ttl_seconds)
        claim = QueueClaim(
            item=item,
            receipt=LeaseReceipt(
                work_id=work_id,
                worker_id=self.worker_id,
                lease_token=token,
                lease_generation=generation,
                lease_expires_at=expires,
            ),
        )
        self._inflight[work_id] = claim
        return claim

    def renew(self, claim: QueueClaim) -> QueueClaim:
        current = self._inflight.get(claim.receipt.work_id)
        if (
            current is None
            or current.receipt.lease_token != claim.receipt.lease_token
            or current.receipt.lease_generation != claim.receipt.lease_generation
            or current.receipt.worker_id != claim.receipt.worker_id
        ):
            raise StaleLeaseError(
                f"local lease is no longer owned for work_id={claim.receipt.work_id}"
            )
        from datetime import UTC, datetime, timedelta

        renewed = QueueClaim(
            item=claim.item,
            receipt=LeaseReceipt(
                work_id=claim.receipt.work_id,
                worker_id=claim.receipt.worker_id,
                lease_token=claim.receipt.lease_token,
                lease_generation=claim.receipt.lease_generation,
                lease_expires_at=datetime.now(UTC)
                + timedelta(seconds=self.lease_ttl_seconds),
            ),
        )
        self._inflight[claim.receipt.work_id] = renewed
        return renewed

    def ack(self, claim: QueueClaim, result: TranslationWorkerResult) -> None:
        self.renew(claim)  # fence ownership
        del self._inflight[claim.receipt.work_id]
        self.acked.append(result)

    def nack(self, claim: QueueClaim, result: TranslationWorkerResult) -> None:
        self.renew(claim)  # fence ownership
        del self._inflight[claim.receipt.work_id]
        self.nacked.append(result)


class _SignalStopFlag:
    """StopFlag driven by SIGTERM/SIGINT for production daemon graceful shutdown.

    On signal the flag is set; run_forever will finish the current in-flight
    item (drain) then exit the poll loop without claiming more work.
    """

    def __init__(self) -> None:
        self._event = threading.Event()
        self._installed = False
        try:
            # In test processes or restricted envs this may be a no-op; callers
            # can still call .stop() explicitly for simulation.
            signal.signal(signal.SIGTERM, self._on_signal)
            signal.signal(signal.SIGINT, self._on_signal)
            self._installed = True
        except (ValueError, OSError):
            # e.g. signal only works in main thread; tests use explicit stop()
            pass

    def _on_signal(self, signum: int, frame: Any) -> None:
        self._event.set()

    def is_set(self) -> bool:
        return self._event.is_set()

    def stop(self) -> None:
        """Force stop for tests / simulation (does not send real signal)."""
        self._event.set()


def _make_health_handler(
    settings: WorkerRuntimeSettings,
    readiness_check: Callable[[], tuple[bool, dict[str, dict[str, Any]]]] | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Factory returning a request handler that serves runtime config + liveness."""

    # Derive accepted liveness paths from the single-source contract so the
    # handler and HEALTH_ENDPOINT_CONTRACT cannot drift. "" covers a bare "/".
    accepted_paths = ("", *HEALTH_ENDPOINT_CONTRACT)

    class _HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path.rstrip("/") == "/metrics":
                if os.getenv("EDC_METRICS_ENABLED", "false").strip().lower() != "true":
                    self.send_response(404)
                    self.end_headers()
                    return
                body = METRICS.render().encode("utf-8")
                self.send_response(200)
                self.send_header(
                    "Content-Type", "text/plain; version=0.0.4; charset=utf-8"
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            normalized_path = self.path.rstrip("/")
            if normalized_path in accepted_paths:
                ready = True
                checks: dict[str, str] = {}
                if normalized_path == "/readyz" and readiness_check is not None:
                    try:
                        ready, probes = readiness_check()
                        checks = public_checks(probes)
                    except Exception:
                        ready = False
                        checks = {"runtime": "unavailable"}
                self.send_response(200 if ready else 503)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                payload = settings.to_health_payload()
                payload["status"] = "ready" if ready else "unavailable"
                if normalized_path == "/readyz":
                    payload["checks"] = checks
                self.wfile.write(
                    json.dumps(payload, ensure_ascii=False).encode("utf-8")
                )
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Quiet in container logs unless DEBUG
            if os.environ.get("EDC_WORKER_HEALTH_DEBUG"):
                super().log_message(format, *args)

    return _HealthHandler


@dataclass
class WorkerHealthServer:
    """Stoppable/joinable health HTTP server for the worker process."""

    server: HTTPServer
    thread: threading.Thread

    def stop(self, timeout: float = 5.0) -> None:
        if timeout <= 0:
            raise ValueError("worker health stop timeout must be positive")
        deadline = perf_counter() + timeout
        shutdown_error: BaseException | None = None

        def _shutdown() -> None:
            nonlocal shutdown_error
            try:
                self.server.shutdown()
            except BaseException as exc:  # pragma: no cover - defensive server API
                shutdown_error = exc

        shutdown_thread = threading.Thread(
            target=_shutdown,
            daemon=True,
            name=f"{self.thread.name}-shutdown",
        )
        shutdown_thread.start()
        try:
            shutdown_thread.join(timeout=max(0.0, deadline - perf_counter()))
        finally:
            self.server.server_close()
            self.thread.join(timeout=max(0.0, deadline - perf_counter()))
        if shutdown_error is not None:
            raise RuntimeError(
                "worker health server shutdown failed"
            ) from shutdown_error
        if shutdown_thread.is_alive() or self.thread.is_alive():
            raise RuntimeError(
                f"worker health server did not stop within {timeout:.3f} seconds"
            )


def _start_health_server(
    settings: WorkerRuntimeSettings,
    port: int | None,
    readiness_check: Callable[[], tuple[bool, dict[str, dict[str, Any]]]] | None = None,
) -> WorkerHealthServer | None:
    """Start a minimal HTTP health server on a background thread (stoppable)."""
    if not port:
        return None
    try:
        handler_cls = _make_health_handler(settings, readiness_check)
        server = HTTPServer(("", port), handler_cls)
    except Exception as exc:
        raise RuntimeError(
            f"worker health listener failed to bind port {port}"
        ) from exc
    thread = threading.Thread(
        target=server.serve_forever,
        daemon=True,
        name=f"worker-health-{port}",
    )
    try:
        thread.start()
        return WorkerHealthServer(server=server, thread=thread)
    except Exception as exc:
        # Thread startup can fail after the listener has bound. Release it so
        # a supervisor can retry immediately.
        server.server_close()
        raise RuntimeError(
            f"worker health listener failed to start port {port}"
        ) from exc


class TranslationWorker:
    """Runs queued work through the existing contract-first service layer."""

    def process(self, item: TranslationWorkItem) -> TranslationWorkerResult:
        # Durable execution always requires the enqueue-time snapshot. Caller
        # metadata must not be able to relax or bypass this contract.
        item.validate(require_governance_snapshot=True)
        from edc_translation.governance import _coerce_strict_bool

        # Segmented work belongs on the segments topic / segment consumer.
        # Never raise here after a durable poll claim: an uncaught ValueError
        # aborts run_once without ack/nack and permanently stalls Kafka
        # partitions on redelivery of the same governed payload (Local/PG
        # also leave the item un-finalized). Return a non-retryable failed
        # result so the queue adapter can nack/DLQ and advance.
        # Strict bool: string "false" is truthy and must not mark whole-doc
        # work as segmented (or the inverse confuse durable fanout gates).
        try:
            segmented = _coerce_strict_bool(
                item.metadata.get("segment_fanout", False), field="segment_fanout"
            ) or bool(item.metadata.get("expected_segment_ids"))
        except ValueError as exc:
            return TranslationWorkerResult.failed(
                item,
                structured_error(
                    code="invalid_segment_fanout_metadata",
                    message=str(exc),
                    retryable=False,
                    job_id=item.resolved_job_id,
                    work_id=item.resolved_work_id,
                    suggested_action=(
                        "Remove non-bool segment_fanout from jobs-topic work "
                        "items; use durable segment fanout / segment consumer"
                    ),
                ),
            )
        if segmented:
            return TranslationWorkerResult.failed(
                item,
                structured_error(
                    code="segmented_work_on_whole_document_worker",
                    message=(
                        "segmented work item cannot be processed by "
                        "whole-document worker"
                    ),
                    retryable=False,
                    job_id=item.resolved_job_id,
                    work_id=item.resolved_work_id,
                    suggested_action=(
                        "Route segment_fanout / expected_segment_ids work to "
                        "the segment consumer (translation-segments topic); "
                        "do not publish segmented markers on translation-jobs"
                    ),
                ),
            )
        try:
            translation_bundle = translate_document_bundle(
                item.document_bundle,
                target_language=item.target_language,
                provider_id=item.provider_id,
                allow_nc_licensed=item.allow_nc_licensed,
                certified=item.certified,
                tenant_id=item.tenant_id,
                glossary_ids=item.glossary_ids,
                instruction_set_id=item.instruction_set_id,
                governance_snapshot=item.governance_snapshot,
            )
        except RoutingError as exc:
            payload = auto_route_error_payload(str(exc), exc.diagnostics)["error"]
            payload.setdefault("retryable", False)
            payload.setdefault("job_id", item.resolved_job_id)
            payload.setdefault("work_id", item.resolved_work_id)
            return TranslationWorkerResult.failed(item, payload)
        except Exception as exc:
            # Client-visible job errors must not embed host paths from str(exc).
            LOGGER.exception(
                "translation worker failed job_id=%s work_id=%s",
                item.resolved_job_id,
                item.resolved_work_id,
            )
            return TranslationWorkerResult.failed(
                item,
                public_job_error(
                    exc,
                    code=TRANSLATION_WORKER_FAILED,
                    generic_message=PUBLIC_TRANSLATION_WORKER_FAILED_MESSAGE,
                    retryable=True,
                    job_id=item.resolved_job_id,
                    work_id=item.resolved_work_id,
                    suggested_action=(
                        "Inspect worker logs for correlation_id; "
                        "retry or apply operator correction after the root cause is fixed"
                    ),
                ),
            )
        from edc_translation.job_ops import (
            coerce_attempts_for_stats,
            job_consumption_stats,
            priority_from_metadata_soft,
        )

        result = TranslationWorkerResult.succeeded(item, translation_bundle)
        # Consumption stats are observational. Never let corrupt metadata
        # (non-int attempts/priority) raise after a successful translation —
        # that previously aborted run_once without ack/nack and permanently
        # stalled Kafka partitions on redelivery of the same payload.
        try:
            stats = job_consumption_stats(
                job_id=item.resolved_job_id,
                tenant_id=item.tenant_id,
                attempts=coerce_attempts_for_stats(
                    (item.metadata or {}).get("attempts")
                ),
                provider_id=item.provider_id,
                priority=priority_from_metadata_soft(item.metadata),
                extra={"checkpoint": (item.metadata or {}).get("checkpoint")},
            )
            merged_meta = dict(result.metadata or {})
            merged_meta["consumption"] = stats
            return TranslationWorkerResult(
                job_id=result.job_id,
                work_id=result.work_id,
                document_id=result.document_id,
                status=result.status,
                target_language=result.target_language,
                provider_id=result.provider_id,
                tenant_id=result.tenant_id,
                translation_bundle=result.translation_bundle,
                error=result.error,
                metadata=merged_meta,
            )
        except Exception:
            LOGGER.exception(
                "consumption stats failed after successful translation; "
                "returning success without stats job_id=%s work_id=%s",
                item.resolved_job_id,
                item.resolved_work_id,
            )
            return result

    def run_once(
        self,
        queue: WorkQueue,
        *,
        lease_heartbeat_seconds: float = 0.0,
        processing_deadline_seconds: float | None = None,
    ) -> TranslationWorkerResult | None:
        backend = backend_label(
            queue.__class__.__name__.removesuffix("WorkQueue").lower()
        )
        # Polling is not yet associated with an item. Clear context from the
        # prior iteration so a poll failure cannot be attributed to that job.
        bind_context()
        try:
            claim = queue.poll()
        except Exception:
            METRICS.add(
                QUEUE_OPERATIONS, backend=backend, operation="poll", outcome="failed"
            )
            LOGGER.exception("queue poll failed")
            raise
        METRICS.add(
            QUEUE_OPERATIONS, backend=backend, operation="poll", outcome="succeeded"
        )
        if claim is None:
            return None

        item = claim.item
        bind_context(tenant=item.tenant_id, job=item.resolved_job_id)
        started = perf_counter()
        outcome = "error"
        active_claim = claim
        stop_heartbeat = threading.Event()
        heartbeat_failed = {"value": False}
        heartbeat_thread: threading.Thread | None = None
        # Transient renew failures (network blips, brief DB errors) must not
        # abort the job after a single miss. Fail closed only on StaleLeaseError
        # (ownership lost) or after a small consecutive-transient budget.
        _HEARTBEAT_TRANSIENT_BUDGET = 3
        _HEARTBEAT_TRANSIENT_BACKOFF_SECONDS = 0.1

        def _heartbeat() -> None:
            nonlocal active_claim
            interval = float(lease_heartbeat_seconds)
            transient_failures = 0
            while not stop_heartbeat.wait(interval):
                try:
                    active_claim = queue.renew(active_claim)
                    transient_failures = 0
                except StaleLeaseError:
                    heartbeat_failed["value"] = True
                    LOGGER.exception("lease heartbeat failed: stale lease")
                    return
                except Exception:
                    transient_failures += 1
                    LOGGER.exception(
                        "lease heartbeat renew transient failure (%s/%s)",
                        transient_failures,
                        _HEARTBEAT_TRANSIENT_BUDGET,
                    )
                    if transient_failures >= _HEARTBEAT_TRANSIENT_BUDGET:
                        heartbeat_failed["value"] = True
                        LOGGER.error(
                            "lease heartbeat exhausted transient renew budget "
                            "for work_id=%s",
                            claim.receipt.work_id,
                        )
                        return
                    if stop_heartbeat.wait(_HEARTBEAT_TRANSIENT_BACKOFF_SECONDS):
                        return

        try:
            if lease_heartbeat_seconds and lease_heartbeat_seconds > 0:
                heartbeat_thread = threading.Thread(
                    target=_heartbeat,
                    name=f"lease-heartbeat-{claim.receipt.work_id}",
                    daemon=True,
                )
                heartbeat_thread.start()

            result = self._process_with_deadline(
                item,
                processing_deadline_seconds=processing_deadline_seconds,
            )
            outcome = (
                result.status if result.status in {"succeeded", "failed"} else "error"
            )
            stop_heartbeat.set()
            if heartbeat_thread is not None:
                heartbeat_thread.join(timeout=max(1.0, float(lease_heartbeat_seconds)))
            if heartbeat_failed["value"]:
                raise StaleLeaseError(
                    f"lease heartbeat failed for work_id={claim.receipt.work_id}"
                )
            operation = "ack" if result.status == "succeeded" else "nack"
            try:
                if result.status == "succeeded":
                    queue.ack(active_claim, result)
                else:
                    queue.nack(active_claim, result)
            except Exception:
                METRICS.add(
                    QUEUE_OPERATIONS,
                    backend=backend,
                    operation=operation,
                    outcome="failed",
                )
                LOGGER.exception("queue operation failed")
                raise
            METRICS.add(
                QUEUE_OPERATIONS,
                backend=backend,
                operation=operation,
                outcome="succeeded",
            )
            LOGGER.info(
                "worker item processed", extra={"outcome": outcome, "backend": backend}
            )
            return result
        finally:
            stop_heartbeat.set()
            if heartbeat_thread is not None and heartbeat_thread.is_alive():
                heartbeat_thread.join(timeout=1.0)
            METRICS.add(WORK_ITEMS, backend=backend, outcome=outcome)
            METRICS.add(
                WORK_DURATION,
                perf_counter() - started,
                backend=backend,
                outcome=outcome,
            )

    def _process_with_deadline(
        self,
        item: TranslationWorkItem,
        *,
        processing_deadline_seconds: float | None,
    ) -> TranslationWorkerResult:
        """Run process(); on hard deadline, nack-ready structured timeout result."""

        if processing_deadline_seconds is None or float(processing_deadline_seconds) <= 0:
            return self.process(item)

        deadline = float(processing_deadline_seconds)
        holder: dict[str, Any] = {}

        def _target() -> None:
            try:
                holder["result"] = self.process(item)
            except Exception as exc:  # noqa: BLE001 - re-raised on join path
                holder["error"] = exc

        thread = threading.Thread(
            target=_target,
            name=f"process-deadline-{item.resolved_work_id}",
            daemon=True,
        )
        thread.start()
        thread.join(timeout=deadline)
        if thread.is_alive():
            return TranslationWorkerResult.failed(
                item,
                structured_error(
                    code=PROCESSING_DEADLINE_EXCEEDED,
                    message=(
                        f"processing exceeded deadline of {deadline:g} seconds"
                    ),
                    retryable=True,
                    job_id=item.resolved_job_id,
                    work_id=item.resolved_work_id,
                    suggested_action=(
                        "Inspect hang telemetry; requeue after fixing the stall "
                        "or raise EDC_TRANSLATION_PROCESSING_DEADLINE_SECONDS"
                    ),
                    details={"deadline_seconds": deadline, "reason": "timeout"},
                ),
            )
        if "error" in holder:
            raise holder["error"]
        result = holder.get("result")
        if not isinstance(result, TranslationWorkerResult):
            raise RuntimeError("process thread completed without a result")
        return result

    def run_until_idle(
        self,
        queue: WorkQueue,
        *,
        max_idle_polls: int = 1,
        poll_interval_seconds: float = 0.0,
        max_items: int | None = None,
        lease_heartbeat_seconds: float = 0.0,
        processing_deadline_seconds: float | None = None,
    ) -> list[TranslationWorkerResult]:
        """Run queued work until the queue is idle for the configured polls."""

        if max_idle_polls < 1:
            raise ValueError("max_idle_polls must be at least 1")
        if poll_interval_seconds < 0:
            raise ValueError("poll_interval_seconds must be non-negative")
        if max_items is not None and max_items < 1:
            raise ValueError("max_items must be at least 1 when provided")
        results: list[TranslationWorkerResult] = []
        idle_polls = 0
        while idle_polls < max_idle_polls:
            if max_items is not None and len(results) >= max_items:
                break
            result = self.run_once(
                queue,
                lease_heartbeat_seconds=lease_heartbeat_seconds,
                processing_deadline_seconds=processing_deadline_seconds,
            )
            if result is None:
                idle_polls += 1
                if poll_interval_seconds > 0 and idle_polls < max_idle_polls:
                    sleep(poll_interval_seconds)
                continue
            results.append(result)
            idle_polls = 0
        return results

    def run_forever(
        self,
        queue: WorkQueue,
        *,
        stop_flag: StopFlag | None = None,
        poll_interval_seconds: float = 1.0,
        max_items: int | None = None,
        sleep_func: Callable[[float], None] = sleep,
        result_sink: Callable[[TranslationWorkerResult], None] | None = None,
        lease_heartbeat_seconds: float = 0.0,
        processing_deadline_seconds: float | None = None,
        reap_interval_seconds: float = 0.0,
    ) -> list[TranslationWorkerResult]:
        """Continuously poll work until stopped or a bounded item count is reached.

        When result_sink is provided (e.g. no-op for long-running daemons), results
        are forwarded to the sink instead of being retained in the returned list.
        This prevents unbounded memory growth in production worker daemons.

        When ``reap_interval_seconds > 0`` and the queue exposes
        ``reap_expired_max_attempts``, expired max-attempt running rows are
        reaped periodically so terminal failure does not require a manual SQL job.
        """

        if poll_interval_seconds < 0:
            raise ValueError("poll_interval_seconds must be non-negative")
        if max_items is not None and max_items < 1:
            raise ValueError("max_items must be at least 1 when provided")
        if reap_interval_seconds < 0:
            raise ValueError("reap_interval_seconds must be non-negative")

        results: list[TranslationWorkerResult] = []
        processed = 0
        last_reap = perf_counter()
        reaper = getattr(queue, "reap_expired_max_attempts", None)
        while stop_flag is None or not stop_flag.is_set():
            if max_items is not None and processed >= max_items:
                break

            if (
                reap_interval_seconds > 0
                and callable(reaper)
                and (perf_counter() - last_reap) >= float(reap_interval_seconds)
            ):
                try:
                    reaped = reaper()
                    if reaped:
                        LOGGER.info(
                            "reaped expired max-attempt work",
                            extra={"count": len(reaped), "work_ids": list(reaped)},
                        )
                except Exception:
                    LOGGER.exception("queue reaper failed")
                last_reap = perf_counter()

            result = self.run_once(
                queue,
                lease_heartbeat_seconds=lease_heartbeat_seconds,
                processing_deadline_seconds=processing_deadline_seconds,
            )
            if result is None:
                if poll_interval_seconds > 0:
                    sleep_func(poll_interval_seconds)
                continue
            processed += 1
            if result_sink is not None:
                result_sink(result)
            else:
                results.append(result)
        return results


def prewarm_models(
    registry: ModelRegistryStore,
    profile: str = "gpu-1x16",
    worker_id: str | None = None,
    *,
    runtime: Any | None = None,
    loader: Any | None = None,
) -> int:
    """Prewarm active approved models through the process-owned model runtime.

    Performs a real load via ``ModelRuntimeManager`` (fake loader by default for
    deterministic local proof; inject a CT2/native loader only for operator-approved
    local paths). Does not download models or approve licenses.

    The manager is retained as the process-owned runtime so loaded instances remain
    reachable for inference after prewarm returns (M1).

    Returns the number of models successfully loaded to ready state.
    """

    from edc_translation.model_runtime import prewarm_with_runtime

    loaded, manager = prewarm_with_runtime(
        registry,
        profile=profile,
        worker_id=worker_id,
        loader=loader,
        runtime=runtime,
        retain=True,
    )
    # Explicit retention reference for callers/tests; process singleton also holds it.
    prewarm_models._retained_runtime = manager  # type: ignore[attr-defined]
    return loaded


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="edc-translation-worker")
    parser.add_argument(
        "--input",
        help="Path to a TranslationWorkItem JSON message. Reads stdin when omitted.",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print the worker result JSON.",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Process local input messages until idle. Requires --input-dir.",
    )
    parser.add_argument(
        "--input-dir",
        help="Directory of TranslationWorkItem JSON messages for local loop mode.",
    )
    parser.add_argument(
        "--max-idle-polls",
        type=int,
        default=1,
        help="Idle polls before loop mode exits.",
    )
    parser.add_argument(
        "--poll-interval-seconds",
        type=float,
        default=0.0,
        help="Seconds to sleep between idle polls in loop mode.",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        help="Maximum number of input messages to process in loop mode.",
    )
    parser.add_argument(
        "--queue-backend",
        choices=("local", "postgres", "kafka"),
        default="local",
        help="Queue backend to use. Unit tests use local; durable backends are opt-in.",
    )
    parser.add_argument(
        "--worker-id",
        default="local-worker",
        help="Stable worker identity used for durable queue claims and health.",
    )
    parser.add_argument(
        "--health-port",
        type=int,
        help="Health endpoint port reserved for production worker deployments.",
    )
    parser.add_argument(
        "--model-profile",
        default="local-cpu",
        help="Runtime model/GPU profile label, for example gpu-1x16 or gpu-1x24.",
    )
    parser.add_argument(
        "--lease-ttl-seconds",
        type=int,
        default=None,
        help=(
            "Durable lease TTL in seconds (default 900 or "
            f"{LEASE_TTL_ENV}). Heartbeat defaults to TTL/3."
        ),
    )
    parser.add_argument(
        "--lease-heartbeat-seconds",
        type=float,
        default=None,
        help=(
            "Lease renew interval. Omit for TTL/3 on durable backends; "
            f"0 disables. Override with {LEASE_HEARTBEAT_ENV}."
        ),
    )
    parser.add_argument(
        "--processing-deadline-seconds",
        type=float,
        default=None,
        help=(
            "Hard processing deadline per item. Omit to align with lease TTL "
            f"on durable backends; 0 disables. Override with {PROCESSING_DEADLINE_ENV}."
        ),
    )
    parser.add_argument(
        "--reap-interval-seconds",
        type=float,
        default=None,
        help=(
            "How often the durable loop reaps expired max-attempt running work "
            f"(default {DEFAULT_REAP_INTERVAL_SECONDS:g}). 0 disables. "
            f"Override with {REAP_INTERVAL_ENV}."
        ),
    )
    parser.add_argument(
        "--print-runtime-config",
        action="store_true",
        help="Print parsed runtime settings and exit without connecting to a queue.",
    )
    return parser


def _optional_float_env(name: str, environ: Mapping[str, str]) -> float | None:
    raw = environ.get(name, "").strip()
    if not raw:
        return None
    return float(raw)


def _optional_int_env(name: str, environ: Mapping[str, str]) -> int | None:
    raw = environ.get(name, "").strip()
    if not raw:
        return None
    return int(raw)


def runtime_settings_from_args(
    args: argparse.Namespace,
    *,
    environ: Mapping[str, str] | None = None,
) -> WorkerRuntimeSettings:
    env = os.environ if environ is None else environ
    lease_ttl = (
        args.lease_ttl_seconds
        if getattr(args, "lease_ttl_seconds", None) is not None
        else _optional_int_env(LEASE_TTL_ENV, env)
    )
    if lease_ttl is None:
        lease_ttl = DEFAULT_LEASE_TTL_SECONDS

    heartbeat = getattr(args, "lease_heartbeat_seconds", None)
    if heartbeat is None:
        heartbeat = _optional_float_env(LEASE_HEARTBEAT_ENV, env)

    deadline = getattr(args, "processing_deadline_seconds", None)
    if deadline is None:
        deadline = _optional_float_env(PROCESSING_DEADLINE_ENV, env)

    reap_interval = getattr(args, "reap_interval_seconds", None)
    if reap_interval is None:
        reap_interval = _optional_float_env(REAP_INTERVAL_ENV, env)
    if reap_interval is None:
        reap_interval = DEFAULT_REAP_INTERVAL_SECONDS

    return WorkerRuntimeSettings(
        queue_backend=str(args.queue_backend),
        worker_id=str(args.worker_id),
        health_port=args.health_port,
        model_profile=str(args.model_profile),
        max_items=args.max_items,
        lease_heartbeat_seconds=heartbeat,
        lease_ttl_seconds=int(lease_ttl),
        processing_deadline_seconds=deadline,
        reap_interval_seconds=float(reap_interval),
    )


def _run_worker_cleanup_steps(
    steps: tuple[tuple[str, Callable[[], None]], ...],
) -> None:
    """Attempt all teardown steps without masking an active worker error."""

    active_error = sys.exception()
    failures: list[tuple[str, Exception]] = []
    for label, cleanup in steps:
        try:
            cleanup()
        except Exception as cleanup_error:
            cleanup_error.add_note(f"Worker shutdown step {label!r} failed.")
            failures.append((label, cleanup_error))

    if not failures:
        return
    if active_error is not None:
        for label, failure in failures:
            active_error.add_note(
                "Worker shutdown also failed during "
                f"{label!r}: {type(failure).__name__}: {failure}"
            )
        return
    if len(failures) == 1:
        raise failures[0][1]
    raise ExceptionGroup(
        "multiple worker shutdown steps failed",
        [failure for _label, failure in failures],
    )


def main(argv: list[str] | None = None) -> int:
    """Run local worker input, bounded loops, or production daemon for durable queue backends.

    When --queue-backend=postgres (or future kafka) and neither --input nor --loop
    are supplied, the process enters long-running daemon mode:
    - Claims work via the durable PostgresWorkQueue (with built-in retry/DLQ)
    - Uses TranslationWorker.run_forever with signal-driven graceful shutdown
    - Starts a best-effort /readyz HTTP server if --health-port is given
    - Drains the current in-flight item on SIGTERM/SIGINT before exit
    """

    parser = build_parser()
    args = parser.parse_args(argv)
    runtime_settings = runtime_settings_from_args(args)

    if args.print_runtime_config:
        print(
            json.dumps(
                runtime_settings.to_health_payload(),
                ensure_ascii=False,
                indent=2 if args.pretty else None,
            )
        )
        return 0

    backend = str(args.queue_backend)

    if backend == "local":
        if args.loop:
            if not args.input_dir:
                parser.error("--loop requires --input-dir")
            local_queue = LocalWorkQueue()
            for path in sorted(Path(args.input_dir).glob("*.json")):
                local_queue.push(
                    TranslationWorkItem.from_message(
                        json.loads(path.read_text(encoding="utf-8"))
                    )
                )
            results = TranslationWorker().run_until_idle(
                local_queue,
                max_idle_polls=args.max_idle_polls,
                poll_interval_seconds=args.poll_interval_seconds,
                max_items=runtime_settings.max_items,
            )
            print(
                json.dumps(
                    [result.to_message() for result in results],
                    ensure_ascii=False,
                    indent=2 if args.pretty else None,
                )
            )
            return 0 if all(result.status == "succeeded" for result in results) else 1

        # one-shot local mode
        raw = (
            Path(args.input).read_text(encoding="utf-8")
            if args.input
            else sys.stdin.read()
        )
        if not raw.strip():
            parser.error("local worker mode requires --input or --loop --input-dir")
        item = TranslationWorkItem.from_message(json.loads(raw))
        result = TranslationWorker().process(item)
        print(
            json.dumps(
                result.to_message(),
                ensure_ascii=False,
                indent=2 if args.pretty else None,
            )
        )
        return 0 if result.status == "succeeded" else 1

    from edc_translation.model_runtime import (
        get_process_model_runtime,
        shutdown_process_model_runtime,
    )
    from edc_translation.postgres_runtime import (
        POSTGRES_DSN_ENV_VAR,
        PROCESS_POSTGRES_RUNTIME,
        close_process_postgres_runtime,
    )

    health: WorkerHealthServer | None = None
    # Strong local reference so the process-owned runtime cannot be collected
    # while the durable worker loop is running (M1).
    retained_model_runtime = None
    try:
        # Open shared Postgres runtime before any durable adapter I/O.
        if backend in {"postgres", "kafka"}:
            dsn = os.environ.get(POSTGRES_DSN_ENV_VAR, "").strip()
            if not dsn:
                raise RuntimeError(
                    f"{POSTGRES_DSN_ENV_VAR} must be set for --queue-backend={backend}"
                )
            PROCESS_POSTGRES_RUNTIME.start(dsn=dsn)

        # Durable backends (postgres for job state + queue; kafka for decoupled fanout)
        queue: WorkQueue
        if backend == "postgres":
            from .postgres_backend import make_postgres_work_queue

            queue = make_postgres_work_queue(
                worker_id=runtime_settings.worker_id,
                visibility_timeout_seconds=runtime_settings.lease_ttl_seconds,
                lease_ttl_seconds=runtime_settings.lease_ttl_seconds,
                # retry/DLQ defaults: max_attempts=3, retry 30s
            )
        elif backend == "kafka":
            from .kafka_backend import make_kafka_work_queue

            bootstrap, consumer_group, consume_topics = (
                _kafka_runtime_settings_from_env()
            )
            queue = make_kafka_work_queue(
                bootstrap_servers=bootstrap,
                group_id=consumer_group,
                consume_topics=consume_topics,
            )
        else:
            parser.error(f"unknown queue-backend: {backend}")

        # Start optional health/liveness HTTP endpoint (daemon or bounded test)
        health = _start_health_server(
            runtime_settings,
            runtime_settings.health_port,
            lambda: evaluate_runtime_dependencies(
                require_postgres=backend in {"postgres", "kafka"},
                require_kafka=backend == "kafka",
                include_model_runtime=True,
            ),
        )

        # Tranche 4 prewarm hook (runs for durable worker daemons): real load path
        # via process-owned ModelRuntimeManager (fake loader default; no downloads).
        # Manager is retained for the process lifetime and shut down on exit.
        model_store: ModelRegistryStore = make_model_registry_store()
        prewarm_models(
            model_store,
            profile=runtime_settings.model_profile,
            worker_id=runtime_settings.worker_id,
        )
        retained_model_runtime = get_process_model_runtime()

        # For durable consumption: use run_forever + signal stop flag.
        # If caller supplied --max-items we bound the run and collect results (test aid);
        # otherwise use a discard sink so the results list does not grow unbounded in prod.
        stop_flag = _SignalStopFlag()
        poll_interval = args.poll_interval_seconds
        if poll_interval <= 0:
            poll_interval = 1.0  # sensible daemon default (1s poll when idle)

        def _discard(_result: TranslationWorkerResult) -> None:
            # no-op: prevents OOM on long-running worker daemons
            return None

        use_sink = runtime_settings.max_items is None
        heartbeat = runtime_settings.effective_lease_heartbeat_seconds()
        deadline = runtime_settings.effective_processing_deadline_seconds()
        results = TranslationWorker().run_forever(
            queue,
            stop_flag=stop_flag,
            poll_interval_seconds=poll_interval,
            max_items=runtime_settings.max_items,
            result_sink=_discard if use_sink else None,
            lease_heartbeat_seconds=heartbeat,
            processing_deadline_seconds=deadline,
            reap_interval_seconds=runtime_settings.reap_interval_seconds,
        )

        # Only emit output for bounded runs (max-items supplied); daemons exit silently on signal
        if results:
            print(
                json.dumps(
                    [r.to_message() for r in results],
                    ensure_ascii=False,
                    indent=2 if args.pretty else None,
                )
            )
            return 0 if all(r.status == "succeeded" for r in results) else 1

        return 0
    finally:
        # Keep a local ref live through cleanup; silence unused lint.
        _ = retained_model_runtime
        steps: list[tuple[str, Callable[[], None]]] = []
        if health is not None:
            steps.append(("health.stop", health.stop))
        steps.append(("model_runtime.shutdown", shutdown_process_model_runtime))
        steps.append(("postgres.close", close_process_postgres_runtime))
        _run_worker_cleanup_steps(tuple(steps))


if __name__ == "__main__":
    raise SystemExit(main())
