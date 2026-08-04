from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

import edc_translation.kafka_backend as kafka_backend
from edc_translation.jobs import InMemoryTranslationJobRepository, TranslationWorkItem
from edc_translation.kafka_backend import (
    InMemoryKafkaTransport,
    KafkaTransportError,
    KafkaWorkQueue,
    make_kafka_work_queue,
)
from edc_translation.service import (
    _build_work_queue,
    _job_backend,
    _queue_backend,
    submit_document_bundle_job,
)
from edc_translation.worker import TranslationWorker, TranslationWorkerResult

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


def _document_bundle() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _work_item(*, attempt: int = 0) -> TranslationWorkItem:
    from edc_translation.governance import (
        GlossaryRepository,
        InstructionSetRepository,
        TenantPolicyRepository,
        resolve_governance_snapshot,
    )

    governance = resolve_governance_snapshot(
        tenant_id="standalone",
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
        job_id="trjob_delivery",
        work_id="trwork_delivery",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="standalone",
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
        metadata={"kafka_attempt": attempt} if attempt else {},
    )


class _FailingTransport(InMemoryKafkaTransport):
    def __init__(self) -> None:
        super().__init__()
        self.fail_event_prefix: str | None = None
        self.fail_commit = False

    def publish(self, envelope: kafka_backend.KafkaEnvelope) -> None:
        if self.fail_event_prefix and envelope.event_type.startswith(
            self.fail_event_prefix
        ):
            raise KafkaTransportError("injected publish failure")
        super().publish(envelope)

    def commit(self, record: kafka_backend.KafkaRecord) -> None:
        if self.fail_commit:
            raise KafkaTransportError("injected commit failure")
        super().commit(record)


def _failed(item: TranslationWorkItem) -> TranslationWorkerResult:
    return TranslationWorkerResult.failed(
        item,
        {"code": "injected_failure", "retryable": True},
    )


def test_kafka_selection_fails_when_optional_dependency_is_absent(monkeypatch):
    monkeypatch.setattr(kafka_backend, "AIOKafkaProducer", None)
    monkeypatch.setattr(kafka_backend, "AIOKafkaConsumer", None)
    monkeypatch.setattr(kafka_backend, "TopicPartition", None)

    with pytest.raises(KafkaTransportError, match=r"edc-translation\[kafka\]"):
        make_kafka_work_queue()


def test_service_rejects_invalid_queue_backend_instead_of_falling_back(monkeypatch):
    monkeypatch.setenv("EDC_TRANSLATION_QUEUE_BACKEND", "kakfa")

    with pytest.raises(ValueError, match="unsupported EDC_TRANSLATION_QUEUE_BACKEND"):
        _queue_backend()


def test_service_requires_explicit_job_store_for_durable_queue(monkeypatch):
    monkeypatch.setenv("EDC_TRANSLATION_QUEUE_BACKEND", "kafka")
    monkeypatch.delenv("EDC_TRANSLATION_JOB_BACKEND", raising=False)

    with pytest.raises(ValueError, match="JOB_BACKEND must be explicitly set"):
        _job_backend()


def test_service_rejects_invalid_job_backend_instead_of_falling_back(monkeypatch):
    monkeypatch.setenv("EDC_TRANSLATION_JOB_BACKEND", "postgress")

    with pytest.raises(ValueError, match="unsupported EDC_TRANSLATION_JOB_BACKEND"):
        _job_backend()


@pytest.mark.parametrize("queue_backend", ["local", "kafka"])
def test_fresh_process_import_with_postgres_job_backend_has_no_import_cycle(
    queue_backend: str,
) -> None:
    code = """
import edc_translation.postgres_backend as postgres_backend
postgres_backend.make_postgres_job_repository = lambda: object()
postgres_backend.make_postgres_model_registry_store = lambda: object()
postgres_backend.make_postgres_tenant_policy_repository = lambda: object()
postgres_backend.make_postgres_glossary_repository = lambda: object()
postgres_backend.make_postgres_instruction_set_repository = lambda: object()
postgres_backend.make_postgres_review_repository = lambda: object()
postgres_backend.make_postgres_evidence_store = lambda: object()
if __import__('os').environ['EDC_TRANSLATION_QUEUE_BACKEND'] == 'kafka':
    postgres_backend.make_postgres_transactional_outbox_submit_queue = lambda: object()
import edc_translation.service
print('service-import-ok')
"""
    env = os.environ.copy()
    env.update(
        {
            "EDC_TRANSLATION_JOB_BACKEND": "postgres",
            "EDC_TRANSLATION_QUEUE_BACKEND": queue_backend,
            "EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9092",
            "EDC_TRANSLATION_OUTBOX_PUBLISHER_ENABLED": "true",
        }
    )

    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "service-import-ok"


