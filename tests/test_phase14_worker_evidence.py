from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

import pytest

from edc_translation.governance import (
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.jobs import TranslationWorkItem
from edc_translation.worker import (
    HEALTH_ENDPOINT_CONTRACT,
    SUPPORTED_DURABLE_QUEUE_BACKENDS,
    LocalWorkQueue,
    TranslationWorker,
    WorkerRuntimeEvidence,
    WorkerRuntimeSettings,
    _make_health_handler,
    worker_runtime_evidence,
)


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


class _FakeRequest:
    """In-memory request socket so the health handler runs without binding a port."""

    def __init__(self, raw: bytes) -> None:
        self._rfile = BytesIO(raw)
        self.wfile = BytesIO()

    def makefile(self, mode: str, *args: object) -> BytesIO:
        return self.wfile if "w" in mode else self._rfile

    def sendall(self, data: bytes) -> None:  # pragma: no cover - unused by handler
        self.wfile.write(data)


def _drive_health_handler(
    settings: WorkerRuntimeSettings, path: str
) -> tuple[int, str]:
    """Run the real _HealthHandler against an in-memory GET request for ``path``."""

    handler_cls = _make_health_handler(settings)
    request = _FakeRequest(f"GET {path} HTTP/1.1\r\n\r\n".encode("utf-8"))
    handler_cls(request, ("127.0.0.1", 0), None)  # type: ignore[arg-type]
    raw_response = request.wfile.getvalue().decode("utf-8", errors="replace")
    status_line = raw_response.splitlines()[0] if raw_response else ""
    status_code = (
        int(status_line.split(" ")[1]) if status_line.startswith("HTTP/") else 0
    )
    body = raw_response.split("\r\n\r\n", 1)[1] if "\r\n\r\n" in raw_response else ""
    return status_code, body


class _StopFlag:
    def __init__(self) -> None:
        self.stopped = False

    def is_set(self) -> bool:
        return self.stopped

    def stop(self) -> None:
        self.stopped = True


class _StoppingWorker(TranslationWorker):
    def __init__(self, stop_flag: _StopFlag) -> None:
        self.stop_flag = stop_flag

    def process(self, item: TranslationWorkItem):
        self.stop_flag.stop()
        return super().process(item)


def _document_bundle() -> dict:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _work_item(job_id: str) -> TranslationWorkItem:
    governance = resolve_governance_snapshot(
        tenant_id="tenant-a",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    )
    return TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id=job_id,
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
    )


def test_worker_runtime_evidence_exposes_supported_runtime_contracts():
    settings = WorkerRuntimeSettings(
        queue_backend="postgres",
        worker_id="phase14-worker",
        health_port=18090,
        model_profile="gpu-1x16",
        max_items=2,
    )

    evidence = worker_runtime_evidence(settings).to_dict()

    assert evidence["queue_backend"] == "postgres"
    assert evidence["worker_id"] == "phase14-worker"
    assert evidence["health_endpoint_contract"]["paths"] == list(
        HEALTH_ENDPOINT_CONTRACT
    )
    assert evidence["health_endpoint_contract"]["payload_fields"] == [
        "queue_backend",
        "worker_id",
        "health_port",
        "model_profile",
        "max_items",
        "lease_heartbeat_seconds",
        "lease_ttl_seconds",
        "processing_deadline_seconds",
        "reap_interval_seconds",
        "status",
    ]
    assert evidence["max_items_bounded_loop"]["configured_limit"] == 2
    assert evidence["max_items_bounded_loop"]["supported"] is True
    assert evidence["graceful_stop_drain_semantics"]["supported"] is True
    assert evidence["supported_durable_backends"] == list(
        SUPPORTED_DURABLE_QUEUE_BACKENDS
    )


