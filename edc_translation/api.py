"""FastAPI surface for EDC_TRANSLATION."""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from queue import Empty, Queue
from threading import BoundedSemaphore, Thread
from time import monotonic
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.openapi.utils import get_openapi
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from edc_translation.auth import (
    AuthError,
    Principal,
    create_session_jwt,
    require_deployment_auth_policy,
)
from edc_translation.auth_middleware import (
    PUBLIC_PATHS,
    SESSION_COOKIE_NAME,
    SESSION_BOOTSTRAP_PATHS,
    PrincipalAuthMiddleware,
    bind_request_tenant,
    current_principal,
    principal_from_presented_token,
    require_route_scope,
    resolve_allow_nc_licensed,
)
from edc_translation.errors import structured_error
from edc_translation.request_limits import (
    RequestLimitMiddleware,
    SessionLoginLimiter,
    positive_int_from_env,
)
from edc_translation.browser_security import (
    BrowserSecurityMiddleware,
    browser_security_configuration_status,
    csrf_token_for_session,
    secured_html_response,
)
from edc_translation.dependency_readiness import (
    KAFKA_TIMEOUT_SECONDS,
    POSTGRES_TIMEOUT_SECONDS,
    probe_identity_configuration,
    probe_kafka,
    probe_postgres,
)
from edc_translation.deployment_policy import (
    LOCAL_DEPLOYMENT_ENVIRONMENTS,
    governance_runtime_contract,
    text_file_batch_runtime_contract,
    text_file_batch_unavailable_detail,
)
from edc_translation.governance import (
    GlossaryAlreadyExistsError,
    GlossaryVersionConflictError,
)
from edc_translation.errors import (
    auto_route_error_payload,
    auto_route_unavailable_message,
)
from edc_translation.language_catalog import language_catalog_payload
from edc_translation.jobs import IdempotencyConflictError
from edc_translation.model_registry import (
    ModelLifecycleConflict,
    ModelLifecycleError,
)
from edc_translation.observability import (
    CORRELATION_HEADER,
    HTTP_DURATION,
    HTTP_REQUESTS,
    METRICS,
    bind_context,
    configure_json_logging,
    metrics_server_from_env,
    route_template,
)
from edc_translation.readiness import model_runtime_probes
from edc_translation.hardware_profiles import (
    list_modular_profiles,
    probe_host_inventory,
    recommend_profile,
)
from edc_translation.multi_machine_scale_controller import ScalePolicy
from edc_translation.review import ReviewDecisionKind
from edc_translation.routing import RoutingError
from edc_translation.service import (
    ModelPathError,
    bhs_evidence_status,
    create_glossary,
    delete_glossary,
    discover_env_contracts,
    env_discovery_root_allowed,
    engine_routing_diagnostics,
    get_certification_projection,
    get_evidence_bundle,
    get_glossary,
    get_tenant_policy,
    get_text_file_batch_logs,
    get_text_file_batch_log_text,
    get_text_file_batch_outputs,
    get_text_file_batch_status,
    get_translation_job_bundle,
    get_translation_job_status,
    list_glossaries,
    list_engine_providers,
    list_instruction_sets,
    list_model_lifecycle_transitions,
    list_model_statuses,
    list_review_decisions,
    list_text_file_batch_jobs,
    list_translation_jobs,
    live_provider_smoke,
    local_model_ranking,
    record_review_decision,
    rollback_model_lifecycle,
    score_pair,
    save_text_file_batch_log,
    set_glossary_approval,
    submit_document_bundle_job,
    submit_text_file_batch_job,
    submit_text_job,
    translate_document_bundle,
    transition_model_lifecycle,
    update_tenant_policy,
    upsert_glossary,
    upsert_instruction_set,
    validate_custody_payload,
    validate_model_bundle,
)
from edc_translation.version import VERSION

configure_json_logging()

IdempotencyKey = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=256),
]


def _run_lifespan_cleanup(
    steps: tuple[tuple[str, Callable[[], None]], ...],
) -> None:
    """Run every shutdown step without masking an active application error."""

    active_error = sys.exception()
    failures: list[tuple[str, Exception]] = []
    for label, cleanup in steps:
        try:
            cleanup()
        except Exception as cleanup_error:
            cleanup_error.add_note(f"API lifespan cleanup step {label!r} failed.")
            failures.append((label, cleanup_error))

    if not failures:
        return
    if active_error is not None:
        for label, failure in failures:
            active_error.add_note(
                "API lifespan cleanup also failed during "
                f"{label!r}: {type(failure).__name__}: {failure}"
            )
        return
    if len(failures) == 1:
        raise failures[0][1]
    raise ExceptionGroup(
        "multiple API lifespan cleanup steps failed",
        [failure for _label, failure in failures],
    )


@asynccontextmanager
async def _app_lifespan(application: FastAPI):
    from edc_translation.postgres_runtime import (
        close_process_postgres_runtime,
        start_process_postgres_runtime_if_configured,
    )

    server = metrics_server_from_env()
    postgres_runtime = None
    try:
        postgres_runtime = start_process_postgres_runtime_if_configured()
        if server is not None:
            server.start()
        application.state.metrics_server = server
        application.state.postgres_runtime = postgres_runtime
        yield
    finally:
        steps: list[tuple[str, Callable[[], None]]] = []
        if server is not None:
            steps.append(("metrics.close", server.close))
        steps.append(("postgres.close", close_process_postgres_runtime))
        _run_lifespan_cleanup(tuple(steps))


app = FastAPI(
    title="EDC_TRANSLATION",
    version=VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=_app_lifespan,
)
# Starlette runs last-added middleware first (outermost). Desired request order:
# BrowserSecurity → RequestLimit (body/concurrency) → PrincipalAuth → routes.
# Auth must not run before concurrency/body gates (CPU DoS on failed Bearer).
app.add_middleware(PrincipalAuthMiddleware)
app.add_middleware(RequestLimitMiddleware)
app.add_middleware(BrowserSecurityMiddleware)

POSTGRES_READINESS_TIMEOUT_SECONDS = POSTGRES_TIMEOUT_SECONDS
KAFKA_READINESS_TIMEOUT_SECONDS = KAFKA_TIMEOUT_SECONDS
READINESS_AGGREGATE_BUDGET_SECONDS = 4.0
_READINESS_PROBE_SLOTS = BoundedSemaphore(value=4)

SENSITIVE_BROWSER_PATHS = frozenset(
    {
        "/admin/login",
        "/api/v1/translation/admin",
        "/api/v1/translation/session",
    }
)


# SessionLoginLimiter is imported from request_limits and re-exported via this
# module for mcp_http / tests that historically imported it from api.
# Session bootstrap / credential verify flood guard (env-tunable).
SESSION_LOGIN_RATE_PER_SOURCE = positive_int_from_env(
    "EDC_SESSION_LOGIN_RATE_PER_SOURCE", 5
)
SESSION_LOGIN_RATE_GLOBAL = positive_int_from_env("EDC_SESSION_LOGIN_RATE_GLOBAL", 20)
SESSION_LOGIN_RATE_CONCURRENT = positive_int_from_env(
    "EDC_SESSION_LOGIN_RATE_CONCURRENT", 2
)
SESSION_LOGIN_RATE_WINDOW_SECONDS = positive_int_from_env(
    "EDC_SESSION_LOGIN_RATE_WINDOW_SECONDS", 60
)
_SESSION_LOGIN_LIMITER = SessionLoginLimiter(
    per_source=SESSION_LOGIN_RATE_PER_SOURCE,
    global_attempts=SESSION_LOGIN_RATE_GLOBAL,
    concurrent=SESSION_LOGIN_RATE_CONCURRENT,
    window_seconds=float(SESSION_LOGIN_RATE_WINDOW_SECONDS),
)

# Per-principal submit attempt bounds aligned with MCP tool attempt limiter
# (mcp_http._MCP_ATTEMPT_LIMITER). Bounds authenticated flood on jobs/bundles.
# Operator-tunable via env (defaults preserve prior hard-coded laptop posture).
# Bulk ingest / farm gateways may raise these; 100k-doc runs should still prefer
# batch/queue enqueue rather than hot-looping HTTP submits.
SUBMIT_RATE_PER_SOURCE = positive_int_from_env(
    "EDC_TRANSLATION_SUBMIT_RATE_PER_SOURCE", 60
)
SUBMIT_RATE_GLOBAL = positive_int_from_env("EDC_TRANSLATION_SUBMIT_RATE_GLOBAL", 240)
SUBMIT_RATE_CONCURRENT = positive_int_from_env(
    "EDC_TRANSLATION_SUBMIT_RATE_CONCURRENT", 32
)
SUBMIT_RATE_WINDOW_SECONDS = positive_int_from_env(
    "EDC_TRANSLATION_SUBMIT_RATE_WINDOW_SECONDS", 60
)
_SUBMIT_RATE_LIMITER = SessionLoginLimiter(
    per_source=SUBMIT_RATE_PER_SOURCE,
    global_attempts=SUBMIT_RATE_GLOBAL,
    concurrent=SUBMIT_RATE_CONCURRENT,
    window_seconds=float(SUBMIT_RATE_WINDOW_SECONDS),
)


