"""Minimal MCP-style tool surface for the Phase 2 skeleton."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from copy import deepcopy
import json
import os
import re
import sys
from typing import Any

from edc_translation.auth import (
    AuditOutcome,
    AuthError,
    AuthMode,
    MCP_TOOL_SCOPES,
    Principal,
    audit_event,
    deployment_auth_policy_error,
    disabled_auth_principal,
    load_oidc_config_from_env,
    principal_from_oidc_jwt,
    require_mcp_tool_scope,
    _fetch_jwks_document as fetch_jwks_document,
)
from edc_translation.service import (
    DEFAULT_AUDIT_STORE,
    bhs_evidence_status,
    discover_env_contracts,
    engine_routing_diagnostics,
    get_evidence_bundle,
    get_translation_job_bundle,
    get_translation_job_status,
    list_engine_providers,
    local_model_ranking,
    live_provider_smoke,
    score_pair,
    submit_document_bundle_job,
    submit_text_job,
    validate_custody_payload,
    validate_model_bundle,
)

# Env keys accepted for stdio / in-process principal binding when auth is protected.
# Prefer Authorization-shaped values; raw token keys are MCP-process conveniences.
_BEARER_HEADER_PATTERN = re.compile(
    r"^Bearer[ \t]+([^ \t,]+)[ \t]*$", re.IGNORECASE
)
_BEARER_ENV_KEYS = ("AUTHORIZATION", "EDC_AUTHORIZATION", "EDC_MCP_AUTHORIZATION")
_RAW_TOKEN_ENV_KEYS = ("EDC_MCP_BEARER_TOKEN", "EDC_BEARER_TOKEN")
_PROTECTED_AUTH_MODES = frozenset(
    {
        AuthMode.STATIC.value,
        AuthMode.STANDALONE_JWT.value,
        AuthMode.OIDC.value,
    }
)

TOOLS: list[dict[str, Any]] = [
    {
        "name": "translation_list_engines",
        "description": "List available translation provider engines.",
        "input_schema": {
            "type": "object",
            "properties": {
                "include_routing_diagnostics": {"type": "boolean"},
                "source_language": {"type": "string"},
                "target_language": {"type": "string"},
                "allow_nc_licensed": {"type": "boolean"},
            },
        },
    },
    {
        "name": "translation_submit_bundle",
        "description": "Submit a DocumentBundle v1 translation job.",
        "input_schema": {
            "type": "object",
            "properties": {
                "document_bundle": {"type": "object"},
                "target_language": {"type": "string"},
                "provider_id": {"type": "string"},
                "allow_nc_licensed": {"type": "boolean"},
            },
            "required": ["document_bundle", "target_language"],
        },
    },
    {
        "name": "translation_get_job_status",
        "description": "Get local translation job status.",
        "input_schema": {
            "type": "object",
            "properties": {"job_id": {"type": "string"}},
            "required": ["job_id"],
        },
    },
    {
        "name": "translation_get_bundle",
        "description": "Get a completed TranslationBundle v1 by job id.",
        "input_schema": {
            "type": "object",
            "properties": {"job_id": {"type": "string"}},
            "required": ["job_id"],
        },
    },
    {
        "name": "translation_submit_text",
        "description": "Submit raw text as a normalized DocumentBundle translation job.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "source_language": {"type": "string"},
                "target_language": {"type": "string"},
                "provider_id": {"type": "string"},
                "source_name": {"type": "string"},
                "allow_nc_licensed": {"type": "boolean"},
            },
            "required": ["text", "target_language"],
        },
    },
    {
        "name": "translation_score_pair",
        "description": "Score a source/translation text pair.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source_text": {"type": "string"},
                "translated_text": {"type": "string"},
                "source_language": {"type": "string"},
                "target_language": {"type": "string"},
            },
            "required": ["source_text", "translated_text"],
        },
    },
    {
        "name": "translation_validate_model_bundle",
        "description": "Validate a local model bundle and provenance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "model_dir": {"type": "string"},
                "model_id": {"type": "string"},
                "enforce_supply_chain": {"type": "boolean"},
            },
            "required": ["model_dir"],
        },
    },
    {
        "name": "translation_get_evidence_bundle",
        "description": "Get a translation evidence bundle by job id.",
        "input_schema": {
            "type": "object",
            "properties": {"job_id": {"type": "string"}},
            "required": ["job_id"],
        },
    },
    {
        "name": "translation_validate_custody",
        "description": "Validate TranslationBundle custody fields.",
        "input_schema": {
            "type": "object",
            "properties": {"translation_bundle": {"type": "object"}},
            "required": ["translation_bundle"],
        },
    },
    {
        "name": "translation_live_smoke",
        "description": "Run one opt-in tiny live provider smoke check.",
        "input_schema": {
            "type": "object",
            "properties": {
                "provider_id": {"type": "string"},
                "source_language": {"type": "string"},
                "target_language": {"type": "string"},
                "text": {"type": "string"},
                "max_tokens": {"type": "integer"},
            },
        },
    },
    {
        "name": "translation_rank_local_models",
        "description": "Rank local OpenAI-compatible models with tiny opt-in probes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source_language": {"type": "string"},
                "target_language": {"type": "string"},
                "text": {"type": "string"},
                "max_tokens": {"type": "integer"},
                "max_models": {"type": "integer"},
            },
        },
    },
    {
        "name": "translation_discover_env",
        "description": "Scan top-level env files for relevant variable names without values.",
        "input_schema": {
            "type": "object",
            "properties": {"root": {"type": "string"}},
        },
    },
    {
        "name": "translation_bhs_evidence_status",
        "description": "Check BHS evidence prerequisites without changing scores.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

TOOL_ANNOTATIONS: dict[str, dict[str, Any]] = {
    "translation_list_engines": {
        "title": "List Translation Engines",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "translation_submit_bundle": {
        "title": "Submit Document Bundle",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
    "translation_get_job_status": {
        "title": "Get Translation Job Status",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "translation_get_bundle": {
        "title": "Get Translation Bundle",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "translation_submit_text": {
        "title": "Submit Text for Translation",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
    "translation_score_pair": {
        "title": "Score Translation Pair",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "translation_validate_model_bundle": {
        "title": "Validate Model Bundle",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "translation_get_evidence_bundle": {
        "title": "Get Translation Evidence",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "translation_validate_custody": {
        "title": "Validate Translation Custody",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "translation_live_smoke": {
        "title": "Run Live Provider Smoke",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
    "translation_rank_local_models": {
        "title": "Rank Local Models",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
    "translation_discover_env": {
        "title": "Discover Environment Contracts",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "translation_bhs_evidence_status": {
        "title": "Check BHS Evidence Status",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
}

TOOL_INPUT_METADATA: dict[str, dict[str, dict[str, Any]]] = {
    "translation_list_engines": {
        "include_routing_diagnostics": {
            "description": "Include deterministic routing diagnostics in the result."
        },
        "source_language": {
            "description": "BCP 47 source language tag.",
            "maxLength": 64,
        },
        "target_language": {
            "description": "BCP 47 target language tag.",
            "maxLength": 64,
        },
        "allow_nc_licensed": {
            "description": "Request the policy-gated non-commercial model override."
        },
    },
    "translation_submit_bundle": {
        "document_bundle": {"description": "DocumentBundle v1 JSON object."},
        "target_language": {
            "description": "BCP 47 target language tag.",
            "minLength": 1,
            "maxLength": 64,
        },
        "provider_id": {
            "description": "Configured translation provider identifier.",
            "minLength": 1,
            "maxLength": 128,
        },
        "allow_nc_licensed": {
            "description": "Request the policy-gated non-commercial model override."
        },
    },
    "translation_get_job_status": {
        "job_id": {
            "description": "Tenant-scoped translation job identifier.",
            "minLength": 1,
            "maxLength": 256,
        }
    },
    "translation_get_bundle": {
        "job_id": {
            "description": "Tenant-scoped completed translation job identifier.",
            "minLength": 1,
            "maxLength": 256,
        }
    },
    "translation_submit_text": {
        "text": {
            "description": "Source text to normalize and translate.",
            "minLength": 1,
        },
        "source_language": {
            "description": "BCP 47 source language tag or auto.",
            "maxLength": 64,
        },
        "target_language": {
            "description": "BCP 47 target language tag.",
            "minLength": 1,
            "maxLength": 64,
        },
        "provider_id": {
            "description": "Configured translation provider identifier.",
            "minLength": 1,
            "maxLength": 128,
        },
        "source_name": {
            "description": "Non-secret display name for the source text.",
            "maxLength": 512,
        },
        "allow_nc_licensed": {
            "description": "Request the policy-gated non-commercial model override."
        },
    },
    "translation_score_pair": {
        "source_text": {"description": "Source text to compare.", "minLength": 1},
        "translated_text": {
            "description": "Translated text to compare.",
            "minLength": 1,
        },
        "source_language": {
            "description": "BCP 47 source language tag.",
            "maxLength": 64,
        },
        "target_language": {
            "description": "BCP 47 target language tag.",
            "maxLength": 64,
        },
    },
    "translation_validate_model_bundle": {
        "model_dir": {
            "description": "Local path to the model bundle directory.",
            "minLength": 1,
            "maxLength": 4096,
        },
        "model_id": {
            "description": "Optional expected model identifier.",
            "maxLength": 256,
        },
        "enforce_supply_chain": {
            "description": "Require supply-chain metadata and checks."
        },
    },
    "translation_get_evidence_bundle": {
        "job_id": {
            "description": "Tenant-scoped translation job identifier.",
            "minLength": 1,
            "maxLength": 256,
        }
    },
    "translation_validate_custody": {
        "translation_bundle": {
            "description": "TranslationBundle v1 JSON object to validate."
        }
    },
    "translation_live_smoke": {
        "provider_id": {
            "description": "Configured provider identifier.",
            "minLength": 1,
            "maxLength": 128,
        },
        "source_language": {
            "description": "BCP 47 source language tag.",
            "maxLength": 64,
        },
        "target_language": {
            "description": "BCP 47 target language tag.",
            "maxLength": 64,
        },
        "text": {
            "description": "Tiny smoke-test source text.",
            "minLength": 1,
            "maxLength": 4096,
        },
        "max_tokens": {
            "description": "Maximum provider output tokens.",
            "minimum": 1,
            "maximum": 256,
        },
    },
    "translation_rank_local_models": {
        "source_language": {
            "description": "BCP 47 source language tag.",
            "maxLength": 64,
        },
        "target_language": {
            "description": "BCP 47 target language tag.",
            "maxLength": 64,
        },
        "text": {
            "description": "Tiny ranking-probe source text.",
            "minLength": 1,
            "maxLength": 4096,
        },
        "max_tokens": {
            "description": "Maximum output tokens per probe.",
            "minimum": 1,
            "maximum": 256,
        },
        "max_models": {
            "description": "Maximum configured models to probe.",
            "minimum": 1,
            "maximum": 32,
        },
    },
    "translation_discover_env": {
        "root": {
            "description": "Allowlisted local root to scan for env variable names.",
            "minLength": 1,
            "maxLength": 4096,
        }
    },
    "translation_bhs_evidence_status": {},
}


def list_tools() -> dict[str, Any]:
    tools: list[dict[str, Any]] = []
    for tool in TOOLS:
        inventory_item = deepcopy(tool)
        inventory_item["input_schema"]["additionalProperties"] = False
        for property_name, metadata in TOOL_INPUT_METADATA[
            inventory_item["name"]
        ].items():
            inventory_item["input_schema"]["properties"][property_name].update(
                deepcopy(metadata)
            )
        inventory_item["annotations"] = deepcopy(
            TOOL_ANNOTATIONS[inventory_item["name"]]
        )
        inventory_item["required_scope"] = MCP_TOOL_SCOPES[inventory_item["name"]]
        tools.append(inventory_item)
    return {"tools": tools}


def _bearer_token_from_environ(environ: Mapping[str, str]) -> str:
    """Extract a Bearer token for stdio MCP auth (fail closed on malformed values)."""

    for name in _BEARER_ENV_KEYS:
        raw = environ.get(name)
        if raw is None:
            continue
        value = raw.strip()
        if not value:
            continue
        match = _BEARER_HEADER_PATTERN.fullmatch(value)
        if match is None:
            raise AuthError(
                f"{name} must be a Bearer token (Authorization: Bearer <token>)"
            )
        return match.group(1)
    for name in _RAW_TOKEN_ENV_KEYS:
        value = environ.get(name, "").strip()
        if not value:
            continue
        # Tolerate accidental "Bearer …" on raw-token keys.
        match = _BEARER_HEADER_PATTERN.fullmatch(value)
        if match is not None:
            return match.group(1)
        return value
    raise AuthError(
        "Bearer authentication is required for MCP stdio when "
        "EDC_AUTH_MODE is protected"
    )


def _principal_from_stdio_token(mode: str, token: str) -> Principal | None:
    """Resolve a principal from a presented token under a protected auth mode."""

    if mode == AuthMode.OIDC.value:
        cfg = load_oidc_config_from_env()
        jwks = fetch_jwks_document(
            jwks_json=cfg["jwks_json"], jwks_url=cfg["jwks_url"]
        )
        return principal_from_oidc_jwt(
            token,
            issuer=cfg["issuer"],
            audience=cfg["audience"],
            jwks=jwks,
        )
    # Reuse middleware-parity token resolution (static hash / JWT / durable store).
    from edc_translation.auth_middleware import principal_from_presented_token

    return principal_from_presented_token(
        token,
        required_jwt_token_use="access",
        static_only=mode == AuthMode.STATIC.value,
    )


def resolve_mcp_call_principal(
    arguments: dict[str, Any] | None = None,
    *,
    principal: Principal | None = None,
    environ: Mapping[str, str] | None = None,
) -> Principal:
    """Resolve the principal for an MCP tool call.

    Explicit ``principal`` wins (HTTP / library callers already authenticated).
    When ``principal`` is None (stdio CLI or bare ``call_tool``), honor
    ``EDC_AUTH_MODE``:

    * ``disabled`` — local full-scope principal (existing laptop default)
    * ``static`` / ``standalone_jwt`` / ``oidc`` — require env Bearer, fail closed
    * local-only modes outside local/dev/test — fail closed via deployment policy
    """

    if principal is not None:
        return principal

    source = os.environ if environ is None else environ
    mode = (
        source.get("EDC_AUTH_MODE", AuthMode.DISABLED.value).strip().lower()
        or AuthMode.DISABLED.value
    )
    deployment_env = (
        source.get("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    )
    policy_error = deployment_auth_policy_error(mode, deployment_env)
    if policy_error is not None:
        raise AuthError(policy_error)

    if mode == AuthMode.DISABLED.value:
        return disabled_auth_principal(
            tenant_id=str((arguments or {}).get("tenant_id", "standalone"))
        )

    if mode == AuthMode.JWT_LDAP.value:
        raise AuthError(
            "EDC_AUTH_MODE=jwt_ldap is retired because it never "
            "performed an LDAP bind; use standalone_jwt only for "
            "local/test JWT validation"
        )

    if mode not in _PROTECTED_AUTH_MODES:
        raise AuthError(f"Unsupported EDC_AUTH_MODE: {mode}")

    token = _bearer_token_from_environ(source)
    resolved = _principal_from_stdio_token(mode, token)
    if resolved is None:
        raise AuthError("Authentication required")
    return resolved


def _record_stdio_tool_authorization(principal: Principal, tool_name: str) -> None:
    """Pre-call audit gate for protected stdio/in-process default path (HTTP parity)."""

    try:
        DEFAULT_AUDIT_STORE.record(
            audit_event(
                event_type="mcp.tool.call",
                outcome=AuditOutcome.SUCCESS,
                principal=principal,
                resource=tool_name,
                details={
                    "stage": "authorized",
                    "required_scope": MCP_TOOL_SCOPES.get(tool_name, ""),
                    "transport": "stdio",
                },
            )
        )
    except Exception as exc:
        raise AuthError(
            "Tool call was not executed because audit storage is unavailable."
        ) from exc


def call_tool(
    name: str,
    arguments: dict[str, Any] | None = None,
    *,
    principal: Principal | None = None,
) -> dict[str, Any]:
    # JSON-RPC / MCP tool arguments must be an object. Non-dict values (array,
    # string, number, bool) made args.get / Mapping access raise AttributeError
    # outside the KeyError/TypeError/ValueError client-error belt (stdio CLI
    # main() and in-process hosts). HTTP rejects non-object arguments earlier;
    # keep call_tool fail-closed for library + stdio parity.
    # (ERROR-MCP-ARGS-NON-OBJECT-ATTRIBUTEERROR incomplete residual of
    # ERROR-MCP-STDIO-KEYERROR-UNCAUGHT / ERROR-MCP-INT-ARG-UNCAUGHT.)
    if arguments is None:
        args: dict[str, Any] = {}
    elif isinstance(arguments, dict):
        args = arguments
    else:
        return _mcp_client_error(TypeError("arguments must be a JSON object"))
    # When principal is omitted (stdio / bare call_tool), never silently grant
    # disabled_auth full scopes under a protected EDC_AUTH_MODE.
    resolved_from_env = principal is None
    try:
        effective_principal = resolve_mcp_call_principal(args, principal=principal)
        require_mcp_tool_scope(effective_principal, name)
    except AuthError as exc:
        return _mcp_auth_error(exc)

    if (
        resolved_from_env
        and effective_principal.auth_type != AuthMode.DISABLED.value
    ):
        try:
            _record_stdio_tool_authorization(effective_principal, name)
        except AuthError as exc:
            return {
                "is_error": True,
                "error": {
                    "code": "mcp_audit_unavailable",
                    "message": str(exc),
                },
            }
    if name == "translation_list_engines":
        try:
            include_routing_diagnostics = _mcp_bool_arg(
                args, "include_routing_diagnostics", False
            )
            source_language = str(args.get("source_language", "und"))
            target_language = str(args.get("target_language", "und"))
            allow_nc_licensed = _resolve_mcp_allow_nc(
                effective_principal,
                _mcp_bool_arg(args, "allow_nc_licensed", False),
            )
        except AuthError as exc:
            return _mcp_auth_error(exc)
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
        response: dict[str, Any] = {
            "engines": list_engine_providers(
                include_routing_diagnostics=include_routing_diagnostics,
                source_language=source_language,
                target_language=target_language,
                allow_nc_licensed=allow_nc_licensed,
            )
        }
        if include_routing_diagnostics:
            response["routing_diagnostics"] = engine_routing_diagnostics(
                source_language=source_language,
                target_language=target_language,
                allow_nc_licensed=allow_nc_licensed,
            )
        return response
    if name == "translation_submit_bundle":
        try:
            tenant_id = _bound_mcp_tenant(effective_principal, args)
            allow_nc = _resolve_mcp_allow_nc(
                effective_principal,
                _mcp_bool_arg(args, "allow_nc_licensed", False),
            )
        except AuthError as exc:
            return _mcp_auth_error(exc)
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
        try:
            job = submit_document_bundle_job(
                args["document_bundle"],
                target_language=args["target_language"],
                provider_id=args.get("provider_id", "passthrough"),
                allow_nc_licensed=allow_nc,
                tenant_id=tenant_id,
                submitted_by=effective_principal.subject,
            )
        except (KeyError, TypeError, ValueError) as exc:
            # Missing args KeyError + schema-invalid DocumentBundle ValueError
            # must be is_error, not uncaught traceback
            # (ERROR-MCP-STDIO-KEYERROR-UNCAUGHT incomplete c09 ValueError-only close).
            return _mcp_client_error(exc)
        response = {"job": job}
        if job["status"] == "succeeded":
            response["translation_bundle"] = get_translation_job_bundle(
                job["job_id"], tenant_id=tenant_id
            )
        if job["status"] == "failed":
            response["is_error"] = True
            response["error"] = job["error"]
        return response
    if name == "translation_submit_text":
        try:
            tenant_id = _bound_mcp_tenant(effective_principal, args)
            allow_nc = _resolve_mcp_allow_nc(
                effective_principal,
                _mcp_bool_arg(args, "allow_nc_licensed", False),
            )
        except AuthError as exc:
            return _mcp_auth_error(exc)
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
        try:
            job = submit_text_job(
                str(args["text"]),
                source_language=str(args.get("source_language", "auto")),
                target_language=str(args["target_language"]),
                provider_id=str(args.get("provider_id", "passthrough")),
                source_name=str(args.get("source_name", "raw-text.txt")),
                allow_nc_licensed=allow_nc,
                tenant_id=tenant_id,
                submitted_by=effective_principal.subject,
            )
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
        response = {"job": job}
        if job["status"] == "succeeded":
            response["translation_bundle"] = get_translation_job_bundle(
                job["job_id"], tenant_id=tenant_id
            )
        if job["status"] == "failed":
            response["is_error"] = True
            response["error"] = job["error"]
        return response
    if name == "translation_get_job_status":
        # Bind job_id before the not-found KeyError path so missing args cannot
        # re-raise inside the except body (ERROR-MCP-GET-JOB-KEYERROR-RERAISE
        # incomplete residual of c10 ERROR-MCP-STDIO-KEYERROR-UNCAUGHT).
        try:
            job_id = str(args["job_id"])
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
        try:
            return {
                "job": get_translation_job_status(
                    job_id,
                    tenant_id=effective_principal.tenant_id,
                )
            }
        except KeyError:
            return {
                "is_error": True,
                "error": {
                    "code": "translation_job_not_found",
                    "message": f"Translation job not found: {job_id}",
                },
            }
    if name == "translation_get_bundle":
        try:
            job_id = str(args["job_id"])
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
        try:
            return {
                "translation_bundle": get_translation_job_bundle(
                    job_id,
                    tenant_id=effective_principal.tenant_id,
                )
            }
        except KeyError:
            return {
                "is_error": True,
                "error": {
                    "code": "translation_job_not_found",
                    "message": f"Translation job not found: {job_id}",
                },
            }
        except ValueError as exc:
            return {
                "is_error": True,
                "error": {
                    "code": "translation_bundle_unavailable",
                    "message": str(exc),
                },
            }
    if name == "translation_score_pair":
        try:
            return {
                "quality": score_pair(
                    str(args["source_text"]),
                    str(args["translated_text"]),
                    source_language=str(args.get("source_language", "und")),
                    target_language=str(args.get("target_language", "und")),
                )
            }
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
    if name == "translation_validate_model_bundle":
        try:
            result = validate_model_bundle(
                str(args["model_dir"]),
                model_id=args.get("model_id"),
                enforce_supply_chain=_mcp_bool_arg(
                    args, "enforce_supply_chain", True
                ),
                tenant_id=effective_principal.tenant_id,
            )
        except (KeyError, TypeError, ValueError) as exc:
            # ModelPathError (path jail) is a ValueError; refuse outside allowlist.
            # Missing model_dir KeyError must also be is_error (not traceback).
            return _mcp_client_error(exc)
        return {"model_status": result, "is_error": not result["valid"]}
    if name == "translation_get_evidence_bundle":
        try:
            job_id = str(args["job_id"])
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
        try:
            return {
                "evidence_bundle": get_evidence_bundle(
                    job_id,
                    tenant_id=effective_principal.tenant_id,
                )
            }
        except KeyError:
            return {
                "is_error": True,
                "error": {
                    "code": "translation_job_not_found",
                    "message": f"Translation job not found: {job_id}",
                },
            }
    if name == "translation_validate_custody":
        try:
            return {
                "custody": validate_custody_payload(
                    dict(args["translation_bundle"]),
                )
            }
        except (KeyError, TypeError, ValueError) as exc:
            return _mcp_client_error(exc)
    if name == "translation_live_smoke":
        # Strict int: reject bool/float/string/inf before live smoke (c11/c13 +
        # residual bool True→1 / float 1.5→1 type confusion).
        # Range matches TOOL_PARAMETER_CONSTRAINTS (1..256); smoke also clamps.
        try:
            raw_tokens = args.get("max_tokens", 64)
            max_tokens = _mcp_strict_int(raw_tokens, field="max_tokens", default=64)
            _mcp_require_int_range(max_tokens, field="max_tokens", minimum=1, maximum=256)
        except (TypeError, ValueError, OverflowError) as exc:
            return _mcp_client_error(exc)
        return {
            "smoke": live_provider_smoke(
                str(args.get("provider_id", "local_openai_compat")),
                source_language=str(args.get("source_language", "en")),
                target_language=str(args.get("target_language", "fr")),
                text=str(args.get("text", "Translate this sentence.")),
                max_tokens=max_tokens,
            )
        }
    if name == "translation_rank_local_models":
        try:
            max_tokens = _mcp_strict_int(
                args.get("max_tokens", 64), field="max_tokens", default=64
            )
            max_models = _mcp_strict_int(
                args.get("max_models", 4), field="max_models", default=4
            )
            _mcp_require_int_range(max_tokens, field="max_tokens", minimum=1, maximum=256)
            _mcp_require_int_range(max_models, field="max_models", minimum=1, maximum=32)
        except (TypeError, ValueError, OverflowError) as exc:
            return _mcp_client_error(exc)
        return {
            "models": local_model_ranking(
                source_language=str(args.get("source_language", "en")),
                target_language=str(args.get("target_language", "fr")),
                text=str(args.get("text", "Translate this sentence.")),
                max_tokens=max_tokens,
                max_models=max_models,
            )
        }
    if name == "translation_discover_env":
        return {
            "env_files": discover_env_contracts(root=str(args.get("root", "D:/GITHUB")))
        }
    if name == "translation_bhs_evidence_status":
        return {"bhs": bhs_evidence_status()}
    raise ValueError(f"Unknown MCP tool: {name!r}")


def _mcp_strict_bool(value: Any, *, field: str) -> bool:
    """Accept only real booleans. Reject string/int truthiness type confusion.

    ``bool("false")`` is True in Python, so MCP JSON string booleans must not
    pass through ``bool(...)`` (MCP-ALLOW-NC-STRING-FALSE-TRUTHY incomplete
    residual after API Pydantic bool + tenant-policy strict bool closes).
    """

    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a boolean")
    return value


def _mcp_strict_int(value: Any, *, field: str, default: int | None = None) -> int:
    """Accept only real integers. Reject bool (True→1) and float (1.5→1).

    ``int(True)`` is 1 and ``int(1.5)`` is 1 in Python; MCP JSON must not
    type-confuse booleans/floats into token/model caps (C17–C19 residual).
    """

    if value is None and default is not None:
        return int(default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer")
    return int(value)


def _mcp_require_int_range(
    value: int, *, field: str, minimum: int, maximum: int
) -> int:
    """Enforce documented MCP integer bounds after strict type checks."""

    if value < minimum or value > maximum:
        raise ValueError(f"{field} must be between {minimum} and {maximum}")
    return value


def _mcp_bool_arg(args: Mapping[str, Any], field: str, default: bool = False) -> bool:
    """Read optional boolean tool argument with strict typing."""

    if field not in args or args[field] is None:
        return default
    return _mcp_strict_bool(args[field], field=field)


def _mcp_client_error(exc: BaseException) -> dict[str, Any]:
    """Stable is_error envelope for client/contract failures (not traceback)."""

    if isinstance(exc, KeyError):
        missing = exc.args[0] if exc.args else "argument"
        message = f"missing required argument: {missing}"
        code = "contract_validation_failed"
    else:
        message = str(exc) or "invalid MCP tool arguments"
        code = "contract_validation_failed"
    return {
        "is_error": True,
        "error": {
            "code": code,
            "message": message,
        },
    }


def _resolve_mcp_allow_nc(principal: Principal, allow_nc_licensed: bool) -> bool:
    """MCP analogue of resolve_allow_nc_licensed (BE006-C)."""
    if not allow_nc_licensed:
        return False
    if "tenant:policy:write" not in principal.scopes:
        raise AuthError("allow_nc_licensed override requires tenant:policy:write")
    try:
        DEFAULT_AUDIT_STORE.record(
            audit_event(
                event_type="policy.allow_nc_override",
                outcome=AuditOutcome.SUCCESS,
                principal=principal,
                resource=principal.tenant_id,
                details={"allow_nc_licensed": True},
            )
        )
    except Exception as exc:
        raise AuthError("allow_nc_licensed override audit write failed") from exc
    return True


def _bound_mcp_tenant(principal: Principal, args: dict[str, Any]) -> str:
    """MCP analogue of bind_request_tenant.

    Tenant always derived from Principal for authenticated principals (Auth tranche).
    disabled auth allows caller tenant_id for local flexibility.
    """
    requested = str(args.get("tenant_id", principal.tenant_id))
    if principal.auth_type == "disabled":
        return requested
    if requested != principal.tenant_id:
        raise AuthError(
            f"principal tenant {principal.tenant_id!r} cannot access {requested!r}"
        )
    return principal.tenant_id


def _mcp_auth_error(exc: AuthError) -> dict[str, Any]:
    return {
        "is_error": True,
        "error": {
            "code": "mcp_authorization_failed",
            "message": str(exc),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="edc-translation-mcp")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--call-tool")
    parser.add_argument("--arguments-json", default="{}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # Static tool metadata must remain available without database ownership.
    if not args.call_tool:
        print(json.dumps(list_tools(), indent=2))
        return 0

    from edc_translation.postgres_runtime import (
        close_process_postgres_runtime,
        start_process_postgres_runtime_if_configured,
    )

    try:
        start_process_postgres_runtime_if_configured()
        try:
            result = call_tool(args.call_tool, json.loads(args.arguments_json))
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            # Last-line belt for residual client/contract failures (KeyError
            # missing args, JSONDecodeError subclass of ValueError, type
            # confusion, int(+/-inf) OverflowError): stable is_error JSON,
            # not traceback.
            result = _mcp_client_error(exc)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        # Envelope delivered (including is_error from call_tool) exits 0 so agent
        # hosts parse JSON; uncaught client-error path above exits 1.
        return 0
    finally:
        close_process_postgres_runtime()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