@pytest.mark.parametrize(
    "settings, expected",
    [
        (
            WorkerRuntimeSettings(queue_backend="memory", worker_id="worker-a"),
            "unsupported queue_backend",
        ),
        (
            WorkerRuntimeSettings(queue_backend="local", worker_id=" "),
            "worker_id must be non-empty",
        ),
        (
            WorkerRuntimeSettings(
                queue_backend="local",
                worker_id="worker-a",
                max_items=0,
            ),
            "max_items must be at least 1",
        ),
    ],
)
def test_worker_runtime_evidence_rejects_invalid_runtime_contracts(
    settings: WorkerRuntimeSettings, expected: str
):
    with pytest.raises(ValueError, match=expected):
        worker_runtime_evidence(settings)


def test_worker_runtime_evidence_validates_health_contract_paths():
    evidence = WorkerRuntimeEvidence(
        queue_backend="local",
        worker_id="worker-a",
        health_endpoint_contract={"paths": ["/health"]},
        max_items_bounded_loop={"configured_limit": None},
        graceful_stop_drain_semantics={"supported": True},
        supported_durable_backends=SUPPORTED_DURABLE_QUEUE_BACKENDS,
    )

    with pytest.raises(ValueError, match="health endpoint contract missing paths"):
        evidence.validate()


def test_worker_bounded_consumption_keeps_unprocessed_item_in_queue():
    queue = LocalWorkQueue(
        [_work_item("trjob_phase14_0"), _work_item("trjob_phase14_1")]
    )

    results = TranslationWorker().run_forever(
        queue,
        poll_interval_seconds=0.0,
        max_items=1,
    )

    assert [result.job_id for result in results] == ["trjob_phase14_0"]
    assert [result.job_id for result in queue.acked] == ["trjob_phase14_0"]
    assert TranslationWorker().run_once(queue).job_id == "trjob_phase14_1"  # type: ignore[union-attr]


def test_worker_stop_flag_drains_in_flight_item_before_exit():
    stop_flag = _StopFlag()
    queue = LocalWorkQueue(
        [_work_item("trjob_phase14_drain_0"), _work_item("trjob_phase14_drain_1")]
    )

    results = _StoppingWorker(stop_flag).run_forever(
        queue,
        stop_flag=stop_flag,
        poll_interval_seconds=0.0,
    )

    assert stop_flag.is_set()
    assert [result.job_id for result in results] == ["trjob_phase14_drain_0"]
    assert [result.job_id for result in queue.acked] == ["trjob_phase14_drain_0"]
    assert TranslationWorker().run_once(queue).job_id == "trjob_phase14_drain_1"  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "settings",
    [
        WorkerRuntimeSettings(),
        WorkerRuntimeSettings(
            queue_backend="kafka",
            worker_id="phase14-kafka",
            health_port=18091,
            model_profile="gpu-1x24",
            max_items=5,
        ),
    ],
)
def test_evidence_payload_fields_track_health_payload(
    settings: WorkerRuntimeSettings,
):
    """payload_fields must be derived from to_health_payload(), not a literal.

    This guards the local-fidelity contract: if the actual health payload shape
    changes, the evidence document provably changes with it.
    """

    evidence = worker_runtime_evidence(settings).to_dict()

    assert evidence["health_endpoint_contract"]["payload_fields"] == list(
        settings.to_health_payload().keys()
    )


def test_evidence_health_paths_match_handler_accepts_only_contract():
    """Evidence paths and the live handler accept exactly the same contract paths."""

    settings = WorkerRuntimeSettings(
        queue_backend="postgres",
        worker_id="phase14-health",
        health_port=18092,
    )
    evidence = worker_runtime_evidence(settings).to_dict()
    evidence_paths = evidence["health_endpoint_contract"]["paths"]
    assert evidence_paths == list(HEALTH_ENDPOINT_CONTRACT)

    # Every advertised contract path (and bare "/") is served by the real handler.
    for path in (*HEALTH_ENDPOINT_CONTRACT, "/"):
        status_code, body = _drive_health_handler(settings, path)
        assert status_code == 200, f"{path} should be alive"
        payload = json.loads(body)
        assert payload["status"] == "ready"
        assert set(settings.to_health_payload().keys()) <= set(payload.keys())

    # A path outside the contract is rejected.
    not_found_code, _ = _drive_health_handler(settings, "/metrics")
    assert not_found_code == 404