def _submit_rate_source(principal: Principal) -> str:
    """Stable key: tenant + token id when present, else subject."""

    return f"{principal.tenant_id}:{principal.token_id or principal.subject}"


@contextmanager
def _submit_rate_limit(principal: Principal):
    """Acquire per-principal submit rate/concurrency slot; release on exit."""

    source = _submit_rate_source(principal)
    if not _SUBMIT_RATE_LIMITER.try_acquire(source):
        raise HTTPException(
            status_code=429,
            detail={
                "code": "submit_rate_limited",
                "message": (
                    "Translation submit rate limit exceeded. Retry after "
                    f"{SUBMIT_RATE_WINDOW_SECONDS} seconds."
                ),
            },
            headers={"Retry-After": str(SUBMIT_RATE_WINDOW_SECONDS)},
        )
    try:
        yield
    finally:
        _SUBMIT_RATE_LIMITER.release()


@app.middleware("http")
async def observe_http_requests(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    correlation = bind_context(correlation=request.headers.get(CORRELATION_HEADER))
    started = monotonic()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers[CORRELATION_HEADER] = correlation
        return response
    finally:
        method = (
            request.method
            if request.method in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
            else "OTHER"
        )
        route = route_template(request.scope)
        status_class = f"{status // 100}xx" if 200 <= status <= 599 else "5xx"
        METRICS.add(
            HTTP_REQUESTS,
            service="api",
            method=method,
            route=route,
            status_class=status_class,
        )
        METRICS.add(
            HTTP_DURATION,
            monotonic() - started,
            service="api",
            method=method,
            route=route,
        )


@app.middleware("http")
async def no_store_sensitive_browser_responses(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    response = await call_next(request)
    if request.url.path in SENSITIVE_BROWSER_PATHS:
        response.headers["Cache-Control"] = "no-store"
    return response


def _auth_mode() -> str:
    return os.getenv("EDC_AUTH_MODE", "disabled").strip().lower() or "disabled"


def _require_local_text_file_batch() -> None:
    """Reject process-local batch access before path/thread/file operations."""

    detail = text_file_batch_unavailable_detail()
    if detail is not None:
        raise HTTPException(status_code=503, detail=detail)


def _confine_batch_path(value: str, *, field: str) -> str:
    """Confine a caller-supplied filesystem path to an allowed base.

    Returns the **resolved** path string so callers can pin it into job settings
    and defeat rename/symlink rebind TOCTOU between submit and worker open.

    Symlink leaf and intermediate components are refused before resolve so a
    plant-at-submit symlink under the shared jail cannot pin writes/reads into
    a co-tenant sibling tree still inside ``EDC_TRANSLATION_BATCH_ROOT``.

    Confinement is opt-in: when ``EDC_TRANSLATION_BATCH_ROOT`` is unset and auth
    is in the default ``disabled`` (local-desktop) mode, paths are accepted as-is
    (still nofollow-resolved) so existing local behavior is preserved. When the
    var is set, or when auth is in any protected (non-disabled) mode, the path
    must resolve inside the configured base; otherwise a 400 is raised. In
    protected mode without a configured base the request fails closed.
    """

    from edc_translation.text_batch import _resolve_batch_path_nofollow

    base = os.getenv("EDC_TRANSLATION_BATCH_ROOT", "").strip()
    try:
        candidate = _resolve_batch_path_nofollow(value, label=f"batch {field}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"invalid batch {field}") from exc
    if not base:
        if _auth_mode() == "disabled":
            return str(candidate)
        raise HTTPException(
            status_code=400,
            detail=(
                "EDC_TRANSLATION_BATCH_ROOT must be configured to confine batch "
                f"{field} when auth is enabled"
            ),
        )
    try:
        base_resolved = _resolve_batch_path_nofollow(base, label="BATCH_ROOT")
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"invalid EDC_TRANSLATION_BATCH_ROOT: {exc}",
        ) from exc
    if not candidate.is_relative_to(base_resolved):
        raise HTTPException(
            status_code=400,
            detail=f"batch {field} must be within EDC_TRANSLATION_BATCH_ROOT",
        )
    return str(candidate)


# OpenAPI description for glossary_ids: omit/null applies tenant policy
# defaults; explicit [] means no glossaries (API-GLOSSARY-IDS-DEFAULT-SKIPS-POLICY).
_GLOSSARY_IDS_DESCRIPTION = (
    "Glossary ids to apply. Omit or null to use tenant policy.glossary_ids; "
    "send [] to apply no glossaries (does not fall back to policy defaults)."
)


class TranslateBundleRequest(BaseModel):
    document_bundle: dict[str, Any]
    target_language: str = Field(min_length=1)
    provider_id: str = "passthrough"
    allow_nc_licensed: bool = False
    certified: bool = False
    tenant_id: str = "standalone"
    # None (omit) → service applies tenant policy.glossary_ids; [] → no glossaries.
    # default_factory=list previously made omit indistinguishable from explicit []
    # and silently skipped policy defaults (API-GLOSSARY-IDS-DEFAULT-SKIPS-POLICY).
    glossary_ids: list[str] | None = Field(
        default=None, description=_GLOSSARY_IDS_DESCRIPTION
    )
    instruction_set_id: str | None = None
    idempotency_key: IdempotencyKey | None = Field(default=None, repr=False)


class TranslateTextRequest(BaseModel):
    text: str = Field(min_length=1)
    source_language: str = Field("auto", min_length=1)
    target_language: str = Field(min_length=1)
    source_name: str = "raw-text.txt"
    provider_id: str = "passthrough"
    allow_nc_licensed: bool = False
    certified: bool = False
    tenant_id: str = "standalone"
    glossary_ids: list[str] | None = Field(
        default=None, description=_GLOSSARY_IDS_DESCRIPTION
    )
    instruction_set_id: str | None = None
    idempotency_key: IdempotencyKey | None = Field(default=None, repr=False)


class ScorePairRequest(BaseModel):
    source_text: str
    translated_text: str
    source_language: str = "auto"
    target_language: str = "und"


class ReviewRequest(BaseModel):
    decision: ReviewDecisionKind
    # BE004-A: authoritative reviewer is principal.subject. Client fields are
    # non-authoritative labels only (display_name preferred; reviewer accepted
    # as a legacy alias for display_name).
    display_name: str | None = None
    reviewer: str | None = None
    notes: str = ""


class LiveSmokeRequest(BaseModel):
    # Reject bool/float coercion (True→1, 1.5→1) for token caps (residual closeout).
    model_config = ConfigDict(strict=True)

    provider_id: str = "local_openai_compat"
    source_language: str = "auto"
    target_language: str = "fr"
    text: str = "Translate this sentence."
    max_tokens: int = Field(default=64, ge=1, le=4096)


class ModelLifecycleRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    action: Literal["approve", "activate", "revoke", "reactivate"]
    expected_version: int = Field(ge=0)
    reference: str = Field(min_length=1, max_length=2048)
    reason: str = Field(min_length=1, max_length=4096)


class GlossaryApprovalRequest(BaseModel):
    """Optional CAS body for glossary approve/revoke.

    Existing clients may omit the body entirely. When ``expected_version`` is
    supplied, a stale head maps to HTTP 409.
    """

    model_config = ConfigDict(strict=True)

    expected_version: int | None = Field(default=None, ge=0)


# Stripped non-empty identifiers / language tags for glossary write requests.
_GlossaryId = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=256),
]
_GlossaryLanguage = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
]
_GlossaryName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=512),
]


class GlossaryWriteRequest(BaseModel):
    """Typed POST body for create-only and privileged glossary upsert.

    ``name`` may be omitted and then defaults to the validated ``glossary_id``.
    A supplied ``name`` must itself be stripped and non-empty. ``approved`` may
    be present for client compatibility but never self-approves on this path;
    approval remains a separate policy-authorized endpoint.
    """

    glossary_id: _GlossaryId
    source_language: _GlossaryLanguage
    target_language: _GlossaryLanguage
    name: _GlossaryName | None = None
    entries: dict[str, str] = Field(default_factory=dict)
    approved: bool = False

    def to_payload(self) -> dict[str, Any]:
        """Convert to the service-layer glossary payload.

        The persisted ``name`` is always non-empty: either the validated client
        name or the validated ``glossary_id`` when name is omitted.
        """

        return {
            "glossary_id": self.glossary_id,
            "name": self.glossary_id if self.name is None else self.name,
            "source_language": self.source_language,
            "target_language": self.target_language,
            "entries": dict(self.entries),
            "approved": self.approved,
        }


class ModelRollbackRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    active_model_id: str = Field(min_length=1, max_length=512)
    rollback_model_id: str = Field(min_length=1, max_length=512)
    expected_active_version: int = Field(ge=0)
    expected_rollback_version: int = Field(ge=0)
    reference: str = Field(min_length=1, max_length=2048)
    reason: str = Field(min_length=1, max_length=4096)


class TextFileBatchRequest(BaseModel):
    source_path: str = Field(min_length=1)
    output_dir: str = Field(min_length=1)
    source_language: str = Field("auto", min_length=1)
    target_language: str = Field(min_length=1)
    provider_id: str = "deterministic_ci"
    input_encoding: str = "auto"
    output_encoding: str = "utf-8"
    recursive: bool = True
    file_extensions: list[str] = Field(default_factory=lambda: [".txt"])
    allow_nc_licensed: bool = False
    certified: bool = False
    tenant_id: str = "standalone"
    glossary_ids: list[str] | None = Field(
        default=None, description=_GLOSSARY_IDS_DESCRIPTION
    )
    instruction_set_id: str | None = None
    write_translation_bundles: bool = True
    write_manifest: bool = True
    continue_on_error: bool = True


class TextFileBatchLogSaveRequest(BaseModel):
    log_path: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "edc_translation"}


def production_readiness_endpoint_contract() -> dict[str, Any]:
    """Return the local readiness contract without probing external systems."""

    dependency_categories = [
        {
            "id": "database",
            "configured_by": [
                "EDC_TRANSLATION_QUEUE_BACKEND",
                "EDC_TRANSLATION_POSTGRES_DSN",
            ],
            "fail_closed_expected": True,
            "current_local_coverage": (
                "evaluate_readyz_dependencies probes configured Postgres "
                "(DSN / postgres queue or job backend) and fails closed when "
                "unreachable; unconfigured local defaults stay ready."
            ),
            "remaining_blocker": (
                "Approved production/staging evidence of database probe failure "
                "and recovery is still required outside local unit coverage."
            ),
        },
        {
            "id": "kafka",
            "configured_by": [
                "EDC_TRANSLATION_QUEUE_BACKEND",
                "EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS",
            ],
            "fail_closed_expected": True,
            "current_local_coverage": (
                "evaluate_readyz_dependencies probes configured Kafka bootstrap "
                "when queue backend or bootstrap servers are set, and fails "
                "closed on probe failure."
            ),
            "remaining_blocker": (
                "Approved production/staging evidence of Kafka bootstrap/topic "
                "probe failure and recovery is still required."
            ),
        },
        {
            "id": "auth",
            "configured_by": [
                "EDC_AUTH_MODE",
                "EDC_TRANSLATION_AUTH_STORE_BACKEND",
                "EDC_JWT_SECRET",
                "EDC_STATIC_API_TOKEN_HASH",
                "EDC_TOKEN_AUDIT_STORE_PATH",
                "EDC_BROWSER_TRUSTED_ORIGINS",
                "EDC_DEPLOYMENT_ENV",
            ],
            "fail_closed_expected": True,
            "current_local_coverage": (
                "evaluate_readyz_dependencies probes auth configuration when "
                "EDC_AUTH_MODE is enabled (JWT/static secrets, postgres auth "
                "store DSN); protected API routes require principals and scopes."
            ),
            "remaining_blocker": (
                "Approved production auth-provider, token-store, and audit-store "
                "operator evidence is still required outside local probes."
            ),
        },
        {
            "id": "model_cache",
            "configured_by": [
                "TRANSLATION_CT2_MODEL_DIR",
                "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
                "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
                "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
            ],
            "fail_closed_expected": True,
            "current_local_coverage": (
                "/readyz verifies configured cache and CT2 model directories "
                "and fails closed when a configured runtime path is unavailable."
            ),
            "remaining_blocker": (
                "Path checks do not prove model load, translation quality, "
                "provenance approval, or production runtime evidence."
            ),
        },
        {
            "id": "gpu_runtime",
            "configured_by": [
                "EDC_TRANSLATION_GPU_REQUIRED",
                "CUDA_VISIBLE_DEVICES",
            ],
            "fail_closed_expected": True,
            "current_local_coverage": (
                "/readyz runs a bounded nvidia-smi probe when CUDA or an explicit "
                "GPU requirement is configured; environment variables alone do "
                "not count as GPU evidence."
            ),
            "remaining_blocker": (
                "GPU discovery does not prove configured model load or non-mock "
                "inference success."
            ),
        },
        {
            "id": "live_provider",
            "configured_by": [
                "EDC_TRANSLATION_LIVE_SMOKE",
                "EDC_TRANSLATION_LOCAL_LLM_BASE_URL",
                "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS",
                "EDC_TRANSLATION_LOCAL_LLM_API_KEY",
                "OPENROUTER_API_KEY",
                "TRANSLATION_TSA_URL",
            ],
            "fail_closed_expected": True,
            "current_local_coverage": (
                "/readyz checks the model-list endpoint only when the local "
                "OpenAI-compatible provider is configured and explicitly "
                "enabled. External providers are not called by readiness."
            ),
            "remaining_blocker": (
                "Approved staging or production smoke evidence is required before "
                "claiming live provider readiness."
            ),
        },
    ]
    return {
        "contract_version": "phase19-readiness-v1",
        "production_evidence": False,
        "claim_boundary": (
            "Local structured endpoint evidence only; this is not production, "
            "live, or BHS 100 readiness proof."
        ),
        "routes": [
            {
                "path": "/health",
                "method": "GET",
                "purpose": "Liveness/identity check.",
                "public": True,
                "fail_closed_for_dependencies": False,
            },
            {
                "path": "/healthz",
                "method": "GET",
                "purpose": "Liveness alias for /health.",
                "public": True,
                "fail_closed_for_dependencies": False,
            },
            {
                "path": "/readyz",
                "method": "GET",
                "purpose": (
                    "Readiness with fail-closed probes when Postgres/Kafka/auth "
                    "backends are configured; local unconfigured deps stay ready."
                ),
                "public": True,
                "fail_closed_for_dependencies": True,
            },
            {
                "path": "/api/v1/translation/readiness/auto-route",
                "method": "GET",
                "purpose": "Protected auto-routing readiness for a language pair.",
                "public": False,
                "fail_closed_for_dependencies": True,
            },
        ],
        "dependency_categories": dependency_categories,
        "fail_closed_expectation": (
            "Production readiness must fail closed when any configured required "
            "dependency is unavailable, invalid, or unapproved."
        ),
        "current_local_coverage": {
            "endpoint_metadata_declared": True,
            "health_routes_public": True,
            "protected_translation_routes_require_scope": True,
            "auto_route_readiness_can_return_503": True,
            "configured_dependency_fail_closed_in_readyz": True,
            "configured_model_runtime_fail_closed_in_readyz": True,
            "interactive_api_docs_disabled": True,
            "text_file_batch": text_file_batch_runtime_contract(),
            "governance": governance_runtime_contract(),
        },
        "remaining_blockers": [
            "Configured path and GPU discovery do not prove a real model load.",
            "No approved staging or production live-provider smoke transcript.",
        ],
    }


def _probe_postgres_dsn(dsn: str) -> tuple[bool, str]:
    result = probe_postgres(dsn)
    return bool(result["ok"]), str(result["detail"])


def _probe_kafka_bootstrap(bootstrap: str) -> tuple[bool, str]:
    result = probe_kafka(bootstrap)
    return bool(result["ok"]), str(result["detail"])


