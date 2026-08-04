"""FastAPI auth middleware with explicit disabled-local default."""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from edc_translation.auth import (
    AuditOutcome,
    AuthError,
    AuthMode,
    JsonTokenAuditStore,
    Principal,
    audit_event,
    deployment_auth_policy_error,
    disabled_auth_principal,
    principal_from_session_jwt,
    principal_from_oidc_jwt,
    load_oidc_config_from_env,
    _fetch_jwks_document as fetch_jwks_document,
    require_tenant,
    require_scope,
    verify_api_token,
)
from edc_translation.credential_channel import AuthorizationState, parse_authorization
from edc_translation.observability import tenant_context
from edc_translation.request_limits import SessionLoginLimiter, positive_int_from_env
from .service import DEFAULT_AUDIT_STORE  # enables audit on tenant binding for durable auth paths (Auth tranche)


PUBLIC_PATHS = {
    "/health",
    "/healthz",
    "/readyz",
    "/admin/login",
}
LIVENESS_AND_READINESS_PATHS = {"/health", "/healthz", "/readyz"}
DISABLED_DOCUMENTATION_PATHS = {"/docs", "/redoc", "/openapi.json"}

# FE001 browser session: exchange bearer token for cookie without requiring an
# existing principal. Cookie is validated on subsequent protected routes.
SESSION_BOOTSTRAP_PATHS = {
    "/api/v1/translation/session",
}

# Failed-auth attempt budget for protected modes (standalone_jwt / static / oidc).
# Counts only client auth failures (401 paths), not successful auth or backend
# outages (503). When the budget is exhausted, further attempts 429 before crypto.
# Operator-tunable; keep defaults low for brute-force resistance.
AUTH_ATTEMPT_RATE_PER_SOURCE = positive_int_from_env(
    "EDC_AUTH_ATTEMPT_RATE_PER_SOURCE", 20
)
AUTH_ATTEMPT_RATE_GLOBAL = positive_int_from_env("EDC_AUTH_ATTEMPT_RATE_GLOBAL", 100)
AUTH_ATTEMPT_RATE_CONCURRENT = positive_int_from_env(
    "EDC_AUTH_ATTEMPT_RATE_CONCURRENT", 32
)
AUTH_ATTEMPT_RETRY_AFTER_SECONDS = positive_int_from_env(
    "EDC_AUTH_ATTEMPT_RATE_WINDOW_SECONDS", 60
)
_AUTH_ATTEMPT_LIMITER = SessionLoginLimiter(
    per_source=AUTH_ATTEMPT_RATE_PER_SOURCE,
    global_attempts=AUTH_ATTEMPT_RATE_GLOBAL,
    concurrent=AUTH_ATTEMPT_RATE_CONCURRENT,
    window_seconds=float(AUTH_ATTEMPT_RETRY_AFTER_SECONDS),
)


