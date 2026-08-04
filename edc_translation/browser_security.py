"""Browser-only request integrity and response hardening.

Bearer-authenticated API clients remain independent from the browser session
channel.  Requests that rely on the HttpOnly browser cookie must prove both a
trusted browser origin and possession of a token bound to that exact cookie.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import os
import re
import secrets
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import HTMLResponse, JSONResponse, Response

from edc_translation.auth_middleware import SESSION_COOKIE_NAME
from edc_translation.credential_channel import AuthorizationState, parse_authorization
from edc_translation.deployment_policy import LOCAL_DEPLOYMENT_ENVIRONMENTS


CSRF_HEADER_NAME = "X-EDC-CSRF-Token"
TRUSTED_ORIGINS_ENV = "EDC_BROWSER_TRUSTED_ORIGINS"
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_SESSION_PATH = "/api/v1/translation/session"
_LOCAL_CSRF_SECRET = secrets.token_bytes(32)
_DNS_LABEL = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


class BrowserSecurityConfigurationError(ValueError):
    """Raised when browser security configuration cannot be used safely."""


def _canonical_origin(value: str) -> str:
    """Return a strict HTTP(S) origin without accepting URL-like ambiguity."""

    candidate = value.strip()
    if not candidate or candidate == "null":
        raise ValueError("origin is missing or opaque")
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("origin is malformed") from exc
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("origin must be an absolute HTTP(S) origin")
    if parsed.username or parsed.password:
        raise ValueError("origin credentials are not allowed")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("origin must not contain a path, query, or fragment")
    host = parsed.hostname.lower().rstrip(".")
    if not host:
        raise ValueError("origin host is empty")
    _validate_hostname(host)
    default_port = 80 if parsed.scheme == "http" else 443
    rendered_host = f"[{host}]" if ":" in host else host
    authority = (
        rendered_host
        if port in {None, default_port}
        else f"{rendered_host}:{port}"
    )
    return f"{parsed.scheme}://{authority}"


def _validate_hostname(host: str) -> None:
    """Reject ambiguous, Unicode, and syntactically invalid hostnames."""

    try:
        ipaddress.ip_address(host)
        return
    except ValueError:
        pass
    if len(host) > 253 or any(not _DNS_LABEL.fullmatch(label) for label in host.split(".")):
        raise ValueError("origin hostname is invalid")


def _is_loopback_origin(origin: str) -> bool:
    hostname = urlsplit(origin).hostname
    if hostname is None:
        return False
    if hostname.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def _configured_origins(deployment: str) -> frozenset[str] | None:
    configured = os.getenv(TRUSTED_ORIGINS_ENV, "").strip()
    if not configured:
        return None
    origins: set[str] = set()
    for value in configured.split(","):
        if not value.strip():
            raise ValueError("empty trusted-origin entry")
        origin = _canonical_origin(value)
        if (
            deployment not in LOCAL_DEPLOYMENT_ENVIRONMENTS
            and not origin.startswith("https://")
        ):
            raise ValueError("non-local trusted origins must use HTTPS")
        origins.add(origin)
    return frozenset(origins)


def trusted_browser_origins(request: Request) -> frozenset[str]:
    """Resolve trusted origins without trusting proxy-forwarded headers."""

    deployment = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    try:
        origins = _configured_origins(deployment)
    except ValueError as exc:
        raise BrowserSecurityConfigurationError(
            f"{TRUSTED_ORIGINS_ENV} is invalid"
        ) from exc
    if origins is not None:
        return frozenset(origins)

    if deployment not in LOCAL_DEPLOYMENT_ENVIRONMENTS:
        raise BrowserSecurityConfigurationError(
            f"{TRUSTED_ORIGINS_ENV} is required outside local/dev/test"
        )

    # Local development can use the actual ASGI request origin. Deliberately do
    # not consume Forwarded/X-Forwarded-*. Only independently recognizable
    # loopback hosts are safe from Host spoofing and DNS rebinding here.
    try:
        origin = _canonical_origin(f"{request.url.scheme}://{request.url.netloc}")
    except ValueError as exc:
        raise BrowserSecurityConfigurationError("request origin is invalid") from exc
    if not _is_loopback_origin(origin):
        raise BrowserSecurityConfigurationError(
            f"{TRUSTED_ORIGINS_ENV} is required for non-loopback hosts"
        )
    return frozenset({origin})


def browser_security_configuration_status() -> tuple[bool, str]:
    """Validate browser-origin configuration without needing a request."""

    deployment = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    try:
        origins = _configured_origins(deployment)
    except ValueError:
        return False, "trusted_origins_invalid"
    if origins is None:
        if deployment in LOCAL_DEPLOYMENT_ENVIRONMENTS:
            return True, "loopback_request_origin_fallback"
        return False, "trusted_origins_required"
    return True, "trusted_origins_configured"


def csrf_token_for_session(session_token: str) -> str:
    """Create a domain-separated token bound to one browser session cookie."""

    secret_text = os.getenv("EDC_JWT_SECRET", "").strip()
    deployment = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    if secret_text:
        secret = secret_text.encode("utf-8")
    elif deployment in LOCAL_DEPLOYMENT_ENVIRONMENTS:
        secret = _LOCAL_CSRF_SECRET
    else:
        raise BrowserSecurityConfigurationError(
            "browser CSRF signing is unavailable"
        )
    digest = hmac.new(
        secret,
        b"edc-translation-browser-csrf-v1\0" + session_token.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _origin_is_trusted(request: Request) -> bool:
    values = request.headers.getlist("origin")
    if len(values) != 1:
        return False
    supplied = values[0]
    try:
        origin = _canonical_origin(supplied)
    except ValueError:
        return False
    return origin in trusted_browser_origins(request)


def _csrf_token_is_valid(request: Request, session_token: str) -> bool:
    values = request.headers.getlist(CSRF_HEADER_NAME)
    if len(values) != 1:
        return False
    supplied = values[0].strip()
    if not supplied or len(supplied) > 256:
        return False
    # hmac.compare_digest(str, str) requires ASCII; non-ASCII would TypeError → 500
    # instead of 403 CSRF rejection (c12-a08).
    if not supplied.isascii():
        return False
    expected = csrf_token_for_session(session_token)
    return hmac.compare_digest(supplied, expected)


def _apply_standard_security_headers(response: Response, request: Request) -> None:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), geolocation=(), microphone=()",
    )
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'none'; base-uri 'none'; frame-ancestors 'none'",
    )
    deployment = os.getenv("EDC_DEPLOYMENT_ENV", "local").strip().lower() or "local"
    if deployment not in LOCAL_DEPLOYMENT_ENVIRONMENTS:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")


class BrowserSecurityMiddleware(BaseHTTPMiddleware):
    """Protect cookie-authenticated mutations and harden HTTP responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        rejection: Response | None = None
        if request.method in _UNSAFE_METHODS:
            session_token = (request.cookies.get(SESSION_COOKIE_NAME) or "").strip()
            authorization = parse_authorization(request.headers)
            bearer = authorization.state is AuthorizationState.BEARER
            if authorization.state is AuthorizationState.MALFORMED:
                rejection = JSONResponse(
                    status_code=401,
                    content={"detail": "Malformed Authorization header"},
                )
            elif len(request.headers.getlist("origin")) > 1:
                rejection = JSONResponse(
                    status_code=403,
                    content={"detail": "Exactly one Origin header is permitted"},
                )
            elif len(request.headers.getlist(CSRF_HEADER_NAME)) > 1:
                rejection = JSONResponse(
                    status_code=403,
                    content={"detail": "Exactly one browser CSRF header is permitted"},
                )
            browser_session_bootstrap = (
                request.url.path == _SESSION_PATH and request.method == "POST"
            )
            cookie_channel = bool(session_token and not bearer)
            if rejection is None and (browser_session_bootstrap or cookie_channel):
                try:
                    trusted_origin = _origin_is_trusted(request)
                except BrowserSecurityConfigurationError:
                    rejection = JSONResponse(
                        status_code=500,
                        content={"detail": "Browser security configuration is invalid"},
                    )
                else:
                    if not trusted_origin:
                        rejection = JSONResponse(
                            status_code=403,
                            content={"detail": "Trusted browser origin required"},
                        )
                if (
                    rejection is None
                    and cookie_channel
                    and not browser_session_bootstrap
                ):
                    try:
                        valid_csrf = _csrf_token_is_valid(request, session_token)
                    except BrowserSecurityConfigurationError:
                        rejection = JSONResponse(
                            status_code=500,
                            content={"detail": "Browser security configuration is invalid"},
                        )
                    else:
                        if not valid_csrf:
                            rejection = JSONResponse(
                                status_code=403,
                                content={"detail": "Valid browser CSRF token required"},
                            )

        response = rejection if rejection is not None else await call_next(request)
        _apply_standard_security_headers(response, request)
        return response


def secured_html_response(html: str, *, no_store: bool = True) -> HTMLResponse:
    """Render trusted inline assets with a per-response CSP nonce."""

    nonce = secrets.token_urlsafe(18)
    rendered = html.replace("<style>", f'<style nonce="{nonce}">').replace(
        "<script>", f'<script nonce="{nonce}">'
    )
    headers = {
        "Content-Security-Policy": (
            "default-src 'none'; base-uri 'none'; connect-src 'self'; "
            "form-action 'self'; frame-ancestors 'none'; img-src 'self' data:; "
            f"object-src 'none'; script-src 'nonce-{nonce}'; "
            f"style-src 'nonce-{nonce}'"
        )
    }
    if no_store:
        headers["Cache-Control"] = "no-store"
    return HTMLResponse(rendered, headers=headers)
