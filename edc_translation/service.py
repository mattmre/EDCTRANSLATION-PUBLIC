"""Translation service layer for DocumentBundle v1 inputs."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any, cast

from edc_translation.contracts import (
    DOCUMENT_BUNDLE_SCHEMA,
    TRANSLATION_BUNDLE_SCHEMA,
    canonical_json_sha256,
    validate_payload,
)
from edc_translation.bhs_evidence import bhs_lane_status
from edc_translation.custody import (
    DEFAULT_CUSTODY_LEDGER,
    AppendOnlyCustodyLedger,
    CustodyConflictError,
    evidence_bundle_for_job,
    record_job_custody,
    validate_translation_custody,
)
from edc_translation.engines import get_engine, iter_engines
from edc_translation.engines.metadata import (
    engine_list_entry,
    engine_model_provenance,
    engine_provider_payload,
    quality_scores_payload,
)
from edc_translation.errors import (
    PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE,
    TRANSLATION_JOB_FAILED,
    auto_route_error_payload,
    public_job_error,
)
from edc_translation.governance import (
    DEFAULT_TENANT_ID,
    GovernanceSnapshot,
    Glossary,
    GlossaryRepository,
    GlossaryRepositoryProtocol,
    InstructionSet,
    InstructionSetRepository,
    InstructionSetRepositoryProtocol,
    TenantPolicy,
    TenantPolicyRepository,
    TenantPolicyRepositoryProtocol,
    _coerce_strict_bool,
    enforce_target_language_constraints,
    find_glossary_hits,
    resolve_governance_snapshot,
)
from edc_translation.language_id import LanguageDetection, detect_language
from edc_translation.jobs import (
    FileTranslationJobRepository,
    InMemoryTranslationJobRepository,
    JobRepository,
    LocalSynchronousWorkQueue,
    TranslationJob,
    TranslationWorkItem,
    WorkQueue,
)
from edc_translation.llm_live import (
    discover_env_variable_names,
    local_runtime_readiness as llm_local_runtime_readiness,
    rank_local_models,
    smoke_provider,
)
from edc_translation.model_registry import ModelLifecycleAction, ModelRegistry
from edc_translation.models import SpanTranslation, TranslationRequest
from edc_translation.quality import score_translation_pair
from edc_translation.review import (
    ReviewRepository,
    ReviewRepositoryProtocol,
    derive_certification_projection,
)
from edc_translation.routing import (
    EngineRoutingPolicy,
    RoutingError,
    diagnose_auto_route,
    enforce_nc_license_policy,
    resolve_provider_id,
)
from edc_translation.stores import (
    AuditStore,
    EvidenceStore,
    InMemoryAuditStore,
    InMemoryEvidenceStore,
    InMemoryModelRegistryStore,
    InMemoryTokenStore,
    ModelRegistryStore,
    TokenStore,
)
from edc_translation.text_batch import (
    TextFileBatchRepository,
    format_batch_log,
    save_batch_log,
    submit_text_file_batch_job as submit_text_file_batch_job_to_repository,
)


def _default_job_repository() -> (
    InMemoryTranslationJobRepository | FileTranslationJobRepository
):
    job_store_dir = os.environ.get("EDC_TRANSLATION_JOB_STORE_DIR")
    if job_store_dir:
        return FileTranslationJobRepository(job_store_dir)
    return InMemoryTranslationJobRepository()


def _job_backend() -> str:
    """'postgres' enables durable PostgresJobRepository + PostgresSubmitWorkQueue via env; else local."""
    configured = os.environ.get("EDC_TRANSLATION_JOB_BACKEND", "").strip().lower()
    if configured:
        if configured not in ("local", "postgres"):
            raise ValueError(f"unsupported EDC_TRANSLATION_JOB_BACKEND: {configured}")
        return configured
    queue_backend = os.environ.get("EDC_TRANSLATION_QUEUE_BACKEND", "").strip().lower()
    if queue_backend in ("kafka", "postgres"):
        raise ValueError(
            "EDC_TRANSLATION_JOB_BACKEND must be explicitly set when a durable "
            "queue backend is selected"
        )
    return "local"


def _queue_backend() -> str:
    """Queue backend for work distribution/fanout.

    'kafka' enables KafkaWorkQueue (producer/consumer to jobs/segments/results topics, Redpanda/Strimzi ready)
    alongside Postgres (or local) for job repository/state. Falls back to _job_backend() for compatibility.
    """
    qenv = os.environ.get("EDC_TRANSLATION_QUEUE_BACKEND", "").strip().lower()
    if qenv:
        if qenv not in ("kafka", "postgres", "local"):
            raise ValueError(f"unsupported EDC_TRANSLATION_QUEUE_BACKEND: {qenv}")
        return qenv
    jb = _job_backend()
    return jb if jb in ("postgres", "kafka") else "local"


def _build_job_repository() -> JobRepository:
    if _job_backend() == "postgres":
        from .postgres_backend import make_postgres_job_repository

        return make_postgres_job_repository()
    return _default_job_repository()


def _build_work_queue() -> WorkQueue:
    qb = _queue_backend()
    if qb == "kafka":
        bootstrap = os.environ.get(
            "EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", ""
        ).strip()
        if not bootstrap:
            raise ValueError(
                "EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS is required when "
                "EDC_TRANSLATION_QUEUE_BACKEND=kafka"
            )
        if _job_backend() != "postgres":
            raise ValueError(
                "EDC_TRANSLATION_JOB_BACKEND=postgres is required when "
                "EDC_TRANSLATION_QUEUE_BACKEND=kafka so job and outbox writes "
                "are atomic"
            )
        if os.environ.get(
            "EDC_TRANSLATION_OUTBOX_PUBLISHER_ENABLED", ""
        ).strip().lower() not in {
            "1",
            "true",
            "yes",
        }:
            raise ValueError(
                "EDC_TRANSLATION_OUTBOX_PUBLISHER_ENABLED=true is required when "
                "EDC_TRANSLATION_QUEUE_BACKEND=kafka; enable the supervised "
                "edc-translation-data-plane outbox-publisher"
            )
        from .postgres_backend import make_postgres_transactional_outbox_submit_queue

        # API processes persist only. A supervised publisher owns broker I/O
        # after commit, eliminating publish-before-job-commit loss windows.
        return make_postgres_transactional_outbox_submit_queue()
    if qb == "postgres":
        from .postgres_backend import make_postgres_submit_work_queue

        return make_postgres_submit_work_queue()
    return LocalSynchronousWorkQueue()


def _auth_store_backend() -> str:
    """'postgres' enables durable Postgres*Store for Token/Audit; 'json' uses JsonTokenAuditStore when EDC_TOKEN_AUDIT_STORE_PATH set; else in-memory."""
    return os.environ.get("EDC_TRANSLATION_AUTH_STORE_BACKEND", "json").strip().lower()


def _build_token_store() -> TokenStore:
    backend = _auth_store_backend()
    if backend == "postgres":
        from .postgres_backend import make_postgres_token_store

        return make_postgres_token_store()
    if backend == "json":
        store_path = os.getenv("EDC_TOKEN_AUDIT_STORE_PATH", "").strip()
        if store_path:
            from .auth import JsonTokenAuditStore

            return JsonTokenAuditStore(store_path)
    return InMemoryTokenStore()


def _build_audit_store() -> AuditStore:
    backend = _auth_store_backend()
    if backend == "postgres":
        from .postgres_backend import make_postgres_audit_store

        return make_postgres_audit_store()
    if backend == "json":
        store_path = os.getenv("EDC_TOKEN_AUDIT_STORE_PATH", "").strip()
        if store_path:
            from .auth import JsonTokenAuditStore

            return JsonTokenAuditStore(store_path)
    return InMemoryAuditStore()


def _model_registry_backend() -> str:
    """'postgres' enables PostgresModelRegistryStore + current state tracking; else 'local' InMemory.
    When JOB_BACKEND=postgres, default model registry to postgres too (consistent durable path).
    """
    env = os.environ.get("EDC_TRANSLATION_MODEL_REGISTRY_BACKEND", "").strip().lower()
    if env in {"postgres", "local"}:
        return env
    if _job_backend() == "postgres":
        return "postgres"
    return "local"


def make_model_registry_store(backend: str | None = None) -> ModelRegistryStore:
    """Public factory returning a ModelRegistryStore (in-memory or Postgres-backed).
    Used by service surfaces, worker prewarm, CLI/MCP wiring, and tests.
    """
    if backend is None:
        backend = _model_registry_backend()
    if backend == "postgres":
        from .postgres_backend import make_postgres_model_registry_store

        return make_postgres_model_registry_store()
    return InMemoryModelRegistryStore()


def _governance_backend() -> str:
    """Resolve governance/review backend with fail-closed deployment policy."""

    from edc_translation.deployment_policy import resolve_governance_backend

    return resolve_governance_backend()


def _build_policy_repository() -> TenantPolicyRepositoryProtocol:
    if _governance_backend() == "postgres":
        from .postgres_backend import make_postgres_tenant_policy_repository

        return make_postgres_tenant_policy_repository()
    return TenantPolicyRepository()


def _build_glossary_repository() -> GlossaryRepositoryProtocol:
    if _governance_backend() == "postgres":
        from .postgres_backend import make_postgres_glossary_repository

        return make_postgres_glossary_repository()
    return GlossaryRepository()


def _build_instruction_repository() -> InstructionSetRepositoryProtocol:
    if _governance_backend() == "postgres":
        from .postgres_backend import make_postgres_instruction_set_repository

        return make_postgres_instruction_set_repository()
    return InstructionSetRepository()


def _build_review_repository() -> ReviewRepositoryProtocol:
    if _governance_backend() == "postgres":
        from .postgres_backend import make_postgres_review_repository

        return make_postgres_review_repository()
    return ReviewRepository()


DEFAULT_JOB_REPOSITORY: JobRepository = _build_job_repository()

def _job_repository(repository: JobRepository | None = None) -> JobRepository:
    """Resolve the process job repository at call time (reload-safe)."""
    return DEFAULT_JOB_REPOSITORY if repository is None else repository

def _work_queue(work_queue: WorkQueue | None = None) -> WorkQueue:
    """Resolve the process work queue at call time (reload-safe)."""
    return DEFAULT_WORK_QUEUE if work_queue is None else work_queue

DEFAULT_WORK_QUEUE: WorkQueue = _build_work_queue()
DEFAULT_POLICY_REPOSITORY: TenantPolicyRepositoryProtocol = _build_policy_repository()
DEFAULT_GLOSSARY_REPOSITORY: GlossaryRepositoryProtocol = _build_glossary_repository()
DEFAULT_INSTRUCTION_REPOSITORY: InstructionSetRepositoryProtocol = (
    _build_instruction_repository()
)
DEFAULT_MODEL_REGISTRY = (
    ModelRegistry()
)  # legacy validator (used transiently for bundle validation logic)
DEFAULT_MODEL_REGISTRY_STORE: ModelRegistryStore = make_model_registry_store()
DEFAULT_REVIEW_REPOSITORY: ReviewRepositoryProtocol = _build_review_repository()
DEFAULT_TEXT_FILE_BATCH_REPOSITORY = TextFileBatchRepository()

DEFAULT_TOKEN_STORE: TokenStore = _build_token_store()
DEFAULT_AUDIT_STORE: AuditStore = _build_audit_store()


def _policy_repository(
    repository: TenantPolicyRepositoryProtocol | None = None,
) -> TenantPolicyRepositoryProtocol:
    """Resolve tenant policy repository at call time (reload-safe).

    Default-arg binding of DEFAULT_POLICY_REPOSITORY freezes the instance at
    function definition time. After ``importlib.reload(service)`` (e.g. postgres
    runtime import-inertness tests), modules that imported service callables
    (notably ``api``) would write/read different process-local stores than
    post-reload helpers — omit glossary_ids then silently skipped policy defaults.
    """
    return DEFAULT_POLICY_REPOSITORY if repository is None else repository


def _glossary_repository(
    repository: GlossaryRepositoryProtocol | None = None,
) -> GlossaryRepositoryProtocol:
    """Resolve glossary repository at call time (reload-safe)."""
    return DEFAULT_GLOSSARY_REPOSITORY if repository is None else repository


def _instruction_repository(
    repository: InstructionSetRepositoryProtocol | None = None,
) -> InstructionSetRepositoryProtocol:
    """Resolve instruction-set repository at call time (reload-safe)."""
    return DEFAULT_INSTRUCTION_REPOSITORY if repository is None else repository


def _review_repository(
    repository: ReviewRepositoryProtocol | None = None,
) -> ReviewRepositoryProtocol:
    """Resolve review repository at call time (reload-safe)."""
    return DEFAULT_REVIEW_REPOSITORY if repository is None else repository


def _model_registry_store(
    store: ModelRegistryStore | None = None,
) -> ModelRegistryStore:
    """Resolve model registry store at call time (reload-safe)."""
    return DEFAULT_MODEL_REGISTRY_STORE if store is None else store


def _build_evidence_store() -> EvidenceStore:
    """Evidence bundle store: Postgres when job backend is postgres, else process-local."""
    if _job_backend() == "postgres":
        from .postgres_backend import make_postgres_evidence_store

        return make_postgres_evidence_store()
    return InMemoryEvidenceStore()


DEFAULT_EVIDENCE_STORE: EvidenceStore = _build_evidence_store()


def finalize_job_custody_and_evidence(
    job: TranslationJob,
    *,
    actor: str = "system",
    ledger: AppendOnlyCustodyLedger | None = None,
    evidence_store: EvidenceStore | None = None,
) -> dict[str, Any]:
    """Append custody and persist evidence for a terminal job (success or failure).

    Product completion path: binds digests via the append-only custody ledger and
    saves the derived evidence bundle to the configured EvidenceStore. Identical
    re-finalize is idempotent; conflicting content is fail-closed.
    """
    store = evidence_store if evidence_store is not None else DEFAULT_EVIDENCE_STORE
    active_ledger = ledger if ledger is not None else DEFAULT_CUSTODY_LEDGER
    custody = record_job_custody(job, actor=actor, ledger=active_ledger)
    evidence = evidence_bundle_for_job(job)
    evidence["custody_record"] = {
        "record_version": custody["record_version"],
        "content_sha256": custody["content_sha256"],
        "custody_chain_head": custody["custody_chain_head"],
        "source_bundle_sha256": custody["source_bundle_sha256"],
        "translation_bundle_sha256": custody["translation_bundle_sha256"],
        "result_ref": custody["result_ref"],
        "governance_snapshot_sha256": custody["governance_snapshot_sha256"],
        "recorded_at": custody["recorded_at"],
        "actor": custody["actor"],
    }
    return store.save(job.job_id, evidence)


def _maybe_finalize_terminal_job(
    job: TranslationJob,
    *,
    actor: str,
) -> None:
    """Best-effort custody/evidence finalize for terminal local/async completions."""
    from edc_translation.stores import EvidenceConflictError

    if job.status not in {"succeeded", "failed"}:
        return
    try:
        finalize_job_custody_and_evidence(job, actor=actor)
    except (CustodyConflictError, EvidenceConflictError):
        # Conflicting re-complete is fail-closed at the ledger/store; do not
        # break the already-returned terminal job status for operators.
        pass


def translate_document_bundle(
    document_bundle: dict[str, Any],
    *,
    target_language: str,
    provider_id: str = "passthrough",
    allow_nc_licensed: bool = False,
    certified: bool = False,
    tenant_id: str = DEFAULT_TENANT_ID,
    glossary_ids: list[str] | None = None,
    instruction_set_id: str | None = None,
    governance_snapshot: dict[str, Any] | None = None,
    policy_repository: TenantPolicyRepositoryProtocol | None = None,
    glossary_repository: GlossaryRepositoryProtocol | None = None,
    instruction_repository: InstructionSetRepositoryProtocol | None = None,
) -> dict[str, Any]:
    """Translate a validated DocumentBundle and emit TranslationBundle v1."""

    # Caller-supplied certified is intentionally ignored (AEP BE001).
    _ = certified
    policy_repository = _policy_repository(policy_repository)
    glossary_repository = _glossary_repository(glossary_repository)
    instruction_repository = _instruction_repository(instruction_repository)
    validate_payload(document_bundle, DOCUMENT_BUNDLE_SCHEMA)
    source_language = _source_language(document_bundle)
    snapshot: GovernanceSnapshot | None = None
    if governance_snapshot is not None:
        snapshot = GovernanceSnapshot.from_dict(governance_snapshot)
        if snapshot.tenant_id != tenant_id:
            raise ValueError("translation governance snapshot tenant mismatch")
        policy = TenantPolicy.from_dict(snapshot.policy)
    else:
        policy = policy_repository.get(tenant_id)
    # Request allow_nc is only the override signal; tenant policy remains the
    # baseline. API/MCP gate unauthorized overrides before calling here (BE006-C).
    # Strict bool only: bool("false") is True in Python and must not enable NC
    # (incomplete residual of GOV-TENANT-POLICY-ALLOW-NC-STRING-FALSE /
    # MCP-ALLOW-NC-STRING-FALSE after edge closes — worker/queue/service paths).
    request_allow_nc = _coerce_strict_bool(
        allow_nc_licensed, field="allow_nc_licensed"
    )
    policy_allow_nc = _coerce_strict_bool(
        policy.allow_nc_licensed, field="policy.allow_nc_licensed"
    )
    effective_allow_nc = request_allow_nc or policy_allow_nc
    effective_provider_id = provider_id
    if effective_provider_id == "tenant_default":
        effective_provider_id = policy.default_provider_id
    # Fail closed on type-confused / empty provider ids before engine lookup.
    # Unknown engines raise KeyError from get_engine; map to ValueError so API
    # and MCP ValueError handlers return stable 4xx / is_error (not HTTP 500).
    if not isinstance(effective_provider_id, str) or not effective_provider_id.strip():
        raise ValueError("provider_id must be a non-empty string")
    effective_provider_id = effective_provider_id.strip()
    approved_ids = list(policy.approved_instruction_set_ids)
    selected_instruction_set_id: str | None
    if snapshot is not None:
        instruction_set = InstructionSet.from_dict(snapshot.instruction_set)
        selected_instruction_set_id = instruction_set.instruction_set_id
        if instruction_set_id != selected_instruction_set_id:
            raise ValueError("translation instruction_set_id does not match snapshot")
        active_glossaries = [Glossary.from_dict(value) for value in snapshot.glossaries]
        if list(glossary_ids or []) != [
            glossary.glossary_id for glossary in active_glossaries
        ]:
            raise ValueError("translation glossary_ids do not match snapshot")
    else:
        if instruction_set_id is not None:
            # BE005: client-supplied instruction_set_id must be tenant-approved.
            if instruction_set_id not in approved_ids:
                raise ValueError(
                    f"instruction_set_id {instruction_set_id!r} is not approved "
                    f"for tenant {tenant_id!r}"
                )
            selected_instruction_set_id = instruction_set_id
        else:
            selected_instruction_set_id = approved_ids[0] if approved_ids else None
        if selected_instruction_set_id is None:
            raise ValueError(f"tenant {tenant_id!r} has no approved instruction sets")
        try:
            instruction_set = instruction_repository.get(
                selected_instruction_set_id,
                tenant_id=tenant_id,
            )
        except KeyError as exc:
            # Same class as resolve_governance_snapshot: approved id without a
            # store row must be client 4xx ValueError, not KeyError → HTTP 500.
            raise ValueError(
                f"instruction_set_id {selected_instruction_set_id!r} not found "
                f"for tenant {tenant_id!r}"
            ) from exc
        approval = getattr(instruction_set, "approval", None) or {}
        status = (
            str(approval.get("status") or "")
            if isinstance(approval, dict)
            else str(getattr(approval, "status", "") or "")
        )
        if status != "approved":
            raise ValueError(
                f"instruction_set_id {selected_instruction_set_id!r} is not approved "
                f"for tenant {tenant_id!r}"
            )
        if bool(getattr(instruction_set, "deprecated", False)):
            raise ValueError(
                f"instruction_set_id {selected_instruction_set_id!r} is deprecated"
            )
        active_glossaries = _resolve_glossaries(
            glossary_ids if glossary_ids is not None else policy.glossary_ids,
            glossary_repository,
            tenant_id=tenant_id,
            source_language=source_language,
            target_language=target_language,
        )
    # Live governance and durable snapshot paths both re-check constraints here.
    enforce_target_language_constraints(
        instruction_set,
        target_language,
        context="translation",
    )
    request = TranslationRequest(
        src_lang=source_language,
        tgt_lang=target_language,
        tenant_id=tenant_id,
    )
    routing_policy = EngineRoutingPolicy(allow_nc_licensed=effective_allow_nc)
    resolved_provider_id = resolve_provider_id(
        effective_provider_id,
        request,
        policy=routing_policy,
    )
    try:
        engine = get_engine(resolved_provider_id)()
    except KeyError as exc:
        raise ValueError(
            f"unknown translation provider: {resolved_provider_id!r}"
        ) from exc
    try:
        _validate_policy_allows_engine(
            engine,
            policy.to_dict(),
            instruction_set,
            allow_nc_licensed=effective_allow_nc,
        )
        capability = engine.capability
        source_bundle_sha256 = canonical_json_sha256(document_bundle)

        source_spans = _source_spans_for_engine(document_bundle)
        translated = engine.translate_spans(
            source_spans,
            request.src_lang,
            request.tgt_lang,
            glossary=[glossary.to_dict() for glossary in active_glossaries],
        )
        translated_spans = _translated_spans(translated, source_spans)
        glossary_hits = _apply_glossary_hits(translated_spans, active_glossaries)

        translation_bundle = {
            "schema_version": TRANSLATION_BUNDLE_SCHEMA,
            "document_id": document_bundle["document_id"],
            "source_ocr_sha256": document_bundle["source_ocr_sha256"],
            "source_bundle_sha256": source_bundle_sha256,
            "target_language": target_language,
            "translated_spans": translated_spans,
            "engine_provider": engine_provider_payload(engine),
            "model_provenance": engine_model_provenance(engine),
            "quality_scores": quality_scores_payload(
                translated_spans,
                quality_class=capability.quality_class,
            ),
            # Custody certification is review-workflow only (AEP BE001). Client/API
            # request flags must not stamp certified=true on emit paths.
            "certified": False,
            "custody_chain_head": document_bundle["custody_chain_head"],
            "artifact_manifest": {
                "artifacts": [
                    {
                        "artifact_id": "source_document_bundle",
                        "artifact_type": "document_bundle",
                        "sha256": source_bundle_sha256,
                    },
                    {
                        "artifact_id": "translation_bundle",
                        "artifact_type": "translation_bundle",
                    },
                ]
            },
            "glossary_hits": glossary_hits,
            "model_approval_refs": [
                f"instruction_set:{instruction_set.instruction_set_id}@{instruction_set.version}"
            ],
        }
        validate_payload(translation_bundle, TRANSLATION_BUNDLE_SCHEMA)
        return translation_bundle
    finally:
        engine.close()


def submit_document_bundle_job(
    document_bundle: dict[str, Any],
    *,
    target_language: str,
    provider_id: str = "passthrough",
    allow_nc_licensed: bool = False,
    certified: bool = False,
    tenant_id: str = DEFAULT_TENANT_ID,
    glossary_ids: list[str] | None = None,
    instruction_set_id: str | None = None,
    submitted_by: str | None = None,
    idempotency_key: str | None = None,
    repository: JobRepository | None = None,
    work_queue: WorkQueue | None = None,
    policy_repository: TenantPolicyRepositoryProtocol | None = None,
    glossary_repository: GlossaryRepositoryProtocol | None = None,
    instruction_repository: InstructionSetRepositoryProtocol | None = None,
) -> dict[str, Any]:
    """Submit a DocumentBundle translation job and run it synchronously locally."""

    repository = _job_repository(repository)
    work_queue = _work_queue(work_queue)
    policy_repository = _policy_repository(policy_repository)
    glossary_repository = _glossary_repository(glossary_repository)
    instruction_repository = _instruction_repository(instruction_repository)
    validate_payload(document_bundle, DOCUMENT_BUNDLE_SCHEMA)
    # Ignore client certified flag on submit (AEP BE001); review path alone may certify.
    _ = certified
    # Fail closed on stringly NC flags before enqueue (worker path trusts bool).
    allow_nc_licensed = _coerce_strict_bool(
        allow_nc_licensed, field="allow_nc_licensed"
    )
    governance = resolve_governance_snapshot(
        tenant_id=tenant_id,
        source_language=_source_language(document_bundle),
        target_language=target_language,
        glossary_ids=glossary_ids,
        instruction_set_id=instruction_set_id,
        policy_repository=policy_repository,
        glossary_repository=glossary_repository,
        instruction_repository=instruction_repository,
    )
    resolved_glossary_ids = [
        str(value["glossary_id"]) for value in governance.glossaries
    ]
    resolved_instruction_set_id = str(governance.instruction_set["instruction_set_id"])
    metadata: dict[str, Any] = {
        "persistence": _job_persistence_label(repository),
        "input_contract": DOCUMENT_BUNDLE_SCHEMA,
        "output_contract": TRANSLATION_BUNDLE_SCHEMA,
        "tenant_id": tenant_id,
        "glossary_ids": resolved_glossary_ids,
        "instruction_set_id": resolved_instruction_set_id,
        "governance_snapshot_schema": governance.schema_version,
        "governance_snapshot_sha256": governance.snapshot_sha256,
        "governance_snapshot_required": True,
    }
    if submitted_by:
        metadata["submitted_by"] = submitted_by
    if os.getenv("EDC_TRANSLATION_SEGMENT_FANOUT", "false").strip().lower() == "true":
        spans_per_segment = int(
            os.getenv("EDC_TRANSLATION_SPANS_PER_SEGMENT", "1").strip()
        )
        if spans_per_segment < 1:
            raise ValueError("EDC_TRANSLATION_SPANS_PER_SEGMENT must be positive")
        metadata["segment_fanout"] = True
        metadata["spans_per_segment"] = spans_per_segment
    work_item = TranslationWorkItem(
        document_bundle=document_bundle,
        target_language=target_language,
        provider_id=provider_id,
        allow_nc_licensed=allow_nc_licensed,
        certified=False,
        tenant_id=tenant_id,
        glossary_ids=resolved_glossary_ids,
        instruction_set_id=resolved_instruction_set_id,
        governance_snapshot=governance.to_dict(),
        metadata=metadata,
        idempotency_key=idempotency_key,
    )
    submitted = work_queue.submit(
        work_item,
        repository=repository,
        executor=_execute_translation_work_item,
        error_mapper=_translation_job_error,
    )
    # Local synchronous path completes in-process; durable queue paths leave the
    # job queued/running and finalize on worker ack/nack instead.
    _maybe_finalize_terminal_job(submitted, actor="submit")
    return submitted.status_payload()


def _job_persistence_label(repository: JobRepository) -> str:
    if isinstance(repository, FileTranslationJobRepository):
        return "local_json_file"
    if isinstance(repository, InMemoryTranslationJobRepository):
        return "process_local_in_memory"
    return repository.__class__.__name__


def submit_text_job(
    text: str,
    *,
    source_language: str,
    target_language: str,
    provider_id: str = "passthrough",
    source_name: str = "raw-text.txt",
    allow_nc_licensed: bool = False,
    certified: bool = False,
    tenant_id: str = DEFAULT_TENANT_ID,
    glossary_ids: list[str] | None = None,
    instruction_set_id: str | None = None,
    submitted_by: str | None = None,
    idempotency_key: str | None = None,
    repository: JobRepository | None = None,
    work_queue: WorkQueue | None = None,
    policy_repository: TenantPolicyRepositoryProtocol | None = None,
    glossary_repository: GlossaryRepositoryProtocol | None = None,
    instruction_repository: InstructionSetRepositoryProtocol | None = None,
) -> dict[str, Any]:
    repository = _job_repository(repository)
    language_detection = None
    effective_source_language = source_language
    if source_language.casefold() == "auto":
        language_detection = detect_language(text)
        effective_source_language = language_detection.language
    document_bundle = raw_text_to_document_bundle(
        text,
        source_language=effective_source_language,
        source_name=source_name,
        language_detection=language_detection,
    )
    return submit_document_bundle_job(
        document_bundle,
        target_language=target_language,
        provider_id=provider_id,
        allow_nc_licensed=allow_nc_licensed,
        certified=certified,
        tenant_id=tenant_id,
        glossary_ids=glossary_ids,
        instruction_set_id=instruction_set_id,
        submitted_by=submitted_by,
        idempotency_key=idempotency_key,
        repository=repository,
        work_queue=work_queue,
        policy_repository=policy_repository,
        glossary_repository=glossary_repository,
        instruction_repository=instruction_repository,
    )


def _execute_translation_work_item(work_item: TranslationWorkItem) -> dict[str, Any]:
    work_item.validate(require_governance_snapshot=True)
    return translate_document_bundle(
        work_item.document_bundle,
        target_language=work_item.target_language,
        provider_id=work_item.provider_id,
        allow_nc_licensed=work_item.allow_nc_licensed,
        certified=work_item.certified,
        tenant_id=work_item.tenant_id,
        glossary_ids=work_item.glossary_ids,
        instruction_set_id=work_item.instruction_set_id,
        governance_snapshot=work_item.governance_snapshot,
    )


def _translation_job_error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, RoutingError):
        return auto_route_error_payload(str(exc), exc.diagnostics)["error"]
    # Public job status must not embed host paths from OSError/str(exc).
    return public_job_error(
        exc,
        code=TRANSLATION_JOB_FAILED,
        generic_message=PUBLIC_TRANSLATION_JOB_FAILED_MESSAGE,
        retryable=False,
        use_structured=False,
    )


def raw_text_to_document_bundle(
    text: str,
    *,
    source_language: str,
    source_name: str = "raw-text.txt",
    language_detection: LanguageDetection | None = None,
) -> dict[str, Any]:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    document_id = f"raw-text-{digest[:16]}"
    bundle = {
        "schema_version": DOCUMENT_BUNDLE_SCHEMA,
        "document_id": document_id,
        "source_file_name": source_name,
        "source_file_sha256": digest,
        "source_ocr_sha256": digest,
        "pages": [{"page_number": 1, "text": text, "span_ids": ["span-1"]}],
        "spans": [
            {
                "span_id": "span-1",
                "page_number": 1,
                "text": text,
                "bbox": [0, 0, 0, 0],
                "bboxes": [[0, 0, 0, 0]],
                "language": source_language,
            }
        ],
        "language_metadata": _raw_text_language_metadata(
            source_language,
            language_detection=language_detection,
        ),
        "ocr_engine_metadata": {"engine_id": "raw_text_normalizer"},
        "custody_chain_head": f"raw-text:{digest}",
        "artifact_manifest": {
            "artifacts": [
                {
                    "artifact_id": "raw_text_input",
                    "artifact_type": "text",
                    "sha256": digest,
                    "mime_type": "text/plain",
                }
            ]
        },
    }
    validate_payload(bundle, DOCUMENT_BUNDLE_SCHEMA)
    return bundle


def _raw_text_language_metadata(
    source_language: str,
    *,
    language_detection: LanguageDetection | None,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "primary_language": source_language,
        "detected_languages": [source_language],
        "source": "raw_text_submission",
    }
    if language_detection is not None:
        metadata["source"] = "raw_text_auto_detection"
        metadata["detector"] = language_detection.to_dict()
    return metadata


def _job_tenant_id(job: Any) -> str:
    meta = getattr(job, "metadata", None) or {}
    if isinstance(meta, dict) and meta.get("tenant_id"):
        return str(meta["tenant_id"])
    return str(getattr(job, "tenant_id", DEFAULT_TENANT_ID) or DEFAULT_TENANT_ID)


def _require_job_tenant(job: Any, tenant_id: str | None) -> None:
    """Raise KeyError (not found) on tenant mismatch to avoid IDOR oracle."""
    if tenant_id is None:
        return
    if _job_tenant_id(job) != tenant_id:
        raise KeyError(f"translation job not found for tenant {tenant_id!r}")


def get_translation_job_status(
    job_id: str,
    *,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
) -> dict[str, Any]:
    repository = _job_repository(repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    return job.status_payload()


def get_translation_job_bundle(
    job_id: str,
    *,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
) -> dict[str, Any]:
    repository = _job_repository(repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    if job.translation_bundle is None:
        raise ValueError(f"TranslationBundle is not available for job {job_id!r}")
    validate_payload(job.translation_bundle, TRANSLATION_BUNDLE_SCHEMA)
    return job.translation_bundle


def list_translation_jobs(
    *,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
) -> list[dict[str, Any]]:
    from edc_translation.job_ops import lean_job_metadata_for_list

    repository = _job_repository(repository)
    jobs = repository.list(tenant_id=tenant_id)
    # List payloads must not rehydrate unbounded operator_actions / detail blobs
    # (DOS-JOB-CONTROL-METADATA-UNBOUNDED-LIST). Single-job GET keeps full history.
    payloads: list[dict[str, Any]] = []
    for job in jobs:
        payload = job.status_payload()
        payload["metadata"] = lean_job_metadata_for_list(payload.get("metadata"))
        payloads.append(payload)
    return payloads


def get_evidence_bundle(
    job_id: str,
    *,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
    evidence_store: EvidenceStore | None = None,
) -> dict[str, Any]:
    repository = _job_repository(repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    store = evidence_store if evidence_store is not None else DEFAULT_EVIDENCE_STORE
    try:
        return store.get(job_id)
    except KeyError:
        # Prefer durable store; fall back to derived bundle for pre-finalize jobs
        # or backends without a persisted evidence row.
        return evidence_bundle_for_job(job)


def _apply_job_metadata_update(
    repository: JobRepository,
    job_id: str,
    mutator: Any,
    *,
    fallback_prior: dict[str, Any] | None = None,
) -> Any:
    """Apply a metadata merge under the repository lock when mutator is supported.

    Falls back to a pre-image merge for repositories that only accept a plain
    metadata dict (no ``mutator`` kwarg).
    """

    updater = getattr(repository, "update_metadata", None)
    if not callable(updater):
        raise ValueError("job repository does not support metadata updates")
    try:
        return updater(job_id, mutator=mutator)
    except TypeError:
        prior = dict(fallback_prior or {})
        return updater(job_id, mutator(prior))


def set_job_priority(
    job_id: str,
    priority: int,
    *,
    actor: str,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
    scope: str = "job",
) -> dict[str, Any]:
    """Set job priority 1–100 and record an audited operator action (J2)."""

    from edc_translation.job_ops import build_priority_metadata

    repository = _job_repository(repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)

    def _mutate(prior: dict[str, Any]) -> dict[str, Any]:
        return build_priority_metadata(
            prior_metadata=prior,
            priority=priority,
            actor=actor,
            scope=scope,
        )

    # Validate against the observed snapshot before locking so bad input fails
    # closed without a partial write; mutator re-merges against the locked row.
    _mutate(dict(job.metadata or {}))
    updated = _apply_job_metadata_update(
        repository, job_id, _mutate, fallback_prior=job.metadata
    )
    return updated.status_payload()


def request_job_resume(
    job_id: str,
    *,
    actor: str,
    checkpoint: dict[str, Any] | None = None,
    reason: str | None = None,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
) -> dict[str, Any]:
    """Mark a job for resume from an optional checkpoint (J1)."""

    from edc_translation.job_ops import (
        build_resume_metadata,
        extract_checkpoint,
        normalize_checkpoint,
    )

    repository = _job_repository(repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    # Normalize client body once; when omitted, re-extract under the mutator so
    # concurrent checkpoint edits are not lost/stale.
    body_checkpoint: dict[str, Any] | None
    if checkpoint is None:
        body_checkpoint = None
    else:
        body_checkpoint = normalize_checkpoint(checkpoint)

    def _mutate(prior: dict[str, Any]) -> dict[str, Any]:
        if body_checkpoint is None:
            resolved = extract_checkpoint(prior)
        else:
            resolved = body_checkpoint
        return build_resume_metadata(
            prior_metadata=prior,
            checkpoint=resolved,
            actor=actor,
            reason=reason,
        )

    # Fail closed on invalid body/reason before lock; also surfaces poisoned
    # stored checkpoints early when body is omitted.
    preview = _mutate(dict(job.metadata or {}))
    updated = _apply_job_metadata_update(
        repository, job_id, _mutate, fallback_prior=job.metadata
    )
    payload = updated.status_payload()
    payload["resume"] = {
        "requested": True,
        "checkpoint": (updated.metadata or {}).get("checkpoint")
        or preview.get("checkpoint"),
    }
    return payload


def apply_job_correction(
    job_id: str,
    *,
    action: str,
    actor: str,
    reason: str,
    details: dict[str, Any] | None = None,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
) -> dict[str, Any]:
    """Apply a manual operator correction action (J5)."""

    from edc_translation.job_ops import build_correction_metadata

    repository = _job_repository(repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    updater = getattr(repository, "update_metadata", None)
    if not callable(updater):
        raise ValueError("job repository does not support metadata updates")

    def _mutate(prior: dict[str, Any]) -> dict[str, Any]:
        return build_correction_metadata(
            prior_metadata=prior,
            action=action,
            actor=actor,
            reason=reason,
            details=details,
        )

    # Validate correction payload before any terminal status change.
    preview = _mutate(dict(job.metadata or {}))
    if action == "force_fail":
        fail_message = str(
            (preview.get("last_correction") or {}).get("reason") or reason
        ).strip() or str(reason)
        updated = repository.mark_failed(
            job_id,
            error={
                "code": "operator_force_fail",
                "message": fail_message,
                "retryable": False,
            },
        )
        # Sticky terminal: if succeed already won, do not stamp force_fail
        # correction metadata onto a succeeded job (audit would claim an
        # operator fail that the ledger rejected).
        if updated.status != "failed":
            return updated.status_payload()
        # Merge correction onto the post-fail metadata under lock so concurrent
        # priority/resume cannot wipe last_correction with a stale pre-image.
        # Do not swallow stamp failures: a silent 200 with status=failed and
        # missing last_correction is an incomplete force_fail audit (c13 residual
        # of the c12 mutator integrity control). Propagate so the client can
        # retry; a second force_fail is sticky on status and re-attempts stamp.
        updated = _apply_job_metadata_update(
            repository, job_id, _mutate, fallback_prior=updated.metadata
        )
        return updated.status_payload()
    updated = _apply_job_metadata_update(
        repository, job_id, _mutate, fallback_prior=job.metadata
    )
    return updated.status_payload()


def get_job_consumption(
    job_id: str,
    *,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
) -> dict[str, Any]:
    """Return consumption/stats metadata for billing attribution (J6/J7)."""

    from edc_translation.job_ops import (
        coerce_attempts_for_stats,
        job_consumption_stats,
        priority_from_metadata_soft,
    )

    repository = _job_repository(repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    meta = dict(job.metadata or {})
    if isinstance(meta.get("consumption"), dict):
        return {"job_id": job_id, "consumption": meta["consumption"]}
    return {
        "job_id": job_id,
        "consumption": job_consumption_stats(
            job_id=job_id,
            tenant_id=str(meta.get("tenant_id") or tenant_id or "standalone"),
            # Soft coerce: corrupt attempts/priority must not 500 a read path.
            attempts=coerce_attempts_for_stats(meta.get("attempts")),
            provider_id=job.provider_id,
            priority=priority_from_metadata_soft(meta),
            extra={"status": job.status},
        ),
    }


def assess_job_hang(
    job_id: str,
    *,
    window_seconds: float = 300.0,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
) -> dict[str, Any]:
    """Assess whether a running job appears hung (J3)."""

    from datetime import datetime

    from edc_translation.job_ops import assess_hang

    repository = _job_repository(repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    last_raw = (job.metadata or {}).get("last_progress_at") or job.updated_at
    last_dt: datetime | None
    try:
        last_dt = datetime.fromisoformat(str(last_raw).replace("Z", "+00:00"))
    except ValueError:
        last_dt = None
    assessment = assess_hang(
        last_progress_at=last_dt,
        window_seconds=window_seconds,
    )
    return {
        "job_id": job_id,
        "status": job.status,
        "hanging": assessment.hanging,
        "reason": assessment.reason,
        "age_seconds": assessment.age_seconds,
        "window_seconds": assessment.window_seconds,
    }


def validate_custody_payload(translation_bundle: dict[str, Any]) -> dict[str, Any]:
    validate_payload(translation_bundle, TRANSLATION_BUNDLE_SCHEMA)
    return validate_translation_custody(translation_bundle)


def score_pair(
    source_text: str,
    translated_text: str,
    *,
    source_language: str = "und",
    target_language: str = "und",
) -> dict[str, object]:
    return score_translation_pair(
        source_text,
        translated_text,
        source_language=source_language,
        target_language=target_language,
    )


def get_tenant_policy(
    tenant_id: str = DEFAULT_TENANT_ID,
    *,
    repository: TenantPolicyRepositoryProtocol | None = None,
) -> dict[str, Any]:
    return _policy_repository(repository).get(tenant_id).to_dict()


def update_tenant_policy(
    tenant_id: str,
    updates: dict[str, Any],
    *,
    actor: str = "local-operator",
    reference: str | None = None,
    repository: TenantPolicyRepositoryProtocol | None = None,
) -> dict[str, Any]:
    return _policy_repository(repository).update(
        tenant_id,
        updates,
        actor=actor,
        reference=reference,
    ).to_dict()


def _glossary_from_payload(
    payload: dict[str, Any],
    *,
    tenant_id: str,
    approval_authorized: bool,
) -> Glossary:
    return Glossary(
        glossary_id=str(payload["glossary_id"]),
        name=str(payload.get("name", payload["glossary_id"])),
        source_language=str(payload["source_language"]),
        target_language=str(payload["target_language"]),
        entries={str(k): str(v) for k, v in dict(payload.get("entries", {})).items()},
        # Draft create/update surfaces (API translation:submit and CLI) cannot
        # self-approve. Approval is a separate policy-authorized append.
        # When authorized, still reject stringly "false" (bool("false") is True).
        approved=(
            _coerce_strict_bool(payload.get("approved", False), field="approved")
            if approval_authorized
            else False
        ),
        tenant_id=tenant_id,
    )


def create_glossary(
    payload: dict[str, Any],
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    actor: str = "local-operator",
    reference: str | None = None,
    repository: GlossaryRepositoryProtocol | None = None,
) -> dict[str, Any]:
    """Create-only draft glossary; fails with GlossaryAlreadyExistsError on reuse."""

    repository = _glossary_repository(repository)
    create = getattr(repository, "create", None)
    if not callable(create):
        raise TypeError(f"{type(repository).__name__} does not implement create")
    glossary = _glossary_from_payload(
        payload,
        tenant_id=tenant_id,
        approval_authorized=False,
    )
    return create(
        glossary,
        actor=actor,
        reference=reference,
    ).to_dict()


def upsert_glossary(
    payload: dict[str, Any],
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    actor: str = "local-operator",
    reference: str | None = None,
    approval_authorized: bool = False,
    repository: GlossaryRepositoryProtocol | None = None,
) -> dict[str, Any]:
    repository = _glossary_repository(repository)
    glossary = _glossary_from_payload(
        payload,
        tenant_id=tenant_id,
        approval_authorized=approval_authorized,
    )
    return repository.upsert(
        glossary,
        actor=actor,
        reference=reference,
    ).to_dict()


def set_glossary_approval(
    glossary_id: str,
    *,
    approved: bool,
    tenant_id: str = DEFAULT_TENANT_ID,
    actor: str,
    reference: str | None = None,
    expected_version: int | None = None,
    repository: GlossaryRepositoryProtocol | None = None,
) -> dict[str, Any]:
    # Atomic repository transition: never read-then-upsert outside the
    # repository lock/CAS boundary (would clobber concurrent edits).
    repository = _glossary_repository(repository)
    set_approval = getattr(repository, "set_approval", None)
    if callable(set_approval):
        return set_approval(
            glossary_id,
            approved=approved,
            tenant_id=tenant_id,
            actor=actor,
            reference=reference,
            expected_version=expected_version,
        ).to_dict()
    raise TypeError(
        f"{type(repository).__name__} does not implement atomic set_approval"
    )


def list_glossaries(
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    repository: GlossaryRepositoryProtocol | None = None,
) -> list[dict[str, Any]]:
    repository = _glossary_repository(repository)
    return [glossary.to_dict() for glossary in repository.list(tenant_id=tenant_id)]


def get_glossary(
    glossary_id: str,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    repository: GlossaryRepositoryProtocol | None = None,
) -> dict[str, Any]:
    return _glossary_repository(repository).get(
        glossary_id, tenant_id=tenant_id
    ).to_dict()


def delete_glossary(
    glossary_id: str,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    actor: str = "local-operator",
    reference: str | None = None,
    repository: GlossaryRepositoryProtocol | None = None,
) -> None:
    _glossary_repository(repository).delete(
        glossary_id,
        tenant_id=tenant_id,
        actor=actor,
        reference=reference,
    )


def list_instruction_sets(
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    repository: InstructionSetRepositoryProtocol | None = None,
) -> list[dict[str, Any]]:
    repository = _instruction_repository(repository)
    return [
        instruction.to_dict() for instruction in repository.list(tenant_id=tenant_id)
    ]


def upsert_instruction_set(
    payload: dict[str, Any],
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    actor: str = "local-operator",
    reference: str | None = None,
    repository: InstructionSetRepositoryProtocol | None = None,
) -> dict[str, Any]:
    from edc_translation.governance import _coerce_str_list

    repository = _instruction_repository(repository)
    instruction = InstructionSet(
        tenant_id=tenant_id,
        instruction_set_id=str(payload["instruction_set_id"]),
        version=str(payload["version"]),
        # Reject bare strings (list(str) character-token expansion). Same class as
        # TenantPolicy _coerce_str_list; InstructionSet path was still fail-closed
        # but stored corrupt char tokens via untyped API body.
        allowed_engine_families=_coerce_str_list(
            payload.get("allowed_engine_families", []),
            field="allowed_engine_families",
        ),
        document_classes=_coerce_str_list(
            payload.get("document_classes", []),
            field="document_classes",
        ),
        target_language_constraints=_coerce_str_list(
            payload.get("target_language_constraints", []),
            field="target_language_constraints",
        ),
        template=str(payload["template"]),
        deterministic_settings=dict(payload.get("deterministic_settings", {})),
        safety_constraints=_coerce_str_list(
            payload.get("safety_constraints", []),
            field="safety_constraints",
        ),
        approval=dict(payload.get("approval", {})),
        deprecated=_coerce_strict_bool(
            payload.get("deprecated", False), field="deprecated"
        ),
    )
    return repository.upsert(
        instruction,
        actor=actor,
        reference=reference,
    ).to_dict()


MODEL_CACHE_DIR_ENV = "EDC_TRANSLATION_MODEL_CACHE_DIR"
MODEL_VALIDATION_ROOTS_ENV = "EDC_TRANSLATION_MODEL_VALIDATION_ROOTS"


class ModelPathError(ValueError):
    """Caller-supplied model_dir failed allowlist / path-jail confinement."""


def model_validation_roots() -> list[Path]:
    """Resolved allowlist bases for model_dir validation.

    Prefer ``EDC_TRANSLATION_MODEL_VALIDATION_ROOTS`` (``os.pathsep``-separated)
    when set; otherwise fall back to ``EDC_TRANSLATION_MODEL_CACHE_DIR`` (the
    same trusted cache root used by CT2 runtime loading).
    """

    multi = os.getenv(MODEL_VALIDATION_ROOTS_ENV, "").strip()
    single = os.getenv(MODEL_CACHE_DIR_ENV, "").strip()
    raw_entries: list[str] = []
    if multi:
        raw_entries.extend(
            part.strip() for part in multi.split(os.pathsep) if part.strip()
        )
    elif single:
        raw_entries.append(single)
    roots: list[Path] = []
    for entry in raw_entries:
        try:
            roots.append(Path(entry).resolve())
        except OSError:
            continue
    return roots


def confine_model_validation_dir(model_dir: str | Path) -> Path:
    """Resolve ``model_dir`` and require it stay inside the model allowlist.

    Mirrors batch-path jail semantics and CT2 ``_trusted_runtime_artifacts``:

    - Refuse when ``model_dir`` itself is a symlink (confused-deputy escape).
    - When roots are configured: ``resolve()`` + ``is_relative_to`` each root.
    - When roots are empty and auth is protected (``EDC_AUTH_MODE`` not
      ``disabled``): fail closed — remote API/MCP must not probe arbitrary FS.
    - When roots are empty and auth is disabled: allow unrestricted paths for
      local-desktop CLI convenience (same residual class as batch BE017).
    """

    path = Path(model_dir)
    if path.is_symlink():
        raise ModelPathError("model_dir must not be a symlink")
    try:
        resolved = path.resolve()
    except OSError as exc:
        raise ModelPathError(f"invalid model_dir: {exc}") from exc

    roots = model_validation_roots()
    if not roots:
        auth = os.getenv("EDC_AUTH_MODE", "disabled").strip().lower() or "disabled"
        if auth != "disabled":
            raise ModelPathError(
                f"{MODEL_CACHE_DIR_ENV} (or {MODEL_VALIDATION_ROOTS_ENV}) must be "
                "configured to confine model_dir when auth is enabled"
            )
        return resolved

    for base in roots:
        if resolved == base or resolved.is_relative_to(base):
            return resolved
    raise ModelPathError(
        f"model_dir must be within {MODEL_CACHE_DIR_ENV} "
        f"(or {MODEL_VALIDATION_ROOTS_ENV})"
    )


def validate_model_bundle(
    model_dir: str | Path,
    *,
    model_id: str | None = None,
    enforce_supply_chain: bool = True,
    tenant_id: str = DEFAULT_TENANT_ID,
    model_registry_store: ModelRegistryStore | None = None,
) -> dict[str, Any]:
    # Transient legacy instance only for the validation/provenance logic + CT2 bundle checks.
    # Its internal dict side-effect is ignored; we persist the resulting status to the
    # configured store (InMemory or Postgres) so list/approve surfaces see durable data.
    model_registry_store = _model_registry_store(model_registry_store)
    confined = confine_model_validation_dir(model_dir)
    temp_registry = ModelRegistry()
    status = temp_registry.validate_bundle(
        confined,
        model_id=model_id,
        enforce_supply_chain=enforce_supply_chain,
        tenant_id=tenant_id,
        validation_roots=model_validation_roots() or None,
    )
    return model_registry_store.save(status).to_dict()


def list_model_statuses(
    *,
    tenant_id: str | None = DEFAULT_TENANT_ID,
    model_registry_store: ModelRegistryStore | None = None,
) -> list[dict[str, Any]]:
    model_registry_store = _model_registry_store(model_registry_store)
    return [
        status.to_dict() for status in model_registry_store.list(tenant_id=tenant_id)
    ]


def transition_model_lifecycle(
    model_id: str,
    *,
    action: str,
    actor: str,
    expected_version: int,
    reference: str,
    reason: str,
    tenant_id: str = DEFAULT_TENANT_ID,
    model_registry_store: ModelRegistryStore | None = None,
) -> dict[str, Any]:
    """Apply one explicit, attributable non-rollback lifecycle transition."""

    model_registry_store = _model_registry_store(model_registry_store)
    if action == ModelLifecycleAction.ROLLBACK.value:
        raise ValueError("rollback requires rollback_model_lifecycle")
    return model_registry_store.transition(
        tenant_id=tenant_id,
        model_id=model_id,
        action=action,
        actor=actor,
        expected_version=expected_version,
        reference=reference,
        reason=reason,
    ).to_dict()


def rollback_model_lifecycle(
    *,
    active_model_id: str,
    rollback_model_id: str,
    actor: str,
    expected_active_version: int,
    expected_rollback_version: int,
    reference: str,
    reason: str,
    tenant_id: str = DEFAULT_TENANT_ID,
    model_registry_store: ModelRegistryStore | None = None,
) -> dict[str, Any]:
    """Atomically replace a tenant's active model with an approved rollback model."""

    model_registry_store = _model_registry_store(model_registry_store)
    return model_registry_store.rollback(
        tenant_id=tenant_id,
        active_model_id=active_model_id,
        rollback_model_id=rollback_model_id,
        actor=actor,
        expected_active_version=expected_active_version,
        expected_rollback_version=expected_rollback_version,
        reference=reference,
        reason=reason,
    ).to_dict()


