"""Dependency-free evidence contracts for PHASE-17 outbox/reassembly/DLQ.

The helpers in this module intentionally return plain dictionaries. They are
compatible with the existing Postgres outbox/dead-letter row shapes and Kafka
envelope conventions without importing either backend.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import uuid4

from edc_translation.contracts import canonical_json_sha256
from edc_translation.governance import _coerce_strict_bool

CONTRACT_VERSION = "translation-kafka-v1"
TRANSLATION_JOBS_TOPIC = "translation-jobs"
TRANSLATION_SEGMENTS_TOPIC = "translation-segments"
TRANSLATION_RESULTS_TOPIC = "translation-results"
TRANSLATION_DLQ_TOPIC = "translation-dlq"
TRANSLATION_EVENTS_TOPIC = "translation-events"


class OutboxStore(Protocol):
    """Persistent outbox operations required by :class:`OutboxPublisher`."""

    def claim(
        self,
        *,
        owner_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]: ...

    def mark_published(
        self,
        outbox_id: int,
        *,
        owner_id: str,
        claim_token: str,
        publish_attempts: int,
    ) -> None: ...

    def mark_failed(
        self,
        outbox_id: int,
        *,
        owner_id: str,
        claim_token: str,
        publish_attempts: int,
        error: dict[str, Any],
        retry: bool = True,
    ) -> None: ...


class EnvelopePublisher(Protocol):
    def publish_message(
        self,
        *,
        topic: str,
        key: str,
        message: dict[str, Any],
    ) -> None: ...


class ReassemblyStore(Protocol):
    """Persistence boundary for idempotent segment results and completion."""

    def put_segment_result(
        self,
        *,
        job_id: str,
        segment_id: str,
        idempotency_key: str,
        message: dict[str, Any],
    ) -> None: ...

    def list_segment_results(self, *, job_id: str) -> list[dict[str, Any]]: ...

    def put_reassembly(
        self,
        *,
        job_id: str,
        idempotency_key: str,
        payload: dict[str, Any],
    ) -> None: ...


class OutboxPublishError(RuntimeError):
    """An outbox event remains unpublished after a confirmed failure."""


@dataclass(frozen=True)
class OutboxPublishSummary:
    claimed: int
    published: int


class OutboxPublisher:
    """Claim persistent events, confirm Kafka delivery, then mark published.

    Failures are recorded for a later retry and then re-raised. This makes a
    failed batch visible to the supervising process instead of silently
    acknowledging work that never reached the broker.
    """

    def __init__(
        self,
        store: OutboxStore,
        publisher: EnvelopePublisher,
        *,
        max_attempts: int = 3,
        owner_id: str | None = None,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self.store = store
        self.publisher = publisher
        self.max_attempts = max_attempts
        self.owner_id = owner_id or f"outbox-publisher-{uuid4().hex}"
        if not self.owner_id.strip():
            raise ValueError("owner_id must be non-empty")

    def publish_once(self, *, limit: int = 100) -> OutboxPublishSummary:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        events = self.store.claim(owner_id=self.owner_id, limit=limit)
        published = 0
        for event in events:
            outbox_id = int(event["outbox_id"])
            claim_owner = str(event.get("claimed_by") or "")
            claim_token = str(event.get("claim_token") or "")
            attempt = int(event.get("publish_attempts", 0))
            if claim_owner != self.owner_id or not claim_token or attempt < 1:
                raise OutboxPublishError(
                    f"outbox event {outbox_id} has an invalid claim fence"
                )
            try:
                message = dict(event["payload"])
                _validate_message(message)
                if str(event["aggregate_id"]) != str(message["job_id"]):
                    raise ValueError(
                        "outbox aggregate_id does not match message job_id"
                    )
                if str(event["event_type"]) != str(message["event_type"]):
                    raise ValueError(
                        "outbox event_type does not match message event_type"
                    )
                self.publisher.publish_message(
                    topic=topic_for_event(str(event["event_type"])),
                    key=str(message["key"]),
                    message=message,
                )
                self.store.mark_published(
                    outbox_id,
                    owner_id=claim_owner,
                    claim_token=claim_token,
                    publish_attempts=attempt,
                )
            except Exception as exc:
                retry = attempt < self.max_attempts
                error = {
                    "code": "outbox_publish_failed",
                    "message": type(exc).__name__,
                }
                try:
                    self.store.mark_failed(
                        outbox_id,
                        owner_id=claim_owner,
                        claim_token=claim_token,
                        publish_attempts=attempt,
                        error=error,
                        retry=retry,
                    )
                except Exception as fence_exc:
                    raise OutboxPublishError(
                        f"outbox event {outbox_id} lost its claim fence"
                    ) from fence_exc
                if not retry:
                    # Terminal failure: best-effort DLQ so one bad outbox row
                    # leaves a durable sink (Kafka DLQ topic / message shape).
                    self._publish_terminal_dead_letter(event, error=error, attempts=attempt)
                raise OutboxPublishError(
                    f"outbox event {outbox_id} was not published"
                ) from exc
            published += 1
        return OutboxPublishSummary(claimed=len(events), published=published)

    def _publish_terminal_dead_letter(
        self,
        event: dict[str, Any],
        *,
        error: dict[str, Any],
        attempts: int,
    ) -> None:
        """Best-effort terminal DLQ publish; never raises to the claim loop."""

        try:
            payload = dict(event.get("payload") or {})
            job_id = str(
                payload.get("job_id")
                or event.get("aggregate_id")
                or f"outbox:{event.get('outbox_id')}"
            )
            tenant_id = str(payload.get("tenant_id") or "system")
            source_key = str(
                payload.get("key")
                or event.get("kafka_key")
                or f"outbox:{event.get('outbox_id')}"
            )
            work_id = str(
                (payload.get("payload") or {}).get("work_id")
                if isinstance(payload.get("payload"), dict)
                else source_key
            )
            if not work_id:
                work_id = source_key
            dlq = build_dead_letter_record(
                job_id=job_id,
                work_id=work_id,
                tenant_id=tenant_id,
                source_topic=str(
                    event.get("kafka_topic") or topic_for_event(str(event.get("event_type") or ""))
                ),
                source_key=source_key,
                payload=payload,
                error=error,
                attempts=attempts,
                worker_id=self.owner_id,
            )
            self.publisher.publish_message(
                topic=TRANSLATION_DLQ_TOPIC,
                key=str(dlq["kafka_key"]),
                message=dict(dlq["message"]),
            )
            record = getattr(self.store, "record_dead_letter", None)
            if callable(record):
                record(
                    work_id=work_id,
                    job_id=job_id,
                    payload=payload,
                    error=error,
                    attempts=attempts,
                    worker_id=self.owner_id,
                )
        except Exception:
            return


class PersistentResultReassembler:
    """Persist idempotent segment results and a deterministic completion record."""

    def __init__(self, store: ReassemblyStore) -> None:
        self.store = store

    def record(
        self,
        *,
        job_id: str,
        tenant_id: str,
        expected_segment_ids: list[str],
        result_message: dict[str, Any],
    ) -> dict[str, Any]:
        _validate_message(result_message)
        payload = dict(result_message["payload"])
        if str(payload.get("job_id")) != job_id:
            raise ValueError("result message job_id does not match reassembly job_id")
        if (
            str(result_message.get("tenant_id")) != tenant_id
            or str(payload.get("tenant_id")) != tenant_id
        ):
            raise ValueError(
                "result message tenant_id does not match reassembly tenant_id"
            )
        segment_id = str(payload.get("segment_id") or "")
        if not segment_id:
            raise ValueError("result message must contain a segment_id")
        if segment_id not in expected_segment_ids:
            raise ValueError(f"unexpected segment_id for reassembly: {segment_id}")
        message_expected = dict(payload.get("metadata") or {}).get(
            "expected_segment_ids"
        )
        if message_expected != expected_segment_ids:
            raise ValueError(
                "result message expected_segment_ids does not match reassembly contract"
            )
        key = message_idempotency_key(result_message)
        self.store.put_segment_result(
            job_id=job_id,
            segment_id=segment_id,
            idempotency_key=key,
            message=result_message,
        )
        results = self.store.list_segment_results(job_id=job_id)
        readiness = reassembly_readiness(
            job_id=job_id,
            expected_segment_ids=expected_segment_ids,
            result_messages=results,
        )
        if readiness["ready"]:
            translation_bundle = assemble_translation_bundle(
                job_id=job_id,
                tenant_id=tenant_id,
                expected_segment_ids=expected_segment_ids,
                result_messages=results,
            )
            completion = {
                "contract_version": CONTRACT_VERSION,
                "job_id": job_id,
                "tenant_id": tenant_id,
                "expected_segment_ids": sorted(expected_segment_ids),
                "result_messages": sorted(
                    results,
                    key=lambda value: str(value["payload"]["segment_id"]),
                ),
                "translation_bundle": translation_bundle,
            }
            self.store.put_reassembly(
                job_id=job_id,
                idempotency_key=message_idempotency_key(completion),
                payload=completion,
            )
            readiness["translation_bundle"] = translation_bundle
        return readiness


def assemble_translation_bundle(
    *,
    job_id: str,
    tenant_id: str,
    expected_segment_ids: list[str],
    result_messages: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministically assemble successful segment bundles.

    Contract identity and provenance fields must agree across every segment.
    Span order follows ``expected_segment_ids`` (and each segment's local order),
    so broker arrival order cannot affect the durable parent result.
    """

    readiness = reassembly_readiness(
        job_id=job_id,
        expected_segment_ids=expected_segment_ids,
        result_messages=result_messages,
    )
    if not readiness["ready"]:
        raise ValueError("segment results are not ready for terminal assembly")

    by_segment = {
        str(message["payload"]["segment_id"]): message
        for message in result_messages
        if str(message["payload"].get("job_id")) == job_id
    }
    bundles: list[dict[str, Any]] = []
    for segment_id in expected_segment_ids:
        message = by_segment[segment_id]
        payload = dict(message["payload"])
        if (
            str(message.get("tenant_id")) != tenant_id
            or str(payload.get("tenant_id")) != tenant_id
        ):
            raise ValueError("segment result tenant identity does not match parent job")
        bundle = payload.get("translation_bundle")
        if not isinstance(bundle, dict):
            raise ValueError("successful segment result requires translation_bundle")
        bundles.append(dict(bundle))

    invariant_fields = (
        "schema_version",
        "document_id",
        "source_ocr_sha256",
        "source_bundle_sha256",
        "target_language",
        "engine_provider",
        "model_provenance",
        "certified",
        "custody_chain_head",
        "artifact_manifest",
    )
    first = bundles[0]
    for bundle in bundles[1:]:
        mismatches = [
            field for field in invariant_fields if bundle.get(field) != first.get(field)
        ]
        if mismatches:
            raise ValueError(
                "segment translation bundles disagree on parent fields: "
                + ", ".join(mismatches)
            )

    translated_spans: list[dict[str, Any]] = []
    span_ids: set[str] = set()
    for bundle in bundles:
        spans = bundle.get("translated_spans")
        if not isinstance(spans, list):
            raise ValueError(
                "segment translation_bundle translated_spans must be a list"
            )
        for raw_span in spans:
            if not isinstance(raw_span, dict):
                raise ValueError("translated span must be an object")
            span = dict(raw_span)
            span_id = str(span.get("span_id") or "")
            if not span_id or span_id in span_ids:
                raise ValueError(f"duplicate or empty translated span_id: {span_id!r}")
            span_ids.add(span_id)
            translated_spans.append(span)

    quality_classes = {
        str(dict(bundle.get("quality_scores") or {}).get("quality_class") or "")
        for bundle in bundles
    }
    if len(quality_classes) != 1 or "" in quality_classes:
        raise ValueError("segment translation bundles disagree on quality_class")
    scored = [
        float(span["quality_score"])
        for span in translated_spans
        if span.get("quality_score") is not None
    ]
    below_threshold_count = sum(
        int(dict(bundle.get("quality_scores") or {}).get("below_threshold_count", 0))
        for bundle in bundles
    )

    assembled = dict(first)
    assembled["translated_spans"] = translated_spans
    assembled["quality_scores"] = {
        "mean_score": (sum(scored) / len(scored)) if scored else None,
        "below_threshold_count": below_threshold_count,
        "quality_class": quality_classes.pop(),
    }
    for field in ("glossary_hits", "model_approval_refs"):
        values = {
            str(value)
            for bundle in bundles
            for value in bundle.get(field, [])
            if isinstance(value, str)
        }
        if values or field in assembled:
            assembled[field] = sorted(values)
    for field in ("review_decisions", "tsa_anchors"):
        object_values = [
            value
            for bundle in bundles
            for value in bundle.get(field, [])
            if isinstance(value, dict)
        ]
        if object_values or field in assembled:
            assembled[field] = sorted(
                object_values,
                key=lambda value: json.dumps(
                    value, sort_keys=True, separators=(",", ":")
                ),
            )
    return assembled


