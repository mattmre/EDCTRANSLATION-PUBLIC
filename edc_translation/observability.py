"""Dependency-light production observability primitives.

Metrics deliberately accept only enumerated/bucketed labels. Request, tenant,
and job identifiers belong in structured logs and are never metric labels.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from collections import defaultdict
from contextvars import ContextVar
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any, Mapping


CORRELATION_HEADER = "X-Correlation-ID"
_SAFE_CORRELATION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")
tenant_context: ContextVar[str] = ContextVar("tenant_context", default="")
job_context: ContextVar[str] = ContextVar("job_context", default="")
client_correlation_id: ContextVar[str] = ContextVar("client_correlation_id", default="")


def bind_context(*, correlation: str | None = None, tenant: str = "", job: str = "") -> str:
    """Bind context without trusting a public client identifier as server linkage."""

    client_value = correlation if correlation and _SAFE_CORRELATION_ID.fullmatch(correlation) else ""
    trusted = os.getenv("EDC_TRUST_CORRELATION_HEADER", "false").strip().lower() == "true"
    value = client_value if trusted and client_value else uuid.uuid4().hex
    correlation_id.set(value)
    client_correlation_id.set(client_value if client_value != value else "")
    tenant_context.set(tenant)
    job_context.set(job)
    return value


class JsonFormatter(logging.Formatter):
    """Emit stable JSON logs without serializing arbitrary application objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if correlation := correlation_id.get():
            payload["correlation_id"] = correlation
        if tenant := tenant_context.get():
            payload["tenant_id"] = tenant
        if job := job_context.get():
            payload["job_id"] = job
        if client_id := client_correlation_id.get():
            payload["client_correlation_id"] = client_id
        if record.exc_info:
            payload["error_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "unknown"
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


def configure_json_logging() -> None:
    """Install one JSON handler when explicitly enabled by the operator."""

    if os.getenv("EDC_JSON_LOGS", "false").strip().lower() != "true":
        return
    root = logging.getLogger()
    if any(getattr(handler, "_edc_json_handler", False) for handler in root.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    handler._edc_json_handler = True  # type: ignore[attr-defined]
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(os.getenv("EDC_LOG_LEVEL", "INFO").upper())


@dataclass(frozen=True)
class MetricFamily:
    name: str
    help: str
    labels: tuple[str, ...]


HTTP_REQUESTS = MetricFamily("edc_http_requests_total", "HTTP requests processed.", ("service", "method", "route", "status_class"))
HTTP_DURATION = MetricFamily("edc_http_request_duration_seconds", "Cumulative HTTP request duration.", ("service", "method", "route"))
WORK_ITEMS = MetricFamily("edc_worker_items_total", "Worker item outcomes.", ("backend", "outcome"))
WORK_DURATION = MetricFamily("edc_worker_item_duration_seconds", "Cumulative worker item duration.", ("backend", "outcome"))
QUEUE_OPERATIONS = MetricFamily("edc_queue_operations_total", "Queue poll and acknowledgement outcomes.", ("backend", "operation", "outcome"))

_ALLOWED: dict[str, dict[str, frozenset[str]]] = {
    HTTP_REQUESTS.name: {
        "service": frozenset({"api", "mcp"}), "method": frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "OTHER"}),
        "status_class": frozenset({"2xx", "3xx", "4xx", "5xx"}),
    },
    HTTP_DURATION.name: {"service": frozenset({"api", "mcp"}), "method": frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "OTHER"})},
    WORK_ITEMS.name: {"backend": frozenset({"local", "postgres", "kafka", "other"}), "outcome": frozenset({"succeeded", "failed", "error"})},
    WORK_DURATION.name: {"backend": frozenset({"local", "postgres", "kafka", "other"}), "outcome": frozenset({"succeeded", "failed", "error"})},
    QUEUE_OPERATIONS.name: {"backend": frozenset({"local", "postgres", "kafka", "other"}), "operation": frozenset({"poll", "ack", "nack"}), "outcome": frozenset({"succeeded", "failed"})},
}