def list_model_lifecycle_transitions(
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    model_id: str | None = None,
    model_registry_store: ModelRegistryStore | None = None,
) -> list[dict[str, Any]]:
    """Return the tenant-scoped append-only lifecycle transition ledger."""

    model_registry_store = _model_registry_store(model_registry_store)
    return [
        transition.to_dict()
        for transition in model_registry_store.list_transitions(
            tenant_id=tenant_id,
            model_id=model_id,
        )
    ]


def _canonical_result_binding(job: TranslationJob) -> tuple[str, str]:
    """Return stable result_ref and content digest for a certifiable job."""

    if job.status != "succeeded":
        raise ValueError(
            f"certification requires a terminal succeeded job (status={job.status!r})"
        )
    if not isinstance(job.translation_bundle, dict):
        raise ValueError(
            "certification requires an existing canonical translation result"
        )
    result_ref = str(
        getattr(job, "result_ref", None)
        or job.metadata.get("result_ref")
        or f"canonical_result:{job.job_id}"
    ).strip()
    if not result_ref:
        raise ValueError("certification requires a stable result_ref")
    digest = canonical_json_sha256(job.translation_bundle)
    return result_ref, digest


def record_review_decision(
    job_id: str,
    *,
    decision: str,
    reviewer: str,
    notes: str = "",
    display_name: str | None = None,
    principal_subject: str | None = None,
    tenant_id: str | None = None,
    repository: JobRepository | None = None,
    reference: str | None = None,
    review_repository: ReviewRepositoryProtocol | None = None,
) -> dict[str, Any]:
    repository = _job_repository(repository)
    review_repository = _review_repository(review_repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    effective_tenant_id = _job_tenant_id(job)
    # BE004-A: authoritative reviewer identity is the authenticated principal.
    # Client-supplied labels are non-authoritative display_name only.
    authoritative_reviewer = (
        principal_subject.strip() if principal_subject is not None else reviewer
    )
    result_ref: str | None = None
    result_content_sha256: str | None = None
    if decision == "certified":
        # Result-bound certification: only tenant-owned terminal succeeded jobs
        # with an existing canonical result may be certified. Binding is durable.
        result_ref, result_content_sha256 = _canonical_result_binding(job)
        if principal_subject is not None:
            # Certification is a custody assertion: it must be attributable to an
            # authenticated, independent principal and may not be self-certified by
            # the job submitter. Mirrors the reviewer != submitter rule enforced in
            # custody_audit_download_acceptance_packet.py.
            submitter = str(job.metadata.get("submitted_by", "")).strip().casefold()
            certifier = principal_subject.strip().casefold()
            if not submitter:
                raise ValueError(
                    "certification requires known submitted_by "
                    "(cannot prove independence)"
                )
            if certifier and submitter == certifier:
                raise ValueError(
                    "certification reviewer must be independent of the job submitter"
                )
    review = review_repository.add(
        job_id=job_id,
        decision=decision,
        reviewer=authoritative_reviewer,
        notes=notes,
        display_name=display_name,
        tenant_id=effective_tenant_id,
        reference=reference,
        result_ref=result_ref,
        result_content_sha256=result_content_sha256,
    )
    return review.to_dict()


def list_review_decisions(
    *,
    job_id: str | None = None,
    tenant_id: str | None = None,
    review_repository: ReviewRepositoryProtocol | None = None,
    repository: JobRepository | None = None,
) -> list[dict[str, Any]]:
    repository = _job_repository(repository)
    review_repository = _review_repository(review_repository)
    # Push tenant filter to the repository when available (Postgres SQL predicate;
    # in-memory list filter). Avoids loading the full multi-tenant review ledger
    # into process memory for a single-tenant list call.
    reviews = review_repository.list(job_id=job_id, tenant_id=tenant_id)
    if tenant_id is None:
        return [review.to_dict() for review in reviews]
    # Belt-and-suspenders: also require the live job tenant matches (AEP BE002).
    allowed: list[dict[str, Any]] = []
    for review in reviews:
        try:
            job = repository.get(review.job_id)
        except KeyError:
            continue
        if _job_tenant_id(job) == tenant_id:
            allowed.append(review.to_dict())
    return allowed


def get_certification_projection(
    job_id: str,
    *,
    tenant_id: str | None = None,
    review_repository: ReviewRepositoryProtocol | None = None,
    repository: JobRepository | None = None,
) -> dict[str, Any]:
    repository = _job_repository(repository)
    review_repository = _review_repository(review_repository)
    job = repository.get(job_id)
    _require_job_tenant(job, tenant_id)
    effective_tenant_id = _job_tenant_id(job)
    decisions = review_repository.list(
        job_id=job_id,
        tenant_id=effective_tenant_id,
    )
    current_result_ref: str | None = None
    current_result_content_sha256: str | None = None
    if job.status == "succeeded" and isinstance(job.translation_bundle, dict):
        current_result_ref = str(
            getattr(job, "result_ref", None)
            or job.metadata.get("result_ref")
            or f"canonical_result:{job.job_id}"
        )
        current_result_content_sha256 = canonical_json_sha256(job.translation_bundle)
    return derive_certification_projection(
        decisions,
        job_id=job_id,
        tenant_id=effective_tenant_id,
        current_result_ref=current_result_ref,
        current_result_content_sha256=current_result_content_sha256,
    )


def live_provider_smoke(
    provider_id: str,
    *,
    source_language: str = "en",
    target_language: str = "fr",
    text: str = "Translate this sentence.",
    max_tokens: int = 64,
) -> dict[str, Any]:
    return smoke_provider(
        provider_id,
        source_language=source_language,
        target_language=target_language,
        text=text,
        max_tokens=max_tokens,
    )


def local_model_ranking(
    *,
    source_language: str = "en",
    target_language: str = "fr",
    text: str = "Translate this sentence.",
    max_tokens: int = 64,
    max_models: int = 4,
) -> list[dict[str, Any]]:
    return rank_local_models(
        source_language=source_language,
        target_language=target_language,
        text=text,
        max_tokens=max_tokens,
        max_models=max_models,
    )


def local_runtime_readiness(
    *,
    provider_id: str = "local_openai_compat",
) -> dict[str, Any]:
    return llm_local_runtime_readiness(provider_id=provider_id)


def env_discovery_root_allowed(root: str | Path) -> bool:
    """Return True when ``root`` is within the shared env-discovery allowlist.

    Allowlist is ``EDC_TRANSLATION_ENV_DISCOVERY_ROOTS`` (``os.pathsep``-separated
    resolved base directories). When unset/empty the allowlist is empty and
    discovery is fail-closed (deny) for HTTP, MCP, CLI, and client (MCP env-A).
    """

    raw = os.getenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", "").strip()
    if not raw:
        return False
    try:
        candidate = Path(root).resolve()
    except OSError:
        return False
    for entry in raw.split(os.pathsep):
        entry = entry.strip()
        if not entry:
            continue
        try:
            base = Path(entry).resolve()
        except OSError:
            continue
        if candidate == base or candidate.is_relative_to(base):
            return True
    return False


def discover_env_contracts(
    *,
    root: str | Path = "D:/GITHUB",
) -> list[dict[str, Any]]:
    if not env_discovery_root_allowed(root):
        return []
    return discover_env_variable_names(root=root)


def bhs_evidence_status(
    *,
    live_smoke_results: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return bhs_lane_status(live_smoke_results=live_smoke_results)


def submit_text_file_batch_job(
    *,
    source_path: str | Path,
    output_dir: str | Path,
    source_language: str,
    target_language: str,
    provider_id: str = "deterministic_ci",
    input_encoding: str = "auto",
    output_encoding: str = "utf-8",
    recursive: bool = True,
    file_extensions: list[str] | None = None,
    allow_nc_licensed: bool = False,
    certified: bool = False,
    tenant_id: str = DEFAULT_TENANT_ID,
    glossary_ids: list[str] | None = None,
    instruction_set_id: str | None = None,
    write_translation_bundles: bool = True,
    write_manifest: bool = True,
    continue_on_error: bool = True,
    batch_root: str | Path | None = None,
    run_async: bool = True,
    repository: TextFileBatchRepository = DEFAULT_TEXT_FILE_BATCH_REPOSITORY,
) -> dict[str, Any]:
    return submit_text_file_batch_job_to_repository(
        source_path=source_path,
        output_dir=output_dir,
        source_language=source_language,
        target_language=target_language,
        provider_id=provider_id,
        input_encoding=input_encoding,
        output_encoding=output_encoding,
        recursive=recursive,
        file_extensions=file_extensions,
        allow_nc_licensed=allow_nc_licensed,
        certified=certified,
        tenant_id=tenant_id,
        glossary_ids=glossary_ids,
        instruction_set_id=instruction_set_id,
        write_translation_bundles=write_translation_bundles,
        write_manifest=write_manifest,
        continue_on_error=continue_on_error,
        batch_root=batch_root,
        repository=repository,
        run_async=run_async,
    )


def _batch_tenant_id(job: Any) -> str:
    settings = getattr(job, "settings", None) or {}
    if isinstance(settings, dict) and settings.get("tenant_id"):
        return str(settings["tenant_id"])
    return DEFAULT_TENANT_ID


def _require_batch_tenant(job: Any, tenant_id: str | None) -> None:
    if tenant_id is None:
        return
    if _batch_tenant_id(job) != tenant_id:
        raise KeyError(f"text file batch job not found for tenant {tenant_id!r}")


def get_text_file_batch_status(
    job_id: str,
    *,
    tenant_id: str | None = None,
    repository: TextFileBatchRepository = DEFAULT_TEXT_FILE_BATCH_REPOSITORY,
) -> dict[str, Any]:
    job = repository.get(job_id)
    _require_batch_tenant(job, tenant_id)
    return job.status_payload()


def list_text_file_batch_jobs(
    *,
    tenant_id: str | None = None,
    repository: TextFileBatchRepository = DEFAULT_TEXT_FILE_BATCH_REPOSITORY,
) -> list[dict[str, Any]]:
    jobs = repository.list()
    if tenant_id is not None:
        jobs = [job for job in jobs if _batch_tenant_id(job) == tenant_id]
    return [job.status_payload() for job in jobs]


def get_text_file_batch_logs(
    job_id: str,
    *,
    offset: int = 0,
    tenant_id: str | None = None,
    repository: TextFileBatchRepository = DEFAULT_TEXT_FILE_BATCH_REPOSITORY,
) -> dict[str, Any]:
    job = repository.get(job_id)
    _require_batch_tenant(job, tenant_id)
    logs = job.logs
    start = max(0, offset)
    return {
        "job_id": job_id,
        "offset": start,
        "next_offset": len(logs),
        "logs": logs[start:],
    }


def get_text_file_batch_log_text(
    job_id: str,
    *,
    tenant_id: str | None = None,
    repository: TextFileBatchRepository = DEFAULT_TEXT_FILE_BATCH_REPOSITORY,
) -> str:
    job = repository.get(job_id)
    _require_batch_tenant(job, tenant_id)
    return format_batch_log(job)


def save_text_file_batch_log(
    job_id: str,
    *,
    log_path: str | Path | None = None,
    tenant_id: str | None = None,
    repository: TextFileBatchRepository = DEFAULT_TEXT_FILE_BATCH_REPOSITORY,
) -> dict[str, Any]:
    job = repository.get(job_id)
    _require_batch_tenant(job, tenant_id)
    path = save_batch_log(job, log_path=log_path)
    return {"job_id": job_id, "log_path": path}


def get_text_file_batch_outputs(
    job_id: str,
    *,
    tenant_id: str | None = None,
    repository: TextFileBatchRepository = DEFAULT_TEXT_FILE_BATCH_REPOSITORY,
) -> dict[str, Any]:
    job = repository.get(job_id)
    _require_batch_tenant(job, tenant_id)
    return {
        "job_id": job_id,
        "files": job.files,
        "manifest_path": job.manifest_path,
    }


def list_engine_providers(
    *,
    include_routing_diagnostics: bool = False,
    source_language: str = "und",
    target_language: str = "und",
    allow_nc_licensed: bool = False,
) -> list[dict[str, Any]]:
    providers = [
        engine_list_entry(engine_cls()) for _engine_id, engine_cls in iter_engines()
    ]
    if include_routing_diagnostics:
        diagnostics = engine_routing_diagnostics(
            source_language=source_language,
            target_language=target_language,
            allow_nc_licensed=allow_nc_licensed,
        )
        candidates = cast("list[dict[str, Any]]", diagnostics["candidates"])
        candidates_by_id = {candidate["id"]: candidate for candidate in candidates}
        for provider in providers:
            provider["auto_routing"] = candidates_by_id.get(
                provider["id"],
                {
                    "id": provider["id"],
                    "eligible": False,
                    "selected": False,
                    "reason": "not an auto-routing candidate",
                },
            )
    return providers


def engine_routing_diagnostics(
    *,
    source_language: str,
    target_language: str,
    allow_nc_licensed: bool = False,
) -> dict[str, object]:
    request = TranslationRequest(
        src_lang=source_language,
        tgt_lang=target_language,
        tenant_id="standalone",
    )
    return diagnose_auto_route(
        request,
        policy=EngineRoutingPolicy(allow_nc_licensed=allow_nc_licensed),
    )


def _resolve_glossaries(
    glossary_ids: list[str],
    repository: GlossaryRepositoryProtocol,
    *,
    tenant_id: str,
    source_language: str,
    target_language: str,
) -> list[Glossary]:
    glossaries: list[Glossary] = []
    for glossary_id in glossary_ids:
        try:
            glossary = repository.get(glossary_id, tenant_id=tenant_id)
        except KeyError as exc:
            raise ValueError(
                f"glossary {glossary_id!r} not found for tenant {tenant_id!r}"
            ) from exc
        if not bool(getattr(glossary, "approved", False)):
            raise ValueError(
                f"glossary {glossary_id!r} is not approved for tenant {tenant_id!r}"
            )
        if bool(getattr(glossary, "deleted", False)):
            raise ValueError(f"glossary {glossary_id!r} is deleted")
        if (
            glossary.source_language == source_language
            and glossary.target_language == target_language
        ):
            glossaries.append(glossary)
    return glossaries


def _apply_glossary_hits(
    translated_spans: list[dict[str, Any]],
    glossaries: list[Glossary],
) -> list[str]:
    all_hits: list[str] = []
    for span in translated_spans:
        hits = find_glossary_hits(str(span["source_text"]), glossaries)
        span["glossary_hits"] = hits
        all_hits.extend(hits)
    return sorted(set(all_hits))


def _validate_policy_allows_engine(
    engine: Any,
    policy: dict[str, Any],
    instruction_set: InstructionSet,
    *,
    allow_nc_licensed: bool = False,
) -> None:
    provider = engine_provider_payload(engine)
    family = provider["family"]
    if family in policy["blocked_provider_families"]:
        raise ValueError(f"provider family blocked by tenant policy: {family}")
    if family not in policy["allowed_provider_families"]:
        raise ValueError(f"provider family not allowed by tenant policy: {family}")
    if family not in instruction_set.allowed_engine_families:
        raise ValueError(
            "provider family not allowed by instruction set "
            f"{instruction_set.instruction_set_id}: {family}"
        )
    # Central post-resolution gate: alternate/direct paths cannot bypass NC policy.
    enforce_nc_license_policy(
        str(provider["id"]),
        policy=EngineRoutingPolicy(allow_nc_licensed=allow_nc_licensed),
        capability=engine.capability,
    )


def _source_language(document_bundle: dict[str, Any]) -> str:
    metadata = document_bundle.get("language_metadata", {})
    if metadata.get("primary_language"):
        return str(metadata["primary_language"])
    for span in document_bundle.get("spans", []):
        if span.get("language"):
            return str(span["language"])
    return "und"


def _source_spans_for_engine(document_bundle: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "span_id": span["span_id"],
            "page_number": span["page_number"],
            "text": span["text"],
            "bbox": span["bbox"],
            "bboxes": span.get("bboxes", [span["bbox"]]),
            "language": span.get("language"),
        }
        for span in document_bundle["spans"]
    ]


def _translated_spans(
    translated: list[SpanTranslation],
    source_spans: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    source_by_id = {span["span_id"]: span for span in source_spans}
    out: list[dict[str, Any]] = []
    for index, span_model in enumerate(translated):
        source = source_by_id.get(span_model.span_id, source_spans[index])
        out.append(
            {
                "span_id": span_model.span_id,
                "page_number": int(source["page_number"]),
                "source_text": span_model.source_text,
                "translated_text": span_model.target_text,
                "source_bbox": span_model.source_bbox,
                "source_bboxes": span_model.source_bboxes,
                "source_language": span_model.source_language,
                "target_language": span_model.target_language,
                "confidence": span_model.confidence,
                "quality_score": span_model.quality_score,
                "engine_id": span_model.engine_id,
                "glossary_hits": span_model.glossary_hits,
            }
        )
    return out
