"""Local translation job repository abstractions."""

from __future__ import annotations

import fcntl
import json
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any, Callable, Iterator, Protocol
from uuid import uuid4

from edc_translation.governance import GovernanceSnapshot, _coerce_strict_bool


QUEUE_BACKEND_CONTRACT_VERSION = "translation-queue-backend-contract-v2"
CALLER_IDEMPOTENCY_METADATA_KEY = "idempotency_key"


class IdempotencyConflictError(ValueError):
    """Raised when one tenant-scoped request identity is reused incompatibly."""

    code = "idempotency_key_conflict"
    public_message = "idempotency key is already bound to a different request"

    def __init__(self) -> None:
        super().__init__(self.public_message)


def _normalize_caller_idempotency_key(value: Any) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    if not normalized or len(normalized) > 256:
        raise ValueError("idempotency_key must contain 1 to 256 characters")
    return normalized


def _without_caller_idempotency_metadata(
    metadata: dict[str, Any] | None,
) -> dict[str, Any]:
    sanitized = dict(metadata or {})
    sanitized.pop(CALLER_IDEMPOTENCY_METADATA_KEY, None)
    return sanitized


class JobRepository(Protocol):
    """Storage boundary for local and future durable translation job ledgers."""

    def create(
        self,
        *,
        document_id: str,
        target_language: str,
        provider_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> "TranslationJob": ...

    def mark_running(self, job_id: str) -> "TranslationJob": ...

    def mark_succeeded(
        self,
        job_id: str,
        *,
        translation_bundle: dict[str, Any],
    ) -> "TranslationJob": ...

    def mark_failed(
        self, job_id: str, *, error: dict[str, Any]
    ) -> "TranslationJob": ...

    def get(self, job_id: str) -> "TranslationJob": ...

    def list(self, *, tenant_id: str | None = None) -> list["TranslationJob"]: ...

    def clear(self) -> None: ...


@dataclass(frozen=True)
class TranslationWorkItem:
    """Queue payload for one DocumentBundle translation job."""

    document_bundle: dict[str, Any]
    target_language: str
    provider_id: str
    allow_nc_licensed: bool = False
    certified: bool = False
    tenant_id: str = "standalone"
    glossary_ids: list[str] | None = None
    instruction_set_id: str | None = None
    governance_snapshot: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    idempotency_key: str | None = field(default=None, repr=False, compare=False)
    job_id: str | None = None
    work_id: str | None = None
    source_language: str | None = None

    def __post_init__(self) -> None:
        metadata = dict(self.metadata)
        legacy_key = metadata.pop(CALLER_IDEMPOTENCY_METADATA_KEY, None)
        explicit_key = _normalize_caller_idempotency_key(self.idempotency_key)
        normalized_legacy_key = _normalize_caller_idempotency_key(legacy_key)
        if (
            explicit_key is not None
            and normalized_legacy_key is not None
            and explicit_key != normalized_legacy_key
        ):
            raise ValueError("conflicting caller idempotency identities")
        object.__setattr__(
            self,
            "idempotency_key",
            explicit_key if explicit_key is not None else normalized_legacy_key,
        )
        object.__setattr__(self, "metadata", metadata)
        object.__setattr__(self, "glossary_ids", list(self.glossary_ids or []))
        # Central strict bool: from_document_bundle / direct construction must not
        # store stringly "false" that later bool() re-encodes as True in fanout
        # metadata or local idempotency fingerprints (incomplete c11 residual).
        object.__setattr__(
            self,
            "allow_nc_licensed",
            _coerce_strict_bool(self.allow_nc_licensed, field="allow_nc_licensed"),
        )
        object.__setattr__(
            self,
            "certified",
            _coerce_strict_bool(self.certified, field="certified"),
        )
        if self.governance_snapshot is not None:
            snapshot = GovernanceSnapshot.from_dict(self.governance_snapshot)
            object.__setattr__(self, "governance_snapshot", snapshot.to_dict())

    @classmethod
    def from_document_bundle(
        cls,
        document_bundle: dict[str, Any],
        *,
        job_id: str,
        work_id: str | None = None,
        target_language: str,
        provider_id: str = "passthrough",
        tenant_id: str = "standalone",
        source_language: str | None = None,
        allow_nc_licensed: bool = False,
        certified: bool = False,
        glossary_ids: list[str] | None = None,
        instruction_set_id: str | None = None,
        governance_snapshot: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> "TranslationWorkItem":
        return cls(
            document_bundle=document_bundle,
            target_language=target_language,
            provider_id=provider_id,
            allow_nc_licensed=allow_nc_licensed,
            certified=certified,
            tenant_id=tenant_id,
            glossary_ids=list(glossary_ids or []),
            instruction_set_id=instruction_set_id,
            governance_snapshot=(
                dict(governance_snapshot) if governance_snapshot is not None else None
            ),
            metadata=dict(metadata or {}),
            idempotency_key=idempotency_key,
            job_id=job_id,
            work_id=work_id or f"{job_id}:document",
            source_language=source_language or _source_language(document_bundle),
        )

    @classmethod
    def from_message(
        cls,
        payload: dict[str, Any],
        *,
        require_governance_snapshot: bool = False,
    ) -> "TranslationWorkItem":
        item = cls(
            document_bundle=dict(payload["document_bundle"]),
            target_language=str(payload["target_language"]),
            provider_id=str(payload["provider_id"]),
            # Strict bool: bool("false") must not enable NC on queue/worker replay
            # (WORK-ALLOW-NC-STRING-FALSE-TRUTHY / incomplete c08–c10 residual).
            allow_nc_licensed=_coerce_strict_bool(
                payload.get("allow_nc_licensed", False),
                field="allow_nc_licensed",
            ),
            certified=_coerce_strict_bool(
                payload.get("certified", False),
                field="certified",
            ),
            tenant_id=str(payload.get("tenant_id", "standalone")),
            glossary_ids=[str(value) for value in payload.get("glossary_ids", [])],
            instruction_set_id=payload.get("instruction_set_id"),
            governance_snapshot=(
                dict(payload["governance_snapshot"])
                if isinstance(payload.get("governance_snapshot"), dict)
                else None
            ),
            metadata=dict(payload.get("metadata", {})),
            job_id=str(payload["job_id"]),
            work_id=str(payload["work_id"]),
            source_language=str(payload.get("source_language") or ""),
        )
        item.validate(require_governance_snapshot=require_governance_snapshot)
        if (
            payload.get("document_id")
            and str(payload["document_id"]) != item.document_id
        ):
            raise ValueError(
                "work item document_id does not match DocumentBundle document_id"
            )
        return item

    @property
    def document_id(self) -> str:
        return str(self.document_bundle["document_id"])

    @property
    def resolved_job_id(self) -> str:
        return self.job_id or str(self.metadata.get("job_id") or self.document_id)

    @property
    def resolved_work_id(self) -> str:
        return self.work_id or f"{self.resolved_job_id}:document"

    @property
    def resolved_source_language(self) -> str:
        return self.source_language or _source_language(self.document_bundle)

    def to_message(self) -> dict[str, Any]:
        self.validate()
        return {
            "job_id": self.resolved_job_id,
            "work_id": self.resolved_work_id,
            "document_id": self.document_id,
            "source_language": self.resolved_source_language,
            "target_language": self.target_language,
            "provider_id": self.provider_id,
            "tenant_id": self.tenant_id,
            "document_bundle": self.document_bundle,
            "allow_nc_licensed": self.allow_nc_licensed,
            "certified": self.certified,
            "glossary_ids": list(self.glossary_ids or []),
            "instruction_set_id": self.instruction_set_id,
            "governance_snapshot": (
                GovernanceSnapshot.from_dict(self.governance_snapshot).to_dict()
                if self.governance_snapshot is not None
                else None
            ),
            "metadata": self.metadata,
        }

    def validate(self, *, require_governance_snapshot: bool = False) -> None:
        from edc_translation.governance import enforce_target_language_constraints

        if "document_id" not in self.document_bundle:
            raise ValueError("work item document_bundle must include document_id")
        if self.governance_snapshot is None:
            if require_governance_snapshot:
                raise ValueError("durable work item requires governance_snapshot")
            return
        snapshot = GovernanceSnapshot.from_dict(self.governance_snapshot)
        if snapshot.tenant_id != self.tenant_id:
            raise ValueError("work item governance snapshot tenant mismatch")
        instruction_id = str(snapshot.instruction_set["instruction_set_id"])
        if self.instruction_set_id != instruction_id:
            raise ValueError("work item instruction_set_id does not match snapshot")
        snapshot_glossary_ids = [
            str(value["glossary_id"]) for value in snapshot.glossaries
        ]
        if list(self.glossary_ids or []) != snapshot_glossary_ids:
            raise ValueError("work item glossary_ids do not match snapshot")
        # Immutable snapshot constraint: reject before Postgres/Kafka side effects.
        enforce_target_language_constraints(
            snapshot.instruction_set,
            self.target_language,
            context="work item",
        )


TranslationWorkExecutor = Callable[[TranslationWorkItem], dict[str, Any]]
TranslationErrorMapper = Callable[[Exception], dict[str, Any]]


class WorkQueue(Protocol):
    """Execution boundary for local synchronous and future queued backends."""

    def submit(
        self,
        work_item: TranslationWorkItem,
        *,
        repository: JobRepository,
        executor: TranslationWorkExecutor,
        error_mapper: TranslationErrorMapper,
    ) -> TranslationJob: ...


@dataclass(frozen=True)
class QueueBackendContract:
    """Dependency-free behavior contract for queue backend parity evidence."""

    backend: str
    role: str
    submit: str
    poll_claim: str
    ack: str
    nack_retry_dlq: str
    idempotency: str
    tenant_propagation: str
    result_durability: str
    protocol_methods: tuple[str, ...]
    current_evidence: str
    remaining_blocker: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "role": self.role,
            "submit": self.submit,
            "poll_claim": self.poll_claim,
            "ack": self.ack,
            "nack_retry_dlq": self.nack_retry_dlq,
            "idempotency": self.idempotency,
            "tenant_propagation": self.tenant_propagation,
            "result_durability": self.result_durability,
            "protocol_methods": list(self.protocol_methods),
            "current_evidence": self.current_evidence,
            "remaining_blocker": self.remaining_blocker,
        }


def queue_backend_contracts() -> dict[str, Any]:
    """Return the shared queue contract expected of local, Postgres, and Kafka.

    This helper is intentionally pure data. It may be imported in local
    environments without optional Postgres or Kafka client dependencies and
    without importing the backend modules themselves.
    """

    message_fields = (
        "job_id",
        "work_id",
        "document_id",
        "source_language",
        "target_language",
        "provider_id",
        "tenant_id",
        "document_bundle",
        "allow_nc_licensed",
        "certified",
        "glossary_ids",
        "instruction_set_id",
        "governance_snapshot",
        "metadata",
    )
    return {
        "contract_version": QUEUE_BACKEND_CONTRACT_VERSION,
        "message_shape": {
            "type": "TranslationWorkItem.to_message",
            "required_fields": list(message_fields),
            "identity_fields": ["job_id", "work_id", "document_id", "tenant_id"],
            "roundtrip": "TranslationWorkItem.from_message(to_message())",
        },
        "submit_protocol": {
            "owner": "edc_translation.jobs.WorkQueue",
            "methods": ["submit"],
            "result": "TranslationJob",
        },
        "worker_protocol": {
            "owner": "edc_translation.worker.WorkQueue",
            "methods": ["poll", "ack", "nack"],
            "result": "TranslationWorkerResult",
        },
        "backends": {
            contract.backend: contract.to_dict()
            for contract in (
                QueueBackendContract(
                    backend="local_synchronous",
                    role="dependency-free local/dev execution path",
                    submit=(
                        "create job, mark running, execute in-process, then mark "
                        "succeeded or failed"
                    ),
                    poll_claim=(
                        "not exposed on submit adapter; worker local FIFO covers "
                        "poll/ack/nack smoke behavior separately"
                    ),
                    ack="repository.mark_succeeded stores terminal job payload",
                    nack_retry_dlq=(
                        "no retry or DLQ in synchronous submit path; exceptions map "
                        "directly to failed jobs"
                    ),
                    idempotency=(
                        "process-local only: tenant-scoped caller keys bind an "
                        "in-memory map on LocalSynchronousWorkQueue so identical "
                        "retries return the same job_id without re-executing; "
                        "conflicting payloads raise IdempotencyConflictError "
                        "(API 409). Not durable across process restart or multi-"
                        "worker. Durable caller-key binding (tenant-scoped job_id "
                        "digest + conflict 409) is on PostgresSubmitWorkQueue and "
                        "PostgresTransactionalOutboxSubmitQueue"
                    ),
                    tenant_propagation=(
                        "tenant_id is preserved in TranslationWorkItem messages and "
                        "metadata passed to repositories"
                    ),
                    result_durability=(
                        "process-local or file-backed only, depending on repository; "
                        "not production durable by itself"
                    ),
                    protocol_methods=("submit",),
                    current_evidence="local unit tests and message roundtrip tests",
                    remaining_blocker=(
                        "no production queue claim, retry, DLQ, or external result "
                        "store evidence"
                    ),
                ),
                QueueBackendContract(
                    backend="postgres_durable",
                    role="single-GPU durable queue and job/result ledger",
                    submit=(
                        "insert translation_jobs row and translation_work_queue row "
                        "using caller job_id/work_id"
                    ),
                    poll_claim=(
                        "claim queued or expired running work with row locking and "
                        "visibility timeout semantics"
                    ),
                    ack=(
                        "save translation_results, mark job succeeded, and mark work "
                        "succeeded for the claiming worker"
                    ),
                    nack_retry_dlq=(
                        "requeue with retry delay until max_attempts, then mark work "
                        "failed and insert a dead-letter row"
                    ),
                    idempotency=(
                        "a transient caller key derives a tenant-scoped job_id digest; "
                        "raw keys are excluded from job and queue payload metadata"
                    ),
                    tenant_propagation=(
                        "tenant_id is carried in TranslationWorkItem payload, job "
                        "metadata, and translation_jobs.tenant_id"
                    ),
                    result_durability=(
                        "expected in translation_results plus terminal job status in "
                        "Postgres"
                    ),
                    protocol_methods=("submit", "poll", "ack", "nack"),
                    current_evidence=(
                        "SQL contract tests and driver-neutral adapter unit tests; "
                        "limited local Postgres integration evidence elsewhere"
                    ),
                    remaining_blocker=(
                        "no shared local suite currently runs the same submit-to-result "
                        "contract against a live managed Postgres backend"
                    ),
                ),
                QueueBackendContract(
                    backend="kafka_fanout",
                    role="multi-worker fanout queue and result event transport",
                    submit=(
                        "publish TranslationWorkItem-derived envelope to "
                        "translation-jobs or fanout segment envelopes"
                    ),
                    poll_claim=(
                        "manual-offset consumer poll reconstructs TranslationWorkItem "
                        "from schema-complete job envelopes; segment envelopes are "
                        "rejected until a dedicated handler exists"
                    ),
                    ack=(
                        "confirm translation-results publish, then commit the consumed "
                        "offset; publish/commit failures are propagated"
                    ),
                    nack_retry_dlq=(
                        "republish retry work up to max_attempts, then confirm failed "
                        "result and DLQ publishes before committing the source offset"
                    ),
                    idempotency=(
                        "deterministic payload hashes accompany result/retry/DLQ "
                        "publishes; persistent reassembly rejects conflicting duplicates"
                    ),
                    tenant_propagation=(
                        "tenant_id is present in Kafka envelope top-level fields and "
                        "payloads"
                    ),
                    result_durability=(
                        "event durability depends on Kafka topic retention and/or "
                        "Postgres outbox/result persistence"
                    ),
                    protocol_methods=("submit", "poll", "ack", "nack"),
                    current_evidence=(
                        "dependency-free envelope/fanout tests plus explicit in-memory "
                        "transport failure, retry, DLQ, outbox, and reassembly tests"
                    ),
                    remaining_blocker=(
                        "no live broker, Strimzi, consumer-group, retry, or retention "
                        "proof in this local evidence"
                    ),
                ),
            )
        },
    }


def _job_metadata_tenant_id(job: "TranslationJob") -> str:
    """Resolve tenant from job metadata (matches service._job_tenant_id semantics)."""
    meta = job.metadata or {}
    if isinstance(meta, dict) and meta.get("tenant_id"):
        return str(meta["tenant_id"])
    return "standalone"


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _source_language(document_bundle: dict[str, Any]) -> str:
    metadata = document_bundle.get("language_metadata", {})
    if metadata.get("primary_language"):
        return str(metadata["primary_language"])
    for span in document_bundle.get("spans", []):
        if span.get("language"):
            return str(span["language"])
    return "und"


@dataclass
class TranslationJob:
    job_id: str
    status: str
    document_id: str
    target_language: str
    provider_id: str
    created_at: str
    updated_at: str
    completed_at: str | None = None
    translation_bundle: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    result_ref: str | None = None

    def __post_init__(self) -> None:
        self.metadata = _without_caller_idempotency_metadata(self.metadata)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TranslationJob":
        return cls(
            job_id=str(payload["job_id"]),
            status=str(payload["status"]),
            document_id=str(payload["document_id"]),
            target_language=str(payload["target_language"]),
            provider_id=str(payload["provider_id"]),
            created_at=str(payload["created_at"]),
            updated_at=str(payload["updated_at"]),
            completed_at=payload.get("completed_at"),
            translation_bundle=payload.get("translation_bundle"),
            error=payload.get("error"),
            metadata=dict(payload.get("metadata", {})),
            result_ref=payload.get("result_ref"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "document_id": self.document_id,
            "target_language": self.target_language,
            "provider_id": self.provider_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "translation_bundle": self.translation_bundle,
            "error": self.error,
            "metadata": self.metadata,
            "result_ref": self.result_ref,
        }

    def status_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "job_id": self.job_id,
            "status": self.status,
            "document_id": self.document_id,
            "target_language": self.target_language,
            "provider_id": self.provider_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "metadata": self.metadata,
        }
        if self.error is not None:
            payload["error"] = self.error
        if self.translation_bundle is not None or self.status == "succeeded":
            payload["translation_bundle_available"] = True
        else:
            payload["translation_bundle_available"] = False
        return payload


def _local_idempotency_fingerprint(work_item: TranslationWorkItem) -> tuple[str, ...]:
    """Stable process-local request identity for caller-key binding.

    Digests the durable submit identity (full document_bundle, languages,
    provider, glossary, instruction, certified/NC, governance) so same caller
    key with different content conflicts like Postgres/outbox paths. Excludes
    job_id/work_id (unique per submit attempt).
    """

    import hashlib

    # Use already-strict WorkItem bools (post_init). Do not re-wrap with bool():
    # bool("false") is True and would fingerprint disable-intent as enable.
    identity = {
        "tenant_id": work_item.tenant_id,
        "document_id": work_item.document_id,
        "source_language": work_item.resolved_source_language,
        "target_language": work_item.target_language,
        "provider_id": work_item.provider_id,
        "document_bundle": work_item.document_bundle,
        "allow_nc_licensed": work_item.allow_nc_licensed,
        "certified": work_item.certified,
        "glossary_ids": list(work_item.glossary_ids or []),
        "instruction_set_id": work_item.instruction_set_id,
        "governance_snapshot": work_item.governance_snapshot,
    }
    try:
        raw = json.dumps(
            identity,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError):
        raw = repr(identity).encode("utf-8", errors="replace")
    digest = hashlib.sha256(raw).hexdigest()
    return (work_item.tenant_id, digest)


class LocalSynchronousWorkQueue:
    """Immediate in-process job execution for local/dev (not a durable queue).

    Process-local caller idempotency: when ``work_item.idempotency_key`` is set,
    a tenant-scoped in-memory map returns the same ``job_id`` for compatible
    retries without re-running the executor. Conflicting payloads for the same
    key raise :class:`IdempotencyConflictError` (HTTP 409 on the API).

    Limits (honest):
    - Map lives only on this queue instance (typically ``DEFAULT_WORK_QUEUE``).
    - Not durable across process restart, multi-worker, or multi-host.
    - Without a caller key, every submit creates a new repository job.
    - Production-grade durable key binding is on PostgresSubmitWorkQueue and
      PostgresTransactionalOutboxSubmitQueue (tenant-scoped digest + 409 on
      incompatible reuse). This local map is process-local only.
    """

    def __init__(self) -> None:
        # (tenant_id, normalized_key) -> (job_id, fingerprint)
        self._idempotency_index: dict[tuple[str, str], tuple[str, tuple[str, ...]]] = {}
        self._idempotency_lock = Lock()

    def submit(
        self,
        work_item: TranslationWorkItem,
        *,
        repository: JobRepository,
        executor: TranslationWorkExecutor,
        error_mapper: TranslationErrorMapper,
    ) -> TranslationJob:
        caller_key = work_item.idempotency_key
        fingerprint = _local_idempotency_fingerprint(work_item)
        if caller_key is not None:
            index_key = (work_item.tenant_id, caller_key)
            with self._idempotency_lock:
                existing = self._idempotency_index.get(index_key)
                if existing is not None:
                    existing_job_id, existing_fingerprint = existing
                    if existing_fingerprint != fingerprint:
                        raise IdempotencyConflictError()
                    try:
                        return repository.get(existing_job_id)
                    except KeyError:
                        # Repository was cleared or job evicted; rebind below.
                        self._idempotency_index.pop(index_key, None)

        job = repository.create(
            document_id=work_item.document_id,
            target_language=work_item.target_language,
            provider_id=work_item.provider_id,
            metadata=work_item.metadata,
        )
        if caller_key is not None:
            index_key = (work_item.tenant_id, caller_key)
            with self._idempotency_lock:
                raced = self._idempotency_index.get(index_key)
                if raced is not None:
                    raced_job_id, raced_fingerprint = raced
                    if raced_fingerprint != fingerprint:
                        # Best-effort: leave the orphan created job; do not bind.
                        raise IdempotencyConflictError()
                    try:
                        return repository.get(raced_job_id)
                    except KeyError:
                        pass
                self._idempotency_index[index_key] = (job.job_id, fingerprint)

        running = repository.mark_running(job.job_id)
        # If force_fail (or another terminal) won before/during mark_running,
        # do not execute work or attempt a second terminal write.
        if running.status in {"succeeded", "failed"}:
            return running
        try:
            translation_bundle = executor(work_item)
        except Exception as exc:
            return repository.mark_failed(job.job_id, error=error_mapper(exc))
        return repository.mark_succeeded(
            job.job_id,
            translation_bundle=translation_bundle,
        )


class InMemoryTranslationJobRepository:
    """Process-local job store for skeleton and desktop/local deployments."""

    def __init__(self) -> None:
        self._jobs: dict[str, TranslationJob] = {}
        self._lock = Lock()

    def create(
        self,
        *,
        document_id: str,
        target_language: str,
        provider_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> TranslationJob:
        now = utc_now_iso()
        job = TranslationJob(
            job_id=f"trjob_{uuid4().hex}",
            status="queued",
            document_id=document_id,
            target_language=target_language,
            provider_id=provider_id,
            created_at=now,
            updated_at=now,
            metadata=metadata or {},
        )
        with self._lock:
            self._jobs[job.job_id] = job
        return job

    def update_metadata(
        self,
        job_id: str,
        metadata: dict[str, Any] | None = None,
        *,
        mutator: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> TranslationJob:
        """Replace job metadata (operator job-ops path).

        Prefer ``mutator`` so read-modify-write merges under the repository lock
        (avoids lost operator_actions / force_fail audit stamps under concurrent
        priority/resume/correct).
        """

        if mutator is None and metadata is None:
            raise ValueError("metadata or mutator is required")
        with self._lock:
            current = self._jobs[job_id]
            if mutator is not None:
                new_meta = mutator(dict(current.metadata or {}))
            else:
                new_meta = metadata
            if not isinstance(new_meta, dict):
                raise ValueError("metadata must be an object")
            current.metadata = _without_caller_idempotency_metadata(new_meta)
            current.updated_at = utc_now_iso()
            return current

    def mark_running(self, job_id: str) -> TranslationJob:
        # Sticky terminal: never revive succeeded/failed (force_fail CAS).
        now = utc_now_iso()
        with self._lock:
            current = self._jobs[job_id]
            if current.status in {"succeeded", "failed"}:
                return current
            current.status = "running"
            current.updated_at = now
            return current

    def mark_succeeded(
        self,
        job_id: str,
        *,
        translation_bundle: dict[str, Any],
    ) -> TranslationJob:
        # Sticky fail wins (force_fail vs late worker). Re-succeed on already
        # succeeded is allowed so result replacement stays detectable.
        now = utc_now_iso()
        with self._lock:
            current = self._jobs[job_id]
            if current.status == "failed":
                return current
            current.status = "succeeded"
            current.updated_at = now
            current.completed_at = now
            current.translation_bundle = translation_bundle
            current.error = None
            current.result_ref = f"canonical_result:{job_id}"
            return current

    def mark_failed(self, job_id: str, *, error: dict[str, Any]) -> TranslationJob:
        now = utc_now_iso()
        with self._lock:
            current = self._jobs[job_id]
            # Sticky success wins against late force_fail; sticky fail no-op.
            if current.status in {"succeeded", "failed"}:
                return current
            current.status = "failed"
            current.updated_at = now
            current.completed_at = now
            current.error = error
            current.result_ref = None
            current.translation_bundle = None
            return current

    def get(self, job_id: str) -> TranslationJob:
        with self._lock:
            return self._jobs[job_id]

    def list(self, *, tenant_id: str | None = None) -> list[TranslationJob]:
        with self._lock:
            jobs = list(self._jobs.values())
        if tenant_id is None:
            return jobs
        return [job for job in jobs if _job_metadata_tenant_id(job) == tenant_id]

    def clear(self) -> None:
        with self._lock:
            self._jobs.clear()

    def _update(self, job_id: str, **changes: Any) -> TranslationJob:
        with self._lock:
            job = self._jobs[job_id]
            for key, value in changes.items():
                setattr(job, key, value)
            if "updated_at" not in changes:
                job.updated_at = utc_now_iso()
            return job


class FileTranslationJobRepository:
    """Local durable job store using one JSON file per job.

    Thread-safe via an in-process lock, and multi-process safe via an exclusive
    ``fcntl.flock`` on ``.edc_job_store.lock`` under the store root. Prefer a
    single API/worker process for laptop compose; flock exists so two processes
    sharing ``EDC_TRANSLATION_JOB_STORE_DIR`` do not tear JSON mid-write.
    """

    _LOCK_NAME = ".edc_job_store.lock"

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._flock_path = self.root / self._LOCK_NAME
        # Ensure lock file exists for flock open.
        self._flock_path.touch(exist_ok=True)

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        """Hold process lock + OS flock for the critical section."""

        with self._lock:
            with self._flock_path.open("a+", encoding="utf-8") as lock_fh:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)

    def create(
        self,
        *,
        document_id: str,
        target_language: str,
        provider_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> TranslationJob:
        now = utc_now_iso()
        job = TranslationJob(
            job_id=f"trjob_{uuid4().hex}",
            status="queued",
            document_id=document_id,
            target_language=target_language,
            provider_id=provider_id,
            created_at=now,
            updated_at=now,
            metadata=metadata or {},
        )
        with self._exclusive():
            self._write(job)
        return job

    def update_metadata(
        self,
        job_id: str,
        metadata: dict[str, Any] | None = None,
        *,
        mutator: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> TranslationJob:
        """Replace job metadata; prefer ``mutator`` for under-lock RMW merges."""

        if mutator is None and metadata is None:
            raise ValueError("metadata or mutator is required")
        with self._exclusive():
            current = self._read(job_id)
            if mutator is not None:
                new_meta = mutator(dict(current.metadata or {}))
            else:
                new_meta = metadata
            if not isinstance(new_meta, dict):
                raise ValueError("metadata must be an object")
            current.metadata = _without_caller_idempotency_metadata(new_meta)
            current.updated_at = utc_now_iso()
            self._write(current)
            return current

    def mark_running(self, job_id: str) -> TranslationJob:
        # Sticky terminal: never revive succeeded/failed (force_fail CAS).
        now = utc_now_iso()
        with self._exclusive():
            current = self._read(job_id)
            if current.status in {"succeeded", "failed"}:
                return current
            current.status = "running"
            current.updated_at = now
            self._write(current)
            return current

    def mark_succeeded(
        self,
        job_id: str,
        *,
        translation_bundle: dict[str, Any],
    ) -> TranslationJob:
        # Sticky fail wins; re-succeed on succeeded allowed for result replacement.
        now = utc_now_iso()
        with self._exclusive():
            current = self._read(job_id)
            if current.status == "failed":
                return current
            current.status = "succeeded"
            current.updated_at = now
            current.completed_at = now
            current.translation_bundle = translation_bundle
            current.error = None
            current.result_ref = f"canonical_result:{job_id}"
            self._write(current)
            return current

    def mark_failed(self, job_id: str, *, error: dict[str, Any]) -> TranslationJob:
        now = utc_now_iso()
        with self._exclusive():
            current = self._read(job_id)
            if current.status in {"succeeded", "failed"}:
                return current
            current.status = "failed"
            current.updated_at = now
            current.completed_at = now
            current.error = error
            current.result_ref = None
            current.translation_bundle = None
            self._write(current)
            return current

    def get(self, job_id: str) -> TranslationJob:
        with self._exclusive():
            return self._read(job_id)

    def list(self, *, tenant_id: str | None = None) -> list[TranslationJob]:
        # Lean hydrate: strip translation_bundle before from_dict so list does
        # not allocate full result bodies (DOS-FILE-JOB-LIST-FULL-BUNDLE-HYDRATE).
        # status_payload uses status=="succeeded" for translation_bundle_available.
        with self._exclusive():
            jobs: list[TranslationJob] = []
            for path in sorted(self.root.glob("trjob_*.json")):
                payload = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    payload = dict(payload)
                    payload.pop("translation_bundle", None)
                jobs.append(TranslationJob.from_dict(payload))
        if tenant_id is None:
            return jobs
        return [job for job in jobs if _job_metadata_tenant_id(job) == tenant_id]

    def clear(self) -> None:
        with self._exclusive():
            for path in self.root.glob("trjob_*.json"):
                path.unlink()

    def _update(self, job_id: str, **changes: Any) -> TranslationJob:
        with self._exclusive():
            job = self._read(job_id)
            for key, value in changes.items():
                setattr(job, key, value)
            if "updated_at" not in changes:
                job.updated_at = utc_now_iso()
            self._write(job)
            return job

    def _path(self, job_id: str) -> Path:
        if not job_id.startswith("trjob_") or any(
            char not in "abcdefghijklmnopqrstuvwxyz0123456789_"
            for char in job_id.lower()
        ):
            raise KeyError(job_id)
        return self.root / f"{job_id}.json"

    def _read(self, job_id: str) -> TranslationJob:
        path = self._path(job_id)
        if not path.is_file():
            raise KeyError(job_id)
        return TranslationJob.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def _write(self, job: TranslationJob) -> None:
        # Atomic replace under flock: write temp then rename into place.
        path = self._path(job.job_id)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(
            json.dumps(job.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp.replace(path)