def build_outbox_event(
    *,
    job_id: str,
    tenant_id: str,
    event_type: str,
    key: str,
    payload: dict[str, Any],
    aggregate_type: str = "translation_job",
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a Postgres outbox row carrying a Kafka-compatible message."""

    message = build_message(
        event_type=event_type,
        job_id=job_id,
        tenant_id=tenant_id,
        key=key,
        payload=payload,
        headers=headers,
    )
    return {
        "aggregate_type": aggregate_type,
        "aggregate_id": job_id,
        "event_type": event_type,
        "payload": message,
        "kafka_topic": topic_for_event(event_type),
        "kafka_key": key,
    }


def build_segment_requested_outbox_event(
    *,
    job_id: str,
    work_id: str,
    segment_id: str,
    document_id: str,
    source_language: str,
    target_language: str,
    provider_id: str,
    tenant_id: str,
    text: str,
    span_ids: list[str],
    attempt: int = 0,
    glossary_ids: list[str] | None = None,
    instruction_set_id: str | None = None,
    governance_snapshot: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an outbox row for a segment fanout request."""

    if governance_snapshot is None:
        raise ValueError("segment fanout requires governance_snapshot")
    from edc_translation.governance import GovernanceSnapshot

    snapshot = GovernanceSnapshot.from_dict(governance_snapshot).to_dict()
    if snapshot["tenant_id"] != tenant_id:
        raise ValueError("segment governance snapshot tenant mismatch")
    resolved_glossary_ids = list(glossary_ids or [])
    snapshot_glossary_ids = [
        str(value["glossary_id"]) for value in snapshot["glossaries"]
    ]
    if resolved_glossary_ids != snapshot_glossary_ids:
        raise ValueError("segment glossary_ids do not match snapshot")
    resolved_instruction_id = str(snapshot["instruction_set"]["instruction_set_id"])
    if instruction_set_id != resolved_instruction_id:
        raise ValueError("segment instruction_set_id does not match snapshot")
    payload = {
        "job_id": job_id,
        "work_id": work_id,
        "segment_id": segment_id,
        "document_id": document_id,
        "source_language": source_language,
        "target_language": target_language,
        "provider_id": provider_id,
        "tenant_id": tenant_id,
        "text": text,
        "span_ids": list(span_ids),
        "attempt": int(attempt),
        "glossary_ids": resolved_glossary_ids,
        "instruction_set_id": resolved_instruction_id,
        "governance_snapshot": snapshot,
        "metadata": dict(metadata or {}),
    }
    return build_outbox_event(
        job_id=job_id,
        tenant_id=tenant_id,
        event_type="translation.segment.requested",
        key=segment_id,
        payload=payload,
        headers={"document_id": document_id, "provider_id": provider_id},
    )


def build_document_segment_fanout(
    work_item: Any,
    *,
    spans_per_segment: int = 1,
) -> list[dict[str, Any]]:
    """Build schema-preserving segment requests from a validated work item."""

    if spans_per_segment < 1:
        raise ValueError("spans_per_segment must be positive")
    work_item.validate(require_governance_snapshot=True)
    from edc_translation.governance import GovernanceSnapshot

    snapshot = GovernanceSnapshot.from_dict(work_item.governance_snapshot).to_dict()
    document = dict(work_item.document_bundle)
    parent_source_bundle_sha256 = canonical_json_sha256(document)
    spans = document.get("spans")
    if not isinstance(spans, list) or not spans:
        raise ValueError("segmented fanout requires a non-empty spans array")
    events: list[dict[str, Any]] = []
    for offset in range(0, len(spans), spans_per_segment):
        selected = [dict(span) for span in spans[offset : offset + spans_per_segment]]
        segment_id = f"segment-{offset // spans_per_segment + 1:06d}"
        segment_document = {**document, "spans": selected}
        events.append(
            build_segment_requested_outbox_event(
                job_id=work_item.resolved_job_id,
                work_id=f"{work_item.resolved_job_id}:{segment_id}",
                segment_id=segment_id,
                document_id=work_item.document_id,
                source_language=work_item.resolved_source_language,
                target_language=work_item.target_language,
                provider_id=work_item.provider_id,
                tenant_id=work_item.tenant_id,
                text="\n".join(str(span.get("text", "")) for span in selected),
                span_ids=[str(span.get("span_id", "")) for span in selected],
                glossary_ids=list(work_item.glossary_ids or []),
                instruction_set_id=work_item.instruction_set_id,
                governance_snapshot=snapshot,
                metadata={
                    # Root-only v1 contract: governance_snapshot must not be
                    # duplicated under metadata (metadata-only carriers reject).
                    **{
                        key: value
                        for key, value in dict(work_item.metadata).items()
                        if key != "governance_snapshot"
                    },
                    "segment_document_bundle": segment_document,
                    "parent_source_bundle_sha256": parent_source_bundle_sha256,
                    # Fail closed on stringly flags: bool("false") is True and
                    # would re-enable NC on data-plane segment metadata after
                    # c11 edge coerce (GOV-ALLOW-NC-BOOL-REENCODE residual).
                    "allow_nc_licensed": _coerce_strict_bool(
                        work_item.allow_nc_licensed, field="allow_nc_licensed"
                    ),
                    "certified": _coerce_strict_bool(
                        work_item.certified, field="certified"
                    ),
                    "glossary_ids": list(work_item.glossary_ids or []),
                    "instruction_set_id": work_item.instruction_set_id,
                },
            )
        )
    return events


def build_result_message(
    *,
    job_id: str,
    work_id: str,
    segment_id: str,
    document_id: str,
    status: str,
    target_language: str,
    provider_id: str,
    tenant_id: str,
    translation_bundle: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a Kafka-compatible segment result message as a plain dict."""

    return build_message(
        event_type=f"translation.result.{status}",
        job_id=job_id,
        tenant_id=tenant_id,
        key=segment_id,
        headers={"document_id": document_id, "provider_id": provider_id},
        payload={
            "job_id": job_id,
            "work_id": work_id,
            "document_id": document_id,
            "status": status,
            "target_language": target_language,
            "provider_id": provider_id,
            "tenant_id": tenant_id,
            "segment_id": segment_id,
            "translation_bundle": translation_bundle,
            "error": error,
            "metadata": dict(metadata or {}),
        },
    )


def reassembly_readiness(
    *,
    job_id: str,
    expected_segment_ids: list[str],
    result_messages: list[dict[str, Any]],
) -> dict[str, Any]:
    """Return local readiness evidence for segment result reassembly."""

    if not job_id.strip():
        raise ValueError("job_id must be non-empty")
    if not expected_segment_ids:
        raise ValueError("expected_segment_ids must not be empty")
    if len(expected_segment_ids) != len(set(expected_segment_ids)):
        raise ValueError("expected_segment_ids must be unique")
    by_segment: dict[str, dict[str, Any]] = {}
    for message in result_messages:
        _validate_message(message)
        payload = dict(message.get("payload", {}))
        if payload.get("job_id") != job_id:
            continue
        segment_id = payload.get("segment_id")
        if segment_id is not None:
            segment_key = str(segment_id)
            if segment_key not in expected_segment_ids:
                raise ValueError(f"unexpected segment_id for reassembly: {segment_key}")
            existing = by_segment.get(segment_key)
            if existing is not None and existing != payload:
                raise ValueError(
                    f"conflicting duplicate result for segment_id: {segment_key}"
                )
            by_segment[segment_key] = payload

    missing_segments = [
        segment_id
        for segment_id in expected_segment_ids
        if segment_id not in by_segment
    ]
    failed_segments = sorted(
        segment_id
        for segment_id, payload in by_segment.items()
        if payload.get("status") != "succeeded"
    )
    ready = not missing_segments and not failed_segments
    return {
        "contract_version": CONTRACT_VERSION,
        "job_id": job_id,
        "expected_segments": list(expected_segment_ids),
        "received_segments": sorted(by_segment),
        "missing_segments": missing_segments,
        "failed_segments": failed_segments,
        "ready": ready,
        "can_persist_reassembled_result": ready,
        "claim_scope": "local_contract_evidence_only",
        "production_evidence": False,
    }


def build_dead_letter_record(
    *,
    job_id: str,
    work_id: str,
    tenant_id: str,
    source_topic: str,
    source_key: str,
    payload: dict[str, Any],
    error: dict[str, Any],
    attempts: int,
    worker_id: str,
) -> dict[str, Any]:
    """Build a DLQ record compatible with Postgres rows and Kafka envelopes."""

    dlq_payload = {
        "job_id": job_id,
        "work_id": work_id,
        "tenant_id": tenant_id,
        "source_topic": source_topic,
        "source_key": source_key,
        "payload": dict(payload),
        "error": dict(error),
        "attempts": int(attempts),
        "worker_id": worker_id,
    }
    return {
        **dlq_payload,
        "event_type": "translation.dead_letter.recorded",
        "kafka_topic": TRANSLATION_DLQ_TOPIC,
        "kafka_key": source_key,
        "message": build_message(
            event_type="translation.dead_letter.recorded",
            job_id=job_id,
            tenant_id=tenant_id,
            key=source_key,
            headers={"source_topic": source_topic, "work_id": work_id},
            payload=dlq_payload,
        ),
    }


def build_message(
    *,
    event_type: str,
    job_id: str,
    tenant_id: str,
    key: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build the common backend message envelope."""

    message = {
        "contract_version": CONTRACT_VERSION,
        "event_type": event_type,
        "job_id": job_id,
        "tenant_id": tenant_id,
        "key": key,
        "headers": dict(sorted((headers or {}).items())),
        "payload": dict(payload),
    }
    message["idempotency_key"] = message_idempotency_key(message)
    return message


def message_idempotency_key(message: dict[str, Any]) -> str:
    """Hash a message without trusting a caller-provided idempotency key."""

    canonical_message = dict(message)
    canonical_message.pop("idempotency_key", None)
    canonical = json.dumps(
        canonical_message,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _validate_message(message: dict[str, Any]) -> None:
    required = {
        "contract_version",
        "event_type",
        "job_id",
        "tenant_id",
        "key",
        "payload",
    }
    missing = sorted(required - set(message))
    if missing:
        raise ValueError("message missing required fields: " + ", ".join(missing))
    if message["contract_version"] != CONTRACT_VERSION:
        raise ValueError("unsupported message contract version")
    if not isinstance(message["payload"], dict):
        raise ValueError("message payload must be an object")
    supplied_key = message.get("idempotency_key")
    if supplied_key is not None and supplied_key != message_idempotency_key(message):
        raise ValueError("message idempotency_key does not match canonical payload")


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
