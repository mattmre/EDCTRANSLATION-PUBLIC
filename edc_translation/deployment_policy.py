"""Deployment-boundary policies for intentionally local-only capabilities."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any


LOCAL_DEPLOYMENT_ENVIRONMENTS = frozenset({"local", "local-kind", "dev", "test"})
TEXT_FILE_BATCH_BACKEND = "process_local_filesystem_thread"
DURABLE_JOB_BACKENDS = frozenset({"postgres"})
DURABLE_QUEUE_BACKENDS = frozenset({"postgres", "kafka"})
SUPPORTED_GOVERNANCE_BACKENDS = frozenset({"local", "postgres"})


def deployment_environment(environ: Mapping[str, str] | None = None) -> str:
    """Return the normalized deployment environment used by runtime policy."""

    source = os.environ if environ is None else environ
    return source.get("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"


def allow_local_governance_bootstrap(
    environ: Mapping[str, str] | None = None,
) -> bool:
    """Return whether missing governance may be auto-bootstrapped.

    Production and staging must fail closed on unknown tenant policy or baseline
    instruction sets until an authorized ``tenant:policy:write`` path creates
    them. Local/dev/test retain convenient bootstrap defaults.
    """

    return deployment_environment(environ) in LOCAL_DEPLOYMENT_ENVIRONMENTS


def _env_job_backend(source: Mapping[str, str]) -> str:
    configured = source.get("EDC_TRANSLATION_JOB_BACKEND", "").strip().lower()
    if configured:
        return configured
    queue_backend = source.get("EDC_TRANSLATION_QUEUE_BACKEND", "").strip().lower()
    if queue_backend in DURABLE_QUEUE_BACKENDS:
        # Incomplete durable config is treated as durable for fail-closed policy.
        return "postgres"
    return "local"


def _env_queue_backend(source: Mapping[str, str]) -> str:
    configured = source.get("EDC_TRANSLATION_QUEUE_BACKEND", "").strip().lower()
    if configured:
        return configured
    job_backend = _env_job_backend(source)
    return job_backend if job_backend in DURABLE_QUEUE_BACKENDS else "local"


def _uses_durable_job_or_queue(source: Mapping[str, str]) -> bool:
    return (
        _env_job_backend(source) in DURABLE_JOB_BACKENDS
        or _env_queue_backend(source) in DURABLE_QUEUE_BACKENDS
    )


def resolve_governance_backend(
    environ: Mapping[str, str] | None = None,
) -> str:
    """Resolve governance/review repository backend and fail closed on escapes.

    ``EDC_TRANSLATION_GOVERNANCE_BACKEND=local`` is restricted to local/dev/test
    non-durable deployments. Production/staging durable job or queue backends
    must use Postgres governance and review repositories.
    """

    source = os.environ if environ is None else environ
    configured = source.get("EDC_TRANSLATION_GOVERNANCE_BACKEND", "").strip().lower()
    if configured and configured not in SUPPORTED_GOVERNANCE_BACKENDS:
        raise ValueError(
            "unsupported EDC_TRANSLATION_GOVERNANCE_BACKEND: " f"{configured}"
        )

    job_backend = _env_job_backend(source)
    durable_plane = _uses_durable_job_or_queue(source)
    environment = deployment_environment(source)

    if configured:
        backend = configured
    else:
        backend = "postgres" if job_backend in DURABLE_JOB_BACKENDS else "local"

    if backend == "local":
        if environment not in LOCAL_DEPLOYMENT_ENVIRONMENTS:
            raise ValueError(
                "EDC_TRANSLATION_GOVERNANCE_BACKEND=local is only allowed in "
                "local/dev/test; production/staging must use postgres "
                "governance and review repositories"
            )
        if durable_plane:
            raise ValueError(
                "local governance is incompatible with durable job/queue "
                "backends (postgres/kafka); set "
                "EDC_TRANSLATION_GOVERNANCE_BACKEND=postgres"
            )

    if durable_plane and environment not in LOCAL_DEPLOYMENT_ENVIRONMENTS:
        if backend != "postgres":
            raise ValueError(
                "production/staging durable operation requires postgres "
                "governance and review repositories"
            )

    return backend


def governance_runtime_contract(
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Describe the active governance/review backend and its durability.

    Invalid combinations are reported as unavailable rather than raising so
    readiness/summary surfaces can expose a truthful contract. Startup/config
    factories still fail closed via :func:`resolve_governance_backend`.
    """

    source = os.environ if environ is None else environ
    environment = deployment_environment(source)
    job_backend = _env_job_backend(source)
    queue_backend = _env_queue_backend(source)
    configured = source.get("EDC_TRANSLATION_GOVERNANCE_BACKEND", "").strip().lower()
    local_backend_allowed = (
        environment in LOCAL_DEPLOYMENT_ENVIRONMENTS
        and not _uses_durable_job_or_queue(source)
    )
    try:
        backend = resolve_governance_backend(source)
    except ValueError as exc:
        return {
            "feature": "governance",
            "backend": configured or "invalid",
            "deployment_environment": environment,
            "job_backend": job_backend,
            "queue_backend": queue_backend,
            "available": False,
            "availability": "unavailable_invalid_configuration",
            "allowed_local_deployment_environments": sorted(
                LOCAL_DEPLOYMENT_ENVIRONMENTS
            ),
            "durable": False,
            "distributed": False,
            "local_backend_allowed": local_backend_allowed,
            "config_error": str(exc),
        }

    durable = backend == "postgres"
    return {
        "feature": "governance",
        "backend": backend,
        "deployment_environment": environment,
        "job_backend": job_backend,
        "queue_backend": queue_backend,
        "available": True,
        "availability": (
            "available_postgres_durable" if durable else "available_process_local_only"
        ),
        "allowed_local_deployment_environments": sorted(LOCAL_DEPLOYMENT_ENVIRONMENTS),
        "durable": durable,
        "distributed": durable,
        "local_backend_allowed": local_backend_allowed,
        "config_error": None,
    }


def text_file_batch_runtime_contract(
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Describe the real TextFileBatch implementation and its availability.

    The current implementation owns an in-process repository, starts a local
    thread, and reads/writes host filesystem paths.  It is therefore useful for
    a single-node local workflow but is not a durable distributed batch service.
    """

    environment = deployment_environment(environ)
    available = environment in LOCAL_DEPLOYMENT_ENVIRONMENTS
    return {
        "feature": "text_file_batch",
        "backend": TEXT_FILE_BATCH_BACKEND,
        "deployment_environment": environment,
        "available": available,
        "availability": (
            "available_single_node_local"
            if available
            else "unavailable_outside_local_dev_test"
        ),
        "allowed_deployment_environments": sorted(LOCAL_DEPLOYMENT_ENVIRONMENTS),
        "durable": False,
        "distributed": False,
    }


def text_file_batch_unavailable_detail(
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any] | None:
    """Return a structured 503 detail when TextFileBatch must fail closed."""

    contract = text_file_batch_runtime_contract(environ)
    if contract["available"] is True:
        return None
    return {
        "code": "text_file_batch_unavailable",
        "message": (
            "Text-file batch routes use process-local state, threads, and host "
            "filesystem paths; they are available only in local/dev/test."
        ),
        **contract,
        "retryable": False,
    }