@pytest.mark.skipif(shutil.which("helm") is None, reason="helm is not installed")
def test_stock_staging_kafka_profile_renders_with_durable_job_backend() -> None:
    root = Path(__file__).resolve().parents[1]
    values_path = root / "helm" / "edc-translation" / "values-staging.yaml"
    values = yaml.safe_load(values_path.read_text(encoding="utf-8"))
    assert values["worker"]["queueBackend"] == "kafka"
    assert values["keda"]["postgres"]["enabled"] is True
    assert values["dataPlane"]["outboxPublisher"]["enabled"] is True
    assert values["dataPlane"]["resultConsumer"]["enabled"] is True

    result = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            "helm/edc-translation",
            "-f",
            "helm/edc-translation/values-staging.yaml",
        ],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "name: EDC_TRANSLATION_JOB_BACKEND\n" in result.stdout
    assert 'value: "postgres"' in result.stdout
    assert "name: EDC_TRANSLATION_OUTBOX_PUBLISHER_ENABLED\n" in result.stdout
    assert 'value: "true"' in result.stdout
    assert "edc-translation-outbox-publisher" in result.stdout
    assert "edc-translation-result-consumer" in result.stdout


@pytest.mark.skipif(shutil.which("helm") is None, reason="helm is not installed")
def test_helm_rejects_kafka_profile_without_supervised_data_plane() -> None:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            "helm/edc-translation",
            "-f",
            "helm/edc-translation/values-staging.yaml",
            "--set",
            "dataPlane.outboxPublisher.enabled=false",
        ],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0
    assert "dataPlane.outboxPublisher.enabled=true" in result.stderr


@pytest.mark.skipif(shutil.which("helm") is None, reason="helm is not installed")
def test_production_profile_enables_complete_supervised_data_plane() -> None:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            "helm/edc-translation",
            "-f",
            "helm/edc-translation/values-production.yaml",
            "--set",
            "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
            "--set",
            "auth.offlineRenderNonProof=true",
            "--set",
            "platform.environment=offline-render-nonproof",
            "--set",
            "auth.mode=standalone_jwt",
        ],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.count("name: EDC_TRANSLATION_OUTBOX_PUBLISHER_ENABLED") >= 3
    assert "edc-translation-outbox-publisher" in result.stdout
    assert "edc-translation-result-consumer" in result.stdout


@pytest.mark.skipif(shutil.which("helm") is None, reason="helm is not installed")
def test_helm_rejects_kafka_profile_without_durable_job_backend() -> None:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            "helm/edc-translation",
            "-f",
            "helm/edc-translation/values-staging.yaml",
            "--set",
            "keda.postgres.enabled=false",
        ],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0
    assert "job ledger cannot fall back to process memory" in result.stderr


def test_service_requires_explicit_kafka_bootstrap_configuration(monkeypatch):
    monkeypatch.setenv("EDC_TRANSLATION_QUEUE_BACKEND", "kafka")
    monkeypatch.delenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", raising=False)

    with pytest.raises(ValueError, match="KAFKA_BOOTSTRAP_SERVERS is required"):
        _build_work_queue()


def test_service_rejects_kafka_when_supervised_outbox_publisher_is_disabled(
    monkeypatch,
):
    monkeypatch.setenv("EDC_TRANSLATION_QUEUE_BACKEND", "kafka")
    monkeypatch.setenv("EDC_TRANSLATION_JOB_BACKEND", "postgres")
    monkeypatch.setenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", "kafka.internal:9092")
    monkeypatch.delenv("EDC_TRANSLATION_OUTBOX_PUBLISHER_ENABLED", raising=False)

    with pytest.raises(ValueError, match="OUTBOX_PUBLISHER_ENABLED=true"):
        _build_work_queue()


