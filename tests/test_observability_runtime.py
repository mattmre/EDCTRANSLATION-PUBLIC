from __future__ import annotations

import json
import logging
import socket
from urllib.request import urlopen
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from edc_translation.api import app
from edc_translation.governance import (
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.mcp_http import app as mcp_app
from edc_translation.observability import (
    JsonFormatter,
    METRICS,
    MetricsServer,
    bind_context,
    metrics_server_from_env,
)
from edc_translation.worker import (
    LocalWorkQueue,
    TranslationWorker,
    TranslationWorkItem,
    WorkerRuntimeSettings,
    _start_health_server,
)


FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "edc_contracts"
    / "document-bundle-v1.valid.json"
)


@pytest.fixture(autouse=True)
def reset_metrics(monkeypatch: pytest.MonkeyPatch):
    METRICS.reset()
    monkeypatch.delenv("EDC_METRICS_ENABLED", raising=False)
    yield
    METRICS.reset()


def test_request_correlation_is_server_owned_and_metrics_are_bounded():
    client = TestClient(app)
    client_id = "client-request-123"
    response = client.get("/healthz", headers={"X-Correlation-ID": client_id})

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] != client_id
    assert len(response.headers["X-Correlation-ID"]) == 32

    rendered = METRICS.render()
    assert "edc_http_requests_total" in rendered
    assert 'route="/healthz"' in rendered
    assert client_id not in rendered
    assert "tenant" not in rendered


def test_structured_logs_carry_context_without_exception_text():
    server_id = bind_context(correlation="request-123", tenant="tenant-a", job="job-a")
    record = logging.LogRecord(
        "worker", logging.ERROR, __file__, 1, "processing failed", (), None
    )
    payload = json.loads(JsonFormatter().format(record))
    assert payload["correlation_id"] == server_id
    assert payload["client_correlation_id"] == "request-123"
    assert payload["tenant_id"] == "tenant-a"
    assert payload["job_id"] == "job-a"
    assert payload["message"] == "processing failed"


def test_trusted_proxy_may_supply_server_correlation(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("EDC_TRUST_CORRELATION_HEADER", "true")
    assert bind_context(correlation="proxy-request-123") == "proxy-request-123"


def test_product_port_never_exposes_metrics(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("EDC_METRICS_ENABLED", "true")
    response = TestClient(app).get("/metrics")
    assert response.status_code == 404


def test_dedicated_metrics_listener_serves_api_and_mcp_signals():
    response = TestClient(mcp_app).get("/healthz")
    assert response.status_code == 200
    server = MetricsServer("127.0.0.1", 0)
    server.start()
    try:
        with urlopen(f"http://127.0.0.1:{server.port}/metrics") as metrics:
            text = metrics.read().decode("utf-8")
            assert metrics.headers["Cache-Control"] == "no-store"
        assert 'service="mcp"' in text
        assert 'route="/healthz"' in text
    finally:
        server.close()


def test_enabled_metrics_bind_failure_fails_startup(monkeypatch: pytest.MonkeyPatch):
    occupied = socket.socket()
    occupied.bind(("127.0.0.1", 0))
    occupied.listen()
    monkeypatch.setenv("EDC_METRICS_ENABLED", "true")
    monkeypatch.setenv("EDC_METRICS_HOST", "127.0.0.1")
    monkeypatch.setenv("EDC_METRICS_PORT", str(occupied.getsockname()[1]))
    try:
        with pytest.raises(OSError):
            metrics_server_from_env()
    finally:
        occupied.close()


def test_worker_probe_bind_failure_fails_startup(monkeypatch: pytest.MonkeyPatch):
    def fail_bind(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise OSError("address in use")

    monkeypatch.setattr("edc_translation.worker.HTTPServer", fail_bind)
    with pytest.raises(RuntimeError, match="failed to bind"):
        _start_health_server(WorkerRuntimeSettings(), 8082)


def test_worker_emits_success_and_queue_failure_signals():
    document = json.loads(FIXTURE.read_text(encoding="utf-8"))
    governance = resolve_governance_snapshot(
        tenant_id="secret-tenant-id",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    )
    item = TranslationWorkItem.from_document_bundle(
        document,
        job_id="secret-job-id",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="secret-tenant-id",
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
    )
    queue = LocalWorkQueue([item])
    result = TranslationWorker().run_once(queue)
    assert result is not None and result.status == "succeeded"
    rendered = METRICS.render()
    assert 'edc_worker_items_total{backend="local",outcome="succeeded"} 1' in rendered
    assert 'operation="ack",outcome="succeeded"' in rendered
    assert "secret-job-id" not in rendered
    assert "secret-tenant-id" not in rendered

    class BrokenAckQueue(LocalWorkQueue):
        def ack(self, item, result):  # type: ignore[no-untyped-def]
            raise RuntimeError("queue unavailable")

    with pytest.raises(RuntimeError, match="queue unavailable"):
        TranslationWorker().run_once(BrokenAckQueue([item]))
    assert 'operation="ack",outcome="failed"' in METRICS.render()

    class BrokenPollQueue(LocalWorkQueue):
        def poll(self):  # type: ignore[no-untyped-def]
            raise RuntimeError("poll unavailable")

    with pytest.raises(RuntimeError, match="poll unavailable"):
        TranslationWorker().run_once(BrokenPollQueue())
    assert 'operation="poll",outcome="failed"' in METRICS.render()
    poll_failure_context = json.loads(
        JsonFormatter().format(
            logging.LogRecord(
                "worker", logging.ERROR, __file__, 1, "poll failed", (), None
            )
        )
    )
    assert "tenant_id" not in poll_failure_context
    assert "job_id" not in poll_failure_context