def _evaluate_readyz_dependencies(
    *, require_ldap_identity: bool = True
) -> tuple[bool, dict[str, Any]]:
    """Probe configured dependencies for /readyz (BE007-A).

    Unconfigured / local in-memory defaults stay ready. When Postgres DSN,
    Kafka bootstrap/queue backend, or production auth backends are configured,
    failures mark readiness unavailable (HTTP 503 at the route).
    """

    started_at = time.monotonic()
    auth_mode = os.getenv("EDC_AUTH_MODE", "disabled").strip().lower() or "disabled"
    auth_store_backend = (
        os.getenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "local").strip().lower()
        or "local"
    )
    job_backend = (
        os.getenv("EDC_TRANSLATION_JOB_BACKEND", "local").strip().lower() or "local"
    )
    queue_backend = os.getenv("EDC_TRANSLATION_QUEUE_BACKEND", "").strip().lower()
    dsn = os.getenv("EDC_TRANSLATION_POSTGRES_DSN", "").strip()
    kafka_bootstrap = os.getenv("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", "").strip()

    probes: dict[str, Any] = {}
    ready = True

    from edc_translation.postgres_runtime import postgres_backends_configured

    postgres_required = bool(dsn) or postgres_backends_configured()
    if postgres_required:
        if not dsn:
            probes["postgres"] = {
                "required": True,
                "ok": False,
                "detail": "EDC_TRANSLATION_POSTGRES_DSN_required_when_backend_postgres",
            }
            ready = False
        else:
            ok, detail = _probe_postgres_dsn(dsn)
            probes["postgres"] = {"required": True, "ok": ok, "detail": detail}
            if not ok:
                ready = False
    else:
        probes["postgres"] = {
            "required": False,
            "ok": True,
            "detail": "not_configured",
        }

    kafka_required = queue_backend == "kafka" or bool(kafka_bootstrap)
    if kafka_required:
        bootstrap = kafka_bootstrap or "localhost:9092"
        ok, detail = _probe_kafka_bootstrap(bootstrap)
        probes["kafka"] = {
            "required": True,
            "ok": ok,
            "detail": detail,
        }
        if not ok:
            ready = False
    else:
        probes["kafka"] = {"required": False, "ok": True, "detail": "not_configured"}

    identity = probe_identity_configuration(
        os.environ, require_ldap=require_ldap_identity
    )
    auth_required = bool(identity["required"])
    auth_ok = bool(identity["ok"])
    detail = str(identity["detail"])
    if auth_mode != "disabled" and auth_store_backend == "postgres" and not dsn:
        auth_required = True
        auth_ok = False
        detail = "auth_store_postgres_requires_dsn"
    probes["auth"] = {
        "required": auth_required,
        "ok": auth_ok,
        "detail": detail,
        "auth_mode": auth_mode,
        "auth_store_backend": auth_store_backend,
    }
    if auth_required and not auth_ok:
        ready = False

    browser_ok, browser_detail = browser_security_configuration_status()
    deployment_env = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    browser_required = bool(os.getenv("EDC_BROWSER_TRUSTED_ORIGINS", "").strip()) or (
        deployment_env not in LOCAL_DEPLOYMENT_ENVIRONMENTS
    )
    probes["browser_security"] = {
        "required": browser_required,
        "ok": browser_ok,
        "detail": browser_detail,
    }
    if not browser_ok:
        ready = False

    for name, probe in model_runtime_probes().items():
        probes[name] = probe
        if probe["required"] and not probe["ok"]:
            ready = False

    elapsed_seconds = time.monotonic() - started_at
    aggregate_ok = elapsed_seconds <= READINESS_AGGREGATE_BUDGET_SECONDS
    probes["aggregate_budget"] = {
        "required": True,
        "ok": aggregate_ok,
        "detail": "within_budget" if aggregate_ok else "budget_exceeded",
    }
    if not aggregate_ok:
        ready = False

    dependencies = {
        "auth_mode": auth_mode,
        "auth_store_backend": auth_store_backend,
        "jwt_secret_configured": bool(os.getenv("EDC_JWT_SECRET", "").strip()),
        "static_api_token_configured": bool(
            os.getenv("EDC_STATIC_API_TOKEN_HASH", "").strip()
        ),
        "token_audit_store_configured": bool(
            os.getenv("EDC_TOKEN_AUDIT_STORE_PATH", "").strip()
        ),
        "job_backend": job_backend,
        "queue_backend": queue_backend or "local",
        "postgres_dsn_configured": bool(dsn),
        "kafka_bootstrap_configured": bool(kafka_bootstrap),
        "probes": probes,
    }
    return ready, dependencies


def _aggregate_readiness_failure(detail: str) -> tuple[bool, dict[str, Any]]:
    return False, {
        "probes": {
            "aggregate_budget": {
                "required": True,
                "ok": False,
                "detail": detail,
            }
        }
    }


def evaluate_readyz_dependencies(
    *, require_ldap_identity: bool = True
) -> tuple[bool, dict[str, Any]]:
    """Evaluate readiness within a hard aggregate wall-clock budget."""

    if not _READINESS_PROBE_SLOTS.acquire(blocking=False):
        return _aggregate_readiness_failure("probe_capacity_exhausted")

    results: Queue[tuple[bool, dict[str, Any]]] = Queue(maxsize=1)

    def evaluate() -> None:
        try:
            results.put(
                _evaluate_readyz_dependencies(
                    require_ldap_identity=require_ldap_identity
                )
            )
        except Exception:
            results.put(_aggregate_readiness_failure("probe_failed"))
        finally:
            _READINESS_PROBE_SLOTS.release()

    worker = Thread(target=evaluate, name="readiness-probe", daemon=True)
    worker.start()
    worker.join(READINESS_AGGREGATE_BUDGET_SECONDS)
    if worker.is_alive():
        return _aggregate_readiness_failure("budget_exceeded")
    try:
        return results.get_nowait()
    except Empty:
        return _aggregate_readiness_failure("probe_failed")


def public_readiness_checks(dependencies: dict[str, Any]) -> dict[str, str]:
    """Reduce internal probe diagnostics to a non-sensitive public summary."""

    probes = dependencies.get("probes")
    if not isinstance(probes, dict):
        return {"runtime": "unavailable"}
    checks: dict[str, str] = {}
    for name, raw_probe in probes.items():
        probe = raw_probe if isinstance(raw_probe, dict) else {}
        if probe.get("required") is not True:
            checks[name] = "not_required"
        elif probe.get("ok") is True:
            checks[name] = "ready"
        else:
            checks[name] = "unavailable"
    return checks


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return health()


@app.get("/readyz")
def readyz() -> dict[str, Any]:
    ready, dependencies = evaluate_readyz_dependencies()
    payload = {
        **health(),
        "readiness": "ready" if ready else "unavailable",
        "checks": public_readiness_checks(dependencies),
        "capabilities": {
            "text_file_batch": text_file_batch_runtime_contract(),
            "governance": governance_runtime_contract(),
        },
    }
    if not ready:
        raise HTTPException(status_code=503, detail=payload)
    return payload


