"""Kafka contract helpers for production translation fanout.

The contract helpers remain importable without a Kafka client. Selecting the
runtime adapter, however, requires ``edc-translation[kafka]`` and a successful
broker bootstrap; production selection never degrades to process-local memory.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
from collections import deque
from dataclasses import asdict, dataclass, field, replace
from typing import Any, ClassVar, Protocol

from edc_translation.errors import (
    KAFKA_PUBLISH_FAILED,
    PUBLIC_KAFKA_PUBLISH_FAILED_MESSAGE,
    public_job_error,
)
from edc_translation.jobs import (
    TranslationJob,
    TranslationWorkItem,
    WorkQueue as SubmitWorkQueue,
    utc_now_iso,
)

# NOTE: Do NOT import from worker at module level (would create circular import via service -> kafka -> worker -> service when
# _queue_backend=kafka causes early import of kafka_backend during service module initialization).
# The poll/ack/nack methods satisfy the worker.WorkQueue protocol structurally (duck-typing + postponed annotations).
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from edc_translation.worker import TranslationWorkerResult


try:
    # Optional at runtime for actual Kafka connectivity.
    # The rest of the module stays importable without aiokafka installed.
    from aiokafka import AIOKafkaConsumer, AIOKafkaProducer  # type: ignore
    from aiokafka.structs import TopicPartition  # type: ignore
except ImportError:  # pragma: no cover
    AIOKafkaProducer = None  # type: ignore
    AIOKafkaConsumer = None  # type: ignore
    TopicPartition = None  # type: ignore

import asyncio
import threading

KAFKA_CONTRACT_VERSION = "translation-kafka-v1"
TRANSLATION_JOBS_TOPIC = "translation-jobs"
TRANSLATION_SEGMENTS_TOPIC = "translation-segments"
TRANSLATION_RESULTS_TOPIC = "translation-results"
TRANSLATION_EVENTS_TOPIC = "translation-events"
TRANSLATION_DLQ_TOPIC = "translation-dlq"
KAFKA_DEFAULT_BOOTSTRAP_SERVERS = "localhost:9092"
KAFKA_DEFAULT_GROUP_ID = "edc-translation-workers"
KAFKA_DEFAULT_CLIENT_ID = "edc-translation-kafka-queue"

KAFKA_REQUIRED_EVENT_ROUTES: dict[str, str] = {
    "translation.job.*": TRANSLATION_JOBS_TOPIC,
    "translation.segment.requested": TRANSLATION_SEGMENTS_TOPIC,
    "translation.result.*": TRANSLATION_RESULTS_TOPIC,
    "translation.dead_letter.*": TRANSLATION_DLQ_TOPIC,
    "translation.*": TRANSLATION_EVENTS_TOPIC,
}

KAFKA_REQUIRED_BROKER_EVIDENCE: tuple[str, ...] = (
    "Live broker produce/consume transcript for translation-jobs, "
    "translation-segments, translation-results, and translation-dlq.",
    "Consumer group lag/offset evidence for edc-translation-workers under fanout load.",
    "Retry-to-DLQ evidence from a real failed segment after the configured retry limit.",
    "Partition/key ordering evidence showing segment keys preserve deterministic routing.",
)

KAFKA_REQUIRED_STRIMZI_EVIDENCE: tuple[str, ...] = (
    "Applied Strimzi KafkaTopic manifests for all contract topics.",
    "Applied Strimzi KafkaUser/client authentication evidence for workers.",
    "Kubernetes pod logs showing workers connected through the Strimzi bootstrap service.",
    "Operational screenshots or command output for broker health, topic configs, and lag.",
)


@dataclass(frozen=True)
class KafkaTopicContract:
    """Deterministic topic contract for deployment scaffolding and tests."""

    jobs: str = TRANSLATION_JOBS_TOPIC
    segments: str = TRANSLATION_SEGMENTS_TOPIC
    results: str = TRANSLATION_RESULTS_TOPIC
    events: str = TRANSLATION_EVENTS_TOPIC
    dlq: str = TRANSLATION_DLQ_TOPIC
    required_keys: tuple[str, ...] = (
        "contract_version",
        "event_type",
        "job_id",
        "tenant_id",
    )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["contract_version"] = KAFKA_CONTRACT_VERSION
        return payload


@dataclass(frozen=True)
class KafkaEnvelope:
    """Provider-neutral Kafka message envelope."""

    contract_version: ClassVar[str] = KAFKA_CONTRACT_VERSION

    event_type: str
    job_id: str
    tenant_id: str
    key: str
    payload: dict[str, Any]
    headers: dict[str, str] = field(default_factory=dict)

    def to_message(self) -> dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "event_type": self.event_type,
            "job_id": self.job_id,
            "tenant_id": self.tenant_id,
            "key": self.key,
            "headers": dict(sorted(self.headers.items())),
            "payload": self.payload,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_message(), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_message(cls, message: dict[str, Any]) -> "KafkaEnvelope":
        if message.get("contract_version") != KAFKA_CONTRACT_VERSION:
            raise ValueError("unsupported Kafka contract version")
        payload = message.get("payload")
        if not isinstance(payload, dict):
            raise ValueError("Kafka envelope payload must be an object")
        event_type = str(message.get("event_type") or "")
        job_id = str(message.get("job_id") or "")
        tenant_id = str(message.get("tenant_id") or "")
        key = str(message.get("key") or "")
        if not all((event_type, job_id, tenant_id, key)):
            raise ValueError(
                "Kafka envelope event_type, job_id, tenant_id, and key must be non-empty"
            )
        if payload.get("job_id") is not None and str(payload["job_id"]) != job_id:
            raise ValueError("Kafka envelope job_id does not match payload job_id")
        if (
            payload.get("tenant_id") is not None
            and str(payload["tenant_id"]) != tenant_id
        ):
            raise ValueError(
                "Kafka envelope tenant_id does not match payload tenant_id"
            )
        return cls(
            event_type=event_type,
            job_id=job_id,
            tenant_id=tenant_id,
            key=key,
            headers={
                str(k): str(v) for k, v in dict(message.get("headers", {})).items()
            },
            payload=dict(payload),
        )


@dataclass(frozen=True)
class TranslationSegmentMessage:
    """Kafka segment work item for multi-GPU fanout."""

    job_id: str
    work_id: str
    segment_id: str
    document_id: str
    source_language: str
    target_language: str
    provider_id: str
    tenant_id: str
    text: str
    span_ids: list[str]
    model_id: str | None = None
    engine_family: str | None = None
    attempt: int = 0
    glossary_ids: list[str] = field(default_factory=list)
    instruction_set_id: str | None = None
    governance_snapshot: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_work_item(
        cls,
        item: TranslationWorkItem,
        *,
        segment_id: str = "segment-000001",
        text: str | None = None,
        span_ids: list[str] | None = None,
        model_id: str | None = None,
        engine_family: str | None = None,
    ) -> "TranslationSegmentMessage":
        from edc_translation.governance import GovernanceSnapshot

        item.validate(require_governance_snapshot=True)
        if item.governance_snapshot is None:
            raise ValueError("segment message requires governance_snapshot")
        snapshot = GovernanceSnapshot.from_dict(item.governance_snapshot).to_dict()
        spans = item.document_bundle.get("spans", [])
        selected_span_ids = (
            list(span_ids)
            if span_ids is not None
            else [str(span["span_id"]) for span in spans]
        )
        selected_text = text
        if selected_text is None:
            selected_text = "\n".join(str(span.get("text", "")) for span in spans)
        return cls(
            job_id=item.resolved_job_id,
            work_id=item.resolved_work_id,
            segment_id=segment_id,
            document_id=item.document_id,
            source_language=item.resolved_source_language,
            target_language=item.target_language,
            provider_id=item.provider_id,
            tenant_id=item.tenant_id,
            text=selected_text,
            span_ids=selected_span_ids,
            model_id=model_id,
            engine_family=engine_family,
            glossary_ids=list(item.glossary_ids or []),
            instruction_set_id=item.instruction_set_id,
            governance_snapshot=snapshot,
            metadata=dict(item.metadata),
        )

    def to_payload(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)

    def validate(self) -> None:
        from edc_translation.governance import (
            GovernanceSnapshot,
            enforce_target_language_constraints,
        )

        if "governance_snapshot" in self.metadata:
            raise ValueError(
                "segment governance_snapshot must appear only at the payload root"
            )
        if self.governance_snapshot is None:
            raise ValueError("segment message requires governance_snapshot")
        snapshot = GovernanceSnapshot.from_dict(self.governance_snapshot)
        if snapshot.tenant_id != self.tenant_id:
            raise ValueError("segment governance snapshot tenant mismatch")
        instruction_id = str(snapshot.instruction_set["instruction_set_id"])
        if self.instruction_set_id != instruction_id:
            raise ValueError("segment instruction_set_id does not match snapshot")
        snapshot_glossary_ids = [
            str(value["glossary_id"]) for value in snapshot.glossaries
        ]
        if list(self.glossary_ids or []) != snapshot_glossary_ids:
            raise ValueError("segment glossary_ids do not match snapshot")
        # Fail closed on malformed/malicious envelopes before DB/broker/translate/ack.
        enforce_target_language_constraints(
            snapshot.instruction_set,
            self.target_language,
            context="segment message",
        )

    def to_envelope(self) -> KafkaEnvelope:
        return KafkaEnvelope(
            event_type="translation.segment.requested",
            job_id=self.job_id,
            tenant_id=self.tenant_id,
            key=self.segment_id,
            headers={
                "document_id": self.document_id,
                "provider_id": self.provider_id,
            },
            payload=self.to_payload(),
        )

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "TranslationSegmentMessage":
        snapshot_payload = payload.get("governance_snapshot")
        if not isinstance(snapshot_payload, dict):
            # Root-only contract: nested metadata.governance_snapshot is not
            # accepted for executable segment envelopes. Fail closed before any
            # translation/ack side effects that would consume this payload.
            raise ValueError("segment payload requires governance_snapshot")
        message = cls(
            job_id=str(payload["job_id"]),
            work_id=str(payload["work_id"]),
            segment_id=str(payload["segment_id"]),
            document_id=str(payload["document_id"]),
            source_language=str(payload["source_language"]),
            target_language=str(payload["target_language"]),
            provider_id=str(payload["provider_id"]),
            tenant_id=str(payload["tenant_id"]),
            text=str(payload["text"]),
            span_ids=[str(value) for value in payload.get("span_ids", [])],
            model_id=_optional_str(payload.get("model_id")),
            engine_family=_optional_str(payload.get("engine_family")),
            # Strict non-neg int: bare int() accepted bool/float/negative and
            # let failing segments with attempt=-N republish N times before DLQ.
            attempt=_strict_nonneg_int(
                payload.get("attempt", 0),
                field="segment.attempt",
            ),
            glossary_ids=[str(value) for value in payload.get("glossary_ids", [])],
            instruction_set_id=payload.get("instruction_set_id"),
            governance_snapshot=dict(snapshot_payload),
            metadata=dict(payload.get("metadata", {})),
        )
        message.validate()
        return message


@dataclass(frozen=True)
class TranslationResultMessage:
    """Kafka result message emitted by workers."""

    job_id: str
    work_id: str
    document_id: str
    status: str
    target_language: str
    provider_id: str
    tenant_id: str
    segment_id: str | None = None
    translation_bundle: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_worker_result(
        cls,
        result: TranslationWorkerResult,
        *,
        segment_id: str | None = None,
    ) -> "TranslationResultMessage":
        return cls(
            job_id=result.job_id,
            work_id=result.work_id,
            document_id=result.document_id,
            status=result.status,
            target_language=result.target_language,
            provider_id=result.provider_id,
            tenant_id=result.tenant_id,
            segment_id=segment_id,
            translation_bundle=result.translation_bundle,
            error=result.error,
            metadata=dict(result.metadata),
        )

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)

    def to_envelope(self) -> KafkaEnvelope:
        return KafkaEnvelope(
            event_type=f"translation.result.{self.status}",
            job_id=self.job_id,
            tenant_id=self.tenant_id,
            key=self.segment_id or self.work_id,
            headers={
                "document_id": self.document_id,
                "provider_id": self.provider_id,
            },
            payload=self.to_payload(),
        )

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "TranslationResultMessage":
        return cls(
            job_id=str(payload["job_id"]),
            work_id=str(payload["work_id"]),
            document_id=str(payload["document_id"]),
            status=str(payload["status"]),
            target_language=str(payload["target_language"]),
            provider_id=str(payload["provider_id"]),
            tenant_id=str(payload["tenant_id"]),
            segment_id=_optional_str(payload.get("segment_id")),
            translation_bundle=(
                dict(payload["translation_bundle"])
                if isinstance(payload.get("translation_bundle"), dict)
                else None
            ),
            error=dict(payload["error"])
            if isinstance(payload.get("error"), dict)
            else None,
            metadata=dict(payload.get("metadata", {})),
        )


@dataclass(frozen=True)
class TranslationDeadLetterMessage:
    """Kafka dead-letter message for terminal segment or job failures."""

    job_id: str
    work_id: str
    tenant_id: str
    source_topic: str
    source_key: str
    error: dict[str, Any]
    payload: dict[str, Any]
    attempts: int
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_result(
        cls,
        result: TranslationResultMessage,
        *,
        source_topic: str = TRANSLATION_SEGMENTS_TOPIC,
        attempts: int = 1,
    ) -> "TranslationDeadLetterMessage":
        return cls(
            job_id=result.job_id,
            work_id=result.work_id,
            tenant_id=result.tenant_id,
            source_topic=source_topic,
            source_key=result.segment_id or result.work_id,
            error=dict(result.error or {}),
            payload=result.to_payload(),
            attempts=attempts,
            metadata=dict(result.metadata),
        )

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)

    def to_envelope(self) -> KafkaEnvelope:
        return KafkaEnvelope(
            event_type="translation.dead_letter.recorded",
            job_id=self.job_id,
            tenant_id=self.tenant_id,
            key=self.source_key,
            headers={
                "source_topic": self.source_topic,
                "work_id": self.work_id,
            },
            payload=self.to_payload(),
        )

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "TranslationDeadLetterMessage":
        return cls(
            job_id=str(payload["job_id"]),
            work_id=str(payload["work_id"]),
            tenant_id=str(payload["tenant_id"]),
            source_topic=str(payload["source_topic"]),
            source_key=str(payload["source_key"]),
            error=dict(payload["error"]),
            payload=dict(payload["payload"]),
            attempts=int(payload["attempts"]),
            metadata=dict(payload.get("metadata", {})),
        )


def kafka_contract() -> dict[str, Any]:
    """Return a deterministic summary of the Kafka runtime contract."""

    return KafkaTopicContract().to_dict()


def kafka_readiness_evidence(
    *,
    aiokafka_available: bool | None = None,
) -> dict[str, Any]:
    """Return dependency-free Kafka readiness evidence and remaining blockers.

    This helper is intentionally factual: it describes the local contract and
    fail-closed behavior this module can prove without a broker, and it separately
    lists the live broker/Strimzi evidence still required for production proof.
    """

    client_available = (
        AIOKafkaProducer is not None
        if aiokafka_available is None
        else aiokafka_available
    )
    topics = KafkaTopicContract().to_dict()
    return {
        "contract_version": KAFKA_CONTRACT_VERSION,
        "topics": {
            "jobs": topics["jobs"],
            "segments": topics["segments"],
            "results": topics["results"],
            "events": topics["events"],
            "dlq": topics["dlq"],
        },
        "required_event_routes": dict(KAFKA_REQUIRED_EVENT_ROUTES),
        "envelope_required_keys": list(topics["required_keys"]),
        "consumer_defaults": {
            "bootstrap_servers": KAFKA_DEFAULT_BOOTSTRAP_SERVERS,
            "group_id": KAFKA_DEFAULT_GROUP_ID,
            "client_id": KAFKA_DEFAULT_CLIENT_ID,
            "consume_topics": [TRANSLATION_JOBS_TOPIC],
            "segment_fanout_publish_topics": [TRANSLATION_SEGMENTS_TOPIC],
            "auto_offset_reset": "earliest",
            "enable_auto_commit": False,
        },
        "failure_behavior": {
            "aiokafka_available": client_available,
            "when_aiokafka_absent": (
                "KafkaWorkQueue construction fails; install edc-translation[kafka]."
            ),
            "when_broker_unreachable": (
                "KafkaWorkQueue construction or the active operation raises; no "
                "process-local fallback is selected."
            ),
            "delivery_boundary": (
                "submit/ack/nack wait for broker acknowledgement; consumed offsets are "
                "committed only after all required result/retry/DLQ publishes succeed."
            ),
            "production_claim": (
                "Local contract evidence only; this is not live broker or production "
                "runtime proof."
            ),
        },
        "local_evidence_supported": [
            "Envelope serialization and contract version validation.",
            "Event-to-topic routing for jobs, segments, results, events, and DLQ.",
            "Deterministic segment fanout construction from TranslationWorkItem spans.",
            "Work item reconstruction from job envelopes (segment envelopes are "
            "publish-only and not yet consume-ready as translate work).",
            "Dead-letter envelope construction for terminal failures.",
        ],
        "required_for_bhs_100": {
            "broker": list(KAFKA_REQUIRED_BROKER_EVIDENCE),
            "strimzi": list(KAFKA_REQUIRED_STRIMZI_EVIDENCE),
        },
        "bhs_100_ready": False,
    }


def outbox_event_for_envelope(envelope: KafkaEnvelope) -> dict[str, Any]:
    """Build a Postgres outbox payload from a Kafka envelope."""

    message = envelope.to_message()
    return {
        "aggregate_type": "translation_job",
        "aggregate_id": envelope.job_id,
        "event_type": envelope.event_type,
        "payload": message,
        "kafka_topic": topic_for_event(envelope.event_type),
        "kafka_key": envelope.key,
    }


def fanout_segments_for_work_item(
    item: TranslationWorkItem,
    *,
    max_spans_per_segment: int = 1,
    model_id: str | None = None,
    engine_family: str | None = None,
) -> list[TranslationSegmentMessage]:
    """Split a work item into deterministic Kafka segment requests."""

    if max_spans_per_segment < 1:
        raise ValueError("max_spans_per_segment must be at least 1")
    item.validate(require_governance_snapshot=True)
    spans = list(item.document_bundle.get("spans", []))
    if not spans:
        return [
            TranslationSegmentMessage.from_work_item(
                item,
                model_id=model_id,
                engine_family=engine_family,
            )
        ]

    segments: list[TranslationSegmentMessage] = []
    for start in range(0, len(spans), max_spans_per_segment):
        chunk = spans[start : start + max_spans_per_segment]
        segment_number = len(segments) + 1
        span_ids = [str(span["span_id"]) for span in chunk]
        text = "\n".join(str(span.get("text", "")) for span in chunk)
        segments.append(
            TranslationSegmentMessage.from_work_item(
                item,
                segment_id=f"segment-{segment_number:06d}",
                text=text,
                span_ids=span_ids,
                model_id=model_id,
                engine_family=engine_family,
            )
        )
    return segments


def outbox_events_for_fanout(
    segments: list[TranslationSegmentMessage],
) -> list[dict[str, Any]]:
    """Build ordered Postgres outbox rows for Kafka segment fanout."""

    return [outbox_event_for_envelope(segment.to_envelope()) for segment in segments]


def topic_for_event(event_type: str) -> str:
    if event_type == "translation.segment.requested":
        return TRANSLATION_SEGMENTS_TOPIC
    if event_type.startswith("translation.result."):
        return TRANSLATION_RESULTS_TOPIC
    if event_type.startswith("translation.job."):
        return TRANSLATION_JOBS_TOPIC
    if event_type.startswith("translation.dead_letter."):
        return TRANSLATION_DLQ_TOPIC
    return TRANSLATION_EVENTS_TOPIC


def reassembly_plan(
    *,
    job_id: str,
    expected_segment_ids: list[str],
    results: list[TranslationResultMessage],
) -> dict[str, Any]:
    """Return deterministic segment reassembly readiness metadata."""

    by_segment = {
        result.segment_id: result
        for result in results
        if result.segment_id is not None and result.job_id == job_id
    }
    missing = [
        segment_id
        for segment_id in expected_segment_ids
        if segment_id not in by_segment
    ]
    failed = sorted(
        segment_id
        for segment_id, result in by_segment.items()
        if result.status != "succeeded"
    )
    return {
        "job_id": job_id,
        "expected_segments": list(expected_segment_ids),
        "received_segments": sorted(by_segment),
        "missing_segments": missing,
        "failed_segments": failed,
        "ready": not missing and not failed,
    }


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


class KafkaTransportError(RuntimeError):
    """A Kafka operation failed before its durability boundary completed."""


@dataclass(frozen=True)
class KafkaRecord:
    """One uncommitted broker record returned by a transport."""

    topic: str
    partition: int
    offset: int
    envelope: KafkaEnvelope


class KafkaTransport(Protocol):
    """Synchronous transport boundary used by the queue adapter."""

    def start(self) -> None: ...

    def publish(self, envelope: KafkaEnvelope) -> None: ...

    def poll(self, *, timeout_ms: int) -> KafkaRecord | None: ...

    def commit(self, record: KafkaRecord) -> None: ...

    def close(self) -> None: ...


class InMemoryKafkaTransport:
    """Explicit test/development transport; never selected by the Kafka factory."""

    def __init__(self, *, consume_topics: list[str] | None = None) -> None:
        topics = [TRANSLATION_JOBS_TOPIC] if consume_topics is None else consume_topics
        self.consume_topics = set(topics)
        self.published: list[KafkaRecord] = []
        self.committed: list[KafkaRecord] = []
        self._pending: deque[KafkaRecord] = deque()
        self._offsets: dict[str, int] = {}
        self.started = False

    def start(self) -> None:
        self.started = True

    def publish(self, envelope: KafkaEnvelope) -> None:
        if not self.started:
            raise KafkaTransportError("in-memory Kafka transport is not started")
        topic = topic_for_event(envelope.event_type)
        offset = self._offsets.get(topic, 0)
        self._offsets[topic] = offset + 1
        record = KafkaRecord(topic, 0, offset, envelope)
        self.published.append(record)
        if topic in self.consume_topics:
            self._pending.append(record)

    def poll(self, *, timeout_ms: int) -> KafkaRecord | None:
        del timeout_ms
        return self._pending.popleft() if self._pending else None

    def commit(self, record: KafkaRecord) -> None:
        self.committed.append(record)

    def close(self) -> None:
        self.started = False


class AiokafkaSyncTransport:
    """Fail-closed synchronous bridge around aiokafka's asynchronous client."""

    def __init__(
        self,
        *,
        bootstrap_servers: str,
        group_id: str,
        client_id: str,
        consume_topics: list[str],
        operation_timeout_seconds: float = 10.0,
    ) -> None:
        if (
            AIOKafkaProducer is None
            or AIOKafkaConsumer is None
            or TopicPartition is None
        ):
            raise KafkaTransportError(
                "Kafka backend requires the optional dependency: install edc-translation[kafka]"
            )
        if not bootstrap_servers.strip():
            raise ValueError("Kafka bootstrap_servers must be non-empty")
        if not group_id.strip():
            raise ValueError("Kafka group_id must be non-empty")
        if any(not topic.strip() for topic in consume_topics):
            raise ValueError("Kafka consume_topics must contain non-empty topic names")
        if operation_timeout_seconds <= 0:
            raise ValueError("operation_timeout_seconds must be positive")
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
        self.client_id = client_id
        self.consume_topics = list(consume_topics)
        self.operation_timeout_seconds = operation_timeout_seconds
        self._loop = asyncio.new_event_loop()
        self._loop_ready = threading.Event()
        self._thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
            name="edc-kafka-io",
        )
        self._producer: Any = None
        self._consumer: Any = None
        self._started = False

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop_ready.set()
        self._loop.run_forever()

    def _call(self, awaitable: Any) -> Any:
        future = asyncio.run_coroutine_threadsafe(awaitable, self._loop)
        try:
            return future.result(timeout=self.operation_timeout_seconds)
        except concurrent.futures.TimeoutError as exc:
            future.cancel()
            raise KafkaTransportError("Kafka operation timed out") from exc
        except Exception as exc:
            raise KafkaTransportError(f"Kafka operation failed: {exc}") from exc

    async def _start_clients(self) -> None:
        producer = AIOKafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            client_id=self.client_id,
            request_timeout_ms=int(self.operation_timeout_seconds * 1000),
        )
        try:
            await producer.start()
        except Exception:
            await producer.stop()
            raise
        consumer = None
        if self.consume_topics:
            consumer = AIOKafkaConsumer(
                *self.consume_topics,
                bootstrap_servers=self.bootstrap_servers,
                group_id=self.group_id,
                client_id=f"{self.client_id}-consumer",
                auto_offset_reset="earliest",
                enable_auto_commit=False,
                request_timeout_ms=int(self.operation_timeout_seconds * 1000),
            )
            try:
                await consumer.start()
            except Exception:
                await consumer.stop()
                await producer.stop()
                raise
        self._producer = producer
        self._consumer = consumer

    def start(self) -> None:
        if self._started:
            return
        self._thread.start()
        if not self._loop_ready.wait(timeout=self.operation_timeout_seconds):
            raise KafkaTransportError("Kafka event loop did not start")
        try:
            self._call(self._start_clients())
        except Exception:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=self.operation_timeout_seconds)
            self._loop.close()
            raise
        self._started = True

    async def _publish(self, envelope: KafkaEnvelope) -> None:
        await self._producer.send_and_wait(
            topic_for_event(envelope.event_type),
            value=envelope.to_json().encode("utf-8"),
            key=envelope.key.encode("utf-8"),
        )

    def publish(self, envelope: KafkaEnvelope) -> None:
        if not self._started:
            raise KafkaTransportError("Kafka transport is not started")
        self._call(self._publish(envelope))

    async def _poll(self, timeout_ms: int) -> KafkaRecord | None:
        if self._consumer is None:
            raise KafkaTransportError("producer-only Kafka transport cannot poll")
        batch = await self._consumer.getmany(timeout_ms=timeout_ms, max_records=1)
        for messages in batch.values():
            if not messages:
                continue
            message = messages[0]
            try:
                payload = json.loads(message.value.decode("utf-8"))
                envelope = KafkaEnvelope.from_message(payload)
            except (
                UnicodeDecodeError,
                json.JSONDecodeError,
                KeyError,
                TypeError,
                ValueError,
                AttributeError,
            ):
                # Poison envelope: commit past the offset so one bad message
                # cannot permanently stall the partition. Best-effort DLQ publish.
                poison_offset = message.offset
                poison_topic = message.topic
                poison_partition = message.partition
                if self._producer is not None:
                    try:
                        poison_env = KafkaEnvelope(
                            event_type="translation.dead_letter.poison",
                            job_id=(
                                f"poison:{poison_topic}:"
                                f"{poison_partition}:{poison_offset}"
                            ),
                            tenant_id="system",
                            key=(
                                f"{poison_topic}:{poison_partition}:{poison_offset}"
                            ),
                            payload={
                                "source_topic": poison_topic,
                                "source_partition": poison_partition,
                                "source_offset": poison_offset,
                                "reason": "invalid_envelope",
                            },
                            headers={"poison": "1"},
                        )
                        await self._publish(poison_env)
                    except Exception:
                        # Still commit past poison so the partition advances.
                        pass
                partition = TopicPartition(poison_topic, poison_partition)
                await self._consumer.commit({partition: poison_offset + 1})
                continue
            return KafkaRecord(
                topic=message.topic,
                partition=message.partition,
                offset=message.offset,
                envelope=envelope,
            )
        return None

    def poll(self, *, timeout_ms: int) -> KafkaRecord | None:
        if timeout_ms < 0:
            raise ValueError("timeout_ms must be non-negative")
        return self._call(self._poll(timeout_ms))

    async def _commit(self, record: KafkaRecord) -> None:
        if self._consumer is None:
            raise KafkaTransportError("producer-only Kafka transport cannot commit")
        partition = TopicPartition(record.topic, record.partition)
        await self._consumer.commit({partition: record.offset + 1})

    def commit(self, record: KafkaRecord) -> None:
        self._call(self._commit(record))

    async def _close_clients(self) -> None:
        errors: list[Exception] = []
        for client in (self._consumer, self._producer):
            if client is None:
                continue
            try:
                await client.stop()
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise errors[0]

    def close(self) -> None:
        if not self._started:
            return
        try:
            self._call(self._close_clients())
        finally:
            self._started = False
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=self.operation_timeout_seconds)
            self._loop.close()


