"""Supervised Kafka/Postgres data-plane daemons.

The outbox publisher commits broker delivery before marking a fenced Postgres
row published. The result consumer commits a Kafka offset only after the
segment result and any completed reassembly are durable in Postgres.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
from dataclasses import dataclass, replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from time import monotonic, sleep
from typing import Any, Callable, Protocol

from edc_translation.contracts import TRANSLATION_BUNDLE_SCHEMA, validate_payload
from edc_translation.dependency_readiness import (
    evaluate_runtime_dependencies,
    public_checks,
)
from edc_translation.kafka_backend import (
    KAFKA_DEFAULT_BOOTSTRAP_SERVERS,
    AiokafkaSyncTransport,
    KafkaEnvelope,
    KafkaRecord,
    KafkaTransport,
    KafkaWorkQueue,
    TranslationDeadLetterMessage,
    TranslationResultMessage,
    TranslationSegmentMessage,
)
from edc_translation.outbox_contracts import (
    OutboxPublishSummary,
    OutboxPublisher,
    PersistentResultReassembler,
    TRANSLATION_RESULTS_TOPIC,
    TRANSLATION_SEGMENTS_TOPIC,
    build_result_message,
)
from edc_translation.postgres_backend import (
    make_postgres_job_repository,
    make_postgres_outbox,
    make_postgres_reassembly_store,
)
from edc_translation.readiness import model_runtime_probes
from edc_translation.service import translate_document_bundle


class StopFlag(Protocol):
    def is_set(self) -> bool: ...

    def wait(self, timeout: float) -> bool: ...


class RuntimeDaemon(Protocol):
    def run_once(self) -> Any: ...
    def run_forever(self, stop: StopFlag) -> None: ...


class ResultRepository(Protocol):
    def get_for_tenant(self, job_id: str, tenant_id: str) -> Any: ...

    def mark_succeeded(
        self, job_id: str, *, translation_bundle: dict[str, Any]
    ) -> Any: ...

    def mark_failed(self, job_id: str, *, error: dict[str, Any]) -> Any: ...

    def persist_whole_result_atomic(
        self,
        *,
        job_id: str,
        tenant_id: str,
        work_id: str,
        document_id: str,
        target_language: str,
        provider_id: str,
        status: str,
        translation_bundle: dict[str, Any] | None,
        error: dict[str, Any] | None,
    ) -> Any: ...

    def persist_segment_result_atomic(
        self,
        *,
        result_message: dict[str, Any],
        expected_segment_ids: list[str],
    ) -> dict[str, Any]: ...


@dataclass
class RuntimeStatus:
    role: str
    ready: bool = False
    processed: int = 0
    last_error: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "status": "ready" if self.ready else "unavailable",
            "role": self.role,
            "processed": self.processed,
            "last_error": self.last_error,
        }


class SignalStopFlag:
    def __init__(self) -> None:
        self._event = threading.Event()
        for signum in (signal.SIGTERM, signal.SIGINT):
            try:
                signal.signal(signum, self._stop)
            except (OSError, ValueError):
                pass

    def _stop(self, _signum: int, _frame: Any) -> None:
        self._event.set()

    def is_set(self) -> bool:
        return self._event.is_set()

    def wait(self, timeout: float) -> bool:
        return self._event.wait(timeout)

    def stop(self) -> None:
        self._event.set()


class OutboxPublisherDaemon:
    def __init__(
        self,
        publisher: OutboxPublisher,
        *,
        status: RuntimeStatus | None = None,
        batch_size: int = 100,
        idle_seconds: float = 1.0,
        sleep_func: Callable[[float], None] = sleep,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        if idle_seconds < 0:
            raise ValueError("idle_seconds must be non-negative")
        self.publisher = publisher
        self.status = status or RuntimeStatus("outbox-publisher")
        self.batch_size = batch_size
        self.idle_seconds = idle_seconds
        self.sleep_func = sleep_func

    def run_once(self) -> OutboxPublishSummary:
        try:
            summary = self.publisher.publish_once(limit=self.batch_size)
        except Exception as exc:
            self.status.ready = False
            self.status.last_error = type(exc).__name__
            raise
        self.status.ready = True
        self.status.last_error = None
        self.status.processed += summary.published
        return summary

    def run_forever(self, stop: StopFlag) -> None:
        while not stop.is_set():
            summary = self.run_once()
            if summary.claimed == 0 and self.idle_seconds:
                self.sleep_func(self.idle_seconds)


class ResultConsumerDaemon:
    def __init__(
        self,
        transport: KafkaTransport,
        reassembler: PersistentResultReassembler,
        job_repository: ResultRepository,
        *,
        status: RuntimeStatus | None = None,
        poll_timeout_ms: int = 1000,
    ) -> None:
        if poll_timeout_ms < 0:
            raise ValueError("poll_timeout_ms must be non-negative")
        self.transport = transport
        self.reassembler = reassembler
        self.job_repository = job_repository
        self.status = status or RuntimeStatus("result-consumer")
        self.poll_timeout_ms = poll_timeout_ms

    def run_once(self) -> dict[str, Any] | None:
        record = self.transport.poll(timeout_ms=self.poll_timeout_ms)
        if record is None:
            self.status.ready = True
            self.status.last_error = None
            return None
        # Split validation (poison → DLQ+commit) from persistence (retry, no commit).
        # Validation has no repository side effects: ValueError, KeyError, TypeError,
        # and jsonschema.ValidationError are all non-retryable contract poison.
        # Repository/persist failures must never reach this branch (no commit).
        try:
            validated = self._validate_result_record(record)
        except Exception as exc:
            if not self._is_result_contract_poison(exc):
                self.status.ready = False
                self.status.last_error = type(exc).__name__
                raise
            try:
                poison = self._poison_envelope(record, reason=str(exc))
                self.transport.publish(poison)
            except Exception:
                pass
            try:
                self.transport.commit(record)
            except Exception as commit_exc:
                self.status.ready = False
                self.status.last_error = type(commit_exc).__name__
                raise
            self.status.ready = True
            self.status.last_error = "ResultContractPoison"
            self.status.processed += 1
            return {"ready": False, "poison": True, "reason": type(exc).__name__}
        try:
            readiness = self._persist_validated(record, validated)
            self.transport.commit(record)
        except Exception as exc:
            self.status.ready = False
            self.status.last_error = type(exc).__name__
            raise
        self.status.ready = True
        self.status.last_error = None
        self.status.processed += 1
        return readiness

    @staticmethod
    def _is_result_contract_poison(exc: BaseException) -> bool:
        """True for non-retryable envelope/payload contract failures.

        Includes jsonschema.ValidationError (not a ValueError subclass) so
        schema-invalid translation bundles poison+commit instead of stalling.
        """

        if isinstance(exc, (ValueError, KeyError, TypeError)):
            return True
        # jsonschema.ValidationError / SchemaError inherit Exception only.
        module = getattr(type(exc), "__module__", "") or ""
        name = type(exc).__name__
        return module.startswith("jsonschema") and name in {
            "ValidationError",
            "SchemaError",
        }

    def _poison_envelope(self, record: KafkaRecord, *, reason: str) -> KafkaEnvelope:
        envelope = record.envelope
        return KafkaEnvelope(
            event_type="translation.dead_letter.poison",
            job_id=envelope.job_id or f"poison:{record.topic}:{record.offset}",
            tenant_id=envelope.tenant_id or "system",
            key=(
                envelope.key
                or f"{record.topic}:{record.partition}:{record.offset}"
            ),
            payload={
                "source_topic": record.topic,
                "source_partition": record.partition,
                "source_offset": record.offset,
                "reason": "invalid_result_contract",
                "detail": reason[:500],
            },
            headers={"poison": "1"},
        )

    def _validate_result_record(
        self, record: KafkaRecord
    ) -> tuple[Any, list[str] | None]:
        """Envelope/payload contract checks only (no repository side effects)."""

        envelope = record.envelope
        if envelope.event_type not in {
            "translation.result.succeeded",
            "translation.result.failed",
        }:
            raise ValueError("result consumer received a non-result event")
        result = TranslationResultMessage.from_payload(dict(envelope.payload))
        if result.job_id != envelope.job_id or result.tenant_id != envelope.tenant_id:
            raise ValueError("result payload identity does not match Kafka envelope")
        expected_event_type = f"translation.result.{result.status}"
        if (
            result.status not in {"succeeded", "failed"}
            or envelope.event_type != expected_event_type
        ):
            raise ValueError("result status does not match Kafka event type")
        if envelope.key != (result.segment_id or result.work_id):
            raise ValueError("result work identity does not match Kafka envelope key")
        if envelope.headers.get("document_id") != result.document_id:
            raise ValueError("result document identity does not match Kafka headers")
        if envelope.headers.get("provider_id") != result.provider_id:
            raise ValueError("result provider identity does not match Kafka headers")

        expected_segment_ids: list[str] | None = None
        if result.segment_id:
            raw_expected = result.metadata.get("expected_segment_ids")
            if (
                not isinstance(raw_expected, list)
                or not raw_expected
                or any(
                    not isinstance(value, str) or not value for value in raw_expected
                )
                or len(raw_expected) != len(set(raw_expected))
            ):
                raise ValueError("segment result requires unique expected_segment_ids")
            expected_segment_ids = list(raw_expected)
            if result.status == "succeeded":
                if not isinstance(result.translation_bundle, dict):
                    raise ValueError(
                        "succeeded segment result requires translation_bundle"
                    )
                validate_payload(result.translation_bundle, TRANSLATION_BUNDLE_SCHEMA)
                if result.translation_bundle.get("document_id") != result.document_id:
                    raise ValueError(
                        "segment translation bundle does not match result document"
                    )
            elif not isinstance(result.error, dict) or not result.error:
                raise ValueError("failed segment result requires error")
        elif result.status == "succeeded":
            if not isinstance(result.translation_bundle, dict):
                raise ValueError("succeeded result requires translation_bundle")
            validate_payload(result.translation_bundle, TRANSLATION_BUNDLE_SCHEMA)
            if result.translation_bundle.get("document_id") != result.document_id:
                raise ValueError("translation bundle does not match result document")
        else:
            if not isinstance(result.error, dict) or not result.error:
                raise ValueError("failed result requires error")
        return result, expected_segment_ids

    def _persist_validated(
        self,
        record: KafkaRecord,
        validated: tuple[Any, list[str] | None],
    ) -> dict[str, Any]:
        result, expected_segment_ids = validated
        envelope = record.envelope
        if result.segment_id:
            assert expected_segment_ids is not None
            return self.job_repository.persist_segment_result_atomic(
                result_message=envelope.to_message(),
                expected_segment_ids=expected_segment_ids,
            )
        self.job_repository.persist_whole_result_atomic(
            job_id=result.job_id,
            tenant_id=result.tenant_id,
            work_id=result.work_id,
            document_id=result.document_id,
            target_language=result.target_language,
            provider_id=result.provider_id,
            status=result.status,
            translation_bundle=result.translation_bundle,
            error=result.error,
        )
        return {"ready": True, "job_id": result.job_id, "job_result": True}

    def _persist(self, record: KafkaRecord) -> dict[str, Any]:
        """Backward-compatible helper: validate then persist."""

        return self._persist_validated(record, self._validate_result_record(record))

    def run_forever(self, stop: StopFlag) -> None:
        while not stop.is_set():
            self.run_once()


class SegmentConsumerDaemon:
    """Consume trusted segment requests with retry-then-DLQ parity.

    Translation failures republish ``translation.segment.requested`` with an
    incremented ``attempt`` until ``max_attempts``, then publish a failed result
    plus ``translation.dead_letter.recorded`` before committing the offset.
    Contract/identity poison (ValueError, KeyError, TypeError from incomplete
    or malformed segment payloads) is best-effort DLQ'd and always committed so
    one bad envelope cannot stall the partition even when the poison topic
    publish fails (parity with ResultConsumerDaemon / KafkaWorkQueue.poll /
    wire-level AiokafkaSyncTransport poison). Model-runtime unavailability
    re-raises without commit.
    """

    def __init__(
        self,
        transport: KafkaTransport,
        *,
        status: RuntimeStatus | None = None,
        poll_timeout_ms: int = 1000,
        max_attempts: int = 3,
        runtime_probe: Callable[[], dict[str, dict[str, Any]]] = model_runtime_probes,
        runtime_probe_interval_seconds: float = 15.0,
        runtime_unavailable_backoff_seconds: float = 1.0,
    ) -> None:
        if runtime_unavailable_backoff_seconds <= 0:
            raise ValueError("runtime unavailable backoff must be positive")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self.transport = transport
        self.status = status or RuntimeStatus("segment-worker")
        self.poll_timeout_ms = poll_timeout_ms
        self.max_attempts = max_attempts
        self.runtime_probe = runtime_probe
        self.runtime_probe_interval_seconds = runtime_probe_interval_seconds
        self.runtime_unavailable_backoff_seconds = runtime_unavailable_backoff_seconds
        self._next_runtime_probe_at = 0.0

    def _runtime_ready(self, *, force: bool = False) -> bool:
        now = monotonic()
        if not force and now < self._next_runtime_probe_at:
            return self.status.ready
        probes = self.runtime_probe()
        ready = bool(probes) and all(
            probe.get("ok") is True for probe in probes.values()
        )
        self.status.ready = ready
        self.status.last_error = None if ready else "ModelRuntimeUnavailable"
        self._next_runtime_probe_at = now + self.runtime_probe_interval_seconds
        return ready

    def run_once(self) -> dict[str, Any] | None:
        if not self._runtime_ready():
            self.status.ready = False
            return None
        record = self.transport.poll(timeout_ms=self.poll_timeout_ms)
        if record is None:
            self.status.ready = self._runtime_ready()
            return None
        try:
            published = self._handle_record(record)
            # Contract poison must advance the partition even when the best-effort
            # poison DLQ publish fails (parity with ResultConsumerDaemon /
            # KafkaWorkQueue.poll / AiokafkaSyncTransport wire poison). Retryable
            # translation / terminal-result publishes still fail closed without commit.
            poison_only = (
                len(published) == 1
                and published[0].event_type == "translation.dead_letter.poison"
            )
            for envelope in published:
                try:
                    self.transport.publish(envelope)
                except Exception:
                    if poison_only:
                        continue
                    raise
            self.transport.commit(record)
        except Exception as exc:
            self.status.ready = False
            self.status.last_error = type(exc).__name__
            raise
        self.status.ready = self._runtime_ready()
        self.status.processed += 1
        if poison_only:
            self.status.last_error = "SegmentContractPoison"
        return published[-1].to_message() if published else None

    def _handle_record(self, record: KafkaRecord) -> list[KafkaEnvelope]:
        try:
            segment, expected = self._validated_segment(record.envelope)
        except Exception as exc:
            # ValueError (identity/contract), KeyError (incomplete payload keys),
            # TypeError (null attempt / non-iterable span_ids etc.) are permanent
            # poison — same breadth as ResultConsumerDaemon._is_result_contract_poison.
            if not self._is_segment_contract_poison(exc):
                raise
            return [self._poison_envelope(record, reason=f"{type(exc).__name__}: {exc}")]
        try:
            success = self._translate_success(segment, expected)
            return [KafkaEnvelope.from_message(success)]
        except Exception as exc:
            if not self._runtime_ready(force=True):
                raise RuntimeError("segment model runtime became unavailable") from exc
            return self._translation_failure_envelopes(record, segment, expected, exc)

    @staticmethod
    def _is_segment_contract_poison(exc: BaseException) -> bool:
        """True for non-retryable segment envelope/payload contract failures."""

        return isinstance(exc, (ValueError, KeyError, TypeError))

    def _validated_segment(
        self, envelope: KafkaEnvelope
    ) -> tuple[TranslationSegmentMessage, list[str]]:
        if envelope.event_type != "translation.segment.requested":
            raise ValueError("segment consumer received a non-segment event")
        segment = TranslationSegmentMessage.from_payload(dict(envelope.payload))
        if (
            segment.job_id != envelope.job_id
            or segment.tenant_id != envelope.tenant_id
            or segment.segment_id != envelope.key
            or envelope.headers.get("document_id") != segment.document_id
            or envelope.headers.get("provider_id") != segment.provider_id
        ):
            raise ValueError("segment request identity does not match Kafka envelope")
        expected = segment.metadata.get("expected_segment_ids")
        document = segment.metadata.get("segment_document_bundle")
        if (
            not isinstance(expected, list)
            or segment.segment_id not in expected
            or len(expected) != len(set(expected))
            or not isinstance(document, dict)
        ):
            raise ValueError("segment request lacks its trusted execution contract")
        return segment, [str(value) for value in expected]

    def _translate_success(
        self, segment: TranslationSegmentMessage, expected: list[str]
    ) -> dict[str, Any]:
        # Use the exact enqueue-time snapshot carried by the segment payload.
        # Never re-resolve live governance after fanout.
        document = segment.metadata.get("segment_document_bundle")
        if not isinstance(document, dict):
            raise ValueError("segment request lacks its trusted execution contract")
        from edc_translation.governance import _coerce_strict_bool

        bundle = translate_document_bundle(
            document,
            target_language=segment.target_language,
            provider_id=segment.provider_id,
            # Strict bool: segment metadata string "false" must not enable NC.
            allow_nc_licensed=_coerce_strict_bool(
                segment.metadata.get("allow_nc_licensed", False),
                field="allow_nc_licensed",
            ),
            certified=_coerce_strict_bool(
                segment.metadata.get("certified", False),
                field="certified",
            ),
            tenant_id=segment.tenant_id,
            glossary_ids=list(segment.glossary_ids),
            instruction_set_id=segment.instruction_set_id,
            governance_snapshot=segment.governance_snapshot,
        )
        parent_hash = str(segment.metadata.get("parent_source_bundle_sha256") or "")
        if len(parent_hash) != 64 or any(
            character not in "0123456789abcdefABCDEF" for character in parent_hash
        ):
            raise ValueError("segment request lacks canonical parent source hash")
        bundle["source_bundle_sha256"] = parent_hash.lower()
        manifest = dict(bundle.get("artifact_manifest") or {})
        artifacts = [dict(value) for value in manifest.get("artifacts", [])]
        source_artifact = next(
            (
                artifact
                for artifact in artifacts
                if artifact.get("artifact_id") == "source_document_bundle"
            ),
            None,
        )
        if source_artifact is None:
            raise ValueError("segment result lacks source bundle artifact")
        source_artifact["sha256"] = parent_hash.lower()
        manifest["artifacts"] = artifacts
        bundle["artifact_manifest"] = manifest
        return build_result_message(
            job_id=segment.job_id,
            work_id=segment.work_id,
            segment_id=segment.segment_id,
            document_id=segment.document_id,
            status="succeeded",
            target_language=segment.target_language,
            provider_id=segment.provider_id,
            tenant_id=segment.tenant_id,
            translation_bundle=bundle,
            metadata={"expected_segment_ids": list(expected)},
        )

    def _translation_failure_envelopes(
        self,
        record: KafkaRecord,
        segment: TranslationSegmentMessage,
        expected: list[str],
        exc: BaseException,
    ) -> list[KafkaEnvelope]:
        attempts = int(segment.attempt) + 1
        if attempts < self.max_attempts:
            retry = replace(
                segment,
                attempt=attempts,
                metadata={
                    **dict(segment.metadata),
                    "kafka_attempt": attempts,
                    "expected_segment_ids": list(expected),
                },
            )
            retry_envelope = retry.to_envelope()
            return [
                KafkaEnvelope(
                    event_type=retry_envelope.event_type,
                    job_id=retry_envelope.job_id,
                    tenant_id=retry_envelope.tenant_id,
                    key=retry_envelope.key,
                    payload=retry_envelope.payload,
                    headers={
                        **dict(retry_envelope.headers),
                        "retry_attempt": str(attempts),
                    },
                )
            ]
        failed = TranslationResultMessage(
            job_id=segment.job_id,
            work_id=segment.work_id,
            document_id=segment.document_id,
            status="failed",
            target_language=segment.target_language,
            provider_id=segment.provider_id,
            tenant_id=segment.tenant_id,
            segment_id=segment.segment_id,
            error={
                "code": "segment_translation_failed",
                "message": type(exc).__name__,
            },
            metadata={
                "expected_segment_ids": list(expected),
                "kafka_attempt": attempts,
            },
        )
        dead_letter = TranslationDeadLetterMessage.from_result(
            failed,
            source_topic=record.topic or TRANSLATION_SEGMENTS_TOPIC,
            attempts=attempts,
        )
        return [failed.to_envelope(), dead_letter.to_envelope()]

    def _poison_envelope(self, record: KafkaRecord, *, reason: str) -> KafkaEnvelope:
        envelope = record.envelope
        return KafkaEnvelope(
            event_type="translation.dead_letter.poison",
            job_id=envelope.job_id or f"poison:{record.topic}:{record.offset}",
            tenant_id=envelope.tenant_id or "system",
            key=(
                envelope.key
                or f"{record.topic}:{record.partition}:{record.offset}"
            ),
            payload={
                "source_topic": record.topic,
                "source_partition": record.partition,
                "source_offset": record.offset,
                "reason": "invalid_segment_contract",
                "detail": reason[:500],
                "event_type": envelope.event_type,
            },
            headers={"poison": "1", "source_topic": str(record.topic)},
        )

    def run_forever(self, stop: StopFlag) -> None:
        while not stop.is_set():
            result = self.run_once()
            if result is None and not self.status.ready and not stop.is_set():
                stop.wait(self.runtime_unavailable_backoff_seconds)


def _start_health_server(
    status: RuntimeStatus,
    port: int | None,
    readiness_check: Callable[[], tuple[bool, dict[str, dict[str, Any]]]] | None = None,
) -> HTTPServer | None:
    if port is None:
        return None

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path not in {"/health", "/healthz", "/readyz"}:
                self.send_response(404)
                self.end_headers()
                return
            ready = status.ready
            checks: dict[str, str] = {}
            if self.path == "/readyz" and readiness_check is not None:
                try:
                    dependencies_ready, probes = readiness_check()
                    ready = ready and dependencies_ready
                    checks = public_checks(probes)
                except Exception:
                    ready = False
                    checks = {"runtime": "unavailable"}
            code = 200 if self.path != "/readyz" or ready else 503
            payload = status.payload()
            payload["status"] = "ready" if ready else "unavailable"
            if self.path == "/readyz":
                payload["checks"] = checks
            raw = json.dumps(payload, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, _format: str, *_args: Any) -> None:
            return

    server = HTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="edc-translation-data-plane")
    parser.add_argument(
        "role", choices=("outbox-publisher", "segment-worker", "result-consumer")
    )
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--health-port", type=int)
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--poll-timeout-ms", type=int, default=1000)
    parser.add_argument("--idle-seconds", type=float, default=1.0)
    return parser


def _run_shutdown_steps(
    steps: tuple[tuple[str, Callable[[], None]], ...],
) -> None:
    """Attempt ordered teardown while keeping an active daemon error primary."""

    active_error = sys.exception()
    failures: list[tuple[str, Exception]] = []
    for label, cleanup in steps:
        try:
            cleanup()
        except Exception as cleanup_error:
            cleanup_error.add_note(f"Data-plane shutdown step {label!r} failed.")
            failures.append((label, cleanup_error))

    if not failures:
        return
    if active_error is not None:
        for label, failure in failures:
            active_error.add_note(
                "Data-plane shutdown also failed during "
                f"{label!r}: {type(failure).__name__}: {failure}"
            )
        return
    if len(failures) == 1:
        raise failures[0][1]
    raise ExceptionGroup(
        "multiple data-plane shutdown steps failed",
        [failure for _label, failure in failures],
    )


def main(argv: list[str] | None = None) -> int:
    from edc_translation.postgres_runtime import (
        PROCESS_POSTGRES_RUNTIME,
        close_process_postgres_runtime,
    )

    args = build_parser().parse_args(argv)
    dsn = os.environ.get("EDC_TRANSLATION_POSTGRES_DSN", "").strip()
    bootstrap = os.environ.get(
        "EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS",
        KAFKA_DEFAULT_BOOTSTRAP_SERVERS,
    ).strip()
    if not dsn:
        raise RuntimeError("EDC_TRANSLATION_POSTGRES_DSN is required")
    if not bootstrap:
        raise RuntimeError("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS is required")

    stop = SignalStopFlag()
    status = RuntimeStatus(str(args.role))
    server: HTTPServer | None = None
    transport: KafkaTransport | None = None
    daemon: RuntimeDaemon
    try:
        # Start shared pool + migrations before any durable adapter I/O.
        PROCESS_POSTGRES_RUNTIME.start(dsn=dsn)

        if args.role == "outbox-publisher":
            outbox_store = make_postgres_outbox(dsn)
            transport = AiokafkaSyncTransport(
                bootstrap_servers=bootstrap,
                group_id="edc-translation-outbox-producer",
                client_id="edc-translation-outbox-producer",
                consume_topics=[],
            )
            queue = KafkaWorkQueue(transport=transport, consume_topics=[])
            daemon = OutboxPublisherDaemon(
                OutboxPublisher(outbox_store, queue),
                status=status,
                batch_size=args.batch_size,
                idle_seconds=args.idle_seconds,
            )
        elif args.role == "result-consumer":
            reassembly_store = make_postgres_reassembly_store(dsn)
            jobs = make_postgres_job_repository(dsn)
            transport = AiokafkaSyncTransport(
                bootstrap_servers=bootstrap,
                group_id="edc-translation-result-consumers",
                client_id="edc-translation-result-consumer",
                consume_topics=[TRANSLATION_RESULTS_TOPIC],
            )
            transport.start()
            daemon = ResultConsumerDaemon(
                transport,
                PersistentResultReassembler(reassembly_store),
                jobs,
                status=status,
                poll_timeout_ms=args.poll_timeout_ms,
            )
        else:
            segment_topic = os.environ.get(
                "EDC_TRANSLATION_SEGMENT_TOPIC", TRANSLATION_SEGMENTS_TOPIC
            ).strip()
            segment_group = os.environ.get(
                "EDC_TRANSLATION_SEGMENT_CONSUMER_GROUP",
                "edc-translation-segment-workers",
            ).strip()
            if not segment_topic or not segment_group:
                raise RuntimeError("segment topic and consumer group are required")
            transport = AiokafkaSyncTransport(
                bootstrap_servers=bootstrap,
                group_id=segment_group,
                client_id="edc-translation-segment-worker",
                consume_topics=[segment_topic],
            )
            transport.start()
            segment_max_attempts = int(
                os.environ.get("EDC_TRANSLATION_SEGMENT_MAX_ATTEMPTS", "3")
            )
            daemon = SegmentConsumerDaemon(
                transport,
                status=status,
                poll_timeout_ms=args.poll_timeout_ms,
                max_attempts=segment_max_attempts,
            )
        # Runtime start proved the pool + migration path. Keep readiness
        # fail-closed with same-pool probes after startup.
        status.ready = True
        server = _start_health_server(
            status,
            args.health_port,
            lambda: evaluate_runtime_dependencies(
                require_postgres=True,
                require_kafka=True,
                include_model_runtime=args.role == "segment-worker",
            ),
        )
        if args.once:
            daemon.run_once()
        else:
            daemon.run_forever(stop)
        return 0
    finally:
        steps: list[tuple[str, Callable[[], None]]] = []
        if server is not None:
            steps.extend(
                (
                    ("health.shutdown", server.shutdown),
                    ("health.server_close", server.server_close),
                )
            )
        if transport is not None:
            steps.append(("transport.close", transport.close))
        steps.append(("postgres.close", close_process_postgres_runtime))
        _run_shutdown_steps(tuple(steps))
