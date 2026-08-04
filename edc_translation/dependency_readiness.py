"""Bounded, secret-safe readiness checks shared by service runtimes."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from edc_translation.auth import deployment_auth_policy_error
from edc_translation.readiness import model_runtime_probes

POSTGRES_TIMEOUT_SECONDS = 1
POSTGRES_STATEMENT_TIMEOUT_MS = 1_000
KAFKA_TIMEOUT_SECONDS = 0.75


def probe_postgres(dsn: str = "") -> dict[str, Any]:
    """Run a real query without returning the DSN or driver error text.

    When the process Postgres runtime is started, readiness uses that owned pool
    rather than opening a fresh bypass connection.
    """
    try:
        from edc_translation.postgres_runtime import PROCESS_POSTGRES_RUNTIME

        runtime = PROCESS_POSTGRES_RUNTIME.get()
        if runtime is not None:
            return runtime.readiness()
    except Exception as exc:
        return {
            "required": True,
            "ok": False,
            "detail": f"probe_failed:{type(exc).__name__}",
        }

    if not dsn:
        return {"required": True, "ok": False, "detail": "configuration_missing"}
    try:
        from edc_translation.postgres_backend import connect

        connection = connect(
            dsn,
            autocommit=True,
            connect_timeout_seconds=POSTGRES_TIMEOUT_SECONDS,
            statement_timeout_ms=POSTGRES_STATEMENT_TIMEOUT_MS,
        )
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                row = cursor.fetchone()
            value = (
                next(iter(row.values()), None)
                if isinstance(row, Mapping)
                else row[0]
                if row
                else None
            )
            ok = value == 1
        finally:
            connection.close()
    except Exception as exc:
        return {
            "required": True,
            "ok": False,
            "detail": f"probe_failed:{type(exc).__name__}",
        }
    return {"required": True, "ok": ok, "detail": "query_ok" if ok else "query_failed"}


def probe_kafka(bootstrap: str) -> dict[str, Any]:
    """Complete a bounded Kafka metadata handshake; never echo broker addresses."""
    first = bootstrap.split(",", 1)[0].strip()
    if "://" in first:
        first = first.split("://", 1)[1]
    host, separator, raw_port = first.rpartition(":")
    if not separator:
        host, raw_port = first, "9092"
    try:
        port = int(raw_port)
        if not host or not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        return {"required": True, "ok": False, "detail": "configuration_invalid"}
    normalized = f"{host}:{port}"
    transport = None
    try:
        from edc_translation.kafka_backend import AiokafkaSyncTransport

        transport = AiokafkaSyncTransport(
            bootstrap_servers=normalized,
            group_id="edc-translation-readiness",
            client_id="edc-translation-readiness",
            consume_topics=[],
            operation_timeout_seconds=KAFKA_TIMEOUT_SECONDS,
        )
        transport.start()
    except Exception as exc:
        return {
            "required": True,
            "ok": False,
            "detail": f"probe_failed:{type(exc).__name__}",
        }
    finally:
        if transport is not None:
            try:
                transport.close()
            except Exception:
                pass
    return {"required": True, "ok": True, "detail": "broker_handshake_ok"}


def probe_identity_configuration(
    env: Mapping[str, str], *, require_ldap: bool = True
) -> dict[str, Any]:
    """Report only identity behavior the selected runtime actually implements.

    ``require_ldap`` remains as a compatibility argument for callers compiled
    against the old helper.  It no longer changes the result: this application
    has no LDAP bind implementation, and configuration presence must never be
    promoted into directory readiness.
    """

    del require_ldap
    mode = env.get("EDC_AUTH_MODE", "disabled").strip().lower() or "disabled"
    deployment_environment = (
        env.get("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    )
    if deployment_auth_policy_error(mode, deployment_environment) is not None:
        return {
            "required": True,
            "ok": False,
            "detail": "local_only_auth_mode_rejected_nonlocal",
        }
    if mode == "disabled":
        return {"required": False, "ok": True, "detail": "disabled_local"}
    if mode == "jwt_ldap":
        return {
            "required": True,
            "ok": False,
            "detail": "legacy_mode_never_implemented_ldap_bind",
        }
    if mode == "standalone_jwt":
        configured = bool(env.get("EDC_JWT_SECRET", "").strip())
        return {
            "required": True,
            "ok": configured,
            "detail": (
                "standalone_jwt_configured_non_external"
                if configured
                else "configuration_incomplete"
            ),
        }
    if mode == "static":
        ok = bool(env.get("EDC_STATIC_API_TOKEN_HASH", "").strip())
        return {
            "required": True,
            "ok": ok,
            "detail": "configuration_complete" if ok else "configuration_incomplete",
        }
    if mode == "oidc":
        issuer = env.get("EDC_OIDC_ISSUER", "").strip()
        audience = env.get("EDC_OIDC_AUDIENCE", "").strip()
        jwks = env.get("EDC_OIDC_JWKS_JSON", "").strip() or env.get(
            "EDC_OIDC_JWKS_URL", ""
        ).strip()
        ok = bool(issuer and audience and jwks)
        return {
            "required": True,
            "ok": ok,
            "detail": (
                "oidc_jwks_configured" if ok else "oidc_configuration_incomplete"
            ),
        }
    return {"required": True, "ok": False, "detail": "mode_not_production_ready"}


def evaluate_runtime_dependencies(
    env: Mapping[str, str] | None = None,
    *,
    require_postgres: bool = False,
    require_kafka: bool = False,
    include_identity: bool = False,
    include_model_runtime: bool = False,
) -> tuple[bool, dict[str, dict[str, Any]]]:
    active = os.environ if env is None else env
    probes: dict[str, dict[str, Any]] = {}
    dsn = active.get("EDC_TRANSLATION_POSTGRES_DSN", "").strip()
    bootstrap = (
        active.get("EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS", "")
        or active.get("KAFKA_BOOTSTRAP_SERVERS", "")
        or active.get("REDPANDA_BOOTSTRAP_SERVERS", "")
    ).strip()
    if require_postgres or dsn:
        probes["postgres"] = probe_postgres(dsn)
    if require_kafka or bootstrap:
        probes["kafka"] = probe_kafka(bootstrap)
    if include_identity:
        probes["identity"] = probe_identity_configuration(active)
    if include_model_runtime:
        probes.update(model_runtime_probes(active))
    ready = all(not probe["required"] or probe["ok"] for probe in probes.values())
    return ready, probes


def public_checks(probes: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    return {
        name: (
            "not_required"
            if probe.get("required") is not True
            else "ready"
            if probe.get("ok") is True
            else "unavailable"
        )
        for name, probe in probes.items()
    }