def kafka_idempotency_key(envelope: KafkaEnvelope) -> str:
    """Return a deterministic key for downstream de-duplication."""

    canonical = json.dumps(
        envelope.to_message(),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _strict_nonneg_int(raw: Any, *, field: str) -> int:
    """Parse a non-negative int; reject bool/float/negative/non-integral values.

    Callers treat ValueError as contract poison (DLQ + commit) rather than
    stalling a partition or amplifying retries via silent bool/float/neg coerces.
    """

    # bool is an int subclass; reject so True/False cannot silently become 1/0.
    if isinstance(raw, bool) or isinstance(raw, float):
        raise ValueError(f"{field} must be an integer")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an integer") from exc
    if value < 0:
        raise ValueError(f"{field} must be non-negative")
    return value


def _kafka_attempt_count(metadata: dict[str, Any] | None) -> int:
    """Return a non-negative kafka_attempt from work-item metadata.

    Invalid values raise ValueError so callers can treat them as app-level
    poison (DLQ + commit) rather than stalling the partition on int() errors.
    """

    return _strict_nonneg_int(
        (metadata or {}).get("kafka_attempt", 0),
        field="metadata.kafka_attempt",
    )


def _reject_segmented_jobs_topic_item(item: Any) -> None:
    """Raise ValueError when a jobs-topic work item carries segment markers.

    Whole-document KafkaWorkQueue consumers must not claim segmented work:
    TranslationWorker.process previously raised without ack/nack and stalled
    the jobs partition on redelivery. Treat markers as contract poison so
    poll DLQ+commits immediately (parity with invalid kafka_attempt).
    """

    from edc_translation.governance import _coerce_strict_bool

    metadata = dict(getattr(item, "metadata", None) or {})
    if _coerce_strict_bool(
        metadata.get("segment_fanout", False), field="segment_fanout"
    ):
        raise ValueError(
            "segmented work item (segment_fanout) cannot be consumed on the "
            "jobs topic; route to translation-segments"
        )
    if metadata.get("expected_segment_ids"):
        raise ValueError(
            "segmented work item (expected_segment_ids) cannot be consumed on "
            "the jobs topic; route to translation-segments"
        )


class KafkaWorkQueue(SubmitWorkQueue):
    """Kafka queue with synchronous delivery confirmation and manual offsets.

    Selecting this adapter always starts a real Kafka transport unless the
    caller explicitly injects a transport (for example, the deterministic
    in-memory transport in tests). There is no implicit local fallback.
    """

    def __init__(
        self,
        *,
        bootstrap_servers: str = KAFKA_DEFAULT_BOOTSTRAP_SERVERS,
        group_id: str = KAFKA_DEFAULT_GROUP_ID,
        client_id: str = KAFKA_DEFAULT_CLIENT_ID,
        consume_topics: list[str] | None = None,
        transport: KafkaTransport | None = None,
        max_attempts: int = 3,
        poll_timeout_ms: int = 100,
        operation_timeout_seconds: float = 10.0,
    ) -> None:
        topics = list(
            [TRANSLATION_JOBS_TOPIC] if consume_topics is None else consume_topics
        )
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if poll_timeout_ms < 0:
            raise ValueError("poll_timeout_ms must be non-negative")
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
        self.client_id = client_id
        self.consume_topics = topics
        self.max_attempts = max_attempts
        self.poll_timeout_ms = poll_timeout_ms
        self._transport = transport or AiokafkaSyncTransport(
            bootstrap_servers=bootstrap_servers,
            group_id=group_id,
            client_id=client_id,
            consume_topics=topics,
            operation_timeout_seconds=operation_timeout_seconds,
        )
        self._inflight: dict[str, KafkaRecord] = {}
        self._claim_tokens: dict[str, str] = {}
        # Guard process-local inflight maps against concurrent poll/renew/ack/nack
        # (heartbeat renew can race with the worker thread).
        self._inflight_lock = threading.RLock()
        self._transport.start()

    def submit(
        self,
        work_item: TranslationWorkItem,
        *,
        repository: Any = None,
        executor: Any = None,
        error_mapper: Any = None,
    ) -> TranslationJob:
        """Publish work item envelope to Kafka jobs topic (decoupled execution).

        Alongside Postgres: if repository passed, also create the job record (source of truth).
        The executor is never invoked here (that's for the worker consuming the topic).
        """
        del executor, error_mapper
        # Fail closed before any job create or broker side effect.
        work_item.validate(require_governance_snapshot=True)
        if repository is not None:
            job = repository.create(
                document_id=work_item.document_id,
                target_language=work_item.target_language,
                provider_id=work_item.provider_id,
                metadata=dict(work_item.metadata),
            )
            work_item = replace(
                work_item,
                job_id=job.job_id,
                work_id=f"{job.job_id}:document",
                metadata={**dict(work_item.metadata), "job_id": job.job_id},
            )
            try:
                self._transport.publish(self.work_item_to_envelope(work_item))
            except Exception as exc:
                repository.mark_failed(
                    job.job_id,
                    error=public_job_error(
                        exc,
                        code=KAFKA_PUBLISH_FAILED,
                        generic_message=PUBLIC_KAFKA_PUBLISH_FAILED_MESSAGE,
                        retryable=True,
                        job_id=job.job_id,
                        use_structured=False,
                    ),
                )
                raise
            return job

        env = self.work_item_to_envelope(work_item)
        self._transport.publish(env)

        now = utc_now_iso()
        return TranslationJob(
            job_id=work_item.resolved_job_id or env.job_id,
            status="queued",
            document_id=work_item.document_id,
            target_language=work_item.target_language,
            provider_id=work_item.provider_id,
            created_at=now,
            updated_at=now,
            metadata=dict(work_item.metadata),
        )

    def poll(self):
        """Poll one record without committing its offset; wrap in QueueClaim.

        Well-formed envelope wire decode already skips poison at the transport
        layer. Application-level contract poison (``from_envelope`` ValueError)
        is DLQ'd and committed so one bad job message cannot stall the partition.
        """

        from edc_translation.worker import LeaseReceipt, QueueClaim
        import secrets
        from datetime import UTC, datetime, timedelta

        record = self._transport.poll(timeout_ms=self.poll_timeout_ms)
        if record is None:
            return None
        try:
            item = self.from_envelope(record.envelope)
            # Generation fence is process-local, but reading kafka_attempt must
            # stay inside the poison fence: a schema-valid work item with a
            # non-int metadata.kafka_attempt previously raised outside this
            # block and stalled the partition (no DLQ, no commit).
            generation = _kafka_attempt_count(item.metadata) + 1
            # Jobs-topic contract: segment_fanout / expected_segment_ids belong
            # on translation-segments. A governed whole-doc envelope carrying
            # those markers used to claim successfully then raise in
            # TranslationWorker.process without ack/nack → permanent stall.
            _reject_segmented_jobs_topic_item(item)
        except (ValueError, TypeError, KeyError) as exc:
            try:
                envelope = record.envelope
                poison = KafkaEnvelope(
                    event_type="translation.dead_letter.poison",
                    job_id=(
                        getattr(envelope, "job_id", None)
                        or f"poison:{record.topic}:{record.offset}"
                    ),
                    tenant_id=getattr(envelope, "tenant_id", None) or "system",
                    key=(
                        getattr(envelope, "key", None)
                        or f"{record.topic}:{record.partition}:{record.offset}"
                    ),
                    payload={
                        "source_topic": record.topic,
                        "source_partition": record.partition,
                        "source_offset": record.offset,
                        "reason": "invalid_work_item_contract",
                        "detail": str(exc)[:500],
                    },
                    headers={"poison": "1"},
                )
                self._transport.publish(poison)
            except Exception:
                pass
            self._transport.commit(record)
            return None
        work_id = item.resolved_work_id
        # Process-local lease only; not written into the Kafka payload.
        claim = QueueClaim(
            item=item,
            receipt=LeaseReceipt(
                work_id=work_id,
                worker_id=self.client_id,
                lease_token=secrets.token_hex(16),
                lease_generation=generation,
                lease_expires_at=datetime.now(UTC) + timedelta(hours=1),
            ),
        )
        with self._inflight_lock:
            if work_id in self._inflight:
                raise KafkaTransportError(
                    f"duplicate in-flight Kafka work_id: {work_id}"
                )
            self._inflight[work_id] = record
            self._claim_tokens[work_id] = claim.receipt.lease_token
        return claim

    def renew(self, claim):
        """Kafka has no DB lease; process-local renew refreshes the handle only."""

        from edc_translation.worker import LeaseReceipt, QueueClaim, StaleLeaseError
        from datetime import UTC, datetime, timedelta

        work_id = claim.receipt.work_id
        with self._inflight_lock:
            if work_id not in self._inflight:
                raise StaleLeaseError(f"Kafka work item is not in flight: {work_id}")
            if self._claim_tokens.get(work_id) != claim.receipt.lease_token:
                raise StaleLeaseError(f"Kafka lease token mismatch: {work_id}")
        return QueueClaim(
            item=claim.item,
            receipt=LeaseReceipt(
                work_id=claim.receipt.work_id,
                worker_id=claim.receipt.worker_id,
                lease_token=claim.receipt.lease_token,
                lease_generation=claim.receipt.lease_generation,
                lease_expires_at=datetime.now(UTC) + timedelta(hours=1),
            ),
        )

    def _record_for(self, item: TranslationWorkItem) -> KafkaRecord:
        try:
            with self._inflight_lock:
                return self._inflight[item.resolved_work_id]
        except KeyError as exc:
            raise KafkaTransportError(
                f"Kafka work item is not in flight: {item.resolved_work_id}"
            ) from exc

    @staticmethod
    def _validate_result_identity(
        item: TranslationWorkItem,
        result: TranslationWorkerResult,
    ) -> None:
        expected = (
            item.resolved_job_id,
            item.resolved_work_id,
            item.document_id,
            item.tenant_id,
        )
        actual = (
            result.job_id,
            result.work_id,
            result.document_id,
            result.tenant_id,
        )
        if actual != expected:
            raise ValueError("worker result identity does not match Kafka work item")

    def _publish_with_idempotency(self, envelope: KafkaEnvelope) -> None:
        headers = dict(envelope.headers)
        headers["idempotency_key"] = kafka_idempotency_key(envelope)
        self._transport.publish(
            KafkaEnvelope(
                event_type=envelope.event_type,
                job_id=envelope.job_id,
                tenant_id=envelope.tenant_id,
                key=envelope.key,
                payload=envelope.payload,
                headers=headers,
            )
        )

    def publish_message(
        self,
        *,
        topic: str,
        key: str,
        message: dict[str, Any],
    ) -> None:
        """Publish a persisted outbox message through the confirmed transport."""

        from edc_translation.outbox_contracts import _validate_message

        envelope = KafkaEnvelope.from_message(message)
        expected_topic = topic_for_event(envelope.event_type)
        if topic != expected_topic:
            raise ValueError(
                f"outbox topic {topic!r} does not match event route {expected_topic!r}"
            )
        if key != envelope.key:
            raise ValueError("outbox Kafka key does not match envelope key")
        # Executable events: full canonical identity + governance before broker I/O.
        # Non-executable audit/result events remain compatible without governance.
        if envelope.event_type in {
            "translation.job.submitted",
            "translation.segment.requested",
        }:
            _validate_message(message)
            if str(message.get("event_type")) != envelope.event_type:
                raise ValueError("Kafka message event_type does not match envelope")
            if str(message.get("job_id")) != envelope.job_id:
                raise ValueError("Kafka message job_id does not match envelope")
            if str(message.get("key")) != envelope.key:
                raise ValueError("Kafka message key does not match envelope")
        if envelope.event_type == "translation.job.submitted":
            work_item = TranslationWorkItem.from_message(
                envelope.payload,
                require_governance_snapshot=True,
            )
            if work_item.resolved_job_id != envelope.job_id:
                raise ValueError(
                    "submitted-job work item job_id does not match envelope job_id"
                )
            if work_item.resolved_work_id != envelope.key:
                raise ValueError(
                    "submitted-job work item work_id does not match envelope key"
                )
            if work_item.tenant_id != envelope.tenant_id:
                raise ValueError(
                    "submitted-job work item tenant_id does not match envelope tenant_id"
                )
        elif envelope.event_type == "translation.segment.requested":
            segment = TranslationSegmentMessage.from_payload(envelope.payload)
            if segment.job_id != envelope.job_id:
                raise ValueError("segment job_id does not match envelope job_id")
            if segment.tenant_id != envelope.tenant_id:
                raise ValueError("segment tenant_id does not match envelope tenant_id")
            if segment.segment_id != envelope.key:
                raise ValueError("segment_id does not match envelope key")
            if envelope.headers.get("document_id") != segment.document_id:
                raise ValueError(
                    "segment document_id does not match envelope document_id header"
                )
            if envelope.headers.get("provider_id") != segment.provider_id:
                raise ValueError(
                    "segment provider_id does not match envelope provider_id header"
                )
        self._publish_with_idempotency(envelope)

    def ack(self, claim, result: TranslationWorkerResult) -> None:
        """Publish a success result, then commit the consumed offset."""

        from edc_translation.worker import StaleLeaseError

        item = claim.item
        with self._inflight_lock:
            if self._claim_tokens.get(item.resolved_work_id) != claim.receipt.lease_token:
                raise StaleLeaseError(
                    f"Kafka lease token mismatch on ack: {item.resolved_work_id}"
                )
            if result.status != "succeeded":
                raise ValueError("ack requires a succeeded worker result")
            self._validate_result_identity(item, result)
            record = self._record_for(item)
        self._publish_with_idempotency(
            TranslationResultMessage.from_worker_result(result).to_envelope()
        )
        self._transport.commit(record)
        with self._inflight_lock:
            del self._inflight[item.resolved_work_id]
            self._claim_tokens.pop(item.resolved_work_id, None)

    def nack(self, claim, result: TranslationWorkerResult) -> None:
        """Retry failed work or publish a terminal result plus DLQ, then commit."""

        from edc_translation.worker import StaleLeaseError

        item = claim.item
        with self._inflight_lock:
            if self._claim_tokens.get(item.resolved_work_id) != claim.receipt.lease_token:
                raise StaleLeaseError(
                    f"Kafka lease token mismatch on nack: {item.resolved_work_id}"
                )
            if result.status != "failed":
                raise ValueError("nack requires a failed worker result")
            self._validate_result_identity(item, result)
            record = self._record_for(item)
            # Poll already validated kafka_attempt; re-read through the same
            # helper so nack cannot diverge. Invalid values force terminal
            # handling so publish+commit still advance the partition.
            try:
                attempts = _kafka_attempt_count(item.metadata) + 1
            except ValueError:
                attempts = self.max_attempts
        rmsg = TranslationResultMessage.from_worker_result(result)
        if attempts < self.max_attempts:
            retry_payload = item.to_message()
            retry_payload["metadata"] = {
                **dict(item.metadata),
                "kafka_attempt": attempts,
            }
            self._publish_with_idempotency(
                KafkaEnvelope(
                    event_type="translation.job.submitted",
                    job_id=item.resolved_job_id,
                    tenant_id=item.tenant_id,
                    key=item.resolved_work_id,
                    payload=retry_payload,
                    headers={"retry_attempt": str(attempts)},
                )
            )
        else:
            self._publish_with_idempotency(rmsg.to_envelope())
            self._publish_with_idempotency(
                TranslationDeadLetterMessage.from_result(
                    rmsg,
                    source_topic=record.topic,
                    attempts=attempts,
                ).to_envelope()
            )
        self._transport.commit(record)
        with self._inflight_lock:
            del self._inflight[item.resolved_work_id]
            self._claim_tokens.pop(item.resolved_work_id, None)

    @staticmethod
    def from_envelope(envelope: KafkaEnvelope) -> TranslationWorkItem:
        """Reconstruct a TranslationWorkItem from a job-submit envelope.

        Only standard job-submit payloads (which carry the originating
        ``document_bundle``) can be reconstructed into a translate-able work
        item. Segment payloads from the fanout topic are intentionally NOT
        consume-ready here: they do not carry the source DocumentBundle's
        ``source_ocr_sha256``, ``custody_chain_head``, ``artifact_manifest``, or
        per-span ``page_number``/``bbox``/``bboxes``, so they cannot be
        reconstructed into a schema-conformant DocumentBundle. There is no
        per-segment translation handler yet, so rather than fabricate a
        degenerate, custody-stripped bundle that would silently fail
        ``validate_payload(DOCUMENT_BUNDLE_SCHEMA)`` (or be processed with
        custody dropped), this raises a clear error. Route segment topics to a
        dedicated segment handler once one exists.
        """
        p = envelope.payload or {}
        if p.get("job_id") is not None and str(p["job_id"]) != envelope.job_id:
            raise ValueError("Kafka envelope job_id does not match work item job_id")
        if p.get("tenant_id") is not None and str(p["tenant_id"]) != envelope.tenant_id:
            raise ValueError(
                "Kafka envelope tenant_id does not match work item tenant_id"
            )
        # Segment payloads are not translate-able work items (see docstring).
        if "segment_id" in p or ("text" in p and "span_ids" in p):
            raise ValueError(
                "Kafka segment payloads are not consume-ready as translation "
                "work items: they do not carry the source DocumentBundle "
                "(source_ocr_sha256/custody_chain_head/artifact_manifest and "
                "per-span page_number/bbox/bboxes), so a schema-conformant "
                "DocumentBundle v1 cannot be reconstructed. Route the segments "
                "topic to a dedicated segment handler instead."
            )
        # Standard job submit payload only. Legacy incomplete envelopes that
        # reconstructed governance-less work are fail-closed.
        if {"job_id", "work_id", "document_id", "document_bundle"}.issubset(p):
            return TranslationWorkItem.from_message(
                p,
                require_governance_snapshot=True,
            )
        raise ValueError(
            "Kafka envelope payload is not a governance-bound translation work "
            "item; incomplete legacy reconstruction is not permitted"
        )

    @staticmethod
    def work_item_to_envelope(item: TranslationWorkItem) -> KafkaEnvelope:
        """Helper: convert TranslationWorkItem to KafkaEnvelope for submission (jobs topic)."""
        item.validate(require_governance_snapshot=True)
        payload = item.to_message()
        return KafkaEnvelope(
            event_type="translation.job.submitted",
            job_id=item.resolved_job_id,
            tenant_id=item.tenant_id,
            key=item.resolved_work_id,
            payload=payload,
        )

    async def start(self) -> None:
        """Compatibility no-op: construction starts and verifies the transport."""

    async def stop(self) -> None:
        """Close producer and consumer; shutdown errors are propagated."""

        self._transport.close()


# Factory (consistent with postgres_backend pattern; supports segment/result topics)
def make_kafka_work_queue(
    *,
    bootstrap_servers: str = KAFKA_DEFAULT_BOOTSTRAP_SERVERS,
    group_id: str = KAFKA_DEFAULT_GROUP_ID,
    consume_topics: list[str] | None = None,
    transport: KafkaTransport | None = None,
    max_attempts: int = 3,
    poll_timeout_ms: int = 100,
    operation_timeout_seconds: float = 10.0,
) -> "KafkaWorkQueue":
    """Factory for KafkaWorkQueue.

    consume_topics defaults to the jobs topic for standard workers. The
    segments topic is NOT yet consume-ready as translate work (segment
    payloads do not carry the source DocumentBundle, so from_envelope rejects
    them); a dedicated segment handler is required before consuming it.
    Results always published to results topic on ack/nack.
    """
    return KafkaWorkQueue(
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        consume_topics=consume_topics,
        transport=transport,
        max_attempts=max_attempts,
        poll_timeout_ms=poll_timeout_ms,
        operation_timeout_seconds=operation_timeout_seconds,
    )


# ------------------------------------------------------------------
# Intended integration point (for service.py / worker.py when ready)
# ------------------------------------------------------------------
# from edc_translation.stores import make_work_queue
#
# if backend == "kafka":
#     queue = make_kafka_work_queue(
#         bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")
#     )
#
# This keeps the same factory pattern already used for Postgres.


# Small incremental helper for result side (Kafka track, 1-min cadence)
def build_result_envelope(
    *,
    job_id: str,
    work_id: str,
    status: str,
    tenant_id: str,
    payload: dict[str, Any],
) -> KafkaEnvelope:
    """Helper to build a result message envelope for the results topic."""
    return KafkaEnvelope(
        event_type="translation.result",
        job_id=job_id,
        tenant_id=tenant_id,
        key=work_id,
        payload={"status": status, **payload},
    )


# Incremental helper for segment fanout side (aligns with roadmap priority)
def build_segment_envelope(
    *,
    job_id: str,
    segment_id: str,
    tenant_id: str,
    payload: dict[str, Any],
) -> KafkaEnvelope:
    """Build a segment work message for the translation-segments topic."""
    return KafkaEnvelope(
        event_type="translation.segment",
        job_id=job_id,
        tenant_id=tenant_id,
        key=segment_id,
        payload=payload,
    )
