from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import pytest

from edc_translation.governance import (
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.jobs import TranslationWorkItem
from edc_translation.kafka_backend import (
    TRANSLATION_JOBS_TOPIC,
    TRANSLATION_RESULTS_TOPIC,
    AiokafkaSyncTransport,
    KafkaRecord,
    KafkaWorkQueue,
)
from edc_translation.worker import QueueClaim, TranslationWorker

LIVE_KAFKA_ENV = "EDC_TRANSLATION_LIVE_KAFKA"
BOOTSTRAP_ENV = "EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "edc_contracts"

pytestmark = pytest.mark.skipif(
    os.environ.get(LIVE_KAFKA_ENV) != "1",
    reason=f"{LIVE_KAFKA_ENV}=1 is required for the local real-broker test",
)


def _poll_queue(
    queue: KafkaWorkQueue,
    *,
    job_id: str,
    timeout_seconds: float = 20.0,
) -> QueueClaim:
    deadline = monotonic() + timeout_seconds
    while monotonic() < deadline:
        claim = queue.poll()
        if claim is None:
            sleep(0.1)
            continue
        if claim.item.resolved_job_id == job_id:
            return claim
        queue.ack(claim, TranslationWorker().process(claim.item))
    raise AssertionError("timed out waiting for the Redpanda work item")


def _poll_transport(
    transport: AiokafkaSyncTransport,
    *,
    job_id: str,
    timeout_seconds: float = 20.0,
) -> KafkaRecord:
    deadline = monotonic() + timeout_seconds
    while monotonic() < deadline:
        record = transport.poll(timeout_ms=500)
        if record is None:
            continue
        if record.envelope.job_id == job_id:
            return record
        transport.commit(record)
    raise AssertionError("timed out waiting for the Redpanda result record")


def test_real_redpanda_publish_poll_result_and_manual_commit() -> None:
    bootstrap = os.environ.get(BOOTSTRAP_ENV, "").strip()
    if not bootstrap:
        pytest.fail(f"{BOOTSTRAP_ENV} must identify the isolated local broker")

    suffix = uuid4().hex
    document = json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )
    governance = resolve_governance_snapshot(
        tenant_id="local-live",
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
        job_id=f"trjob_live_{suffix}",
        work_id=f"trwork_live_{suffix}",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="local-live",
        instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
        governance_snapshot=governance.to_dict(),
    )
    work_queue: KafkaWorkQueue | None = None
    result_transport: AiokafkaSyncTransport | None = None
    resumed_transport: AiokafkaSyncTransport | None = None
    result_group = f"edc-translation-live-results-{suffix}"
    try:
        work_queue = KafkaWorkQueue(
            bootstrap_servers=bootstrap,
            group_id=f"edc-translation-live-work-{suffix}",
            client_id=f"edc-translation-live-work-{suffix}",
            consume_topics=[TRANSLATION_JOBS_TOPIC],
            poll_timeout_ms=500,
        )
        work_queue.submit(item)
        consumed = _poll_queue(work_queue, job_id=item.resolved_job_id)
        result = TranslationWorker().process(consumed.item)
        assert result.status == "succeeded"
        work_queue.ack(consumed, result)

        result_transport = AiokafkaSyncTransport(
            bootstrap_servers=bootstrap,
            group_id=result_group,
            client_id=f"edc-translation-live-result-{suffix}",
            consume_topics=[TRANSLATION_RESULTS_TOPIC],
        )
        result_transport.start()
        record = _poll_transport(
            result_transport,
            job_id=item.resolved_job_id,
        )
        assert record.envelope.job_id == item.resolved_job_id
        assert record.envelope.tenant_id == "local-live"
        assert record.envelope.event_type == "translation.result.succeeded"
        result_transport.commit(record)
        result_transport.close()
        result_transport = None

        resumed_transport = AiokafkaSyncTransport(
            bootstrap_servers=bootstrap,
            group_id=result_group,
            client_id=f"edc-translation-live-resumed-{suffix}",
            consume_topics=[TRANSLATION_RESULTS_TOPIC],
        )
        resumed_transport.start()
        assert resumed_transport.poll(timeout_ms=1000) is None
    finally:
        if resumed_transport is not None:
            resumed_transport.close()
        if result_transport is not None:
            result_transport.close()
        if work_queue is not None:
            asyncio.run(work_queue.stop())