def test_envelope_rejects_mismatched_tenant_before_worker_consumption():
    message = KafkaWorkQueue.work_item_to_envelope(_work_item()).to_message()
    message["tenant_id"] = "other-tenant"

    with pytest.raises(ValueError, match="tenant_id does not match"):
        kafka_backend.KafkaEnvelope.from_message(message)


def test_ack_publish_failure_is_visible_and_offset_is_not_committed():
    transport = _FailingTransport()
    queue = make_kafka_work_queue(transport=transport)
    queue.submit(_work_item())
    claim = queue.poll()
    item = None if claim is None else claim.item
    assert item is not None
    result = TranslationWorkerResult.succeeded(
        item,
        json.loads(
            (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
        ),
    )
    transport.fail_event_prefix = "translation.result."

    with pytest.raises(KafkaTransportError, match="injected publish failure"):
        queue.ack(claim, result)

    assert transport.committed == []
    transport.fail_event_prefix = None
    queue.ack(claim, result)
    assert len(transport.committed) == 1


def test_commit_failure_is_visible_and_retry_reuses_idempotency_key():
    transport = _FailingTransport()
    queue = make_kafka_work_queue(transport=transport)
    queue.submit(_work_item())
    claim = queue.poll()
    item = None if claim is None else claim.item
    assert item is not None
    result = TranslationWorkerResult.succeeded(
        item,
        json.loads(
            (FIXTURES / "translation-bundle-v1.valid.json").read_text(encoding="utf-8")
        ),
    )
    transport.fail_commit = True

    with pytest.raises(KafkaTransportError, match="injected commit failure"):
        queue.ack(claim, result)

    first_key = transport.published[-1].envelope.headers["idempotency_key"]
    transport.fail_commit = False
    queue.ack(claim, result)
    second_key = transport.published[-1].envelope.headers["idempotency_key"]
    assert first_key == second_key
    assert len(transport.committed) == 1


def test_ack_rejects_cross_tenant_result_without_publish_or_commit():
    transport = InMemoryKafkaTransport()
    queue = make_kafka_work_queue(transport=transport)
    queue.submit(_work_item())
    claim = queue.poll()
    item = None if claim is None else claim.item
    assert item is not None
    result = _failed(item)
    forged = replace(result, tenant_id="other-tenant")

    with pytest.raises(ValueError, match="identity does not match"):
        queue.nack(claim, forged)

    assert len(transport.published) == 1
    assert transport.committed == []


def test_nack_retries_then_publishes_terminal_result_and_dlq():
    transport = InMemoryKafkaTransport()
    queue = make_kafka_work_queue(transport=transport, max_attempts=3)
    queue.submit(_work_item())

    for expected_attempt in (1, 2):
        claim = queue.poll()
        item = None if claim is None else claim.item
        assert item is not None
        queue.nack(claim, _failed(item))
        retry = transport.published[-1].envelope
        assert retry.event_type == "translation.job.submitted"
        assert retry.payload["metadata"]["kafka_attempt"] == expected_attempt

    claim = queue.poll()
    item = None if claim is None else claim.item
    assert item is not None
    queue.nack(claim, _failed(item))
    assert [record.envelope.event_type for record in transport.published[-2:]] == [
        "translation.result.failed",
        "translation.dead_letter.recorded",
    ]
    assert transport.published[-1].envelope.payload["attempts"] == 3
    assert len(transport.committed) == 3


def test_api_submit_worker_consume_result_contract_without_real_broker():
    transport = InMemoryKafkaTransport()
    queue: KafkaWorkQueue = make_kafka_work_queue(transport=transport)
    repository = InMemoryTranslationJobRepository()

    submitted = submit_document_bundle_job(
        _document_bundle(),
        target_language="fr",
        provider_id="deterministic_ci",
        repository=repository,
        work_queue=queue,
    )
    assert transport.published[0].envelope.job_id == submitted["job_id"]
    result = TranslationWorker().run_once(queue)
    assert result is not None
    assert result.status == "succeeded"
    assert result.job_id == submitted["job_id"]
    assert transport.published[-1].envelope.event_type == "translation.result.succeeded"
    assert len(transport.committed) == 1