class PrincipalAuthMiddleware(BaseHTTPMiddleware):
    """Attach a principal in local mode and enforce bearer auth when enabled."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path in DISABLED_DOCUMENTATION_PATHS:
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        if request.url.path in LIVENESS_AND_READINESS_PATHS:
            return await call_next(request)

        mode = os.getenv("EDC_AUTH_MODE", AuthMode.DISABLED.value).strip().lower()
        deployment_env = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower()
        policy_error = deployment_auth_policy_error(mode, deployment_env)
        if policy_error is not None:
            return JSONResponse(status_code=503, content={"detail": policy_error})

        if request.method == "OPTIONS" or request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        if (
            request.url.path in SESSION_BOOTSTRAP_PATHS
            and request.method in {"POST", "DELETE"}
        ):
            # The route validates the POST body only; DELETE only clears a
            # cookie. Resolving Authorization/cookies here would duplicate the
            # expensive credential check before the route's rate limiter.
            return await call_next(request)

        if mode == AuthMode.DISABLED.value:
            request.state.principal = disabled_auth_principal(
                tenant_id=request.headers.get("X-EDC-Tenant-ID", "standalone")
            )
            tenant_context.set(request.state.principal.tenant_id)
            return await call_next(request)

        if mode == AuthMode.JWT_LDAP.value:
            return JSONResponse(
                status_code=500,
                content={
                    "detail": (
                        "EDC_AUTH_MODE=jwt_ldap is retired because it never "
                        "performed an LDAP bind; use standalone_jwt only for "
                        "local/test JWT validation"
                    )
                },
            )
        if mode not in {
            AuthMode.STANDALONE_JWT.value,
            AuthMode.STATIC.value,
            AuthMode.OIDC.value,
        }:
            return JSONResponse(
                status_code=500,
                content={"detail": "Unsupported authentication mode"},
            )

        attempt_key = _auth_attempt_key(request)
        # Reject before credential crypto when this source already exhausted
        # the failed-auth budget (c04-a06 / c05-a07 residual).
        if _AUTH_ATTEMPT_LIMITER.is_limited(attempt_key):
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many authentication attempts"},
                headers={
                    "Retry-After": str(AUTH_ATTEMPT_RETRY_AFTER_SECONDS),
                },
            )

        try:
            if mode == AuthMode.OIDC.value:
                principal = _principal_from_oidc_authorization(request)
            else:
                principal = _principal_from_authorization(
                    request,
                    static_only=mode == AuthMode.STATIC.value,
                )
        except MalformedAuthorizationHeader:
            _AUTH_ATTEMPT_LIMITER.record_attempt(attempt_key)
            return JSONResponse(
                status_code=401,
                content={"detail": "Malformed Authorization header"},
            )
        except AuthError as exc:
            # Do not echo JWT validation details (issuer/kid/signature/exp) —
            # those are authentication failures, not backend outages.
            # Classify by message *prefix*: client token failures from
            # principal_from_oidc_jwt use "OIDC JWT …" / "JWT …"; JWKS/config
            # outages use "OIDC JWKS …", "JWKS …", "EDC_OIDC…", etc.
            # Substring matching on "jwks" misclassified
            # "OIDC JWT kid not found in JWKS" as backend and skipped the
            # failed-auth budget (c07-a01).
            if mode == AuthMode.OIDC.value and _oidc_auth_error_is_client_failure(
                str(exc)
            ):
                _AUTH_ATTEMPT_LIMITER.record_attempt(attempt_key)
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Authentication required"},
                )
            # Backend/config outages are not client auth failures — do not burn
            # the attempt budget or lock operators out during JWKS downtime.
            return JSONResponse(
                status_code=503,
                content={"detail": "Authentication backend unavailable"},
            )
        if principal is None:
            _AUTH_ATTEMPT_LIMITER.record_attempt(attempt_key)
            return JSONResponse(
                status_code=401,
                content={"detail": "Authentication required"},
            )

        tenant_id = request.headers.get("X-EDC-Tenant-ID")
        if tenant_id:
            try:
                require_tenant(principal, tenant_id)
            except AuthError as exc:
                return JSONResponse(status_code=403, content={"detail": str(exc)})

        request.state.principal = principal
        tenant_context.set(principal.tenant_id)
        return await call_next(request)


SESSION_COOKIE_NAME = "edc_session"


def _client_source(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


def _auth_path_class(path: str) -> str:
    """Coarse path class so budgets are not shared across unrelated surfaces."""

    if path.startswith("/api/v1/translation"):
        return "translation-api"
    if path.startswith("/mcp"):
        return "mcp"
    if path.startswith("/admin"):
        return "admin"
    return "other"


def _auth_attempt_key(request: Request) -> str:
    return f"{_client_source(request)}:{_auth_path_class(request.url.path)}"


def _oidc_auth_error_is_client_failure(message: str) -> bool:
    """Return True when an OIDC AuthError is a bad client credential.

    ``principal_from_oidc_jwt`` client-token failures are phrased as
    ``OIDC JWT …`` or ``JWT …``. JWKS fetch/config failures use distinct
    prefixes (``OIDC JWKS …``, bare ``JWKS …``, ``EDC_OIDC…``, RSA JWK
    material errors). Prefix classification avoids false backend-outage
    hits when a client message merely *contains* the substring ``jwks``
    (e.g. ``OIDC JWT kid not found in JWKS``).
    """

    lower = message.strip().lower()
    return lower.startswith("oidc jwt") or lower.startswith("jwt ")


class MalformedAuthorizationHeader(ValueError):
    """A present Authorization header cannot select the cookie channel."""


def resolve_allow_nc_licensed(principal: Principal, allow_nc_licensed: bool) -> bool:
    """Honor request NC override only with tenant:policy:write + audit (BE006-C).

    Returns False when the client did not request an override (effective NC still
    follows tenant policy in the service layer). Raises HTTP 403 when the client
    requests override without policy-write scope.
    """

    if not allow_nc_licensed:
        return False
    if "tenant:policy:write" not in principal.scopes:
        raise HTTPException(
            status_code=403,
            detail=(
                "allow_nc_licensed override requires tenant:policy:write "
                "(or an admin role that includes that scope)"
            ),
        )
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
        # The operator decision requires a durable event for this elevated
        # override. Never authorize it when the audit trail cannot be written.
        raise HTTPException(
            status_code=503,
            detail="allow_nc_licensed override audit write failed",
        ) from exc
    return True


def principal_from_presented_token(
    token: str,
    *,
    required_jwt_token_use: str | None = None,
    jwt_only: bool = False,
    static_only: bool = False,
) -> Principal | None:
    """Resolve a principal from a raw bearer/session token (middleware parity).

    Resolution order matches protected-route auth: postgres token store (when
    configured), JSON token audit store, static API token hash, then JWT via
    ``EDC_JWT_SECRET``. Returns None when the token cannot be validated.
    Raises ``AuthError`` when a configured durable auth backend is unavailable.
    """

    token = (token or "").strip()
    if not token:
        return None

    if static_only:
        static_hash = os.getenv("EDC_STATIC_API_TOKEN_HASH", "").strip()
        if not static_hash:
            raise AuthError("static API token hash is not configured")
        if not verify_api_token(token, static_hash):
            return None
        scopes = frozenset(
            scope.strip()
            for scope in os.getenv("EDC_STATIC_API_TOKEN_SCOPES", "").split(",")
            if scope.strip()
        )
        return Principal(
            subject=os.getenv("EDC_STATIC_API_TOKEN_SUBJECT", "static-api-token"),
            tenant_id=os.getenv("EDC_STATIC_API_TOKEN_TENANT", "standalone"),
            scopes=scopes,
            auth_type="api_token",
            token_id="static",
        )

    # Browser cookies are purpose-bound JWTs. Never reinterpret an API token as
    # a cookie credential, even when it is valid in the bearer channel.
    if jwt_only:
        jwt_secret = os.getenv("EDC_JWT_SECRET", "").strip()
        if not jwt_secret:
            return None
        try:
            return principal_from_session_jwt(
                token,
                secret=jwt_secret,
                required_token_use=required_jwt_token_use,
            )
        except AuthError:
            return None

    # Durable postgres-backed token + audit path (wired for Auth tranche)
    auth_backend = os.getenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "").strip().lower()
    if auth_backend == "postgres":
        try:
            from .postgres_backend import make_postgres_token_store

            ts = make_postgres_token_store()
            return ts.authenticate(token)
        except AuthError:
            return None
        except Exception:
            # A configured durable auth backend must fail closed. Falling back
            # to static or JWT-only auth would hide broken production evidence.
            raise AuthError("configured postgres auth store is unavailable")

    store_path = os.getenv("EDC_TOKEN_AUDIT_STORE_PATH", "").strip()
    if store_path:
        try:
            return JsonTokenAuditStore(store_path).principal_from_token(token)
        except AuthError:
            pass

    static_hash = os.getenv("EDC_STATIC_API_TOKEN_HASH", "").strip()
    if static_hash and verify_api_token(token, static_hash):
        scopes = frozenset(
            scope.strip()
            for scope in os.getenv("EDC_STATIC_API_TOKEN_SCOPES", "").split(",")
            if scope.strip()
        )
        return Principal(
            subject=os.getenv("EDC_STATIC_API_TOKEN_SUBJECT", "static-api-token"),
            tenant_id=os.getenv("EDC_STATIC_API_TOKEN_TENANT", "standalone"),
            scopes=scopes,
            auth_type="api_token",
            token_id="static",
        )

    jwt_secret = os.getenv("EDC_JWT_SECRET", "").strip()
    if jwt_secret:
        try:
            return principal_from_session_jwt(
                token,
                secret=jwt_secret,
                required_token_use=required_jwt_token_use,
            )
        except AuthError:
            return None
    return None


def _principal_from_oidc_authorization(request: Request) -> Principal | None:
    """Resolve principal for EDC_AUTH_MODE=oidc via JWKS-backed RS256 JWT."""

    selection = parse_authorization(request.headers)
    if selection.state is AuthorizationState.MALFORMED:
        raise MalformedAuthorizationHeader
    token: str | None = None
    if selection.state is AuthorizationState.BEARER:
        token = selection.token
    else:
        token = (request.cookies.get(SESSION_COOKIE_NAME) or "").strip() or None
    if not token:
        return None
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


def _principal_from_authorization(
    request: Request,
    *,
    static_only: bool = False,
) -> Principal | None:
    selection = parse_authorization(request.headers)
    if selection.state is AuthorizationState.MALFORMED:
        raise MalformedAuthorizationHeader
    if selection.state is AuthorizationState.BEARER:
        assert selection.token is not None
        return principal_from_presented_token(
            selection.token,
            required_jwt_token_use="access",
            static_only=static_only,
        )
    if static_only:
        return None
    # FE001: accept the HttpOnly cookie only when Authorization is absent.
    token = (request.cookies.get(SESSION_COOKIE_NAME) or "").strip()
    if not token:
        return None
    return principal_from_presented_token(
        token,
        required_jwt_token_use="browser_session",
        jwt_only=True,
    )


def current_principal(request: Request) -> Principal:
    principal = getattr(request.state, "principal", None)
    if isinstance(principal, Principal):
        return principal
    mode = os.getenv("EDC_AUTH_MODE", AuthMode.DISABLED.value).strip().lower()
    if mode != AuthMode.DISABLED.value:
        raise HTTPException(status_code=401, detail="Authentication required")
    return disabled_auth_principal()


def require_route_scope(principal: Principal, scope: str) -> None:
    try:
        require_scope(principal, scope)
    except AuthError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def bind_request_tenant(principal: Principal, requested_tenant: str | None) -> str:
    """Resolve tenant for the request.

    Contract per Auth tranche: tenant always comes from the authenticated
    Principal for non-disabled modes (never arbitrary caller-supplied value).
    In disabled (local-dev) mode, caller-supplied tenant_id is permitted for
    multi-tenant simulation. Admin paths (e.g. tenant-policy) follow the same
    binding; cross-tenant access for admins is future extension with explicit
    audit + super-admin role.
    """
    effective = requested_tenant or principal.tenant_id
    if principal.auth_type == AuthMode.DISABLED.value:
        # local dev flexibility; still audit the choice for evidence
        try:
            DEFAULT_AUDIT_STORE.record(
                audit_event(
                    event_type="tenant.resolved",
                    outcome=AuditOutcome.SUCCESS,
                    principal=principal,
                    resource=effective,
                    details={"requested": requested_tenant, "source": "disabled-override"},
                )
            )
        except Exception:
            pass
        return effective
    if requested_tenant and requested_tenant != principal.tenant_id:
        # record denied cross-tenant attempt (audit durable when postgres backend)
        try:
            DEFAULT_AUDIT_STORE.record(
                audit_event(
                    event_type="tenant.denied",
                    outcome=AuditOutcome.DENIED,
                    principal=principal,
                    resource=requested_tenant,
                    details={"principal_tenant": principal.tenant_id},
                )
            )
        except Exception:
            pass
        raise HTTPException(
            status_code=403,
            detail=(
                f"principal tenant {principal.tenant_id!r} cannot access "
                f"{requested_tenant!r}"
            ),
        )
    # normal case: from principal, audit for durable trail
    try:
        DEFAULT_AUDIT_STORE.record(
            audit_event(
                event_type="tenant.resolved",
                outcome=AuditOutcome.SUCCESS,
                principal=principal,
                resource=principal.tenant_id,
                details={"requested": requested_tenant, "source": "principal"},
            )
        )
    except Exception:
        pass
    return principal.tenant_id