class MetricsRegistry:
    """Thread-safe counters with a fixed metric and label vocabulary."""

    def __init__(self) -> None:
        self._values: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
        self._lock = threading.Lock()

    def add(self, family: MetricFamily, value: float = 1.0, **labels: str) -> None:
        if value < 0 or set(labels) != set(family.labels):
            raise ValueError("metric labels must exactly match the declared family")
        allowed = _ALLOWED[family.name]
        normalized: dict[str, str] = {}
        for label_key in family.labels:
            label = labels[label_key]
            if label_key == "route":
                # ASGI supplies the registered route template, never the raw
                # user path, so the series count is bounded by application routes.
                label = label if label.startswith("/") and len(label) <= 160 else "other"
            elif label not in allowed[label_key]:
                label = "OTHER" if label_key == "method" else "other"
            normalized[label_key] = label
        metric_key = (family.name, tuple(sorted(normalized.items())))
        with self._lock:
            self._values[metric_key] += value

    def render(self) -> str:
        families = {family.name: family for family in (HTTP_REQUESTS, HTTP_DURATION, WORK_ITEMS, WORK_DURATION, QUEUE_OPERATIONS)}
        with self._lock:
            snapshot = sorted(self._values.items())
        lines: list[str] = []
        seen: set[str] = set()
        for (name, labels), value in snapshot:
            if name not in seen:
                lines.extend((f"# HELP {name} {families[name].help}", f"# TYPE {name} counter"))
                seen.add(name)
            encoded = ",".join(f'{key}="{label}"' for key, label in labels)
            lines.append(f"{name}{{{encoded}}} {value:.9g}")
        return "\n".join(lines) + ("\n" if lines else "")

    def reset(self) -> None:
        with self._lock:
            self._values.clear()


METRICS = MetricsRegistry()


def route_template(scope: Mapping[str, Any]) -> str:
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else "other"


def backend_label(value: str) -> str:
    return value if value in {"local", "postgres", "kafka"} else "other"


class MetricsServer:
    """Dedicated internal metrics listener, separate from product HTTP ports."""

    def __init__(self, host: str, port: int) -> None:
        registry = METRICS

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                if self.path != "/metrics":
                    self.send_response(404)
                    self.end_headers()
                    return
                body = registry.render().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

        self._server = ThreadingHTTPServer((host, port), Handler)
        self._thread = Thread(target=self._server.serve_forever, daemon=True, name="edc-metrics")
        self._lifecycle_lock = threading.Lock()
        self._started = False
        self._closing = False
        self._closed = False

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    def start(self) -> None:
        with self._lifecycle_lock:
            if self._closed:
                raise RuntimeError("metrics server is closed")
            if self._closing:
                raise RuntimeError("metrics server close is incomplete")
            if self._started:
                return
            try:
                self._thread.start()
            except BaseException as start_error:
                # Thread.start() failures must not leave the listener bound.
                self._closing = True
                try:
                    self._server.server_close()
                except Exception as close_error:
                    start_error.add_note(
                        "Metrics listener cleanup also failed after thread startup "
                        f"failed: {type(close_error).__name__}: {close_error}"
                    )
                else:
                    self._closed = True
                raise
            self._started = True

    def close(self) -> None:
        with self._lifecycle_lock:
            if self._closed:
                return
            self._closing = True

            # BaseServer.shutdown() waits for serve_forever() to signal its
            # exit. Calling it before the thread starts therefore deadlocks.
            # A constructed-only server owns just the bound socket.
            if not self._started:
                self._server.server_close()
                self._closed = True
                return

            # Leave the server retryable after any failed step. Once the serve
            # thread stops, retries only need to close the listener socket.
            self._server.shutdown()
            self._thread.join(timeout=2)
            if self._thread.is_alive():
                raise RuntimeError("metrics server thread did not stop")
            self._started = False
            self._server.server_close()
            self._closed = True


def metrics_server_from_env() -> MetricsServer | None:
    if os.getenv("EDC_METRICS_ENABLED", "false").strip().lower() != "true":
        return None
    raw_port = os.getenv("EDC_METRICS_PORT", "9090")
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise RuntimeError("EDC_METRICS_PORT must be an integer") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("EDC_METRICS_PORT must be between 1 and 65535")
    return MetricsServer(os.getenv("EDC_METRICS_HOST", "0.0.0.0"), port)