@app.get("/api/v1/translation/engines")
def list_engines(
    request: Request,
    include_routing_diagnostics: bool = False,
    source_language: str = "und",
    target_language: str = "und",
    allow_nc_licensed: bool = False,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    del request
    require_route_scope(principal, "models:read")
    allow_nc = resolve_allow_nc_licensed(principal, allow_nc_licensed)
    response: dict[str, Any] = {
        "engines": list_engine_providers(
            include_routing_diagnostics=include_routing_diagnostics,
            source_language=source_language,
            target_language=target_language,
            allow_nc_licensed=allow_nc,
        )
    }
    if include_routing_diagnostics:
        response["routing_diagnostics"] = engine_routing_diagnostics(
            source_language=source_language,
            target_language=target_language,
            allow_nc_licensed=allow_nc,
        )
    return response


@app.get("/api/v1/translation/languages")
def languages(principal: Principal = Depends(current_principal)) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    return language_catalog_payload()



@app.get("/api/v1/translation/hardware-profiles")
def hardware_profiles(principal: Principal = Depends(current_principal)) -> dict[str, Any]:
    """List modular hardware profiles for admin/tuning (machine landing knobs)."""
    require_route_scope(principal, "models:read")
    return {"profiles": list_modular_profiles()}


@app.get("/api/v1/translation/hardware-profiles/recommend")
def hardware_profile_recommend(
    intent: str = "solo",
    override_profile_id: str | None = None,
    cpu_count: int | None = None,
    memory_mb: int | None = None,
    gpu_count: int | None = None,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    """Recommend a profile for the current host or injected inventory facts."""
    require_route_scope(principal, "models:read")
    inventory = probe_host_inventory(
        cpu_count=cpu_count,
        memory_mb=memory_mb,
        gpu_count=gpu_count,
        run_nvidia_smi=gpu_count is None,
    )
    rec = recommend_profile(
        inventory,
        intent=intent,
        override_profile_id=override_profile_id,
    )
    # recommend_profile already embeds profile + env; attach scale defaults.
    rec["scale_policy_defaults"] = ScalePolicy().to_dict()
    return {"recommendation": rec}


@app.get("/api/v1/translation/scale-policy")
def scale_policy_defaults(principal: Principal = Depends(current_principal)) -> dict[str, Any]:
    """Admin-visible multi-machine scale policy defaults (tuning surface)."""
    require_route_scope(principal, "models:read")
    # Optional env overrides for live admin tuning without code change.
    raw = {
        "min_machines": os.getenv("EDC_TRANSLATION_MM_MIN", "1"),
        "max_machines": os.getenv("EDC_TRANSLATION_MM_MAX", "3"),
        "scale_up_queue_threshold": os.getenv(
            "EDC_TRANSLATION_MM_SCALE_UP_THRESHOLD", "5"
        ),
        "scale_down_idle_seconds": os.getenv("EDC_TRANSLATION_MM_IDLE_DOWN_SEC", "8"),
        "jobs_per_machine_target": os.getenv(
            "EDC_TRANSLATION_MM_JOBS_PER_MACHINE", "20"
        ),
        "scale_up_step": os.getenv("EDC_TRANSLATION_MM_SCALE_UP_STEP", "1"),
    }
    return {"scale_policy": ScalePolicy.from_mapping(raw).to_dict(), "source": "env_or_default"}


@app.get("/api/v1/translation/routing/diagnostics")
def routing_diagnostics(
    source_language: str = "und",
    target_language: str = "und",
    allow_nc_licensed: bool = False,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    allow_nc = resolve_allow_nc_licensed(principal, allow_nc_licensed)
    return {
        "routing_diagnostics": engine_routing_diagnostics(
            source_language=source_language,
            target_language=target_language,
            allow_nc_licensed=allow_nc,
        )
    }


@app.get("/api/v1/translation/readiness/auto-route")
def auto_route_readiness(
    source_language: str = "en",
    target_language: str = "fr",
    allow_nc_licensed: bool = False,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    allow_nc = resolve_allow_nc_licensed(principal, allow_nc_licensed)
    diagnostics = engine_routing_diagnostics(
        source_language=source_language,
        target_language=target_language,
        allow_nc_licensed=allow_nc,
    )
    if diagnostics["selected_provider_id"]:
        return {"status": "ready", "routing_diagnostics": diagnostics}

    message = auto_route_unavailable_message(
        source_language,
        target_language,
        diagnostics,
    )
    raise HTTPException(
        status_code=503,
        detail=auto_route_error_payload(message, diagnostics),
    )


def _map_translation_value_error(exc: ValueError) -> HTTPException:
    message = str(exc)
    if "not approved" in message or "no approved instruction" in message:
        return HTTPException(status_code=400, detail=message)
    # Missing glossary / instruction store rows (ERROR-API-GOV-LOOKUP-KEYERROR-500).
    if "not found for tenant" in message:
        return HTTPException(status_code=400, detail=message)
    # Schema / contract validation is a client error (c08 claimed 400; custody
    # and translate paths share this mapper).
    if "failed schema validation" in message or "payload failed schema" in message:
        return HTTPException(status_code=400, detail=message)
    # Unknown / type-confused provider ids (ERROR-API-UNKNOWN-PROVIDER-KEYERROR-500).
    if (
        "unknown translation provider" in message
        or "provider_id must be a non-empty string" in message
        or "Unknown translation engine" in message
    ):
        return HTTPException(status_code=400, detail=message)
    return HTTPException(status_code=409, detail=message)


def _map_translation_client_error(exc: Exception) -> HTTPException:
    """Map expected client/product validation failures to stable 4xx.

    Covers ValueError (governance/contracts) plus residual KeyError/TypeError
    from engine resolution when a caller bypasses the service ValueError wrap.
    """

    if isinstance(exc, ValueError):
        return _map_translation_value_error(exc)
    message = str(exc)
    if isinstance(exc, KeyError):
        # KeyError str is often quoted; normalize for clients.
        detail = message.strip("'\"") or "invalid translation request"
        if "Unknown translation engine" in message or "unknown" in message.lower():
            return HTTPException(
                status_code=400,
                detail=f"unknown translation provider: {detail}",
            )
        return HTTPException(status_code=400, detail=detail)
    if isinstance(exc, TypeError):
        return HTTPException(status_code=400, detail=message or "invalid translation request")
    return HTTPException(status_code=400, detail=message or "invalid translation request")


def _map_provider_runtime_error(exc: RuntimeError) -> HTTPException:
    """Map provider not-ready / misconfiguration RuntimeError to stable 503.

    Sync translate used to surface missing model_dir / live-smoke / API-key
    configuration failures as uncaught HTTP 500 (ERROR-API-PROVIDER-CONFIG-RUNTIME-500).
    Async job path already marks the job failed; sync must not look like a
    server crash for expected configuration gaps.
    """

    message = str(exc).strip() or "translation provider is not ready"
    return HTTPException(
        status_code=503,
        detail={
            "code": "translation_provider_not_ready",
            "message": message,
            "retryable": True,
        },
    )


def _idempotency_conflict_http(exc: IdempotencyConflictError) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={"code": exc.code, "message": exc.public_message},
    )


@app.post("/api/v1/translation/bundles")
def translate_bundle(
    request: TranslateBundleRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:submit")
    with _submit_rate_limit(principal):
        tenant_id = bind_request_tenant(principal, request.tenant_id)
        allow_nc = resolve_allow_nc_licensed(principal, request.allow_nc_licensed)
        try:
            bundle = translate_document_bundle(
                request.document_bundle,
                target_language=request.target_language,
                provider_id=request.provider_id,
                allow_nc_licensed=allow_nc,
                certified=False,
                tenant_id=tenant_id,
                glossary_ids=request.glossary_ids,
                instruction_set_id=request.instruction_set_id,
            )
        except RoutingError as exc:
            raise HTTPException(
                status_code=409,
                detail=auto_route_error_payload(str(exc), exc.diagnostics),
            ) from exc
        except RuntimeError as exc:
            raise _map_provider_runtime_error(exc) from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise _map_translation_client_error(exc) from exc
        return {"translation_bundle": bundle}


@app.post("/api/v1/translation/jobs", status_code=202)
def submit_translation_job(
    request: TranslateBundleRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:submit")
    with _submit_rate_limit(principal):
        tenant_id = bind_request_tenant(principal, request.tenant_id)
        allow_nc = resolve_allow_nc_licensed(principal, request.allow_nc_licensed)
        try:
            job = submit_document_bundle_job(
                request.document_bundle,
                target_language=request.target_language,
                provider_id=request.provider_id,
                allow_nc_licensed=allow_nc,
                certified=False,
                tenant_id=tenant_id,
                glossary_ids=request.glossary_ids,
                instruction_set_id=request.instruction_set_id,
                submitted_by=principal.subject,
                idempotency_key=request.idempotency_key,
            )
        except IdempotencyConflictError as exc:
            raise _idempotency_conflict_http(exc) from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise _map_translation_client_error(exc) from exc
        return {"job": job}


@app.post("/api/v1/translation/jobs/text", status_code=202)
def submit_text_translation_job(
    request: TranslateTextRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:submit")
    with _submit_rate_limit(principal):
        tenant_id = bind_request_tenant(principal, request.tenant_id)
        allow_nc = resolve_allow_nc_licensed(principal, request.allow_nc_licensed)
        try:
            job = submit_text_job(
                request.text,
                source_language=request.source_language,
                target_language=request.target_language,
                source_name=request.source_name,
                provider_id=request.provider_id,
                allow_nc_licensed=allow_nc,
                certified=False,
                tenant_id=tenant_id,
                glossary_ids=request.glossary_ids,
                instruction_set_id=request.instruction_set_id,
                submitted_by=principal.subject,
                idempotency_key=request.idempotency_key,
            )
        except IdempotencyConflictError as exc:
            raise _idempotency_conflict_http(exc) from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise _map_translation_client_error(exc) from exc
        return {"job": job}


@app.get("/api/v1/translation/jobs")
def translation_jobs(
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    return {"jobs": list_translation_jobs(tenant_id=principal.tenant_id)}


@app.post(
    "/api/v1/translation/files/batch",
    status_code=202,
    responses={
        503: {
            "description": (
                "Process-local TextFileBatch is unavailable outside local/dev/test."
            )
        }
    },
)
def submit_file_batch(
    request: TextFileBatchRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:submit")
    with _submit_rate_limit(principal):
        _require_local_text_file_batch()
        tenant_id = bind_request_tenant(principal, request.tenant_id)
        allow_nc = resolve_allow_nc_licensed(principal, request.allow_nc_licensed)
        source_path = _confine_batch_path(request.source_path, field="source_path")
        output_dir = _confine_batch_path(request.output_dir, field="output_dir")
        batch_root = os.getenv("EDC_TRANSLATION_BATCH_ROOT", "").strip()
        pinned_root = str(Path(batch_root).resolve()) if batch_root else None
        job = submit_text_file_batch_job(
            source_path=source_path,
            output_dir=output_dir,
            source_language=request.source_language,
            target_language=request.target_language,
            provider_id=request.provider_id,
            input_encoding=request.input_encoding,
            output_encoding=request.output_encoding,
            recursive=request.recursive,
            file_extensions=request.file_extensions,
            allow_nc_licensed=allow_nc,
            certified=False,
            tenant_id=tenant_id,
            glossary_ids=request.glossary_ids,
            instruction_set_id=request.instruction_set_id,
            write_translation_bundles=request.write_translation_bundles,
            write_manifest=request.write_manifest,
            continue_on_error=request.continue_on_error,
            batch_root=pinned_root,
            run_async=True,
        )
        return {"job": job}


@app.get(
    "/api/v1/translation/files/batch",
    responses={503: {"description": "TextFileBatch is a local-only capability."}},
)
def text_file_batch_jobs(
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    _require_local_text_file_batch()
    return {"jobs": list_text_file_batch_jobs(tenant_id=principal.tenant_id)}


@app.get(
    "/api/v1/translation/files/batch/{job_id}",
    responses={503: {"description": "TextFileBatch is a local-only capability."}},
)
def text_file_batch_status(
    job_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    _require_local_text_file_batch()
    try:
        return {
            "job": get_text_file_batch_status(job_id, tenant_id=principal.tenant_id)
        }
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail="text file batch job not found"
        ) from exc


@app.get(
    "/api/v1/translation/files/batch/{job_id}/logs",
    responses={503: {"description": "TextFileBatch is a local-only capability."}},
)
def text_file_batch_logs(
    job_id: str,
    offset: int = 0,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    _require_local_text_file_batch()
    try:
        return get_text_file_batch_logs(
            job_id, offset=offset, tenant_id=principal.tenant_id
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail="text file batch job not found"
        ) from exc


@app.get(
    "/api/v1/translation/files/batch/{job_id}/logs/text",
    response_class=PlainTextResponse,
    responses={503: {"description": "TextFileBatch is a local-only capability."}},
)
def text_file_batch_log_text(
    job_id: str,
    principal: Principal = Depends(current_principal),
) -> PlainTextResponse:
    require_route_scope(principal, "translation:read")
    _require_local_text_file_batch()
    try:
        return PlainTextResponse(
            get_text_file_batch_log_text(job_id, tenant_id=principal.tenant_id)
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail="text file batch job not found"
        ) from exc


@app.post(
    "/api/v1/translation/files/batch/{job_id}/logs/save",
    responses={503: {"description": "TextFileBatch is a local-only capability."}},
)
def save_text_file_batch_log_endpoint(
    job_id: str,
    request: TextFileBatchLogSaveRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    _require_local_text_file_batch()
    log_path = request.log_path
    if log_path is not None:
        log_path = _confine_batch_path(log_path, field="log_path")
    try:
        return {
            "log": save_text_file_batch_log(
                job_id,
                log_path=log_path,
                tenant_id=principal.tenant_id,
            )
        }
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail="text file batch job not found"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get(
    "/api/v1/translation/files/batch/{job_id}/outputs",
    responses={503: {"description": "TextFileBatch is a local-only capability."}},
)
def text_file_batch_outputs(
    job_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    _require_local_text_file_batch()
    try:
        return get_text_file_batch_outputs(job_id, tenant_id=principal.tenant_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail="text file batch job not found"
        ) from exc


@app.get("/api/v1/translation/jobs/{job_id}")
def translation_job_status(
    job_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    if not job_id.strip():
        raise HTTPException(status_code=400, detail="job_id is required")
    try:
        return {
            "job": get_translation_job_status(job_id, tenant_id=principal.tenant_id)
        }
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=structured_error(
                code="translation_job_not_found",
                message="translation job not found",
                retryable=False,
                job_id=job_id,
                suggested_action="Verify job_id and tenant scope, then resubmit if needed",
            ),
        ) from exc


@app.get("/api/v1/translation/jobs/{job_id}/bundle")
def translation_job_bundle(
    job_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    if not job_id.strip():
        raise HTTPException(status_code=400, detail="job_id is required")
    try:
        bundle = get_translation_job_bundle(job_id, tenant_id=principal.tenant_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=structured_error(
                code="translation_job_not_found",
                message="translation job not found",
                retryable=False,
                job_id=job_id,
                suggested_action="Verify job_id and tenant scope, then resubmit if needed",
            ),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"translation_bundle": bundle}


@app.get("/api/v1/translation/jobs/{job_id}/evidence")
def translation_job_evidence(
    job_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "evidence:read")
    if not job_id.strip():
        raise HTTPException(status_code=400, detail="job_id is required")
    try:
        return {
            "evidence_bundle": get_evidence_bundle(
                job_id, tenant_id=principal.tenant_id
            )
        }
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail="translation job not found"
        ) from exc


class JobPriorityRequest(BaseModel):
    # Strict ints: Pydantic v2 otherwise coerces JSON true→1 and 1.0→1, which
    # bypasses job_ops.clamp_priority bool/float rejection (C17–C19 residual).
    model_config = ConfigDict(strict=True)

    priority: int = Field(..., ge=1, le=100)
    # Bound scope so priority stamps cannot re-inflate durable metadata (c12 residual).
    scope: str = Field(default="job", min_length=1, max_length=64)


class JobResumeRequest(BaseModel):
    checkpoint: dict[str, Any] | None = None
    # Align with job_ops MAX_CORRECTION_REASON_CHARS; value bounds still enforced in service.
    reason: str | None = Field(default=None, max_length=1024)


class JobCorrectionRequest(BaseModel):
    action: Literal["retry", "requeue", "skip", "force_fail", "edit_checkpoint"]
    reason: str = Field(..., min_length=1, max_length=1024)
    details: dict[str, Any] | None = None


@app.post("/api/v1/translation/jobs/{job_id}/priority")
def translation_job_set_priority(
    job_id: str,
    body: JobPriorityRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    from edc_translation.service import set_job_priority

    require_route_scope(principal, "translation:submit")
    try:
        return {
            "job": set_job_priority(
                job_id,
                body.priority,
                actor=str(getattr(principal, "subject", None) or "operator"),
                tenant_id=principal.tenant_id,
                scope=body.scope,
            )
        }
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=structured_error(
                code="translation_job_not_found",
                message="translation job not found",
                retryable=False,
                job_id=job_id,
            ),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/translation/jobs/{job_id}/resume")
def translation_job_resume(
    job_id: str,
    body: JobResumeRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    from edc_translation.service import request_job_resume

    require_route_scope(principal, "translation:submit")
    try:
        return request_job_resume(
            job_id,
            actor=str(getattr(principal, "subject", None) or "operator"),
            checkpoint=body.checkpoint,
            reason=body.reason,
            tenant_id=principal.tenant_id,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=structured_error(
                code="translation_job_not_found",
                message="translation job not found",
                retryable=False,
                job_id=job_id,
            ),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/translation/jobs/{job_id}/correct")
def translation_job_correct(
    job_id: str,
    body: JobCorrectionRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    from edc_translation.service import apply_job_correction

    require_route_scope(principal, "translation:submit")
    try:
        return {
            "job": apply_job_correction(
                job_id,
                action=body.action,
                actor=str(getattr(principal, "subject", None) or "operator"),
                reason=body.reason,
                details=body.details,
                tenant_id=principal.tenant_id,
            )
        }
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=structured_error(
                code="translation_job_not_found",
                message="translation job not found",
                retryable=False,
                job_id=job_id,
            ),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/translation/jobs/{job_id}/consumption")
def translation_job_consumption(
    job_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    from edc_translation.service import get_job_consumption

    require_route_scope(principal, "translation:read")
    try:
        return get_job_consumption(job_id, tenant_id=principal.tenant_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=structured_error(
                code="translation_job_not_found",
                message="translation job not found",
                retryable=False,
                job_id=job_id,
            ),
        ) from exc


@app.get("/api/v1/translation/jobs/{job_id}/hang")
def translation_job_hang(
    job_id: str,
    principal: Principal = Depends(current_principal),
    window_seconds: float = 300.0,
) -> dict[str, Any]:
    from edc_translation.service import assess_job_hang

    require_route_scope(principal, "translation:read")
    try:
        return assess_job_hang(
            job_id,
            window_seconds=window_seconds,
            tenant_id=principal.tenant_id,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=structured_error(
                code="translation_job_not_found",
                message="translation job not found",
                retryable=False,
                job_id=job_id,
            ),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/translation/score-pair")
def score_translation_pair(
    request: ScorePairRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    return {
        "quality": score_pair(
            request.source_text,
            request.translated_text,
            source_language=request.source_language,
            target_language=request.target_language,
        )
    }


@app.post("/api/v1/translation/custody/validate")
def validate_custody(
    request: dict[str, Any],
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "evidence:read")
    # Contract-invalid client bodies must be 4xx, not uncaught ValueError → 500
    # (ERROR-API-CUSTODY-VALIDATE-VALUEERROR-UNCAUGHT-500 incomplete c08 close).
    try:
        return {"custody": validate_custody_payload(request)}
    except ValueError as exc:
        raise _map_translation_value_error(exc) from exc


@app.get("/api/v1/translation/tenant-policy/{tenant_id}")
def tenant_policy(
    tenant_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "tenant:policy:read")
    bound_tenant_id = bind_request_tenant(principal, tenant_id)
    return {"tenant_policy": get_tenant_policy(bound_tenant_id)}


@app.put("/api/v1/translation/tenant-policy/{tenant_id}")
def put_tenant_policy(
    tenant_id: str,
    request: dict[str, Any],
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "tenant:policy:write")
    bound_tenant_id = bind_request_tenant(principal, tenant_id)
    try:
        policy = update_tenant_policy(
            bound_tenant_id,
            request,
            actor=principal.subject,
            reference=f"api://tenant-policy/{bound_tenant_id}",
        )
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"tenant_policy": policy}


@app.get("/api/v1/translation/glossaries")
def glossaries(principal: Principal = Depends(current_principal)) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    return {"glossaries": list_glossaries(tenant_id=principal.tenant_id)}


@app.post("/api/v1/translation/glossaries")
def post_glossary(
    request: GlossaryWriteRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    # Privileged content mutation/resurrection requires tenant:policy:write.
    # Submit-only principals may create a new unapproved draft once; reusing any
    # existing or tombstoned glossary_id is atomically rejected with 409.
    # Request validation is FastAPI/Pydantic-owned (HTTP 422); service calls only
    # receive a fully-validated payload and never self-approve on this surface.
    payload = request.to_payload()
    if "tenant:policy:write" in principal.scopes:
        require_route_scope(principal, "tenant:policy:write")
        return {
            "glossary": upsert_glossary(
                payload,
                tenant_id=principal.tenant_id,
                actor=principal.subject,
                reference="api://glossaries",
                approval_authorized=False,
            )
        }
    require_route_scope(principal, "translation:submit")
    try:
        return {
            "glossary": create_glossary(
                payload,
                tenant_id=principal.tenant_id,
                actor=principal.subject,
                reference="api://glossaries",
            )
        }
    except GlossaryAlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/v1/translation/glossaries/{glossary_id}")
def glossary(
    glossary_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    try:
        return {
            "glossary": get_glossary(
                glossary_id,
                tenant_id=principal.tenant_id,
            )
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="glossary not found") from exc


def _set_glossary_approval_from_api(
    glossary_id: str,
    *,
    approved: bool,
    principal: Principal,
    expected_version: int | None = None,
) -> dict[str, Any]:
    action = "approve" if approved else "revoke"
    try:
        return {
            "glossary": set_glossary_approval(
                glossary_id,
                approved=approved,
                tenant_id=principal.tenant_id,
                actor=principal.subject,
                reference=f"api://glossaries/{glossary_id}/{action}",
                expected_version=expected_version,
            )
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="glossary not found") from exc
    except GlossaryVersionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/v1/translation/glossaries/{glossary_id}/approve")
def approve_glossary(
    glossary_id: str,
    request: GlossaryApprovalRequest | None = None,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "tenant:policy:write")
    body = request or GlossaryApprovalRequest()
    return _set_glossary_approval_from_api(
        glossary_id,
        approved=True,
        principal=principal,
        expected_version=body.expected_version,
    )


@app.post("/api/v1/translation/glossaries/{glossary_id}/revoke")
def revoke_glossary(
    glossary_id: str,
    request: GlossaryApprovalRequest | None = None,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "tenant:policy:write")
    body = request or GlossaryApprovalRequest()
    return _set_glossary_approval_from_api(
        glossary_id,
        approved=False,
        principal=principal,
        expected_version=body.expected_version,
    )


@app.delete("/api/v1/translation/glossaries/{glossary_id}", status_code=204)
def remove_glossary(
    glossary_id: str,
    principal: Principal = Depends(current_principal),
) -> None:
    # Glossary DELETE is policy mutation, not translation submit (operator A).
    require_route_scope(principal, "tenant:policy:write")
    try:
        delete_glossary(
            glossary_id,
            tenant_id=principal.tenant_id,
            actor=principal.subject,
            reference=f"api://glossaries/{glossary_id}",
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="glossary not found") from exc


@app.get("/api/v1/translation/instruction-sets")
def instruction_sets(
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    return {"instruction_sets": list_instruction_sets(tenant_id=principal.tenant_id)}


@app.post("/api/v1/translation/instruction-sets")
def post_instruction_set(
    request: dict[str, Any],
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "tenant:policy:write")
    try:
        instruction_set = upsert_instruction_set(
            request,
            tenant_id=principal.tenant_id,
            actor=principal.subject,
            reference="api://instruction-sets",
        )
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"instruction_set": instruction_set}


@app.post("/api/v1/translation/models/validate")
def validate_model(
    request: dict[str, Any],
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:write")
    try:
        model_dir = request["model_dir"]
        if not isinstance(model_dir, str) or not model_dir.strip():
            raise ValueError("model_dir must be a non-empty string")
        status = validate_model_bundle(
            model_dir,
            model_id=request.get("model_id"),
            enforce_supply_chain=bool(request.get("enforce_supply_chain", True)),
            tenant_id=principal.tenant_id,
        )
    except ModelPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ModelLifecycleConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"model_status": status}


@app.get("/api/v1/translation/models")
def model_statuses(
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    return {"models": list_model_statuses(tenant_id=principal.tenant_id)}


@app.post("/api/v1/translation/models/{model_id}/lifecycle")
def update_model_lifecycle(
    model_id: str,
    request: ModelLifecycleRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    # Approval changes tenant policy and therefore uses the existing closed-set
    # privileged policy scope. Validation remains a separate models:write action.
    require_route_scope(principal, "tenant:policy:write")
    try:
        status = transition_model_lifecycle(
            model_id,
            action=request.action,
            actor=principal.subject,
            expected_version=request.expected_version,
            reference=request.reference,
            reason=request.reason,
            tenant_id=principal.tenant_id,
        )
    except ModelLifecycleConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ModelLifecycleError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"model_status": status}


@app.post("/api/v1/translation/models/lifecycle/rollback")
def rollback_active_model(
    request: ModelRollbackRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "tenant:policy:write")
    try:
        status = rollback_model_lifecycle(
            active_model_id=request.active_model_id,
            rollback_model_id=request.rollback_model_id,
            actor=principal.subject,
            expected_active_version=request.expected_active_version,
            expected_rollback_version=request.expected_rollback_version,
            reference=request.reference,
            reason=request.reason,
            tenant_id=principal.tenant_id,
        )
    except ModelLifecycleConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ModelLifecycleError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"model_status": status}


@app.get("/api/v1/translation/models/{model_id}/lifecycle/transitions")
def model_lifecycle_transitions(
    model_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    return {
        "transitions": list_model_lifecycle_transitions(
            tenant_id=principal.tenant_id,
            model_id=model_id,
        )
    }


@app.post("/api/v1/translation/live-smoke")
def live_smoke(
    request: LiveSmokeRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    return {
        "smoke": live_provider_smoke(
            request.provider_id,
            source_language=request.source_language,
            target_language=request.target_language,
            text=request.text,
            max_tokens=request.max_tokens,
        )
    }


@app.get("/api/v1/translation/local-model-ranking")
def local_ranking(
    source_language: str = "en",
    target_language: str = "fr",
    text: str = "Translate this sentence.",
    max_tokens: int = 64,
    max_models: int = 4,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    return {
        "models": local_model_ranking(
            source_language=source_language,
            target_language=target_language,
            text=text,
            max_tokens=max_tokens,
            max_models=max_models,
        )
    }


@app.get("/api/v1/translation/env-discovery")
def env_discovery(
    root: str = "",
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    """Discover env file variable *names* under an allowlisted root (FE005).

    Response shape must distinguish:
    - allowlist unconfigured → configured=false (not a success-shaped empty list)
    - configured but root denied → HTTP 403
    - configured and allowed → configured=true with env_files (may be empty)
    """
    require_route_scope(principal, "audit:read")
    allowlist_raw = os.getenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", "").strip()
    if not allowlist_raw:
        return {
            "configured": False,
            "allowed": False,
            "env_files": [],
            "reason": "EDC_TRANSLATION_ENV_DISCOVERY_ROOTS is unset",
        }
    scan_root = (root or "").strip()
    if not scan_root:
        # Prefer the first allowlisted root when UI leaves root blank.
        first = next(
            (part.strip() for part in allowlist_raw.split(os.pathsep) if part.strip()),
            "",
        )
        scan_root = first
    if not scan_root or not env_discovery_root_allowed(scan_root):
        raise HTTPException(
            status_code=403,
            detail=(
                "env discovery root is outside EDC_TRANSLATION_ENV_DISCOVERY_ROOTS "
                "allowlist"
            ),
        )
    return {
        "configured": True,
        "allowed": True,
        "root": scan_root,
        "env_files": discover_env_contracts(root=scan_root),
    }


@app.get("/api/v1/translation/bhs/evidence-status")
def bhs_status(principal: Principal = Depends(current_principal)) -> dict[str, Any]:
    require_route_scope(principal, "audit:read")
    return {"bhs": bhs_evidence_status()}


@app.get("/api/v1/translation/reviews")
def reviews(
    job_id: str | None = None,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    return {
        "reviews": list_review_decisions(
            job_id=job_id,
            tenant_id=principal.tenant_id,
        )
    }


@app.get("/api/v1/translation/jobs/{job_id}/certification")
def certification_projection(
    job_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "translation:read")
    try:
        return {
            "certification": get_certification_projection(
                job_id,
                tenant_id=principal.tenant_id,
            )
        }
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail="translation job not found"
        ) from exc


@app.post("/api/v1/translation/jobs/{job_id}/reviews")
def post_review(
    job_id: str,
    request: ReviewRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "reviews:write")
    display_name = request.display_name or request.reviewer
    try:
        review = record_review_decision(
            job_id,
            decision=request.decision.value,
            reviewer=principal.subject,
            notes=request.notes,
            display_name=display_name,
            principal_subject=principal.subject,
            tenant_id=principal.tenant_id,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail="translation job not found"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"review": review}


class SessionLoginRequest(BaseModel):
    """Exchange a supported access token for an httpOnly browser session cookie."""

    token: str = Field(min_length=1)


@app.post("/api/v1/translation/session")
def create_admin_session(
    body: SessionLoginRequest,
    response: Response,
    request: Request,
) -> dict[str, Any]:
    """Set a browser session cookie from a presented bearer token.

    Browsers call this once, then send ``credentials: include`` instead of
    pasting Authorization on every fetch. ``standalone_jwt`` access tokens are
    validated with the same resolution path as middleware before the cookie is
    set. Disabled auth accepts any non-empty token for local use. Static auth is
    bearer-only because its middleware does not accept browser session cookies.
    """

    token = body.token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="token is required")
    mode = _auth_mode()
    deployment = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    try:
        require_deployment_auth_policy(mode, deployment)
    except AuthError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
    if mode == "static":
        raise HTTPException(
            status_code=409,
            detail=(
                "Browser sessions are not supported when EDC_AUTH_MODE=static; "
                "use bearer authentication"
            ),
        )
    if mode != "disabled":
        source = request.client.host if request.client is not None else "unknown"
        if not _SESSION_LOGIN_LIMITER.try_acquire(source):
            raise HTTPException(
                status_code=429,
                detail="Too many session login attempts",
                headers={"Retry-After": "60"},
            )
        try:
            try:
                principal = principal_from_presented_token(
                    token,
                    required_jwt_token_use="access",
                )
            except AuthError as exc:
                raise HTTPException(
                    status_code=503,
                    detail="Authentication backend is unavailable",
                ) from exc
            except Exception as exc:
                raise HTTPException(
                    status_code=503,
                    detail="Authentication backend is unavailable",
                ) from exc
        finally:
            _SESSION_LOGIN_LIMITER.release()
        if principal is None:
            raise HTTPException(status_code=401, detail="Invalid session token")
        jwt_secret = os.getenv("EDC_JWT_SECRET", "").strip()
        if not jwt_secret:
            raise HTTPException(
                status_code=503, detail="Session signing is unavailable"
            )
        try:
            ttl_seconds = int(os.getenv("EDC_SESSION_TTL_SECONDS", "900"))
            session_token = create_session_jwt(
                principal,
                secret=jwt_secret,
                ttl_seconds=ttl_seconds,
                token_use="browser_session",
            )
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=503, detail="Session configuration is invalid"
            )
    else:
        # Authentication is disabled in local development, so this marker is
        # not a credential and is never accepted in protected modes.
        ttl_seconds = 900
        session_token = "local-disabled-session"
    # Secure only outside local/dev/test so http TestClient and local admin work.
    secure = deployment not in LOCAL_DEPLOYMENT_ENVIRONMENTS
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        # All admin API calls are same-site. Strict prevents cross-site
        # state-changing requests from carrying the operator session.
        samesite="strict",
        secure=secure,
        path="/",
        max_age=ttl_seconds,
    )
    response.headers["Cache-Control"] = "no-store"
    return {"status": "session_set", "cookie": SESSION_COOKIE_NAME}


@app.delete("/api/v1/translation/session")
def clear_admin_session(response: Response) -> dict[str, str]:
    # Match set_cookie Secure flag so browsers clear production Secure cookies.
    deployment = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    secure = deployment not in LOCAL_DEPLOYMENT_ENVIRONMENTS
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        samesite="strict",
        secure=secure,
    )
    response.headers["Cache-Control"] = "no-store"
    return {"status": "session_cleared"}


@app.get("/api/v1/translation/session")
def get_admin_session(
    request: Request,
    response: Response,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    """Return the browser session identity without exposing its token."""

    require_route_scope(principal, "audit:read")
    response.headers["Cache-Control"] = "no-store"
    payload: dict[str, Any] = {
        "status": "authenticated",
        "principal": principal.to_dict(),
    }
    session_token = (request.cookies.get(SESSION_COOKIE_NAME) or "").strip()
    if session_token:
        try:
            payload["csrf_token"] = csrf_token_for_session(session_token)
        except ValueError as exc:
            raise HTTPException(
                status_code=503,
                detail="Browser session integrity is unavailable",
            ) from exc
    return payload


@app.get("/api/v1/translation/admin", response_class=HTMLResponse)
def admin_page(principal: Principal = Depends(current_principal)) -> HTMLResponse:
    require_route_scope(principal, "audit:read")
    html = (
        Path(__file__)
        .with_name("static")
        .joinpath("admin.html")
        .read_text(encoding="utf-8")
    )
    return secured_html_response(html)


@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page() -> HTMLResponse:
    """Serve the public browser-session bootstrap without exposing admin data."""

    html = (
        Path(__file__)
        .with_name("static")
        .joinpath("admin_login.html")
        .read_text(encoding="utf-8")
    )
    return secured_html_response(html)


@app.get("/api/v1/translation/openapi-summary")
def openapi_summary(
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    require_route_scope(principal, "models:read")
    return {
        "service": "EDC_TRANSLATION",
        "capabilities": {
            "text_file_batch": text_file_batch_runtime_contract(),
            "governance": governance_runtime_contract(),
        },
        "endpoints": [
            "/health",
            "/api/v1/translation/engines",
            "/api/v1/translation/languages",
            "/api/v1/translation/routing/diagnostics",
            "/api/v1/translation/readiness/auto-route",
            "/api/v1/translation/bundles",
            "/api/v1/translation/jobs",
            "/api/v1/translation/jobs/text",
            "/api/v1/translation/files/batch",
            "/api/v1/translation/files/batch/{job_id}",
            "/api/v1/translation/files/batch/{job_id}/logs",
            "/api/v1/translation/files/batch/{job_id}/logs/text",
            "/api/v1/translation/files/batch/{job_id}/logs/save",
            "/api/v1/translation/files/batch/{job_id}/outputs",
            "/api/v1/translation/jobs/{job_id}",
            "/api/v1/translation/jobs/{job_id}/bundle",
            "/api/v1/translation/jobs/{job_id}/evidence",
            "/api/v1/translation/score-pair",
            "/api/v1/translation/custody/validate",
            "/api/v1/translation/tenant-policy/{tenant_id}",
            "/api/v1/translation/glossaries",
            "/api/v1/translation/instruction-sets",
            "/api/v1/translation/models",
            "/api/v1/translation/models/validate",
            "/api/v1/translation/models/{model_id}/lifecycle",
            "/api/v1/translation/models/{model_id}/lifecycle/transitions",
            "/api/v1/translation/models/lifecycle/rollback",
            "/api/v1/translation/live-smoke",
            "/api/v1/translation/local-model-ranking",
            "/api/v1/translation/env-discovery",
            "/api/v1/translation/bhs/evidence-status",
            "/api/v1/translation/reviews",
            "/api/v1/translation/jobs/{job_id}/reviews",
            "/api/v1/translation/admin",
        ],
    }


def app_json() -> str:
    """Return the canonical deterministic OpenAPI contract."""

    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


_OPENAPI_HTTP_METHODS = frozenset(
    {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
)


def _canonical_openapi() -> dict[str, Any]:
    """Generate the API contract with the middleware auth boundary declared."""

    if app.openapi_schema is not None:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        openapi_version=app.openapi_version,
        summary=app.summary,
        description=app.description,
        routes=app.routes,
    )
    security_schemes = schema.setdefault("components", {}).setdefault(
        "securitySchemes", {}
    )
    security_schemes.update(
        {
            "bearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "description": (
                    "Bearer API/session/OIDC access token when a protected auth "
                    "mode is enabled (including EDC_AUTH_MODE=oidc). Local-only "
                    "modes are rejected outside "
                    "local/dev/test."
                ),
            },
            "sessionCookie": {
                "type": "apiKey",
                "in": "cookie",
                "name": SESSION_COOKIE_NAME,
                "description": (
                    "Purpose-bound browser session cookie. Unsafe cookie-channel "
                    "requests also require the runtime CSRF/origin checks."
                ),
            },
        }
    )

    for path, path_item in schema.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if method not in _OPENAPI_HTTP_METHODS or not isinstance(operation, dict):
                continue
            public = path in PUBLIC_PATHS or (
                path in SESSION_BOOTSTRAP_PATHS and method.upper() in {"POST", "DELETE"}
            )
            operation["security"] = (
                [] if public else [{"bearerAuth": []}, {"sessionCookie": []}]
            )

    app.openapi_schema = schema
    return schema


app.openapi = _canonical_openapi  # type: ignore[method-assign]
